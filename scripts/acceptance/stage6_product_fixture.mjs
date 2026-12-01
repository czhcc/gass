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
socket.addEventListener("message", ({ data }) => {
    const row = JSON.parse(data);
    if (row.method === "Network.eventSourceMessageReceived" && row.params.eventName === "simulation") streamEvents++;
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

const deadline = setTimeout(() => process.exit(2), 100_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await call("Network.enable");
    const run = env.STAGE6_GASS_RUN;
    const studio = env.STAGE6_FRONTEND_URL + "/#/studio";
    const chosen = "document.querySelector('select[aria-label]')?.value === " + JSON.stringify(run);
    for (let index = 0; index < 3; index++) {
        if (index === 1) {
            await call("Page.navigate", { url: env.STAGE6_FRONTEND_URL + "/?refresh=independent#/studio" });
        } else if (index === 2) {
            await evaluate("location.hash = '#/worlds'");
            await eventually(() => evaluate("!document.querySelector('[data-testid=run-status]')"), "leave studio");
            await evaluate("location.hash = '#/studio'");
        } else {
            await call("Page.navigate", { url: studio });
        }
        await eventually(() => evaluate(chosen + " && !!document.querySelector('[data-testid=world-version]')"), "selected run");
        const previous = streamEvents;
        const url = JSON.stringify("/api/runs/" + run + "/step");
        const result = await evaluate(`fetch(${url}, {method:"POST", headers:{"Idempotency-Key":"workbench-${index}"}})
            .then(async r => ({ status: r.status, version: (await r.json()).version }))`);
        if (result.status !== 200 || !Number.isInteger(result.version)) throw Error("real product step rejected");
        await eventually(() => streamEvents > previous, "fresh live SSE event");
        await eventually(() => evaluate(`document.querySelector('[data-testid=world-version]')?.textContent.trim().endsWith(
            ': ' + ${result.version})`), "DOM caught up with the committed product state");
        const checkpoint = env.STAGE6_BROWSER_CHECKPOINTS;
        writeFileSync(join(checkpoint, "checkpoint-" + index), "", { flag: "wx" });
        await eventually(() => existsSync(join(checkpoint, "observed-" + index)), "trusted observer checkpoint");
    }
    const screenshot = await call("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "screen.png"), Buffer.from(screenshot.data, "base64"), { flag: "wx" });
} finally {
    clearTimeout(deadline);
    socket.close();
}
