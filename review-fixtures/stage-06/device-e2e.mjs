// Drive the frozen device cases on the Chrome target owned by the independent observer.
import assert from "node:assert/strict";
import { existsSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const env = process.env;
const frontend = new URL(env.STAGE6_FRONTEND_URL);
const debug = new URL(env.STAGE6_BROWSER_URL);
const control = new URL(env.STAGE6_DEVICE_FIXTURE_ORIGIN);
assert.ok([frontend, debug, control].every(url => url.protocol === "http:" && url.hostname === "127.0.0.1"));
const checkpoints = env.STAGE6_BROWSER_CHECKPOINTS;
const contract = JSON.parse(readFileSync(join(dirname(checkpoints), "scene-contract.json"), "utf8"));
assert.equal(contract.device, true);
const target = (await (await fetch(new URL("/json/list", debug))).json())
    .find(row => row.id === env.STAGE6_BROWSER_TARGET);
assert.ok(target, "the independent observer must own a Chrome target");
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
const requests = new Map();
const sentRequests = new Map();
const frames = [];
let ordinal = 0;

socket.addEventListener("message", ({ data }) => {
    const row = JSON.parse(data);
    if (row.method === "Network.requestWillBeSent") {
        sentRequests.set(row.params.requestId, row.params.request.url);
    }
    if (row.method === "Network.responseReceived" && row.params.response.status === 200) {
        requests.set(row.params.requestId, row.params.response.url);
    }
    if (row.method === "Network.eventSourceMessageReceived" && row.params.eventName === "simulation") {
        frames.push(JSON.parse(row.params.data));
    }
    if (pending.has(row.id)) {
        const { resolve, reject } = pending.get(row.id);
        pending.delete(row.id);
        row.error ? reject(Error(row.error.message)) : resolve(row.result);
    }
});

function send(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++ordinal;
        pending.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

async function evaluate(expression) {
    const result = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (result.exceptionDetails) throw Error(result.result.description ?? "device workbench operation failed");
    return result.result.value;
}

async function eventually(condition, description, attempts = 300) {
    for (let attempt = 0; attempt < attempts; attempt++) {
        if (await condition()) return;
        await delay(40);
    }
    throw Error("device workbench did not observe " + description);
}

async function fixture(operation, args = {}) {
    const response = await fetch(new URL("/fixture/invoke", control), {
        method: "POST", redirect: "error",
        headers: { "Content-Type": "application/json", "X-Stage6-Fixture": env.STAGE6_DEVICE_FIXTURE_TOKEN },
        body: JSON.stringify({ operation, ...args }),
    });
    if (!response.ok) throw Error(`fixture input ${operation} failed: ${response.status} ${await response.text()}`);
    return response.json();
}

const route = (run, tail = "") => `/api/runs/${encodeURIComponent(run)}${tail}`;
async function api(run, tail, { body, key, status = 200 } = {}) {
    const params = { method: body === undefined ? "GET" : "POST", redirect: "error", headers: {} };
    if (body !== undefined) {
        params.headers["Content-Type"] = "application/json";
        params.body = JSON.stringify(body);
    }
    if (key) params.headers["Idempotency-Key"] = key;
    const outcome = await evaluate(`fetch(${JSON.stringify(route(run, tail))}, ${JSON.stringify(params)})
        .then(async response => ({ status: response.status,
            body: response.status === 204 ? null : await response.json() }))`);
    assert.equal(outcome.status, status, `${params.method} ${tail}: ${outcome.body?.message ?? "unexpected response"}`);
    return outcome.body;
}

function optionFor(value, selector) {
    return `[...document.querySelectorAll(${JSON.stringify(selector)})].find(control =>
        [...control.options].some(option => option.value === ${JSON.stringify(value)}))`;
}

async function select(value, selector) {
    const match = optionFor(value, selector);
    await eventually(() => evaluate(`Boolean(${match})`), `selection ${value}`);
    await evaluate(`(() => { const control = ${match}; control.value = ${JSON.stringify(value)};
        control.dispatchEvent(new Event('change', { bubbles: true })); })()`);
}

async function selectRun(run, oldRequests) {
    const selector = "select[aria-label]";
    await eventually(() => evaluate(`Boolean(${optionFor(run, selector)})`), "the available run");
    const prefix = new URL(route(run, "/stream?after="), frontend).href;
    const streamReady = () => [...sentRequests].some(([id, url]) => !oldRequests.has(id) && url.startsWith(prefix));
    if (await evaluate(`document.querySelector('select[aria-label]')?.value`) !== run) await select(run, selector);
    for (let attempt = 0; attempt < 2 && !streamReady(); attempt++) {
        try { await eventually(streamReady, "the selected run EventSource", 130); }
        catch {
            // Re-request the actual workbench run after any transient initial read error.
            await select(run, selector);
        }
    }
    await eventually(streamReady, "a fresh EventSource request for the selected run", 130);
    await select("all", "select");
}

async function startFault(run, setup) {
    const { eventType, target, time } = setup.observation;
    await api(run, "/inject", { key: "fixture-t3-evaluation", status: 204,
        body: { eventType, targetId: target, simulationTime: time, parameters: {} } });
    const command = { agentId: setup.operator, expectedVersion: 0, decision: {
        actionType: "FAIL_A", targetKind: "ENTITY", targetId: "A", parameters: {}, reason: "T0 fault" } };
    const first = await api(run, "/actions", { key: "s6-device-fault-a", body: command });
    assert.deepEqual(await api(run, "/actions", { key: "s6-device-fault-a", body: command }), first);
}

async function advance(run, name, stop) {
    for (let index = 0; index < 10; index++) {
        if (await stop()) return;
        await api(run, "/step", { key: `review-device-${name}-${index}`, body: {} });
    }
    assert.ok(await stop(), `the product must reach ${name}`);
}

async function waiting(run) {
    await fixture("plan", { run, phase: "wait" });
    await advance(run, "approval", async () => (await api(run, "/workbench")).awaitingKnowledgeApproval);
    const requested = (await api(run, "/events")).find(row => row.eventType === "KNOWLEDGE_APPROVAL_REQUESTED");
    assert.ok(requested?.payload.candidateId);
    return requested.payload.candidateId;
}

async function approve(run, candidateId) {
    const details = await api(run, `/knowledge/candidates/${encodeURIComponent(candidateId)}/preview`);
    assert.equal(details.batch.coverage.completeness, "PARTIAL");
    const decision = { body: { candidateId } };
    const accepted = await api(run, "/knowledge/imports", decision);
    assert.deepEqual(await api(run, "/knowledge/imports", decision), accepted);
    return details;
}

async function finish(run, version) {
    await advance(run, "completion", async () => (await api(run, "")).status === "COMPLETED");
    const state = await api(run, "/state");
    assert.deepEqual([state.simulationTime, state.version], [3, version]);
}

async function showObject(id) {
    await select(id, "article select:not([aria-label])");
    await eventually(() => evaluate("Boolean(document.querySelector('[data-testid=object-name]'))"), "visible object details");
}

async function replay(run) {
    const expected = new URL(route(run, "/replay?sequence=1"), frontend).href;
    const before = await api(run, "/state");
    await evaluate(`(() => { const cursor = document.querySelector('input[type=range]');
        cursor.value = '1'; cursor.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    await eventually(() => [...requests.values()].includes(expected), "server reply for replay sequence 1");
    const stream = new URL(route(run, "/stream?after="), frontend).href;
    await eventually(() => [...requests.values()].some(url => url.startsWith(stream)), "the idle workbench stream response");
    assert.deepEqual(await api(run, "/state"), before);
}

async function bank(run) {
    const agent = (await api(run, "/agents")).find(row => row.allowedActions.includes("TRANSFER"));
    assert.ok(agent, "the approved bank scenario needs one permitted transfer role");
    const body = { agentId: agent.id, expectedVersion: 0, decision: {
        actionType: "TRANSFER", targetKind: "ENTITY", targetId: "account_b", reason: "Frozen one-cent transfer",
        parameters: { sourceId: "account_a", amount: "0.01", currency: "CNY" },
    } };
    const original = await api(run, "/actions", { key: "review-bank-cent", body });
    assert.deepEqual(await api(run, "/actions", { key: "review-bank-cent", body }), original);
    const rows = (await api(run, "/events")).filter(event => event.eventType === "ACTION_ACCEPTED");
    assert.equal(rows.length, 1);
}

const active = new Set(["e2e-n-observed", "s6-35-observed", "e2e-n-unaffected-E", "s6-35-device-A-B-C-D-E"]);
const forked = new Set(["s6-36-same-baseline-fork", "e2e-n-device-drive-and-fork"]);
const pure = new Set(["e2e-n-deterministic-control", "s6-35-deterministic-rule-without-model"]);
const importOnly = new Set(["s6-36-different-coverage-fork", "s6-35-external-import-explicit-approval"]);

async function prepare(id) {
    if (active.has(id) || pure.has(id) || id === "s6-36-read-only-replay") {
        return fixture("create", { pure: pure.has(id) || id === "s6-36-read-only-replay" });
    }
    if (forked.has(id)) {
        const parent = await fixture("prepare", { phase: "approved" });
        const child = await fixture("fork", { run: parent.run, sequence: parent.sequence, label: `review-${id}` });
        return { ...child, parent: parent.run, candidate: parent.candidate };
    }
    if (importOnly.has(id)) return fixture("prepare", { phase: "wait" });
    if (id === "s6-38-observed") return fixture("prepare", { phase: "activated" });
    if (id === "s6-37-leak-ranking-proof") return fixture("ranking");
    if (id === "s6-37-bank-one-cent-idempotency") return fixture("bank");
    throw Error("no approved independent device case for " + id);
}

async function exercise(id, setup) {
    const { run } = setup;
    if (active.has(id) || pure.has(id)) await startFault(run, setup);
    if (active.has(id)) await approve(run, await waiting(run));
    if (active.has(id) || forked.has(id)) {
        await fixture("plan", { run, phase: "activation" });
        await finish(run, 6);
        await showObject(id === "e2e-n-unaffected-E" ? "E" : "C");
    } else if (pure.has(id)) {
        const previous = await fixture("status", { run });
        await finish(run, 3);
        assert.deepEqual(await fixture("status", { run }), previous);
        await showObject("C");
    } else if (importOnly.has(id)) {
        const fork = async (label) => {
            const journal = await api(run, "/events");
            const child = await api(run, "/fork", { key: label, body: { label, sequence: journal.at(-1).sequence } });
            return child.id;
        };
        const controlRun = id === "s6-36-different-coverage-fork" ? await fork("without-knowledge-import") : null;
        const preview = await approve(run, setup.candidate);
        let comparison;
        if (controlRun) {
            const importRun = await fork("with-knowledge-import");
            comparison = await fixture("compare-forks", { run, controlRun, importRun, candidate: setup.candidate });
        }
        const frame = await api(run, "/state");
        const device = frame.entities.find(row => row.properties.status === "STANDBY");
        assert.ok(device, "approved import must add D while it is still on standby");
        await showObject(device.id);
        if (comparison) return { previewCoverage: preview.batch.coverage, comparison };
    } else if (id === "s6-38-observed") {
        await fixture("plan", { run, phase: "evaluation" });
        const resumed = await api(run, "/resume", { body: {} });
        assert.equal(resumed.status, "RUNNING");
        await eventually(async () => (await api(run, "")).status === "COMPLETED", "the resumed T3 horizon");
        const journal = await api(run, "/events");
        assert.equal(journal.find(row => row.eventType === "RUN_RESUMED")?.simulationTime, 1);
        assert.equal(journal.filter(row => row.eventType === "ACTION_ACCEPTED"
            && row.payload.actionType === "ACTIVATE_BACKUP_D").length, 1);
        await showObject("C");
    } else if (id === "s6-37-leak-ranking-proof") {
        const policy = (await api(run, "/workbench")).evaluationPolicy.objectiveContract;
        assert.deepEqual([policy.scope, policy.proof, policy.binding.to], ["RUN_GRAPH", "PATH_RANKING", "person_a"]);
        await eventually(() => evaluate(`document.querySelector('[data-testid="proof-endpoint"]')?.textContent.trim()
            === 'person_a'`), "the fixed-endpoint contract in the workbench");
        // This comparison is read-only. Replay the committed start event via native SSE.
        await evaluate(`new Promise((resolve, reject) => {
            const subscription = new EventSource(${JSON.stringify(route(run, "/stream?after=0"))});
            const timeout = setTimeout(() => { subscription.close(); reject(Error('no ranking replay event')); }, 5000);
            subscription.addEventListener('simulation', event => {
                clearTimeout(timeout); subscription.close(); resolve(event.lastEventId);
            }, { once: true });
        })`);
    } else if (id === "s6-37-bank-one-cent-idempotency") {
        await bank(run);
    } else {
        await replay(run);
    }
}

const timeout = setTimeout(() => process.exit(2), 180_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await send("Network.enable");
    const observations = [];
    const used = new Set();
    for (const [index, id] of contract.slots.entries()) {
        console.log("Observe device window", id);
        if (await evaluate("location.href") !== "about:blank") {
            await send("Page.navigate", { url: "about:blank" });
            await eventually(() => evaluate("location.href === 'about:blank'"), "the previous browser document to close");
        }
        const setup = await prepare(id);
        assert.ok(setup.run && !used.has(setup.run), `distinct run required for ${id}`);
        used.add(setup.run);
        const begin = join(checkpoints, `begin-${index}`);
        writeFileSync(begin + ".tmp", JSON.stringify({ runId: setup.run }), { flag: "wx" });
        for (let attempt = 0; ; attempt++) {
            try { renameSync(begin + ".tmp", begin); break; }
            catch (error) {
                if (attempt >= 10 || !["EPERM", "EBUSY"].includes(error.code)) throw error;
                await delay(20);
            }
        }
        await eventually(() => existsSync(join(checkpoints, `ready-${index}`)), "trusted before capture");
        const oldRequests = new Set(sentRequests.keys());
        const before = frames.length;
        await send("Page.navigate", { url: new URL(contract.scenes[id].navigationPath, frontend).href });
        await selectRun(setup.run, oldRequests);
        const details = await exercise(id, setup);
        const after = await api(setup.run, "/state");
        await eventually(() => evaluate(`document.querySelector('[data-testid=world-version]')?.textContent.trim()
            .endsWith(': ' + ${after.version})`), "the visible committed version");
        if (after.version > 0) await eventually(() => frames.slice(before).some(row => row.runId === setup.run),
            "a delivered persisted event for this selected run");
        writeFileSync(join(checkpoints, `checkpoint-${index}`), "", { flag: "wx" });
        await eventually(() => existsSync(join(checkpoints, `observed-${index}`)), "trusted after capture");
        observations.push({ id, run: setup.run, ...(setup.parent && { parent: setup.parent }), ...(details && { details }) });
    }
    const screenshot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "screen.png"), Buffer.from(screenshot.data, "base64"), { flag: "wx" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "device-exercises.json"), JSON.stringify(observations) + "\n", { flag: "wx" });
} finally {
    clearTimeout(timeout);
    socket.close();
}
