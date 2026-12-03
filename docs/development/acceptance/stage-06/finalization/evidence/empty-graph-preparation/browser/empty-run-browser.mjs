import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as wait } from "node:timers/promises";

const env = process.env;
const debug = new URL(env.S6_EMPTY_CDP);
const frontend = new URL(env.S6_EMPTY_FRONTEND);
assert.ok([debug, frontend].every(url => url.protocol === "http:" && url.hostname === "127.0.0.1"));
const run = env.S6_EMPTY_RUN;
const scene = env.S6_EMPTY_SCENE;
assert.match(run, /^[0-9a-f-]{36}$/i);
const base = "/api/runs/" + run;
const absent = "00000000-0000-4000-8000-00000000000e";
const missingPath = "/api/runs/" + absent + "/state";
const out = env.S6_EMPTY_OUTPUT;
const info = await (await fetch(new URL("/json/version", debug))).json();
const [target] = (await (await fetch(new URL("/json/list", debug))).json()).filter(entry => entry.type === "page");
assert.ok(target);
const socket = new WebSocket(target.webSocketDebuggerUrl);
const calls = new Map();
const requests = [];
const eventSourceCalls = [];
const runtimeExceptions = [];
const consoleErrors = [];
const keyboard = [];
const captures = [];
let serial = 0;
let redirect;
const observation = { scene, run, browserVersion: info.Browser, native: null, requests, eventSourceCalls,
                      runtimeExceptions, consoleErrors, keyboard, captures, failure: null };

function cdp(method, params = {}) {
    const id = ++serial;
    return new Promise((done, reject) => {
        calls.set(id, { done, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

socket.addEventListener("message", ({ data }) => {
    const event = JSON.parse(data);
    const row = event.params;
    if (event.method === "Network.requestWillBeSent" && row.request.url.startsWith(frontend.origin + "/api/")) {
        requests.push({ requestId: row.requestId, loaderId: row.loaderId, frameId: row.frameId,
                        method: row.request.method, path: new URL(row.request.url).pathname,
                        search: new URL(row.request.url).search, stamp: row.timestamp });
    }
    if (event.method === "Network.responseReceived") {
        const matched = requests.findLast(entry => entry.requestId === row.requestId);
        if (matched) Object.assign(matched, { status: row.response.status,
            responsePath: new URL(row.response.url).pathname, mime: row.response.mimeType, responseStamp: row.timestamp });
    }
    if (event.method === "Network.loadingFailed") {
        const matched = requests.findLast(entry => entry.requestId === row.requestId);
        if (matched) Object.assign(matched, { error: row.errorText, cancelled: row.canceled ?? false });
    }
    if (event.method === "Network.eventSourceMessageReceived" && row.eventName === "simulation") {
        eventSourceCalls.push({ requestId: row.requestId, stamp: row.timestamp, cursor: row.eventId,
                               frameUtf8: row.data, event: JSON.parse(row.data) });
    }
    if (event.method === "Runtime.exceptionThrown") {
        runtimeExceptions.push({ text: row.exceptionDetails.text,
            description: row.exceptionDetails.exception?.description });
    }
    if (event.method === "Log.entryAdded" && row.entry.level === "error") {
        consoleErrors.push({ source: row.entry.source, text: row.entry.text, url: row.entry.url });
    }
    if (event.method === "Fetch.requestPaused") {
        if (redirect && !redirect.requestId && row.request.method === "GET" &&
            row.request.url === frontend.origin + base + "/state") {
            Object.assign(redirect, { originalPath: base + "/state", routedPath: missingPath,
                                      requestId: row.requestId, networkId: row.networkId });
            void cdp("Fetch.continueRequest", { requestId: row.requestId,
                url: new URL(missingPath, frontend).href });
        } else {
            void cdp("Fetch.continueRequest", { requestId: row.requestId });
        }
    }
    const call = calls.get(event.id);
    if (call) {
        calls.delete(event.id);
        if (event.error) call.reject(Error(event.error.message));
        else call.done(event.result);
    }
});

async function page(fn, ...args) {
    const result = await cdp("Runtime.evaluate", {
        expression: '(' + fn.toString() + ')(...' + JSON.stringify(args) + ')', awaitPromise: true, returnByValue: true,
    });
    if (result.exceptionDetails) throw Error(result.result.description ?? "Actual browser evaluation failed");
    return result.result.value;
}

async function until(read, description) {
    for (let index = 0; index < 160; index++) {
        const result = await read();
        if (result) return result;
        await wait(55);
    }
    throw Error("Timed out waiting for " + description);
}

const namedButton = label => page(text => [...document.querySelectorAll("button")]
    .some(button => button.innerText.trim() === text), label);

async function focusButton(label) {
    await until(() => namedButton(label), "visible actual button " + label);
    assert.equal(await page(text => {
        const button = [...document.querySelectorAll("button")].find(entry => entry.innerText.trim() === text);
        button.focus();
        return document.activeElement === button;
    }, label), true);
}

async function focused() {
    return page(() => {
        const active = document.activeElement;
        return { tag: active.tagName, label: active.getAttribute("aria-label") ?? active.innerText.trim(),
                 disabled: Boolean(active.disabled) };
    });
}

async function press(key, shift = false) {
    const current = await focused();
    const code = key === "Tab" ? 9 : 13;
    const input = { key, code: key, windowsVirtualKeyCode: code, nativeVirtualKeyCode: code, modifiers: shift ? 8 : 0 };
    await cdp("Input.dispatchKeyEvent", { type: "keyDown", ...input, ...(key === "Enter" ? { text: "\r" } : {}) });
    await cdp("Input.dispatchKeyEvent", { type: "keyUp", ...input });
    const after = await focused();
    keyboard.push({ key, shift, before: current, after });
    return after;
}

async function selectRun() {
    await until(() => page(id => Boolean(document.querySelector(
        'select[aria-label="运行 / 分支"],select[aria-label="Run / branch"]')?.querySelector('option[value="' + id + '"]')), run),
    "the actual workbench run picker receiving the newly seeded run");
    await page(id => {
        const picker = document.querySelector('select[aria-label="运行 / 分支"],select[aria-label="Run / branch"]');
        if (picker.value !== id) {
            picker.value = id;
            picker.dispatchEvent(new Event("change", { bubbles: true }));
        }
    }, run);
}

async function ready(language) {
    await until(() => page((id, locale) => {
        const picker = document.querySelector('select[aria-label="运行 / 分支"],select[aria-label="Run / branch"]');
        return picker?.value === id
            && Boolean(document.querySelector('[data-testid="world-version"]')?.textContent.trim().endsWith(": 0"))
            && document.documentElement.lang === locale;
    }, run, language), "same run's empty live workbench at " + language);
}

async function evidence(label, language) {
    await until(() => page(() => document.readyState === "complete"), "complete document");
    const snapshot = await page(() => {
        const article = document.querySelector('[aria-label="关联图"],[aria-label="Relationship graph"]');
        const picker = document.querySelector('select[aria-label="运行 / 分支"],select[aria-label="Run / branch"]');
        const list = document.querySelector('[aria-label="事件列表"],[aria-label="Event list"]');
        return {
            href: location.href, lang: document.documentElement.lang,
            heading: [...document.querySelectorAll("h2")].map(row => row.textContent.trim()),
            run: picker?.value, workbenchPresent: Boolean(picker),
            runStatus: document.querySelector('[data-testid="run-status"]')?.innerText.trim(),
            mutatingControls: [...document.querySelectorAll("button")].filter(button => /^(Compute one step|Resume computation|Pause computation|Stop run|计算单步|继续计算|暂停计算|停止运行)$/.test(button.innerText.trim())).map(b => ({label:b.innerText.trim(),disabled:b.disabled})),
            graph: article && { label: article.getAttribute("aria-label"), text: article.innerText,
                optionLabels: [...article.querySelectorAll("select")].map(control => [...control.options].map(item => item.value)) },
            alerts: [...document.querySelectorAll('[role="alert"]')].map(element => element.innerText),
            timeline: list?.innerText ?? null, locale: document.querySelector("header button")?.innerText.trim(),
            timeAndVersion: article?.querySelector('[data-testid="world-version"]')?.parentElement?.innerText,
        };
    });
    const { nodes } = await cdp("Accessibility.getFullAXTree");
    assert.ok(nodes.length > 0);
    const png = await cdp("Page.captureScreenshot", { format: "png", fromSurface: true });
    const axFile = label + "-ax.json";
    writeFileSync(join(out, axFile), JSON.stringify({ label, nodes }) + "\n", { flag: "wx" });
    const shot = label + ".png";
    writeFileSync(join(out, shot), Buffer.from(png.data, "base64"), { flag: "wx" });
    captures.push({ label, language, snapshot, axFile, shot, focus: await focused() });
    assert.equal(snapshot.lang, language);
    assert.equal(snapshot.run, run);
    return { nodes, snapshot };
}

function axHas(nodes, role, name) {
    return nodes.some(row => !row.ignored && row.role?.value === role && row.name?.value === name);
}

function verifyEmpty(facts, language) {
    const zh = language === "zh-CN";
    assert.ok(facts.snapshot.heading.includes(zh ? "推演工作台" : "Simulation studio"));
    assert.deepEqual(facts.snapshot.graph.optionLabels, [[""], [""]]);
    assert.ok(facts.snapshot.graph.text.includes(zh ? "图谱中暂无对象或关系。" : "This graph has no objects or relationships."));
    assert.equal(facts.snapshot.runStatus, zh ? "只读查看" : "Read-only inspection");
    assert.equal(facts.snapshot.mutatingControls.length, 4);
    assert.ok(facts.snapshot.mutatingControls.every(button => button.disabled));
    assert.ok(facts.snapshot.timeAndVersion.includes(zh ? "模拟时间: 0" : "Simulation time: 0"));
    assert.ok(facts.snapshot.timeAndVersion.includes(zh ? "状态版本: 0" : "State version: 0"));
    assert.ok(axHas(facts.nodes, "button", zh ? "English" : "中文"));
    assert.ok(axHas(facts.nodes, "combobox", zh ? "运行 / 分支" : "Run / branch"));
    assert.ok(axHas(facts.nodes, "article", zh ? "关联图" : "Relationship graph"));
    assert.deepEqual(facts.snapshot.alerts, []);
}

async function runExecution() {
    await Promise.all([cdp("Page.enable"), cdp("Network.enable"), cdp("Runtime.enable"),
        cdp("Accessibility.enable"), cdp("Log.enable")]);
    const cookie = await cdp("Network.setCookie", { url: frontend.origin, name: "JSESSIONID",
        value: env.S6_EMPTY_SESSION, httpOnly: true, path: "/" });
    assert.equal(cookie.success, true);
    await cdp("Page.addScriptToEvaluateOnNewDocument", { source: `
        const openSources = new Map();
        const Native = window.EventSource;
        window.EventSource = class extends Native {
            constructor(url, options) { super(url, options); openSources.set(new URL(url, location.href).pathname, this); }
        };
        Object.defineProperty(window, '__reviewStage6Deliver', { value: (path, value) =>
            openSources.get(path)?.dispatchEvent(new MessageEvent('simulation', { data: JSON.stringify(value) })) });
    ` });
    if ((await page(() => location.href)) !== "about:blank") {
        await cdp("Page.navigate", { url: "about:blank" });
        await until(() => page(() => location.href === "about:blank"), "new independent browser document");
    }
    await cdp("Page.navigate", { url: new URL("/#/studio", frontend).href });
    await selectRun();
    await ready("zh-CN");
    verifyEmpty(await evidence("01-empty-zh", "zh-CN"), "zh-CN");

    await focusButton("English");
    assert.equal((await press("Tab")).label, "注销");
    assert.equal((await press("Tab", true)).label, "English");
    await press("Enter");
    await ready("en");
    verifyEmpty(await evidence("02-empty-en", "en"), "en");
    await page(() => document.querySelector('select[aria-label="Run / branch"]').focus());
    assert.equal((await press("Tab")).label, "Refresh");
    assert.equal((await press("Tab", true)).label, "Run / branch");
    assert.equal((await press("Tab")).label, "Refresh");

    await until(() => requests.some(row => row.path === base + "/stream" && row.status === 200), "real workbench SSE");
    const native = await page(path => new Promise((resolve, reject) => {
        const stream = new EventSource(path + "?after=0");
        const timer = setTimeout(() => { stream.close(); reject(new Error("Persisted SSE was not delivered")); }, 7000);
        stream.addEventListener("simulation", event => {
            clearTimeout(timer);
            stream.close();
            resolve({ cursor: event.lastEventId, event: JSON.parse(event.data), frameUtf8: event.data });
        });
    }), base + "/stream");
    const wire = await until(() => eventSourceCalls.find(row => row.event.runId === run &&
        row.cursor === native.cursor && row.frameUtf8 === native.frameUtf8), "Chrome Network CDP native EventSource frame");
    assert.equal(native.event.runId, run);
    assert.equal(native.event.simulationTime, 0);
    observation.native = { ...native, requestId: wire.requestId };
    // Refresh one's actual native workbench stream after the read-only independent stream.
    const currentStreams = requests.filter(row => row.path === base + "/stream" && row.search !== "?after=0").length;
    await press("Enter");
    await ready("en");
    await until(() => requests.filter(row => row.path === base + "/stream" && row.search !== "?after=0" &&
        row.status === 200).length > currentStreams, "workbench stream after keyboard refresh");

    const marker = "STAGE6_FOREIGN_FIXTURE_PRIVATE";
    const unknown = "FROZEN_LEGACY_UNKNOWN";
    const tail = Number(env.S6_EMPTY_SEQUENCE);
    const attempt = await page((path, id, foreign, sequence, type, privateMarker) => {
        const picker = document.querySelector('select:has(option[value="all"])');
        picker.value = "all";
        picker.dispatchEvent(new Event("change", { bubbles: true }));
        const fail = window.__reviewStage6Deliver(path,
            { runId: foreign, sequence: sequence + 1, eventType: type + "_FOREIGN", simulationTime: 0,
              agentId: null, payload: { private: privateMarker } });
        const own = window.__reviewStage6Deliver(path,
            { runId: id, sequence: sequence + 1, eventType: type, simulationTime: 0, agentId: null, payload: {} });
        return { fail, own };
    }, base + "/stream", run, absent, tail, unknown, marker);
    assert.equal(attempt.own, true);
    await until(() => page(type => document.body.innerText.includes("Other event (" + type + ")"), unknown), "the actual UI's unknown-type fallback");
    const observed = await evidence("03-unknown-event-browser-negative", "en");
    assert.ok(observed.snapshot.timeline.includes("Other event (" + unknown + ")"));
    assert.ok(!JSON.stringify(observed.nodes).includes(marker) && !JSON.stringify(observed.snapshot).includes(marker));
    assert.equal(await page(token => document.body.textContent.includes(token), marker), false);
    assert.deepEqual(observed.snapshot.graph.optionLabels, [[""], [""]]);
    assert.ok(observed.snapshot.timeAndVersion.includes("State version: 0"));
    observation.syntheticNegative = { origin: "independent browser-only payload injection", unknown, baseSequence: tail,
        foreignPayloadRejected: true, bothClockAndVersionUnchanged: true };

    // The app's Refresh still performs its ordinary requests. Only its state read is sent to the actual API's absent run.
    redirect = {};
    await cdp("Fetch.enable", { patterns: [{ urlPattern: frontend.origin + base + "/state", requestStage: "Request" }] });
    await focusButton("Refresh");
    await press("Enter");
    const error = await until(() => requests.find(row => row.requestId === redirect.networkId && row.status >= 400),
        "actual GASS non-success HTTP for absent run");
    await until(() => page(() => Boolean(document.querySelector('[role="alert"]')?.innerText)), "user-visible workbench error fallback");
    await cdp("Fetch.disable");
    const errorObservation = await evidence("04-real-http-error", "en");
    const directNegative = await page(async url => {
        const response = await fetch(url);
        return { status: response.status, rawUtf8: await response.text() };
    }, missingPath);
    assert.equal(error.status, directNegative.status);
    const negativeBody = JSON.parse(directNegative.rawUtf8);
    assert.ok(errorObservation.snapshot.alerts.some(message => message.includes(negativeBody.message)));
    assert.ok(errorObservation.snapshot.alerts.every(message => !message.includes(marker)));
    assert.ok(errorObservation.nodes.some(row => !row.ignored && row.role?.value === "alert"));
    observation.httpNegative = { original: redirect.originalPath, actual: redirect.routedPath, status: error.status,
        responseUtf8: directNegative.rawUtf8, observationRequestId: error.requestId };
    redirect = null;

    await focusButton("Refresh");
    await press("Enter");
    await ready("en");
    assert.equal(await page(type => document.body.textContent.includes(type), unknown), false);
    await focusButton("中文");
    await press("Enter");
    await ready("zh-CN");
    verifyEmpty(await evidence("05-recovered-zh", "zh-CN"), "zh-CN");
    assert.ok(requests.every(row => row.method === "GET"));
    assert.deepEqual(runtimeExceptions, []);
}

try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await runExecution();
} catch (error) {
    observation.failure = error.stack;
    process.exitCode = 1;
} finally {
    writeFileSync(join(out, "browser-evidence.json"), JSON.stringify(observation, null, 2) + "\n", { flag: "wx" });
    socket.close();
}
