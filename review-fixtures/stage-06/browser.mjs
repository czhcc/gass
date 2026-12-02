// Exercise the frozen workbench cases through a browser owned by the independent observer.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { managedDeviceCases } from "./workbench-device-cases.mjs";

const env = process.env;
const frontend = new URL(env.STAGE6_FRONTEND_URL);
const backend = new URL(env.STAGE6_BACKEND_URL);
const debug = new URL(env.STAGE6_BROWSER_URL);
const checkpoints = env.STAGE6_BROWSER_CHECKPOINTS;
assert.ok([frontend, backend, debug].every(url => url.protocol === "http:" && url.hostname === "127.0.0.1"));
const { slots, scenes } = JSON.parse(readFileSync(join(dirname(checkpoints), "scene-contract.json"), "utf8"));
const target = (await (await fetch(new URL("/json/list", debug))).json())
    .find(row => row.id === env.STAGE6_BROWSER_TARGET);
assert.ok(target, "The independent observer did not provide the managed browser target");
const socket = new WebSocket(target.webSocketDebuggerUrl);
const calls = new Map();
const requests = new Map();
const frames = [];
let responseHold;
let streamBreak;
let next = 0;
let credential;

socket.addEventListener("message", ({ data }) => {
    const row = JSON.parse(data);
    if (row.method === "Network.requestWillBeSent") {
        const { requestId, request } = row.params;
        requests.set(requestId, { method: request.method, address: request.url });
    }
    if (row.method === "Network.responseReceived") {
        const { requestId, response } = row.params;
        const request = requests.get(requestId);
        if (request) Object.assign(request, { status: response.status, mimeType: response.mimeType });
    }
    if (row.method === "Network.eventSourceMessageReceived" && row.params.eventName === "simulation") {
        const { requestId, eventId, data: payload } = row.params;
        frames.push({ requestId, eventId, event: JSON.parse(payload) });
    }
    if (row.method === "Fetch.requestPaused" && responseHold) {
        const { request, responseStatusCode, requestId } = row.params;
        if (request.url === responseHold.address && responseStatusCode === 200 && !responseHold.requestId) {
            responseHold.requestId = requestId;
        } else {
            void send("Fetch.continueRequest", { requestId });
        }
    }
    if (row.method === "Fetch.requestPaused" && streamBreak) {
        const { request, requestId, networkId } = row.params;
        if (request.url.startsWith(streamBreak.address) && !streamBreak.requestId) {
            streamBreak.requestId = requestId;
            streamBreak.networkId = networkId;
        } else {
            void send("Fetch.continueRequest", { requestId });
        }
    }
    if (row.method === "Network.loadingFailed" && streamBreak?.networkId === row.params.requestId) {
        streamBreak.error = row.params.errorText;
    }
    if (calls.has(row.id)) {
        const { resolve, reject } = calls.get(row.id);
        calls.delete(row.id);
        if (row.error) reject(Error(row.error.message));
        else resolve(row.result);
    }
});

function send(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++next;
        calls.set(id, { resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
    });
}

async function page(expression) {
    const result = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (result.exceptionDetails) throw Error(result.result.description ?? "Workbench browser operation failed");
    return result.result.value;
}

async function eventually(read, label) {
    for (let iteration = 0; iteration < 180; iteration++) {
        if (await read()) return;
        await delay(30);
    }
    throw Error("Timed out waiting for " + label);
}

async function api(path, { method = "GET", body, key, status = 200 } = {}) {
    const headers = { Cookie: credential };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (key) headers["Idempotency-Key"] = key;
    const response = await fetch(new URL("/api" + path, backend), {
        method, redirect: "error", headers, body: body === undefined ? undefined : JSON.stringify(body),
    });
    const result = response.status === 204 ? null : await response.json();
    assert.equal(response.status, status, `${method} ${path}: ${result?.message ?? "unexpected response"}`);
    return result;
}

async function browserCall(path, { body, key, status = 200 } = {}) {
    const content = body === undefined ? undefined : JSON.stringify(body);
    const headers = { ...(content === undefined ? {} : { "Content-Type": "application/json" }),
        ...(key ? { "Idempotency-Key": key } : {}) };
    const response = await page(`(async () => {
        const received = await fetch(${JSON.stringify("/api" + path)}, {
            method: 'POST', headers: ${JSON.stringify(headers)}, body: ${JSON.stringify(content)},
        });
        const text = await received.text();
        return { status: received.status, body: text && received.headers.get('Content-Type')?.includes('application/json')
            ? JSON.parse(text) : null };
    })()`);
    assert.equal(response.status, status, `${path}: ${response.body?.message ?? "unexpected browser response"}`);
    return response.body;
}

const node = selector => `document.querySelector(${JSON.stringify(selector)})`;
const option = "select[aria-label]";
const buttons = "[aria-label='Event list'],[aria-label='事件列表']";
const runPath = run => `/runs/${encodeURIComponent(run)}`;

async function select(selector, value) {
    await page(`(() => {
        const control = ${node(selector)};
        if (!control || ![...control.options].some(option => option.value === ${JSON.stringify(value)}))
            throw Error('missing actual select option');
        control.value = ${JSON.stringify(value)};
        control.dispatchEvent(new Event('change', { bubbles: true }));
    })()`);
}

async function chooseRun(run, seenRequests = new Set(requests.keys())) {
    const address = new URL(`/api${runPath(run)}/stream?after=`, frontend).href;
    await eventually(() => page(`[...(${node(option)}?.options ?? [])]
        .some(option => option.value === ${JSON.stringify(run)})`), "the workbench run list");
    if (await page(`${node(option)}.value`) !== run) await select(option, run);
    await eventually(() => page(`${node(option)}?.value === ${JSON.stringify(run)}
        && Boolean(${node("[data-testid=world-version]")})`), "the selected run and committed state");
    await eventually(() => [...requests].some(([id, row]) => !seenRequests.has(id)
        && row.address.startsWith(address) && row.status === 200),
    "an authenticated workbench SSE subscription");
}

async function seek(sequence, version) {
    await page(`(() => {
        const cursor = ${node('input[type="range"]')};
        cursor.value = ${JSON.stringify(String(sequence))};
        cursor.dispatchEvent(new Event('input', { bubbles: true }));
    })()`);
    await eventually(() => page(`${node('input[type="range"]')}?.value === ${JSON.stringify(String(sequence))}
        && ${node("[data-testid=world-version]")}?.textContent.trim().endsWith(': ' + ${version})`),
    `recorded position ${sequence} and version ${version}`);
}

async function selectEvent(sequence) {
    const selector = `(() => [...${node(buttons)}.querySelectorAll('button')]
        .find(item => item.textContent.trim().startsWith('#${sequence} ')))()`;
    await eventually(() => page(`Boolean(${selector})`), `event #${sequence} in the workbench timeline`);
    await page(`${selector}.click()`);
}

async function observeDom(selector, value) {
    await eventually(() => page(`${node(selector)}?.textContent.trim() === ${JSON.stringify(value)}`), selector);
}

async function clickButton(...names) {
    const match = `(() => [...document.querySelectorAll('button')].find(button =>
        !button.disabled && ${JSON.stringify(names)}.includes(button.textContent.trim())))()`;
    await eventually(() => page(`Boolean(${match})`), names.join(" / "));
    await page(`${match}.click()`);
}

async function holdResponse(path) {
    assert.equal(responseHold, undefined);
    const address = new URL("/api" + path, frontend).href;
    const held = { address };
    responseHold = held;
    await send("Fetch.enable", { patterns: [{ urlPattern: address, requestStage: "Response" }] });
    return {
        captured: () => eventually(() => Boolean(held.requestId), "the formerly selected run's actual held HTTP response"),
        release: async () => {
            assert.ok(held.requestId);
            await send("Fetch.continueResponse", { requestId: held.requestId });
            await send("Fetch.disable");
            responseHold = undefined;
        },
    };
}

async function disconnectStream(run, whileDisconnected) {
    assert.equal(streamBreak, undefined);
    const address = new URL(`/api${runPath(run)}/stream?after=`, frontend).href;
    const current = { address };
    streamBreak = current;
    await send("Fetch.enable", { patterns: [{ urlPattern: address + "*", requestStage: "Request" }] });
    try {
        await clickButton("刷新", "Refresh");
        await eventually(() => Boolean(current.requestId), "the native EventSource opening after the real refresh");
        await send("Fetch.failRequest", { requestId: current.requestId, errorReason: "InternetDisconnected" });
        await eventually(() => typeof current.error === "string", "Chrome reporting a real failed EventSource request");
        await whileDisconnected();
        return current.error;
    } finally {
        await send("Fetch.disable");
        streamBreak = undefined;
    }
}

function balance(state, id) {
    const account = state.entities.find(entity => entity.id === id);
    assert.equal(account.properties.currency, "CNY");
    return account.properties.balanceMinor;
}

async function bankSetup() {
    await api("/models/mock", { method: "POST", body: {} });
    const world = await api("/examples/bank-transfer", { method: "POST", body: {} });
    return (await api("/examples/bank/demo", { method: "POST", body: { worldId: world.id, maxSteps: 8 } })).id;
}

async function bank(run, e2e) {
    const path = runPath(run);
    const before = await api(path + "/state");
    assert.deepEqual([before.simulationTime, before.version, balance(before, "account_a"), balance(before, "account_b")],
        [0, 0, 1000000000, 200000000]);
    const agent = (await api(path + "/agents")).find(row => row.allowedActions.includes("TRANSFER"));
    assert.ok(agent, "The legacy bank world must expose a permitted transfer role");
    const transfer = { agentId: agent.id, expectedVersion: 0, decision: {
        actionType: "TRANSFER", targetKind: "ENTITY", targetId: "account_b",
        reason: "Frozen one-cent transfer", parameters: { sourceId: "account_a", amount: "0.01", currency: "CNY" },
    } };
    const body = JSON.stringify(transfer);
    const action = await page(`(async () => {
        const response = await fetch(${JSON.stringify("/api" + path + "/actions")}, {
            method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': 'review-bank-cent' },
            body: ${JSON.stringify(body)},
        });
        return { status: response.status, receipt: await response.json() };
    })()`);
    assert.equal(action.status, 200, "The isolated application must accept the same-currency manual transfer");
    const replayed = await api(path + "/actions", { method: "POST", body: transfer, key: "review-bank-cent" });
    assert.deepEqual(replayed, action.receipt);
    const after = await api(path + "/state");
    assert.deepEqual([after.simulationTime, after.version, balance(after, "account_a"), balance(after, "account_b")],
        [0, 1, 999999999, 200000001]);
    const invalid = { ...transfer, expectedVersion: 1, decision: { ...transfer.decision,
        parameters: { ...transfer.decision.parameters, currency: "USD" } } };
    const rejected = await fetch(new URL("/api" + path + "/actions", backend), {
        method: "POST", redirect: "error", headers: { Cookie: credential, "Content-Type": "application/json",
            "Idempotency-Key": "review-bank-currency" }, body: JSON.stringify(invalid),
    });
    assert.ok([200, 400, 409].includes(rejected.status), "Wrong-currency attempt must receive a business response");
    assert.deepEqual(await api(path + "/state"), after);
    const events = await api(path + "/events");
    const receipts = events.filter(row => row.eventType === "ACTION_ACCEPTED");
    assert.equal(receipts.length, 1);
    const [denial] = events.filter(row => row.eventType === "ACTION_REJECTED"
        && row.payload.commandId === "review-bank-currency");
    assert.equal(denial?.payload.reason, "Currency mismatch");
    await selectEvent(receipts[0].sequence);
    const selected = await page(`${node('[data-testid="selected-event-details"]')}.innerText`);
    assert.match(selected, /TRANSFER|转账|Transfer/i);
    if (e2e) {
        const beforeHistory = await api(path + "/events");
        await seek(1, 0);
        const replay = await api(path + "/replay?sequence=1");
        assert.equal(replay.version, 0);
        assert.deepEqual(await api(path + "/events"), beforeHistory);
        await clickButton("Show live state", "查看实时状态");
        await eventually(() => page(`${node("[data-testid=world-version]")}?.textContent.trim().endsWith(': 1')`),
            "the bank live state after historical replay");
    }
    return { before, after, receipt: receipts[0], wrongCurrencyStatus: rejected.status, denial };
}

const localObjective = "只对当前授权运行图谱中的路径进行排名。";
const conflictObjective = "Rank all paths from document_f within the current authorized run graph.";
const targetedObjective = "At tick 0, rank paths from document_f to person_a within the current authorized run graph.";

const mocks = new Set();
async function targetedRankingModel() {
    let run;
    const operations = [];
    let phase = 0;
    const server = createServer(async (request, response) => {
        try {
            assert.equal(request.method, "POST");
            assert.equal(request.url, "/v1/chat/completions");
            const chunks = [];
            for await (const chunk of request) chunks.push(chunk);
            const message = JSON.parse(Buffer.concat(chunks).toString("utf8"));
            const exposed = (message.tools ?? []).map(row => row.function.name);
            const finalReport = JSON.stringify(message.messages).includes("endGraph")
                && JSON.stringify(message.messages).includes("historicalActions");
            const stage = finalReport ? 5 : phase++;
            let tool, args;
            if (stage === 0) {
                tool = "reader";
                args = { goal: "Rank authorized paths to person_a" };
            } else if (stage === 1) {
                tool = "graph_query";
                args = { tool: "graph_path", arguments: { from: "document_f", to: "person_a", rankByType: "PERSON" } };
            } else if (stage === 3 || stage === 5) {
                const events = await api(runPath(run) + "/events");
                const [witness] = events.filter(row => row.eventType === "GRAPH_QUERY_RESULT");
                assert.ok(witness);
                const evidenceSequences = [witness.sequence];
                tool = stage === 3 ? "complete_objective" : "generate_response";
                args = stage === 3 ? { summary: "Authorized local fixed-endpoint paths ranked", evidenceSequences }
                    : { response: { conclusion: "Ranked the authorized local paths", evidenceSequences,
                        limitations: "The answer covers the frozen local run graph" } };
            } else if (stage === 4) {
                tool = "generate_response";
                args = { response: { summary: "Review completed", findings: [], nextTasks: [] } };
            } else assert.equal(stage, 2, "Unexpected model request in the fixed-endpoint ranking");
            if (tool) assert.ok(exposed.includes(tool), "The configured target tool is not available");
            operations.push({ tool: tool ?? null, arguments: args ?? null });
            const reply = tool ? { role: "assistant", tool_calls: [{ id: `review-rank-${operations.length}`,
                type: "function", function: { name: tool, arguments: JSON.stringify(args) } }] }
                : { role: "assistant", content: "Actual local ranking recorded." };
            response.writeHead(200, { "Content-Type": "application/json" });
            response.end(JSON.stringify({ id: "review-rank-" + operations.length, object: "chat.completion", created: 1,
                model: "local", choices: [{ index: 0, finish_reason: tool ? "tool_calls" : "stop", message: reply }] }));
        } catch (error) {
            response.writeHead(500).end();
            console.error(error.message);
        }
    });
    await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
    mocks.add(server);
    const model = await api("/models", { method: "POST", body: { name: "Frozen local path proof mock",
        baseUrl: `http://127.0.0.1:${server.address().port}/v1`, modelName: "local",
        temperature: 0, maxTokens: 4096, timeoutSeconds: 10, concurrency: 1 } });
    return { id: model.id, operations, bind: value => { run = value; } };
}

async function rankingSetup(kind) {
    const model = kind === "targeted" ? await targetedRankingModel() : await api("/models/mock", { method: "POST", body: {} });
    const world = await api("/examples/information-leak", { method: "POST", body: {} });
    const objective = kind === "targeted" ? targetedObjective : kind === "conflict" ? conflictObjective : localObjective;
    const scope = kind === "conflict" ? "EXTERNAL_GRAPH" : "RUN_GRAPH";
    const preview = await api("/scenario-objectives/preview", { method: "POST",
        body: { worldId: world.id, objective, objectiveScope: scope } });
    assert.equal(preview.resolution, kind === "conflict" ? "CONFLICT" : "RESOLVED");
    if (kind !== "conflict") {
        assert.equal(preview.scope, "RUN_GRAPH");
        assert.equal(preview.proof, "PATH_RANKING");
    }
    if (kind === "targeted") assert.equal(preview.binding.to, "person_a");
    const agent = { goal: "Read the authorized information graph", modelId: model.id,
        maxDecisions: 5, visibleEntityIds: world.entities.map(item => item.id), allowedActions: [] };
    const request = {
        name: "Frozen workbench ranking " + kind, worldId: world.id, maxSteps: 8, maxEvents: 150,
        objective, scheduling: { contractVersion: 1, mode: "EVENT_DRIVEN", timeUnit: "TICK", maxWorkPerTime: 50 },
        evaluationPolicy: { mode: "TEXT_ONLY", objectiveScope: scope,
            ...(kind === "targeted" ? { completionMode: "OBJECTIVE" }
                : { completionMode: "HORIZON", horizonSimulationTime: 1 }) },
        agents: [{ ...agent, id: "master", name: "Master",
            runtime: { role: "MASTER", toolName: "coordinate", description: "Coordinate", tools: ["reader"] } },
        { ...agent, id: "reader", name: "Reader",
            runtime: { role: "QUERY", toolName: "reader", description: "Read the graph", tools: ["graph_path"] } }],
        team: { rootAgentId: "master", maxDelegationsPerRound: 5, maxActionsPerRound: 4,
            inputActions: {}, conditions: [], mockRules: [] },
    };
    const saved = await api("/scenarios", { method: "POST", body: request });
    assert.deepEqual(saved.evaluationPolicy.objectiveContract, preview);
    const run = (await api(`/scenarios/${saved.id}/runs`, { method: "POST", body: {} })).id;
    model.bind?.(run);
    const additional = {};
    if (kind === "budget") {
        const invalid = structuredClone(request);
        invalid.agents[0].runtime.role = "QUERY";
        additional.role = await api("/scenarios", { method: "POST", body: invalid, status: 400 });
        assert.match(additional.role.message, /Master/);
        additional.budget = await api("/scenarios", { method: "POST", body: { ...request, maxSteps: 21 }, status: 400 });
        assert.match(additional.budget.message, /budget/i);
    }
    if (kind === "legacy" || kind === "conflict") {
        const before = (await api(runPath(run) + "/workbench")).evaluationPolicy.objectiveContract;
        const { objectiveScope: _originalScope, ...unscoped } = request.evaluationPolicy;
        const changed = await api(`/scenarios/${saved.id}`, { method: "PUT", body: { ...request,
            evaluationPolicy: unscoped,
            objective: "Who is closest in the entire network, including any records we have yet to discover?" } });
        const later = changed.evaluationPolicy.objectiveContract;
        assert.equal(later.resolution, "UNDETERMINED");
        assert.notEqual(later.objectiveSha256, before.objectiveSha256);
        assert.deepEqual((await api(runPath(run) + "/workbench")).evaluationPolicy.objectiveContract, before);
        additional.changedDraft = later;
    }
    return { run, preview, additional, modelOperations: model.operations, draft: { world: world.id, objective, scope } };
}

async function previewDraft(draft, preview, run) {
    await page("location.hash = '#/scenarios'");
    const world = `select:has(option[value=${JSON.stringify(draft.world)}])`;
    await eventually(() => page(`Boolean(${node(world)})`), "the real scenario editor and frozen world");
    await select(world, draft.world);
    await page(`(() => {
        const input = ${node('textarea[maxlength="2000"]')};
        input.value = ${JSON.stringify(draft.objective)};
        input.dispatchEvent(new Event('input', { bubbles: true }));
    })()`);
    await select('select:has(option[value="EXTERNAL_GRAPH"])', draft.scope);
    const previous = new Set(requests.keys());
    await clickButton("Preview objective contract", "预览目标契约");
    await eventually(() => [...requests].some(([id, row]) => !previous.has(id) && row.method === "POST"
        && new URL(row.address).pathname === "/api/scenario-objectives/preview" && row.status === 200),
    "the managed product's real preview response");
    await observeDom('[data-testid="proof-resolution"]', preview.resolution);
    await observeDom('[data-testid="proof-scope"]', preview.scope);
    if (preview.proof) await observeDom('[data-testid="proof-operation"]', preview.proof);
    if (preview.binding?.to) await observeDom('[data-testid="proof-endpoint"]', preview.binding.to);
    const seen = new Set(requests.keys());
    await page("location.hash = '#/studio'");
    await chooseRun(run, seen);
}

async function ranking(run, kind, { preview, additional, modelOperations, draft }) {
    const path = runPath(run);
    await previewDraft(draft, preview, run);
    const before = await api(path + "/workbench");
    assert.deepEqual(before.evaluationPolicy.objectiveContract, preview);
    await api(path + "/inject", { method: "POST", key: "review-ranking-note", status: 204,
        body: { eventType: "USER_NOTE", targetId: "document_f", simulationTime: 0, parameters: {} } });
    if (kind === "targeted") {
        await eventually(() => frames.some(row => row.event.runId === run && row.event.eventType === "SIMULATION_EVENT_SCHEDULED"),
            "the visible authorized input before ranking");
        const beforeStep = new Set(requests.keys());
        await clickButton("Compute one step", "计算单步");
        let completed;
        await eventually(async () => {
            const events = await api(path + "/events");
            completed = events.find(event => event.eventType === "OBJECTIVE_COMPLETION_RECORDED");
            if (!completed) return false;
            const [sequence] = completed.payload.evidenceSequences;
            const ranked = events.find(event => event.sequence === sequence);
            assert.equal(ranked.eventType, "GRAPH_QUERY_RESULT");
            assert.equal(ranked.payload.result.pathRanking.complete, true);
            assert.equal(ranked.payload.result.version, 0);
            assert.equal(modelOperations.find(row => row.tool === "graph_query").arguments.arguments.to, "person_a");
            additional.ranked = ranked;
            additional.completed = completed;
            additional.modelOperations = modelOperations;
            return true;
        }, "the persisted fixed-endpoint proof used for actual objective completion");
        await eventually(() => [...requests].some(([id, request]) => !beforeStep.has(id)
            && request.method === "POST" && request.status === 200
            && new URL(request.address).pathname === `/api${path}/step`), "the actual completed browser step response");
    }
    if (kind === "conflict") await observeDom('[data-testid="proof-resolution"]', "CONFLICT");
    else {
        await observeDom('[data-testid="proof-scope"]', "RUN_GRAPH");
        await observeDom('[data-testid="proof-operation"]', "PATH_RANKING");
        if (kind === "targeted") await observeDom('[data-testid="proof-endpoint"]', "person_a");
    }
    assert.deepEqual((await api(path + "/workbench")).evaluationPolicy.objectiveContract, preview);
    return { preview, frozen: before.evaluationPolicy.objectiveContract, ...additional };
}

async function history(run) {
    await seek(1, 0);
    const replay = new URL(`/api${runPath(run)}/replay?sequence=1`, frontend).href;
    await eventually(() => [...requests.values()].some(row => row.address === replay && row.status === 200),
        "the authenticated browser replay response");
    return { position: 1 };
}

async function historySetup() {
    if (env.STAGE6_GASS_RUN) return env.STAGE6_GASS_RUN;
    await api("/models/mock", { method: "POST", body: {} });
    const world = await api("/examples/information-leak", { method: "POST", body: {} });
    return (await api("/examples/information/demo", { method: "POST", body: { worldId: world.id, maxSteps: 8 } })).id;
}

const processes = new Set();
async function deviceSetup() {
    const child = spawn(env.GASS_STAGE6_PYTHON ?? "python", ["-B", fileURLToPath(new URL("browser-device.py", import.meta.url))],
        { stdio: ["pipe", "pipe", "inherit"], windowsHide: true });
    processes.add(child);
    const completed = new Promise(resolve => child.once("exit", code => { processes.delete(child); resolve(code); }));
    const lines = createInterface({ input: child.stdout });
    const ready = new Promise((resolve, reject) => {
        lines.once("line", line => resolve(JSON.parse(line)));
        child.once("error", reject);
        child.once("exit", code => reject(Error(`Device fixture could not be prepared (${code})`)));
    });
    child.stdin.write(JSON.stringify({ backend: backend.origin, credential }) + "\n");
    return { ...await ready, finish: async () => {
        child.stdin.end("finish\n");
        assert.equal(await completed, 0, "The isolated pure ECA run must use zero model or provider calls");
    } };
}

async function causalButton(run, sequence, controls = false) {
    if (controls) {
        for (const [selector, value] of [['input[type=number][max="5"]', "1"], ['input[type=number][max="50"]', "1"]]) {
            const input = node(selector);
            await page(`(() => { const control = ${input}; control.value = '${value}';
                control.dispatchEvent(new Event('input', { bubbles: true })); })()`);
        }
    }
    await clickButton("查询因果链", "Trace causes and effects");
    const path = `/api${runPath(run)}/causality?sequence=${sequence}&depth=${controls ? 1 : 2}&limit=${controls ? 1 : 20}&offset=0`;
    await eventually(() => [...requests.values()].some(row => row.status === 200 && row.address === new URL(path, frontend).href),
        "the selected rule's actual causal response");
    if (controls) {
        await clickButton("下一页", "Next page");
        await eventually(() => [...requests.values()].some(row => row.status === 200
            && row.address === new URL(path.replace(/offset=0$/, "offset=1"), frontend).href), "the next causal page");
    }
}

async function inaccessibleCause(run, scenario) {
    const unrelated = (await api(`/scenarios/${scenario}/runs`, { method: "POST", body: {} })).id;
    const before = await api(runPath(unrelated) + "/state");
    assert.notEqual(run, unrelated);
    const paths = [unrelated, "00000000-0000-4000-8000-00000000000e"].map(origin =>
        `/api${runPath(run)}/causal-snapshot?origin=${encodeURIComponent(origin)}&sequence=1`);
    const [denied, absent] = await page(`Promise.all(${JSON.stringify(paths)}.map(async path => {
        const response = await fetch(path); return {status: response.status, body: await response.json()};
    }))`);
    assert.equal(denied.status, 400);
    assert.deepEqual(denied, absent);
    assert.deepEqual(Object.keys(denied.body), ["message"]);
    assert.match(denied.body.message, /unavailable in this run history/);
    assert.deepEqual(await api(runPath(unrelated) + "/state"), before);
    return { unrelated, denied, absent };
}

function deviceFault(operator, version) {
    return { agentId: operator, expectedVersion: version, decision: {
        actionType: "FAIL_A", targetKind: "ENTITY", targetId: "A", parameters: {}, reason: "T0 fault",
    } };
}

async function propagateDevice(run, setup) {
    const path = runPath(run);
    const initial = await api(path + "/state");
    assert.deepEqual([initial.simulationTime, initial.version], [0, 0]);
    await api(path + "/actions", { method: "POST", body: deviceFault(setup.operator, 0), key: "s6-device-fault-a" });
    for (let count = 0; count < 5; count++) {
        if ((await api(path + "/state")).version === 2) break;
        await api(path + "/step", { method: "POST", key: `s6-browser-b-${count}` });
    }
    const state = await api(path + "/state");
    assert.deepEqual([state.simulationTime, state.version], [1, 2]);
    assert.equal(state.entities.find(row => row.id === "B").properties.status, "DOWN");
    const recorded = await api(path + "/events");
    const [scheduled] = recorded.filter(event => event.eventType === "RULE_ACTION_SCHEDULED"
        && event.payload.ruleId === setup.rules["propagate-b"]);
    assert.equal(scheduled?.payload.ruleRevision, 1);
    const [cause] = recorded.filter(event => event.sequence === scheduled.payload.causeEventRef.sequence);
    assert.equal(cause.runId, run);
    assert.equal(cause.eventType, "WORLD_STATE_CHANGED");
    assert.equal(cause.simulationTime, 0);
    const receipts = recorded.filter(event => event.eventType === "ACTION_ACCEPTED");
    assert.deepEqual(receipts.map(event => event.payload.actionType), ["FAIL_A", "FAIL_B"]);
    return { state, scheduled, cause, receipts, recorded };
}

async function deviceCausality(run, setup, kind) {
    const path = runPath(run);
    const { recorded, ...phase } = await propagateDevice(run, setup);
    await eventually(() => page(`${node("[data-testid=world-version]")}?.textContent.trim().endsWith(': 2')`),
        "the actual committed B propagation");
    if (kind === "inaccessible") {
        phase.isolation = await inaccessibleCause(run, setup.scene);
    } else if (kind === "object") {
        const entity = 'select:has(option[value="B"]):not([aria-label])';
        await eventually(() => page(`Boolean(${node(entity)})`), "the graph object picker");
        await select(entity, "B");
        await observeDom('[data-testid="object-name"]', "系统 B");
    } else if (kind === "transport") {
        const all = 'select:has(option[value="all"])';
        await select(all, "all");
        const last = recorded.at(-1).sequence;
        await eventually(() => frames.filter(row => row.event.runId === run).some(row => row.event.sequence === last)
            && [...requests.values()].filter(row => row.status === 200 && row.address.includes(run + "/stream?after=")).length > 1,
        "the persisted tail after native SSE reconnection");
    } else {
        const effect = phase.receipts.find(event => event.payload.actionType === "FAIL_B");
        const committed = recorded.find(event => event.eventType === "WORLD_STATE_CHANGED"
            && event.payload.commandId === effect.payload.commandId);
        assert.equal(committed?.payload.version, 2);
        await selectEvent(effect.sequence);
        await observeDom('[data-testid="selected-event-details"] [data-testid="workflow-label"]', "propagate-b");
        const causalPath = `/causality?sequence=${effect.sequence}`;
        await causalButton(run, effect.sequence, kind === "page");
        phase.trace = await api(path + causalPath + "&depth=2&limit=20&offset=0");
        assert.ok(phase.trace.nodes.some(row => row.event.runId === run && row.event.sequence === phase.cause.sequence));
        if (kind === "page") {
            phase.first = await api(path + causalPath + "&depth=1&limit=1&offset=0");
            phase.next = await api(path + causalPath + "&depth=1&limit=1&offset=1");
            assert.equal(phase.first.nodes.length, 1);
            assert.equal(phase.first.nextOffset, 1);
            assert.equal(phase.next.nodes.length, 1);
            assert.notDeepEqual(phase.first.nodes, phase.next.nodes);
        }
        await clickButton("Show live state", "查看实时状态");
        await eventually(() => page(`${node("[data-testid=world-version]")}?.textContent.trim().endsWith(': 2')`),
            "the unchanged device state after causal navigation");
        await selectEvent(committed.sequence);
        await observeDom('[data-testid="selected-event-details"] [data-testid="workflow-label"]', "propagate-b");
        await eventually(() => page(`${node("[data-testid=world-version]")}?.textContent.trim().endsWith(': 2')`),
            "the actual replay state at the committed B event");
    }
    assert.deepEqual(await api(path + "/events"), recorded);
    await setup.finish();
    return phase;
}

async function futureCauseSetup() {
    const setup = await deviceSetup();
    const parent = setup.run;
    const parentPath = runPath(parent);
    const { recorded } = await propagateDevice(parent, setup);
    const cutoff = recorded.find(event => event.eventType === "WORLD_STATE_CHANGED" && event.payload.version === 2);
    assert.ok(cutoff, "The actual cause history must contain the v2 fork position");
    const child = await api(parentPath + "/fork", { method: "POST", key: "review-cutoff-v2",
        body: { sequence: cutoff.sequence, label: "Causal cutoff before parent v3" } });
    for (let count = 0; count < 5; count++) {
        if ((await api(parentPath + "/state")).version === 3) break;
        await api(parentPath + "/step", { method: "POST", key: `review-parent-v3-${count}` });
    }
    const after = (await api(parentPath + "/events")).find(event =>
        event.eventType === "WORLD_STATE_CHANGED" && event.payload.version === 3);
    assert.ok(after?.sequence > cutoff.sequence, "The parent must commit v3 after the child's fork point");
    return { ...setup, parent, run: child.id, cutoff: cutoff.sequence, future: after.sequence };
}

async function futureCause(run, setup) {
    const path = runPath(run);
    const initial = await api(path + "/state");
    assert.deepEqual([initial.simulationTime, initial.version], [1, 2]);
    const paths = [setup.cutoff, setup.future].map(sequence =>
        `/api${path}/causal-snapshot?origin=${encodeURIComponent(setup.parent)}&sequence=${sequence}`);
    const [inside, beyond] = await page(`Promise.all(${JSON.stringify(paths)}.map(async path => {
        const response = await fetch(path); return {status: response.status, body: await response.json()};
    }))`);
    assert.equal(inside.status, 200);
    assert.equal(inside.body.version, 2);
    assert.equal(beyond.status, 400);
    assert.deepEqual(beyond.body, { message: "Causal snapshot is unavailable in this run history" });
    await api(path + "/actions", { method: "POST", body: deviceFault(setup.operator, 2), key: "review-already-failed-a" });
    assert.deepEqual(await api(path + "/state"), initial);
    const events = await api(path + "/events");
    assert.ok(events.some(event => event.eventType === "ACTION_REJECTED"
        && event.payload.commandId === "review-already-failed-a"));
    await setup.finish();
    return { parent: setup.parent, child: run, throughSequence: setup.cutoff, refusedSequence: setup.future, inside, beyond };
}

const drivers = {
    "e2e-i-observed": { setup: bankSetup, exercise: run => bank(run, true) },
    "s6-04-observed": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "object") },
    "s6-05-observed": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "rule") },
    "s6-08-observed": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "transport") },
    "s6-24-observed": { setup: () => rankingSetup("local"), exercise: (run, setup) => ranking(run, "local", setup) },
    "s6-25-observed": { setup: () => rankingSetup("conflict"), exercise: (run, setup) => ranking(run, "conflict", setup) },
    "s6-26-observed": { setup: () => rankingSetup("targeted"), exercise: (run, setup) => ranking(run, "targeted", setup) },
    "s6-37-leak-ranking-proof": { setup: () => rankingSetup("targeted"), exercise: (run, setup) => ranking(run, "targeted", setup) },
    "s6-37-bank-one-cent-idempotency": { setup: bankSetup, exercise: run => bank(run, false) },
    "s6-34-history-no-write": { setup: historySetup, exercise: history },
    "s6-31-observed": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "rule") },
    "s6-31-causal-navigation": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "rule") },
    "s6-31-inaccessible-run": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "inaccessible") },
    "s6-31-future-parent-event": { setup: futureCauseSetup, exercise: futureCause },
    "s6-31-depth-and-page": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "page") },
    "s6-34-sse-reconnect": { setup: deviceSetup, exercise: (run, setup) => deviceCausality(run, setup, "transport") },
    "s6-24-legacy-and-new-scenario": { setup: () => rankingSetup("legacy"), exercise: (run, setup) => ranking(run, "local", setup) },
    "s6-24-roles-and-budget-negative": { setup: () => rankingSetup("budget"), exercise: (run, setup) => ranking(run, "local", setup) },
    ...managedDeviceCases({ api, browserCall, page, eventually, observeDom, node, clickButton, select, selectEvent,
        chooseRun, holdResponse, disconnectStream,
        requestCount: () => requests.size, snapshots: from => [...requests.values()].slice(from) }),
};

const workbenchLimit = slots.length > 20 ? Math.min(600_000, slots.length * 12_000) : 120_000;
const deadline = setTimeout(() => {
    console.error(`Workbench driver exceeded its ${workbenchLimit / 1000}-second observation limit`);
    process.exit(2);
}, workbenchLimit - 5_000);
try {
    await new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
    });
    await send("Network.enable");
    const { cookies } = await send("Network.getCookies", { urls: [frontend.href] });
    const session = cookies.find(cookie => cookie.name === "JSESSIONID");
    assert.ok(session, "An authenticated browser session must be established by the observer");
    credential = session.name + "=" + session.value;
    const unsupported = slots.filter(id => !drivers[id]);
    if (unsupported.length) throw Error("Missing independent browser workflows: " + unsupported.join(", "));
    const observations = [];
    const screenshots = join(env.STAGE6_CYCLE_OUTPUT, "workbench-windows");
    mkdirSync(screenshots);
    for (const [index, id] of slots.entries()) {
        const driver = drivers[id];
        const setup = await driver.setup();
        const run = typeof setup === "string" ? setup : setup?.run;
        assert.ok(run, "The frozen scene seed is required for " + id);
        if (Object.hasOwn(scenes[id], "history") && (await page("location.href")) !== "about:blank") {
            await send("Page.navigate", { url: "about:blank" });
            await eventually(() => page("location.href === 'about:blank'"), "the previous run's window to close");
        }
        const seen = frames.length;
        const seenRequests = new Set(requests.keys());
        const nomination = join(checkpoints, `begin-${index}`);
        writeFileSync(nomination + ".tmp", JSON.stringify({ runId: run }), { flag: "wx" });
        renameSync(nomination + ".tmp", nomination);
        await eventually(() => existsSync(join(checkpoints, `ready-${index}`)), "the independent observer");
        const route = new URL(scenes[id].navigationPath, frontend).href;
        if ((await page("location.href")) === route) await send("Page.reload", { ignoreCache: true });
        else await send("Page.navigate", { url: route });
        await chooseRun(run, seenRequests);
        if (scenes[id].deliveryFault) {
            const timelineScope = 'select:has(option[value="all"])';
            await eventually(() => page(`Boolean(${node(timelineScope)})`), "the full workbench timeline scope");
            await select(timelineScope, "all");
        }
        const witness = await driver.exercise(run, setup);
        if (!Object.hasOwn(scenes[id], "history")) {
            await eventually(() => frames.slice(seen).some(row => row.event.runId === run), "a persisted live event");
        }
        writeFileSync(join(checkpoints, `checkpoint-${index}`), "", { flag: "wx" });
        await eventually(() => existsSync(join(checkpoints, `observed-${index}`)), "the independent browser checkpoint");
        const image = await send("Page.captureScreenshot", { format: "png" });
        writeFileSync(join(screenshots, id + ".png"), Buffer.from(image.data, "base64"), { flag: "wx" });
        observations.push({ id, run, witness });
    }
    const screenshot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "screen.png"), Buffer.from(screenshot.data, "base64"), { flag: "wx" });
    writeFileSync(join(env.STAGE6_CYCLE_OUTPUT, "browser-business.json"),
        JSON.stringify({ observations, requests: [...requests.values()], frames }) + "\n", { flag: "wx" });
} finally {
    clearTimeout(deadline);
    for (const process of processes) process.kill();
    for (const mock of mocks) mock.closeAllConnections();
    for (const mock of mocks) mock.close();
    socket.close();
}
