import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as pause } from "node:timers/promises";

const env = process.env;
const cdpOrigin = new URL(env.S6_EMPTY_CDP);
const frontend = new URL(env.S6_EMPTY_FRONTEND);
assert.ok([cdpOrigin, frontend].every(url => url.protocol === "http:" && url.hostname === "127.0.0.1"));
const [target] = (await (await fetch(new URL("/json/list", cdpOrigin))).json()).filter(entry => entry.type === "page");
const ws = new WebSocket(target.webSocketDebuggerUrl);
const requests = new Map();
const waiters = new Map();
let serial = 0;

function send(method, params = {}) {
    const id = ++serial;
    return new Promise((resolve, reject) => {
        waiters.set(id, { resolve, reject });
        ws.send(JSON.stringify({ id, method, params }));
    });
}

ws.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    const p = message.params;
    if (message.method === "Network.requestWillBeSent" && p.request.url.startsWith(frontend.origin + "/api/")) {
        requests.set(p.requestId, { method: p.request.method, path: new URL(p.request.url).pathname,
            loaderId: p.loaderId, frameId: p.frameId, timestamp: p.timestamp });
    } else if (message.method === "Network.responseReceived") {
        const item = requests.get(p.requestId);
        if (item) item.status = p.response.status;
    } else if (message.method === "Network.loadingFinished") {
        const item = requests.get(p.requestId);
        if (item) item.finished = true;
    }
    const waiter = waiters.get(message.id);
    if (waiter) {
        waiters.delete(message.id);
        if (message.error) waiter.reject(Error(message.error.message));
        else waiter.resolve(message.result);
    }
});

async function page(fn, ...args) {
    const result = await send("Runtime.evaluate", {
        expression: '(' + fn.toString() + ')(...' + JSON.stringify(args) + ')', awaitPromise: true, returnByValue: true,
    });
    assert.ok(!result.exceptionDetails, result.result.description);
    return result.result.value;
}

async function poll(read, expectation) {
    for (let i = 0; i < 175; i++) {
        const value = await read();
        if (value) return value;
        await pause(60);
    }
    throw Error("Did not observe " + expectation);
}

async function capture(name) {
    const image = await send("Page.captureScreenshot", { format: "png", fromSurface: true });
    writeFileSync(join(env.S6_EMPTY_OUTPUT, name), Buffer.from(image.data, "base64"), { flag: "wx" });
}

try {
    await new Promise((resolve, reject) => {
        ws.addEventListener("open", resolve, { once: true });
        ws.addEventListener("error", reject, { once: true });
    });
    await send("Network.enable");
    await send("Page.enable");
    assert.equal((await send("Network.setCookie", { url: frontend.origin, name: "JSESSIONID",
        value: env.S6_EMPTY_SESSION, httpOnly: true, path: "/" })).success, true);
    await send("Page.navigate", { url: new URL("/#/scenarios", frontend).href });
    const targetButton = await poll(() => page(name => {
        const article = [...document.querySelectorAll("article")].find(element => element.querySelector("h3")?.innerText === name);
        const button = Array.from(article?.querySelectorAll("button") ?? [])
            .find(element => element.textContent.trim() === "创建暂停运行" && !element.disabled);
        if (!button) return null;
        button.scrollIntoView({ block: "center" });
        const box = button.getBoundingClientRect();
        return { x: box.x + box.width / 2, y: box.y + box.height / 2, label: button.innerText.trim() };
    }, env.S6_EMPTY_SCENARIO_NAME), "the actual saved empty scenario's enabled create control");
    await capture("workspace-before-create.png");
    await send("Input.dispatchMouseEvent", { type: "mousePressed", x: targetButton.x, y: targetButton.y,
        button: "left", buttons: 1, clickCount: 1 });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: targetButton.x, y: targetButton.y,
        button: "left", buttons: 0, clickCount: 1 });
    const route = "/api/scenarios/" + env.S6_EMPTY_SCENARIO_ID + "/runs";
    const requestId = await poll(() => [...requests].find(([, value]) => value.path === route &&
        value.method === "POST" && value.status === 200 && value.finished)?.[0], "the completed real creation request");
    const raw = await send("Network.getResponseBody", { requestId });
    assert.equal(raw.base64Encoded, false);
    const response = JSON.parse(raw.body);
    assert.equal(response.status, "READ_ONLY");
    const dom = await poll(() => page(id => {
        const trace = document.querySelector('[data-testid="world-version"]');
        const state = document.querySelector('[data-testid="run-status"]');
        return location.hash === "#/studio?run=" + id && trace?.textContent.trim() === "状态版本: 0" &&
            state?.textContent.trim() === "只读查看" ? {
            hash: location.hash, state: state.textContent.trim(), version: trace.textContent.trim(),
            alert: [...document.querySelectorAll('[role="alert"]')].map(node => node.innerText),
        } : null;
    }, response.id), "real navigation to the new T0/v0 read-only run");
    const stateRoute = "/api/runs/" + response.id + "/state";
    await poll(() => [...requests.values()].some(value => value.method === "GET" && value.path === stateRoute &&
        value.status === 200 && value.finished), "the actual run's HTTP state");
    await capture("workspace-after-create.png");
    assert.deepEqual(dom.alert, []);
    const writes = [...requests.values()].filter(value => !["GET", "OPTIONS"].includes(value.method));
    assert.deepEqual(writes.map(value => [value.method, value.path]), [["POST", route]]);
    assert.ok(![...requests.values()].some(value => value.path.endsWith("/initial-input")));
    writeFileSync(join(env.S6_EMPTY_OUTPUT, "workspace-create.json"),
        JSON.stringify({ clicked: targetButton.label, creationResponseRaw: raw.body, run: response.id, dom,
            requests: [...requests.values()], initialInputRequests: 0, result: "VERIFIED" }, null, 2) + "\n", { flag: "wx" });
} finally {
    ws.close();
}
