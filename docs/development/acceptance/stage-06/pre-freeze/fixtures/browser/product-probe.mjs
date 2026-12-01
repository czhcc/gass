// Observe the running product. The launcher supplies an isolated, real login session.
import { setTimeout as delay } from "node:timers/promises";
import { writeFile } from "node:fs/promises";

const [debug, service, runId, output] = process.argv.slice(2);
const target = await (await fetch(`${debug}/json/new?about:blank`, { method: "PUT" })).json();
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
const responses = new Map();
const navigation = [];
const messages = [];
const errors = [];
let sequence = 0;

socket.addEventListener("message", ({ data }) => {
    const event = JSON.parse(data);
    if (pending.has(event.id)) {
        const { resolve, reject } = pending.get(event.id);
        pending.delete(event.id);
        event.error ? reject(new Error(event.error.message)) : resolve(event.result);
    }
    if (event.method === "Page.frameNavigated" && !event.params.frame.parentId) {
        const { url, urlFragment, loaderId } = event.params.frame;
        navigation.push({ url, urlFragment, loaderId });
    }
    if (event.method === "Network.responseReceived") {
        responses.set(event.params.requestId, event.params.response);
    }
    if (event.method === "Network.eventSourceMessageReceived") messages.push(event.params);
    if (event.method === "Runtime.exceptionThrown") errors.push(event.params.exceptionDetails.text);
});

function send(method, params = {}) {
    const id = ++sequence;
    return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

async function eventually(operation) {
    for (let attempt = 0; attempt < 160; attempt++) {
        const result = await operation();
        if (result) return result;
        await delay(150);
    }
    throw new Error("Product observation timed out");
}

async function readDom(expression) {
    const { result, exceptionDetails } = await send("Runtime.evaluate", { expression, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.text);
    return result.value;
}

const timer = setTimeout(() => process.exit(2), 60_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await send("Page.enable");
    await send("Network.enable");
    await send("Runtime.enable");
    const { cookieName, cookieValue } = JSON.parse(process.env.GASS_REVIEW_BROWSER_SESSION);
    await send("Network.setCookie", { name: cookieName, value: cookieValue, url: service, httpOnly: true });
    await send("Page.navigate", { url: service + "/#/studio" });
    const stateUrl = service + "/api/runs/" + runId + "/state";
    const streamUrl = service + "/api/runs/" + runId + "/stream?after=";
    const stateRequest = await eventually(() => [...responses].find(([, result]) => result.url === stateUrl && result.status === 200));
    await eventually(() => readDom("document.querySelector('[data-testid=run-status]')?.textContent.trim()"));
    const body = await send("Network.getResponseBody", { requestId: stateRequest[0] });
    const initialState = JSON.parse(body.base64Encoded ? Buffer.from(body.body, "base64").toString("utf8") : body.body);
    const stepPath = "/api/runs/" + runId + "/step";
    const { result: step } = await send("Runtime.evaluate", {
        expression: `fetch(${JSON.stringify(stepPath)}, {method: "POST", headers: {"Idempotency-Key": "prefreeze-probe"}}).then(r => r.status)`,
        awaitPromise: true, returnByValue: true,
    });
    if (step.value !== 200) throw new Error("Product step failed");
    const message = await eventually(() => messages.find(item => responses.get(item.requestId)?.url.startsWith(streamUrl)));
    const event = JSON.parse(message.data);
    const selectors = ["[data-testid=run-status]", "[data-testid=world-version]", "select", "[data-testid=selected-event-details]"];
    const dom = await readDom(`Object.fromEntries(${JSON.stringify(selectors)}.map(selector => [selector, Boolean(document.querySelector(selector))]))`);
    const links = [...responses.values()].filter(item => item.url === stateUrl || item.url.startsWith(streamUrl)).map(item => ({
        url: item.url, status: item.status, mimeType: item.mimeType,
    }));
    const goto = "location.hash = '#/worlds'; location.hash";
    await readDom(goto);
    await delay(260);
    const hashOnlyIntroducedLoader = navigation.length > 1;
    await writeFile(output, JSON.stringify({
        navigation, hashOnlyIntroducedLoader, links, dom, exceptions: errors,
        stateKeys: Object.keys(initialState).sort(), eventKeys: Object.keys(event).sort(),
        eventName: message.eventName, eventId: message.eventId,
        comparableFields: Object.keys(initialState).filter(key => key in event).sort(),
    }, null, 2) + "\n", { flag: "wx" });
} finally {
    clearTimeout(timer);
    socket.close();
}
