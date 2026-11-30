// Browser-wide DevTools observation from a trusted collector, separate from the test driver.
import { existsSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const [, , browser, output, httpPath, ssePath] = process.argv;
const target = await (await fetch(browser + "/json/new?about:blank", {method: "PUT"})).json();
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
const requests = new Map();
const responses = new Map();
const messages = [];
const navigations = [];
let sequence = 0;
let ordinal = 0;
socket.addEventListener("message", ({ data }) => {
    const event = JSON.parse(data);
    const params = event.params;
    ordinal++;
    if (event.method === "Page.frameNavigated" && !params.frame.parentId) {
        navigations.push({ frame: params.frame.id, loader: params.frame.loaderId, url: params.frame.url, sequence: ordinal });
    }
    if (event.method === "Network.requestWillBeSent") requests.set(params.requestId, { ...params, sequence: ordinal });
    if (event.method === "Network.responseReceived") responses.set(params.requestId, { ...params, sequence: ordinal });
    if (event.method === "Network.eventSourceMessageReceived") messages.push({ ...params, sequence: ordinal });
    if (pending.has(event.id)) {
        const { resolve, reject } = pending.get(event.id);
        pending.delete(event.id);
        if (event.error) reject(Error(event.error.message));
        else resolve(event.result);
    }
});
function call(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++sequence;
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

async function snapshot(address) {
    const result = await fetch(address, { redirect: "error", signal: AbortSignal.timeout(5000) });
    return { method: "GET", address: result.url, status: result.status, body: await result.json() };
}

async function observeWindow(id, start, before, selectors, stateAddress) {
    const navigation = navigations.at(-1);
    if (!navigation || navigation.sequence <= start) return null;
    const boundary = ordinal;
    const dom = await call("Runtime.evaluate", { expression: `Object.fromEntries(
        Object.entries(${JSON.stringify(selectors)}).map(([field, spec]) => {
            const node = document.querySelector(spec.selector);
            const raw = node && (spec.attribute ? node.getAttribute(spec.attribute) : node.textContent.trim());
            const value = raw !== null && (spec.json || spec.jsonField) ? JSON.parse(raw) : raw;
            return [field, spec.jsonField && value !== null ? value[spec.jsonField] : value];
        }))`, returnByValue: true });
    if (dom.exceptionDetails || !dom.result.value) throw Error("approved DOM snapshot failed");
    const state = await snapshot(stateAddress);
    const network = [];
    const belongs = (request, response) => request && request.frameId === navigation.frame &&
        request.loaderId === navigation.loader && response.loaderId === navigation.loader &&
        request.sequence > start && response.sequence <= boundary;
    const record = (request, response, sequence, value) => ({
        frame: request.frameId, loader: request.loaderId, requestSequence: request.sequence,
        responseSequence: response.sequence, sequence, value
    });
    for (const [requestId, entry] of responses) {
        const request = requests.get(requestId);
        const response = entry.response;
        if (!belongs(request, entry) || response.url !== httpPath || response.status !== 200) continue;
        const body = await call("Network.getResponseBody", { requestId });
        const contents = body.base64Encoded ? Buffer.from(body.body, "base64").toString("utf8") : body.body;
        network.push(record(request, entry, entry.sequence, { id: requestId, kind: "HTTP",
            method: request.request.method, address: response.url, status: response.status, body: JSON.parse(contents) }));
    }
    for (const message of messages) {
        const entry = responses.get(message.requestId);
        const request = requests.get(message.requestId);
        if (!entry || !belongs(request, entry) || message.sequence > boundary) continue;
        const response = entry.response;
        if (response.url !== ssePath || response.status !== 200) continue;
        network.push(record(request, entry, message.sequence, {
            id: "message:" + message.requestId + ":" + message.eventId, kind: "SSE", address: response.url,
            status: response.status, mimeType: response.mimeType, event: message.eventName,
            eventId: message.eventId, requestId: message.requestId, data: JSON.parse(message.data)
        }));
    }
    if (navigations.at(-1) !== navigation) throw Error("navigation changed during independent observation");
    return { id, start, end: ordinal, navigation, network, dom: dom.result.value, before, state };
}

const deadline = setTimeout(() => process.exit(2), 120_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await call("Page.enable");
    await call("Network.enable");
    const selectors = JSON.parse(await readFile(join(output, "dom-contract.json"), "utf8"));
    const { slots, state } = JSON.parse(await readFile(join(output, "scene-contract.json"), "utf8"));
    const windows = [];
    let before = await snapshot(state);
    let start = ordinal;
    await writeFile(join(output, "target.json"), JSON.stringify(target), { flag: "wx" });
    for (const [index, id] of slots.entries()) {
        const request = join(output, "requests", `checkpoint-${index}`);
        while (!existsSync(request) && !existsSync(join(output, "done"))) {
            await new Promise(resolve => setTimeout(resolve, 30));
        }
        if (!existsSync(request)) break;
        const window = await observeWindow(id, start, before, selectors, state);
        if (window) windows.push(window);
        if (index + 1 < slots.length) before = await snapshot(state);
        start = ordinal;
        await writeFile(join(output, "requests", `observed-${index}`), "", { flag: "wx" });
    }
    await writeFile(join(output, "windows.json"), JSON.stringify(windows), { flag: "wx" });
} finally {
    clearTimeout(deadline);
    socket.close();
}
