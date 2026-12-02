// Drive one archived information-demo replay through the managed product observer.
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const env = process.env;
const origin = new URL(env.STAGE6_FRONTEND_URL);
const run = env.STAGE6_GASS_RUN;
const checkpoints = env.STAGE6_BROWSER_CHECKPOINTS;
const historyAddress = new URL(`/api/runs/${encodeURIComponent(run)}/replay?sequence=1`, origin).href;
const debug = new URL(env.STAGE6_BROWSER_URL);
if (origin.hostname !== "127.0.0.1" || debug.hostname !== "127.0.0.1" || !run || !checkpoints) {
    throw Error("An isolated managed browser and a seeded information-demo run are required");
}
const targets = await (await fetch(new URL("/json/list", debug))).json();
const target = targets.find(row => row.id === env.STAGE6_BROWSER_TARGET);
if (!target) throw Error("The managed browser target is missing");

const socket = new WebSocket(target.webSocketDebuggerUrl);
const outstanding = new Map();
let messageId = 0;
let historyReceived = false;
let streamConnected = false;
socket.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    if (message.method === "Network.responseReceived") {
        const response = message.params.response;
        if (response.url === historyAddress && response.status === 200) historyReceived = true;
        if (response.url.startsWith(new URL(`/api/runs/${run}/stream?after=`, origin).href)
                && response.status === 200) streamConnected = true;
    }
    if (!outstanding.has(message.id)) return;
    const { resolve, reject } = outstanding.get(message.id);
    outstanding.delete(message.id);
    if (message.error) reject(Error(message.error.message));
    else resolve(message.result);
});

function send(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++messageId;
        outstanding.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

async function evaluate(expression) {
    const response = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (response.exceptionDetails) throw Error("The replay control could not be read");
    return response.result.value;
}

async function eventually(check, description) {
    for (let attempt = 0; attempt < 150; attempt++) {
        if (await check()) return;
        await delay(100);
    }
    throw Error("Timed out waiting for " + description);
}

const deadline = setTimeout(() => process.exit(2), 60_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await send("Network.enable");
    writeFileSync(join(checkpoints, "begin-0"), "", { flag: "wx" });
    await eventually(() => existsSync(join(checkpoints, "ready-0")), "the managed observer");
    await send("Page.navigate", { url: new URL("/#/studio", origin).href });
    await eventually(() => evaluate(`document.querySelector('select[aria-label]')?.value === ${JSON.stringify(run)}
        && !!document.querySelector('input[type=range]')`), "the seeded run in the workbench");
    await evaluate(`(() => {
        const cursor = document.querySelector('input[type=range]');
        cursor.value = '1';
        cursor.dispatchEvent(new Event('input', { bubbles: true }));
    })()`);
    await eventually(() => historyReceived, "the actual historical HTTP response");
    await eventually(() => streamConnected, "the actual idle stream HTTP response");
    await eventually(() => evaluate(`document.querySelector('input[type=range]')?.value === '1'
        && document.querySelector('[data-testid=world-version]')?.textContent.trim().endsWith(': 0')`),
    "historical position #1 at version 0");
    writeFileSync(join(checkpoints, "checkpoint-0"), "", { flag: "wx" });
    await eventually(() => existsSync(join(checkpoints, "observed-0")), "the managed historical checkpoint");
    const screenshot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "screen.png"), Buffer.from(screenshot.data, "base64"), { flag: "wx" });
} finally {
    clearTimeout(deadline);
    socket.close();
}
