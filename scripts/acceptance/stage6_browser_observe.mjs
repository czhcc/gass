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
let sequence = 0;
socket.addEventListener("message", ({ data }) => {
    const event = JSON.parse(data);
    const params = event.params;
    if (event.method === "Network.requestWillBeSent") requests.set(params.requestId, params.request);
    if (event.method === "Network.responseReceived") responses.set(params.requestId, params.response);
    if (event.method === "Network.eventSourceMessageReceived") messages.push(params);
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
const deadline = setTimeout(() => process.exit(2), 120_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await call("Network.enable");
    await writeFile(join(output, "target.json"), JSON.stringify(target), { flag: "wx" });
    while (!existsSync(join(output, "done"))) await new Promise(resolve => setTimeout(resolve, 50));
    const selectors = JSON.parse(await readFile(join(output, "dom-contract.json"), "utf8"));
    const dom = await call("Runtime.evaluate", { expression: `Object.fromEntries(
        Object.entries(${JSON.stringify(selectors)}).map(([field, spec]) => {
            const node = document.querySelector(spec.selector);
            const raw = node && (spec.attribute ? node.getAttribute(spec.attribute) : node.textContent.trim());
            const value = raw !== null && (spec.json || spec.jsonField) ? JSON.parse(raw) : raw;
            return [field, spec.jsonField && value !== null ? value[spec.jsonField] : value];
        }))`, returnByValue: true });
    if (dom.exceptionDetails || !dom.result.value) throw Error("approved DOM snapshot failed");
    await writeFile(join(output, "rendered.json"), JSON.stringify(dom.result.value), { flag: "wx" });
    const actual = [];
    for (const [id, response] of responses) {
        if (response.url !== httpPath || response.status !== 200) continue;
        const body = await call("Network.getResponseBody", { requestId: id });
        const contents = body.base64Encoded ? Buffer.from(body.body, "base64").toString("utf8") : body.body;
        actual.push({ id, kind: "HTTP", method: requests.get(id)?.method, address: response.url,
                      status: response.status, body: JSON.parse(contents) });
    }
    for (const message of messages) {
        const response = responses.get(message.requestId);
        if (response?.url !== ssePath || response.status !== 200) continue;
        actual.push({ id: "message:" + message.requestId + ":" + message.eventId,
                      kind: "SSE", address: response.url, status: response.status,
                      mimeType: response.mimeType, event: message.eventName, eventId: message.eventId,
                      requestId: message.requestId, data: JSON.parse(message.data) });
    }
    await writeFile(join(output, "network.json"), JSON.stringify(actual), { flag: "wx" });
} finally {
    clearTimeout(deadline);
    socket.close();
}
