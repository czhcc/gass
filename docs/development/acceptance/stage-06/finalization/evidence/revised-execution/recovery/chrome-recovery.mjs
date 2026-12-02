// Independent observer for a single unchanged Chrome document across two JVMs.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";

const [debug, origin, run] = process.argv.slice(2);
const target = (await (await fetch(debug + "/json/list")).json()).find(row => row.type === "page");
assert.ok(target);
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
});
let sequence = 0;
const pending = new Map();
const trace = { target: target.id, navigation: [], routes: {}, frames: [] };
const interesting = path => path.startsWith("/api/runs/" + run) || path === "/api/auth/login" || path === "/api/auth/me";

socket.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    const p = message.params;
    if (message.method === "Page.frameNavigated" && !p.frame.parentId) {
        trace.navigation.push({ id: p.frame.id, loader: p.frame.loaderId, url: p.frame.url, time: Date.now() });
    }
    if (message.method === "Network.requestWillBeSent" && p.request.url.startsWith(origin + "/api/")) {
        const url = new URL(p.request.url);
        if (interesting(url.pathname)) Object.assign(trace.routes[p.requestId] ??= {}, {
            method: p.request.method, path: url.pathname + url.search, loader: p.loaderId, frame: p.frameId, started: Date.now(),
        });
    }
    if (message.method === "Network.requestWillBeSentExtraInfo") {
        const entry = Object.entries(p.headers).find(([key]) => key.toLowerCase() === "last-event-id");
        if (entry) (trace.routes[p.requestId] ??= {}).lastEventId = Number(entry[1]);
    }
    if (message.method === "Network.responseReceived" && trace.routes[p.requestId]) {
        const route = trace.routes[p.requestId];
        const entry = Object.entries(p.response.headers).find(([key]) => key.toLowerCase() === "x-review-exchange");
        Object.assign(route, { status: p.response.status, mime: p.response.mimeType, ref: entry?.[1] ?? null });
    }
    if (message.method === "Network.eventSourceMessageReceived" && p.eventName === "simulation" &&
        trace.routes[p.requestId]?.path?.startsWith("/api/runs/" + run + "/stream")) {
        trace.frames.push({ request: p.requestId, id: Number(p.eventId), journal: JSON.parse(p.data), time: Date.now() });
    }
    if (message.method === "Network.loadingFailed" && trace.routes[p.requestId]) {
        trace.routes[p.requestId].closed = { time: Date.now(), outcome: p.errorText };
    }
    if (message.method === "Network.loadingFinished" && trace.routes[p.requestId]) {
        trace.routes[p.requestId].closed = { time: Date.now(), outcome: "loadingFinished" };
    }
    if (pending.has(message.id)) {
        const { resolve, reject } = pending.get(message.id);
        pending.delete(message.id);
        message.error ? reject(new Error(message.error.message)) : resolve(message.result);
    }
});

function cdp(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++sequence;
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

async function evaluate(expression) {
    const result = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (result.exceptionDetails) throw Error(result.result.description || "browser evaluation failed");
    return result.result.value;
}

async function until(fn, title, ms = 18000) {
    const stop = Date.now() + ms;
    while (Date.now() < stop) {
        const value = await fn();
        if (value) return value;
        await delay(60);
    }
    throw Error("Timed out waiting for " + title);
}

async function pickRun() {
    await until(() => evaluate(`Array.from(document.querySelector('select[aria-label]')?.options || [])
        .some(option => option.value === ${JSON.stringify(run)})`), "real workbench run list");
    await evaluate(`(() => { const control = document.querySelector('select[aria-label]');
        if (control.value !== ${JSON.stringify(run)}) { control.value = ${JSON.stringify(run)};
            control.dispatchEvent(new Event('change', { bubbles: true })); } })()`);
    await until(() => evaluate(`document.querySelector('select[aria-label]')?.value === ${JSON.stringify(run)}
        && !!document.querySelector('[data-testid=world-version]')`), "the nominated run's visible state");
}

async function click(names) {
    const expression = `(() => { const button = [...document.querySelectorAll('button')]
        .find(control => !control.disabled && ${JSON.stringify(names)}.includes(control.textContent.trim()));
        if (!button) return false; button.click(); return true; })()`;
    await until(() => evaluate(expression), "product control " + names.join(" / "));
}

await cdp("Page.enable");
await cdp("Network.enable");
trace.version = await cdp("Browser.getVersion");
await cdp("Page.addScriptToEvaluateOnNewDocument", { source: `
  (() => {
    const NativeEventSource = EventSource;
    const instances = [];
    Object.defineProperty(window, "__reviewNativeStreams", { value: instances });
    window.EventSource = class extends NativeEventSource {
      constructor(url, options) {
        super(url, options);
        const observer = { url: this.url, signals: [] };
        instances.push(observer);
        this.addEventListener("open", () => observer.signals.push({kind:"open", time:Date.now(), readyState:this.readyState}));
        this.addEventListener("error", () => observer.signals.push({kind:"error", time:Date.now(), readyState:this.readyState}));
      }
    };
  })();
` });

async function dispatch(command) {
    switch (command.op) {
        case "navigate":
            await cdp("Page.navigate", { url: origin + command.path });
            return until(() => evaluate("document.readyState === 'complete' && location.origin === " + JSON.stringify(origin)), "the product page");
        case "login":
            return evaluate(`(async () => {
                const result = await fetch('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'},
                    body:${JSON.stringify(JSON.stringify(command.credentials))}});
                const identity = await fetch('/api/auth/me');
                return {status:result.status, identity:identity.status, user:(await identity.json()).username};
            })()`);
        case "pick-run":
            await pickRun();
            return true;
        case "click":
            await click(command.names);
            return true;
        case "version":
            return until(() => evaluate(`document.querySelector('[data-testid=world-version]')?.textContent.trim()
                .endsWith(': ' + ${command.version})`), "committed workbench version " + command.version);
        case "candidate":
            return until(() => evaluate(`document.querySelector('[data-testid=candidate-object-name]')?.textContent.trim()
                === ${JSON.stringify(command.name)}`), "the actual pending read-only candidate preview");
        case "dom":
            return evaluate(`({run:document.querySelector('select[aria-label]')?.value,
                version:document.querySelector('[data-testid=world-version]')?.textContent.trim(),
                status:document.querySelector('[data-testid=run-status]')?.textContent.trim(),
                candidate:document.querySelector('[data-testid=candidate-object-name]')?.textContent.trim(),
                object:document.querySelector('[data-testid=object-name]')?.textContent.trim(),
                streams:window.__reviewNativeStreams})`);
        case "object":
            return until(() => evaluate(`(() => {
                const control = [...document.querySelectorAll('article select')]
                    .find(node => [...node.options].some(option => option.value === ${JSON.stringify(command.object)}));
                if (!control) return false;
                control.value = ${JSON.stringify(command.object)};
                control.dispatchEvent(new Event('change', {bubbles:true}));
                return !!document.querySelector('[data-testid=object-name]');
            })()`), "device details");
        case "tail":
            return until(() => trace.frames.some(row => row.id === command.sequence), "Chrome SSE sequence " + command.sequence);
        case "after-restart":
            return until(() => evaluate(`window.__reviewNativeStreams.some(row =>
                row.url.includes(${JSON.stringify("/api/runs/" + run + "/stream?after=")}) &&
                row.signals.filter(signal => signal.kind === "open").length >= 2 &&
                row.signals.some(signal => signal.kind === "error"))`), "native reconnect of the same stream object", 32000);
        case "resume":
            // The product button reloads the workbench and replaces its stream. Use its real route
            // from the authenticated page to observe this same native EventSource through T3.
            return evaluate(`(async () => { const reply = await fetch(${JSON.stringify("/api/runs/" + run + "/resume")},
                {method:"POST", headers:{"Content-Type":"application/json"},body:"{}"});
                return {status:reply.status,body:await reply.json()}; })()`);
        case "trace":
            return trace;
        case "screenshot":
            writeFileSync(command.path, Buffer.from((await cdp("Page.captureScreenshot", {format:"png"})).data, 'base64'), {flag:"wx"});
            return true;
        default:
            throw Error("unknown browser operation");
    }
}

console.log(JSON.stringify({ ready: true, target: target.id }));
try {
    for await (const line of createInterface({ input: process.stdin, terminal: false })) {
        const command = JSON.parse(line);
        if (command.op === "finish") break;
        try { console.log(JSON.stringify({ result: await dispatch(command) })); }
        catch (error) { console.log(JSON.stringify({ error: String(error) })); }
    }
} finally {
    socket.close();
    process.stdin.destroy();
}
