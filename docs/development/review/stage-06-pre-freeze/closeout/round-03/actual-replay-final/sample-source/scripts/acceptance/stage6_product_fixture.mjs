// Independent driver for the real baseline workbench. The protected observer captures the evidence.
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const env = process.env;
const target = (await (await fetch(env.STAGE6_BROWSER_URL + "/json/list")).json())
    .find(row => row.id === env.STAGE6_BROWSER_TARGET);
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
let next = 0;
let streamEvents = 0;
let streamConnections = 0;
let lastSequence = 0;
const responses = new Set();
socket.addEventListener("message", ({ data }) => {
    const row = JSON.parse(data);
    if (row.method === "Network.eventSourceMessageReceived" && row.params.eventName === "simulation") {
        streamEvents++;
        lastSequence = Math.max(lastSequence, Number(row.params.eventId));
    }
    if (row.method === "Network.responseReceived" && row.params.response.status === 200) {
        responses.add(row.params.response.url);
        if (row.params.response.mimeType === "text/event-stream") streamConnections++;
    }
    if (pending.has(row.id)) {
        const { resolve, reject } = pending.get(row.id);
        pending.delete(row.id);
        row.error ? reject(new Error("CDP request failed")) : resolve(row.result);
    }
});
function call(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++next;
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}
async function evaluate(expression) {
    const row = await call("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (row.exceptionDetails) throw Error(row.exceptionDetails.exception?.description ?? "workbench operation failed");
    return row.result.value;
}
async function eventually(operation, label) {
    for (let iteration = 0; iteration < 150; iteration++) {
        if (await operation()) return;
        await delay(100);
    }
    throw Error("workbench observation timed out: " + label);
}

const deadline = setTimeout(() => process.exit(2), 100_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await call("Network.enable");

    await call("Page.enable");
    await call("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
        // Install before the workbench creates its native connection.
        const Native = globalThis.EventSource;
        const listeners = [];
        let current;
        globalThis.EventSource = class extends Native {
            constructor(...args) {
                super(...args);
                if (!current) current = this;
            }
            addEventListener(type, listener, options) {
                if (this === current && type === "simulation") listeners.push([listener, options]);
                return super.addEventListener(type, listener, options);
            }
        };
        globalThis.closeReviewerStream = () => current.close();
        globalThis.replayReviewerStream = after => {
            if (listeners.length === 0) throw Error("No actual application listener");
            const route = new URL(current.url);
            route.searchParams.set("after", String(after));
            const next = new Native(route.toString());
            for (const [listener, options] of listeners) next.addEventListener("simulation", listener, options);
            globalThis.reviewerReplayStream = next;
        };
    })()` });

    const run = env.STAGE6_GASS_RUN;
    const studio = env.STAGE6_FRONTEND_URL + "/#/studio";
    const chosen = "document.querySelector('select[aria-label]')?.value === " + JSON.stringify(run);
    const checkpoint = env.STAGE6_BROWSER_CHECKPOINTS;
    for (let index = 0; index < 5; index++) {
        const connectionsAtStart = streamConnections;
        writeFileSync(join(checkpoint, "begin-" + index), "", { flag: "wx" });
        await eventually(() => existsSync(join(checkpoint, "ready-" + index)), "trusted observer start");
        if (index === 1) {
            await call("Page.navigate", { url: env.STAGE6_FRONTEND_URL + "/?refresh=independent#/studio" });
        } else if (index === 2) {
            await evaluate("location.hash = '#/worlds'");
            await eventually(() => evaluate("!document.querySelector('[data-testid=run-status]')"), "leave studio");
            await evaluate("location.hash = '#/studio'");
        } else if (index >= 3) {
            const tag = index === 3 ? "history" : "delivery";
            await call("Page.navigate", { url: env.STAGE6_FRONTEND_URL + "/?refresh=" + tag + "#/studio" });
        } else {
            await call("Page.navigate", { url: studio });
        }
        await eventually(() => evaluate(chosen + " && !!document.querySelector('[data-testid=world-version]')"), "selected run");
        if (index === 3) {
            const replay = env.STAGE6_FRONTEND_URL + "/api/runs/" + run + "/replay?sequence=1";
            await evaluate(`(() => { const cursor = document.querySelector('input[type=range]');
                cursor.value = '1'; cursor.dispatchEvent(new Event('input', { bubbles: true })); })()`);
            await eventually(() => responses.has(replay), "actual history read");
            await eventually(() => evaluate("document.querySelector('[data-testid=world-version]').textContent.trim().endsWith(': 0')"
                + " && document.querySelector('input[type=range]').value === '1'"), "historical DOM state");
            await eventually(() => streamConnections > connectionsAtStart, "actual idle history SSE response");
            if (process.argv.includes("--history-write-control")) {
                const path = JSON.stringify("/api/runs/" + run + "/history-write-control");
                const status = await evaluate(`fetch(${path}, {method:"POST"}).then(r => r.status)`);
                if (status !== 405) throw Error("expected a real rejected write request");
            }
        } else {
            if (index === 4) {
                await evaluate(`(() => { const select = [...document.querySelectorAll('select')].find(
                    node => node.querySelector('option[value=all]')); select.value = 'all';
                    select.dispatchEvent(new Event('change', { bubbles: true })); })()`);
            }
            const previous = streamEvents;
            const url = JSON.stringify("/api/runs/" + run + "/step");
            const result = await evaluate(`fetch(${url}, {method:"POST", headers:{"Idempotency-Key":"workbench-${index}"}})
                .then(async r => ({ status: r.status, version: (await r.json()).version }))`);
            if (result.status !== 200 || !Number.isInteger(result.version)) throw Error("real product step rejected");
            await eventually(() => streamEvents > previous, "fresh live SSE event");
            if (index === 4) {
                const path = JSON.stringify("/api/runs/" + run + "/events");
                const persisted = await evaluate(`fetch(${path}).then(async r => (await r.json()).at(-1).sequence)`);
                await eventually(() => streamConnections >= connectionsAtStart + 1 && lastSequence >= persisted,
                    "first connection delivered the persisted tail");
                const beforeReplay = streamEvents;
                await delay(200);
                await evaluate("closeReviewerStream()");
                await delay(250);
                await evaluate("replayReviewerStream(" + (persisted - 3) + ")");
                await eventually(() => streamConnections >= connectionsAtStart + 2 && streamEvents >= beforeReplay + 3
                    && lastSequence >= persisted, "new EventSource replayed the approved persisted range");
            }
            await eventually(() => evaluate(`document.querySelector('[data-testid=world-version]')?.textContent.trim().endsWith(
                ': ' + ${result.version})`), "DOM caught up with the committed product state");
        }
        writeFileSync(join(checkpoint, "checkpoint-" + index), "", { flag: "wx" });
        await eventually(() => existsSync(join(checkpoint, "observed-" + index)), "trusted observer checkpoint");
    }
    const screenshot = await call("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "screen.png"), Buffer.from(screenshot.data, "base64"), { flag: "wx" });
} finally {
    clearTimeout(deadline);
    socket.close();
}
