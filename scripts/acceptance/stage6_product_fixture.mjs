// Independent driver for the real baseline workbench. The protected observer captures the evidence.
import { existsSync, renameSync, writeFileSync } from "node:fs";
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
    if (row.exceptionDetails) throw Error("workbench operation failed");
    return row.result.value;
}
async function eventually(operation, label) {
    for (let iteration = 0; iteration < 150; iteration++) {
        if (await operation()) return;
        await delay(100);
    }
    throw Error("workbench observation timed out: " + label);
}

async function createFixtureRun() {
    const { cookies } = await call("Network.getCookies", { urls: [env.STAGE6_FRONTEND_URL + "/"] });
    const session = cookies.find(cookie => cookie.name === "JSESSIONID");
    const backend = new URL(env.STAGE6_BACKEND_URL);
    if (!session || backend.protocol !== "http:" || backend.hostname !== "127.0.0.1") {
        throw Error("missing isolated fixture backend session");
    }

    async function create(path, body) {
        const response = await fetch(new URL(path, backend), {
            method: "POST", redirect: "error",
            headers: { "Content-Type": "application/json", Cookie: session.name + "=" + session.value },
            body: JSON.stringify(body),
        });
        if (!response.ok) throw Error("isolated run fixture setup failed: " + path + " status " + response.status);
        return response.json();
    }

    await create("/api/models/mock", {});
    const world = await create("/api/examples/information-leak", {});
    return (await create("/api/examples/information/demo", { worldId: world.id, maxSteps: 8 })).id;
}

const deadline = setTimeout(() => process.exit(2), 100_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await call("Network.enable");
    const studio = env.STAGE6_FRONTEND_URL + "/#/studio";
    const checkpoint = env.STAGE6_BROWSER_CHECKPOINTS;
    const device = process.argv.includes("--device-event-control");
    for (let index = 0; index < (device ? 2 : 5); index++) {
        const run = device ? await createFixtureRun() : env.STAGE6_GASS_RUN;
        const chosen = "document.querySelector('select[aria-label]')?.value === " + JSON.stringify(run);
        const connectionsAtStart = streamConnections;
        const begin = join(checkpoint, "begin-" + index);
        if (device) {
            writeFileSync(begin + ".tmp", JSON.stringify({ runId: run }), { flag: "wx" });
            renameSync(begin + ".tmp", begin);
        } else {
            writeFileSync(begin, "", { flag: "wx" });
        }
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
        if (device) {
            const stream = env.STAGE6_FRONTEND_URL + "/api/runs/" + run + "/stream?after=";
            await eventually(() => [...responses].some(url => url.startsWith(stream)), "selected run SSE subscription");
        }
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
            const path = "/api/runs/" + run;
            const result = device
                ? await evaluate(`(async () => {
                    const path = ${JSON.stringify(path)};
                    const agents = await (await fetch(path + "/agents")).json();
                    const agentId = agents.find(agent => agent.allowedActions.includes("DISABLE_SYNC")).id;
                    const response = await fetch(path + "/actions", {
                        method: "POST",
                        headers: {"Content-Type":"application/json", "Idempotency-Key":"isolated-device-action"},
                        body: JSON.stringify({agentId, expectedVersion: 0, decision: {
                            actionType: "DISABLE_SYNC", targetId: "sync_st", parameters: {}, reason: "isolated device journal"
                        }})
                    });
                    return {status: response.status, version: (await response.json()).version};
                })()`)
                : await evaluate(`fetch(${JSON.stringify(path + "/step")}, {
                    method:"POST", headers:{"Idempotency-Key":"workbench-${index}"}
                }).then(async r => ({ status: r.status, version: (await r.json()).version }))`);
            if (result.status !== 200 || !Number.isInteger(result.version)) throw Error("real product step rejected");
            await eventually(() => streamEvents > previous, "fresh live SSE event");
            if (index === 4) {
                const path = JSON.stringify("/api/runs/" + run + "/events");
                const persisted = await evaluate(`fetch(${path}).then(async r => (await r.json()).at(-1).sequence)`);
                await eventually(() => streamConnections >= connectionsAtStart + 2 && streamEvents > previous + 3
                    && lastSequence >= persisted, "reconnected SSE delivered the persisted tail");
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
