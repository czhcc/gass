// Browser-wide DevTools observation from a trusted collector, separate from the test driver.
import { existsSync } from "node:fs";
import { readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { randomUUID } from "node:crypto";

const [, , browser, output, httpPath, ssePath] = process.argv;
const product = process.env.STAGE6_GASS_BROWSER === "1";
const productOrigin = process.env.STAGE6_FRONTEND_URL;
const backendOrigin = process.env.STAGE6_BACKEND_URL;
const authority = process.env.STAGE6_GASS_AUTHORITY;
const target = await (await fetch(browser + "/json/new?about:blank", {method: "PUT"})).json();
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
const requests = new Map();
const responses = new Map();
const messages = [];
const navigations = [];
const sseConnections = [];
const sseClient = [];
const contextFrames = new Map();
const clientBinding = "__gassEventSource_" + randomUUID().replaceAll("-", "");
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
    if (event.method === "Network.responseReceived") {
        const response = { ...params, sequence: ordinal };
        responses.set(params.requestId, response);
        if (product && params.response.mimeType === "text/event-stream") {
            const request = requests.get(params.requestId);
            if (request) sseConnections.push({ response, request });
        }
    }
    if (product && ["Network.loadingFinished", "Network.loadingFailed"].includes(event.method)) {
        const response = responses.get(params.requestId);
        if (response?.response.mimeType === "text/event-stream") {
            response.end = { requestId: params.requestId, proxyRef: routeRef(response.response.headers),
                kind: event.method === "Network.loadingFinished" ? "finished" : "failed", sequence: ordinal };
        }
    }
    if (event.method === "Network.eventSourceMessageReceived") {
        messages.push({ ...params, sequence: ordinal, request: requests.get(params.requestId),
            response: responses.get(params.requestId) });
    }
    if (product && event.method === "Runtime.executionContextCreated") {
        contextFrames.set(params.context.id, params.context.auxData?.frameId);
    }
    if (product && event.method === "Runtime.bindingCalled" && params.name === clientBinding) {
        const { kind, client, address, checkpoint } = JSON.parse(params.payload);
        sseClient.push({ kind, client, address, checkpoint, sequence: ordinal,
            frame: contextFrames.get(params.executionContextId) });
    }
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

async function databasePoint(run, history = false) {
    const helper = fileURLToPath(new URL("./stage6_product.py", import.meta.url));
    const { stdout } = await promisify(execFile)(process.env.STAGE6_OBSERVER_PYTHON,
        ["-B", helper, process.env.STAGE6_DATABASE, run, ...(history ? ["history"] : [])],
        { timeout: 10000, maxBuffer: 4 * 1024 * 1024 });
    return JSON.parse(stdout);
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
            const value = spec.timeline && node ? [...node.querySelectorAll("button[aria-pressed]")]
                .map(item => Number(item.textContent.trim().match(/^#([0-9]+)/)?.[1])).filter(Number.isSafeInteger) :
                raw !== null && (spec.json || spec.jsonField) ? JSON.parse(raw) :
                raw !== null && spec.suffixInteger ? raw.match(/(?:^|:\\s*)([0-9]+)$/)?.[1] ?? null : raw;
            return [field, spec.jsonField && value !== null ? value[spec.jsonField] : value];
        }))`, returnByValue: true });
    if (response.exceptionDetails || !response.result.value) throw Error("approved DOM snapshot failed");
    return response.result.value;
}

const routeRef = headers => Object.entries(headers).find(([name]) => name.toLowerCase() === "x-gass-stage6-route")?.[1];

async function observeEventSource() {
    await call("Runtime.enable");
    await call("Runtime.addBinding", { name: clientBinding });
    await call("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
        const native = globalThis.EventSource;
        const publish = globalThis[${JSON.stringify(clientBinding)}];
        delete globalThis[${JSON.stringify(clientBinding)}];
        let instances = 0;
        globalThis.EventSource = class extends native {
            #checkpoint = null;
            #client = ++instances;
            constructor(...args) {
                super(...args);
                this.addEventListener("simulation", event => {
                    if (event.isTrusted && /^[0-9]{1,19}$/.test(event.lastEventId)) {
                        this.#checkpoint = Number(event.lastEventId);
                    }
                });
                for (const kind of ["open", "error"]) {
                    this.addEventListener(kind, event => {
                        if (event.isTrusted) this.#record(kind);
                    });
                }
            }
            #record(kind) {
                const url = new URL(this.url);
                if (url.origin !== location.origin || !/^\\/api\\/runs\\/[0-9a-f-]+\\/stream$/.test(url.pathname)
                        || !/^\\?after=[0-9]{1,19}$/.test(url.search)) return;
                publish(JSON.stringify({ kind, client: this.#client, address: url.origin + url.pathname + url.search,
                    checkpoint: this.#checkpoint }));
            }
            close() {
                super.close();
                this.#record("close");
            }
        };
    })()` });
}

async function forwarding(ref) {
    if (!/^[0-9a-f]{32}$/.test(ref)) throw Error("missing observed forwarding identity");
    return JSON.parse(await readFile(join(process.env.STAGE6_PROXY_OBSERVATIONS, ref + ".json"), "utf8"));
}

async function responseBody(requestId) {
    const body = await call("Network.getResponseBody", { requestId });
    return JSON.parse(body.base64Encoded ? Buffer.from(body.body, "base64").toString("utf8") : body.body);
}

async function observeWindow(id, start, before, selectors, stateAddress, boundaryKind, scene, historyBefore) {
    const current = navigations.at(-1);
    const document = product && boundaryKind === "document"
        ? navigations.findLast(row => row.kind === "document" && row.loader === current?.loader) : current;
    const navigation = product && document ? { ...document, route: current.route, routeSequence: current.sequence } : document;
    if (!navigation || navigation.sequence <= start) return null;
    const boundary = ordinal;
    const dom = await collectDom(selectors);
    const endPoint = product ? await databasePoint(dom.runId) : null;
    const state = await snapshot(product ? backendOrigin + productPath(dom.runId, "state") : stateAddress);
    const events = product ? await snapshot(backendOrigin + productPath(dom.runId, "events")) : null;
    const endPointAfter = product ? await databasePoint(dom.runId) : null;
    const api = product ? productOrigin + productPath(dom.runId, "") : "";
    const restStates = {};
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
        const parsed = await responseBody(requestId);
        if (product) {
            if (!Number.isSafeInteger(parsed.version) || parsed.version < 0) throw Error("invalid observed state version");
            restStates[requestId] = await snapshot(backendOrigin + productPath(dom.runId, "state") + "?version=" + parsed.version);
        }
        network.push(record(request, entry, entry.sequence, { id: requestId, kind: "HTTP",
            method: request.request.method, address: response.url, status: response.status, body: parsed,
            ...(product ? { proxyRef: routeRef(response.headers) } : {}) }));
    }
    const delivered = new Map();
    const forwards = new Map();
    for (const message of messages) {
        const entry = message.response;
        const request = message.request;
        if (!entry || !request || message.sequence > boundary) continue;
        if (product ? (message.sequence <= navigation.sequence || request.frameId !== navigation.frame)
            : !belongs(request, entry)) continue;
        const response = entry.response;
        if (product ? !response.url.startsWith(productOrigin + "/api/runs/") || !response.url.includes("/stream?after=")
            : response.url !== ssePath) continue;
        if (response.status !== 200) continue;
        const ref = product ? routeRef(response.headers) : null;
        let delivery = "native";
        let source;
        if (product) {
            if (!forwards.has(ref)) forwards.set(ref, await forwarding(ref));
            source = forwards.get(ref);
            const count = delivered.get(ref) ?? 0;
            if (source.fault && count < source.fault.delivered.length) delivery = "injected";
            delivered.set(ref, count + 1);
        }
        network.push(record(request, entry, message.sequence, {
            id: "message:" + message.requestId + ":" + (product ? message.sequence : message.eventId),
            kind: "SSE", address: response.url,
            status: response.status, mimeType: response.mimeType, event: message.eventName,
            eventId: message.eventId, requestId: message.requestId, data: JSON.parse(message.data),
            ...(product ? { method: request.request.method, proxyRef: ref, delivery, authority: source.authority } : {})
        }));
    }
    if (navigations.at(-1) !== current) throw Error("navigation changed during independent observation");
    const window = { id, start, end: product ? boundary : ordinal, navigation, network, dom, before, state,
        ...(product ? { events, restStates, endPoint, endPointAfter } : {}) };
    if (product && !Object.hasOwn(scene, "history")) {
        window.writeRequests = [];
        for (const [id, observed] of requests) {
            const url = new URL(observed.request.url);
            if (observed.sequence <= start || observed.sequence > boundary || observed.frameId !== navigation.frame
                    || observed.loaderId !== navigation.loader || url.origin !== productOrigin
                    || !url.pathname.startsWith("/api/") || url.pathname.startsWith("/api/auth/")
                    || !["POST", "PUT"].includes(observed.request.method)) continue;
            const reply = responses.get(id);
            const correlated = reply?.sequence <= boundary && reply.loaderId === navigation.loader ? reply : undefined;
            window.writeRequests.push({ ref: correlated ? routeRef(correlated.response.headers) : null,
                requestSequence: observed.sequence, responseSequence: correlated?.sequence ?? null,
                frame: observed.frameId, loader: observed.loaderId, method: observed.request.method,
                path: url.pathname, status: correlated?.response.status ?? null });
        }
    }
    if (product && (scene.deliveryFault || scene.reconnect)) {
        window.sseConnections = sseConnections.filter(({ request, response }) =>
            belongs(request, response) && response.response.url.startsWith(api + "stream?after=")
                && response.response.status === 200).map(({ request, response }) => ({
            frame: request.frameId, loader: request.loaderId, requestSequence: request.sequence,
            responseSequence: response.sequence, requestId: request.requestId,
            proxyRef: routeRef(response.response.headers), address: response.response.url,
            end: response.end?.sequence <= boundary ? response.end : null
        }));
        window.sseClient = sseClient.filter(row => start < row.sequence && row.sequence <= boundary &&
            row.frame === navigation.frame && row.address.startsWith(api + "stream?after="));
    }
    if (product && Object.hasOwn(scene, "history")) {
        const replayURL = api + "replay?sequence=" + scene.history;
        const replayResponse = [...responses].find(([requestId, row]) =>
            requests.get(requestId)?.sequence > start && row.response.url === replayURL && row.response.status === 200);
        let replay;
        if (replayResponse) {
            const [id, { response }] = replayResponse;
            replay = { position: scene.history, ref: routeRef(response.headers), actual: await responseBody(id),
                witness: await snapshot(backendOrigin + productPath(dom.runId, "replay") + "?sequence=" + scene.history) };
        }
        const historyAfter = await databasePoint(dom.runId, true);
        const historyEnd = ordinal;
        const catalogue = [];
        const otherRequests = [];
        for (const [requestId, item] of requests) {
            if (item.sequence <= start || item.sequence > historyEnd) continue;
            const url = new URL(item.request.url);
            if (url.protocol !== "http:" && url.protocol !== "https:") continue;
            const observed = responses.get(requestId);
            const response = observed?.sequence <= historyEnd ? observed.response : null;
            if (url.origin !== productOrigin || !url.pathname.startsWith("/api/")) {
                otherRequests.push({ origin: url.origin, path: url.pathname, method: item.request.method,
                    status: response?.status ?? null, sequence: item.sequence });
                continue;
            }
            catalogue.push({ ref: response ? routeRef(response.headers) : null, method: item.request.method,
                path: url.pathname, status: response?.status ?? null, frame: item.frameId,
                loader: item.loaderId, sequence: item.sequence });
        }
        Object.assign(window, { end: historyEnd, requestCatalogue: catalogue, otherRequests, historyBefore,
            historyAfter, historyReplay: replay });
    }
    return window;
}

async function waitFor(path) {
    while (!existsSync(path) && !existsSync(join(output, "done"))) {
        await new Promise(resolve => setTimeout(resolve, 30));
    }
    return existsSync(path);
}

async function setWindow(scene) {
    const path = process.env.STAGE6_PROXY_WINDOW;
    await writeFile(path + ".tmp", JSON.stringify(scene));
    for (let attempt = 0; ; attempt++) {
        try {
            await rename(path + ".tmp", path);
            return;
        } catch (error) {
            // A short-lived proxy read can hold the destination during Windows' atomic replace.
            if (process.platform !== "win32" || !["EPERM", "EBUSY"].includes(error.code) || attempt === 9) throw error;
            await new Promise(resolve => setTimeout(resolve, 20));
        }
    }
}

const { slots, state, boundaries, scenes, device } = JSON.parse(await readFile(join(output, "scene-contract.json"), "utf8"));
const observationLimit = product && !device && slots.length > 20 ? Math.min(600_000, slots.length * 12_000) : 120_000;
const deadline = setTimeout(() => {
    console.error(`Browser observation exceeded its ${observationLimit / 1000}-second limit`);
    process.exit(2);
}, observationLimit);
try {
    if (socket.readyState !== WebSocket.OPEN) {
        await new Promise((resolve, reject) => {
            socket.addEventListener("open", resolve, { once: true });
            socket.addEventListener("error", reject, { once: true });
        });
    }
    await call("Page.enable");
    await call("Network.enable");
    if (product) {
        await observeEventSource();
        const credential = process.env.STAGE6_GASS_COOKIE;
        const split = credential.indexOf("=");
        const cookie = await call("Network.setCookie", { url: productOrigin, name: credential.slice(0, split),
            value: credential.slice(split + 1), httpOnly: true });
        if (!cookie.success) throw Error("isolated browser authentication failed");
    }
    const selectors = JSON.parse(await readFile(join(output, "dom-contract.json"), "utf8"));
    const windows = [];
    let before = product ? (!device && process.env.STAGE6_GASS_RUN
        ? await snapshot(backendOrigin + productPath(process.env.STAGE6_GASS_RUN, "state")) : null) : await snapshot(state);
    let start = ordinal;
    await writeFile(join(output, "target.json"), JSON.stringify({ id: target.id }), { flag: "wx" });
    for (const [index, id] of slots.entries()) {
        const scene = scenes?.[id];
        let historyBefore;
        let beforeObservation;
        let nomination;
        if (product) {
            const begin = join(output, "requests", `begin-${index}`);
            if (!await waitFor(begin)) break;
            start = ordinal;
            await setWindow(scene);
            let run = windows.at(-1)?.dom.runId || process.env.STAGE6_GASS_RUN;
            const input = await readFile(begin, "utf8");
            if (device || input.trim()) {
                nomination = JSON.parse(input);
                if (!nomination || typeof nomination.runId !== "string" || Object.keys(nomination).length !== 1) {
                    throw Error("product window requires its run ID before observation");
                }
                run = nomination.runId;
                const address = backendOrigin + productPath(run, "state");
                const point = await databasePoint(run);
                before = await snapshot(address);
                const pointAfter = await databasePoint(run);
                if (before.status !== 200 || before.address !== address || before.body.runId !== run) {
                    throw Error("product window before state is missing or belongs to another run");
                }
                beforeObservation = { runId: run, sequence: ordinal, point, pointAfter };
            }
            if (Object.hasOwn(scene, "history")) {
                historyBefore = await databasePoint(run, true);
            }
            if (nomination && [...requests.values()].some(({ sequence, request }) => {
                if (sequence <= start || ["GET", "HEAD", "OPTIONS"].includes(request.method)) return false;
                const url = new URL(request.url);
                return [productOrigin, backendOrigin].includes(url.origin) && url.pathname.startsWith("/api/");
            })) {
                throw Error("product business request arrived before the observer was ready");
            }
            await writeFile(join(output, "requests", `ready-${index}`), "", { flag: "wx" });
        }
        const request = join(output, "requests", `checkpoint-${index}`);
        if (!await waitFor(request)) break;
        const window = await observeWindow(id, start, before, selectors, state, boundaries?.[id], scene, historyBefore);
        if (product) await setWindow({});
        if (nomination) {
            if (!window || window.dom.runId !== beforeObservation.runId) {
                throw Error("product observed run does not match its nominated before state");
            }
            window.beforeObservation = beforeObservation;
        }
        if (window) windows.push(window);
        if (!device && index + 1 < slots.length) {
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
