// Browser-wide DevTools observation from a trusted collector, separate from the test driver.
import { existsSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const [, , browser, output, httpPath, ssePath] = process.argv;
const product = process.env.STAGE6_GASS_BROWSER === "1";
const productOrigin = process.env.STAGE6_FRONTEND_URL;
const backendOrigin = process.env.STAGE6_BACKEND_URL;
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
        const navigation = { frame: params.frame.id, loader: params.frame.loaderId, url: params.frame.url, sequence: ordinal };
        if (product) {
            const url = new URL(params.frame.url);
            navigation.route = params.frame.urlFragment || url.hash;
            navigation.url = url.origin + url.pathname + url.search;
            navigation.kind = "document";
        }
        navigations.push(navigation);
    }
    if (product && event.method === "Page.navigatedWithinDocument" && params.frameId === navigations.at(-1)?.frame) {
        const url = new URL(params.url);
        navigations.push({ ...navigations.at(-1), route: url.hash, url: url.origin + url.pathname + url.search,
            kind: "same-document", sequence: ordinal });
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
    const headers = product ? { Cookie: process.env.STAGE6_GASS_COOKIE } : {};
    const result = await fetch(address, { headers, redirect: "error", signal: AbortSignal.timeout(5000) });
    return { method: "GET", address: result.url, status: result.status, body: await result.json() };
}

function productPath(run, operation) {
    if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(run)) throw Error("missing observed workbench run");
    return "/api/runs/" + run + "/" + operation;
}

async function collectDom(selectors) {
    const response = await call("Runtime.evaluate", { expression: `Object.fromEntries(
        Object.entries(${JSON.stringify(selectors)}).map(([field, spec]) => {
            const node = document.querySelector(spec.selector);
            const raw = node && (spec.property === "value" ? node.value :
                spec.attribute ? node.getAttribute(spec.attribute) : node.textContent.trim());
            const value = raw !== null && (spec.json || spec.jsonField) ? JSON.parse(raw) :
                raw !== null && spec.suffixInteger ? raw.match(/(?:^|:\\s*)([0-9]+)$/)?.[1] ?? null : raw;
            return [field, spec.jsonField && value !== null ? value[spec.jsonField] : value];
        }))`, returnByValue: true });
    if (response.exceptionDetails || !response.result.value) throw Error("approved DOM snapshot failed");
    return response.result.value;
}

async function observeWindow(id, start, before, selectors, stateAddress, boundaryKind) {
    const current = navigations.at(-1);
    const document = product && boundaryKind === "document"
        ? navigations.findLast(row => row.kind === "document" && row.loader === current?.loader) : current;
    const navigation = product && document ? { ...document, route: current.route, routeSequence: current.sequence } : document;
    if (!navigation || navigation.sequence <= start) return null;
    const boundary = ordinal;
    const dom = await collectDom(selectors);
    const state = await snapshot(product ? backendOrigin + productPath(dom.runId, "state") : stateAddress);
    const events = product ? await snapshot(backendOrigin + productPath(dom.runId, "events")) : null;
    const api = product ? productOrigin + productPath(dom.runId, "") : "";
    const restStates = {};
    const proxyRef = headers => Object.entries(headers).find(([name]) => name.toLowerCase() === "x-gass-stage6-route")?.[1];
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
        if (!belongs(request, entry) || response.url !== (product ? api + "state" : httpPath) || response.status !== 200) continue;
        const body = await call("Network.getResponseBody", { requestId });
        const contents = body.base64Encoded ? Buffer.from(body.body, "base64").toString("utf8") : body.body;
        const parsed = JSON.parse(contents);
        if (product) {
            if (!Number.isSafeInteger(parsed.version) || parsed.version < 0) throw Error("invalid observed state version");
            restStates[requestId] = await snapshot(backendOrigin + productPath(dom.runId, "state") + "?version=" + parsed.version);
        }
        network.push(record(request, entry, entry.sequence, { id: requestId, kind: "HTTP",
            method: request.request.method, address: response.url, status: response.status, body: parsed,
            ...(product ? { proxyRef: proxyRef(response.headers) } : {}) }));
    }
    for (const message of messages) {
        const entry = responses.get(message.requestId);
        const request = requests.get(message.requestId);
        if (!entry || !belongs(request, entry) || message.sequence > boundary) continue;
        const response = entry.response;
        if ((product ? !response.url.startsWith(api + "stream?after=") : response.url !== ssePath) || response.status !== 200) continue;
        network.push(record(request, entry, message.sequence, {
            id: "message:" + message.requestId + ":" + message.eventId, kind: "SSE", address: response.url,
            status: response.status, mimeType: response.mimeType, event: message.eventName,
            eventId: message.eventId, requestId: message.requestId, data: JSON.parse(message.data),
            ...(product ? { method: request.request.method, proxyRef: proxyRef(response.headers) } : {})
        }));
    }
    if (navigations.at(-1) !== current) throw Error("navigation changed during independent observation");
    return { id, start, end: ordinal, navigation, network, dom, before, state, ...(product ? { events, restStates } : {}) };
}

const deadline = setTimeout(() => process.exit(2), 120_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await call("Page.enable");
    await call("Network.enable");
    if (product) {
        const credential = process.env.STAGE6_GASS_COOKIE;
        const split = credential.indexOf("=");
        const cookie = await call("Network.setCookie", { url: productOrigin, name: credential.slice(0, split),
            value: credential.slice(split + 1), httpOnly: true });
        if (!cookie.success) throw Error("isolated browser authentication failed");
    }
    const selectors = JSON.parse(await readFile(join(output, "dom-contract.json"), "utf8"));
    const { slots, state, boundaries } = JSON.parse(await readFile(join(output, "scene-contract.json"), "utf8"));
    const windows = [];
    let before = product ? (process.env.STAGE6_GASS_RUN
        ? await snapshot(backendOrigin + productPath(process.env.STAGE6_GASS_RUN, "state")) : null) : await snapshot(state);
    let start = ordinal;
    await writeFile(join(output, "target.json"), JSON.stringify(target), { flag: "wx" });
    for (const [index, id] of slots.entries()) {
        const request = join(output, "requests", `checkpoint-${index}`);
        while (!existsSync(request) && !existsSync(join(output, "done"))) {
            await new Promise(resolve => setTimeout(resolve, 30));
        }
        if (!existsSync(request)) break;
        const window = await observeWindow(id, start, before, selectors, state, boundaries?.[id]);
        if (window) windows.push(window);
        if (index + 1 < slots.length) {
            before = product ? await snapshot(backendOrigin + productPath(window.dom.runId, "state")) : await snapshot(state);
        }
        start = ordinal;
        await writeFile(join(output, "requests", `observed-${index}`), "", { flag: "wx" });
    }
    await writeFile(join(output, "windows.json"), JSON.stringify(windows), { flag: "wx" });
} finally {
    clearTimeout(deadline);
    socket.close();
}
