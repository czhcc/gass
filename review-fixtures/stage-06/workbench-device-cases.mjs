// Frozen device business inputs for the real managed workbench windows.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

const oracle = JSON.parse(readFileSync(new URL(
    "../../docs/development/acceptance/stage-06/business-contract-precheck/device-scenario.json", import.meta.url), "utf8"));
const source = oracle.externalSource;
const authority = oracle.authority;
const evaluation = oracle.clockAndEvaluation.scheduledObservation;
const deviceId = "kg_" + createHash("sha256")
    .update(JSON.stringify(["node", source.providerId, source.externalIdentity])).digest("hex");
const NAME = "备用设备 D";
const OBJECT = ':is([data-testid="candidate-object-name"], [data-testid="object-name"])';
const WORKFLOW = '[data-testid="selected-event-details"] [data-testid="workflow-label"]';
const versionNode = '[data-testid="world-version"]';
const pathFor = run => `/runs/${encodeURIComponent(run)}`;
const selectOption = value => `select:has(option[value=${JSON.stringify(value)}])`;

async function fixture(operation, arguments_) {
    const base = new URL(process.env.STAGE6_DEVICE_FIXTURE_ORIGIN);
    const token = process.env.STAGE6_DEVICE_FIXTURE_TOKEN;
    assert.ok(base.protocol === "http:" && base.hostname === "127.0.0.1" && token);
    const response = await fetch(new URL("/fixture/invoke", base), { method: "POST", redirect: "error",
        headers: { "Content-Type": "application/json", "X-Stage6-Fixture": token },
        body: JSON.stringify({ operation, ...arguments_ }) });
    if (!response.ok) {
        const message = (await response.text()).match(/<p>Message: ([^<]*)<\/p>/)?.[1];
        throw Error(`The independent device fixture failed ${operation}: HTTP ${response.status}${message ? " " + message : ""}`);
    }
    return response.json();
}

function fault(version = 0, agentId = authority.operator) {
    return { agentId, expectedVersion: version, decision: { actionType: "FAIL_A", targetKind: "ENTITY",
        targetId: "A", parameters: {}, reason: "Device A failure in the frozen closed loop" } };
}

const byKind = (events, kind) => events.filter(row => row.eventType === kind);
function single(events, kind) {
    const found = byKind(events, kind);
    assert.equal(found.length, 1, `Expected a single persisted ${kind}`);
    return found[0];
}

function checkState(state, time, version) {
    assert.deepEqual([state.simulationTime, state.version], [time, version]);
    assert.equal(state.entities.find(row => row.id === "E").properties.status, "UP");
    return state;
}

function backupQuery() {
    return { providerCode: source.providerId,
        query: { operation: "GET_ENTITY", selector: source.externalIdentity, limit: 1, depth: 0 } };
}

export function managedDeviceCases(driver) {
    const { api, browserCall, page, eventually, observeDom, node, clickButton, select, selectEvent, chooseRun, holdResponse, disconnectStream,
        requestCount, snapshots } = driver;
    const plans = (run, phase) => fixture("plan", { run, phase });
    const state = run => api(pathFor(run) + "/state");
    const log = run => api(pathFor(run) + "/events");
    const bench = run => api(pathFor(run) + "/workbench");
    const stepDirect = (run, key) => api(pathFor(run) + "/step", { method: "POST", key });

    async function version(expected) {
        await eventually(() => page(`${node(versionNode)}?.textContent.trim().endsWith(': ' + ${expected})`),
            `the workbench showing actual committed version ${expected}`);
    }

    async function step(run, key, visible) {
        if (!visible) await stepDirect(run, key);
        else if (visible === "stream") await browserCall(pathFor(run) + "/step", { key });
        else {
            const after = requestCount();
            await clickButton("计算单步", "Compute one step");
            await eventually(() => snapshots(after).some(row => row.method === "POST" && row.status === 200
                && new URL(row.address).pathname === `/api${pathFor(run)}/step`), "the UI step's actual HTTP response");
            await eventually(() => page(`[...document.querySelectorAll('button')].some(button =>
                ['计算单步', 'Compute one step'].includes(button.textContent.trim()))`), "workbench step controls");
        }
    }

    async function start(run, visible) {
        checkState(await state(run), 0, 0);
        const inject = { eventType: evaluation.eventType, targetId: evaluation.target,
            simulationTime: evaluation.time, parameters: {} };
        if (visible) {
            await browserCall(pathFor(run) + "/inject", { body: inject, key: "fixture-t3-evaluation", status: 204 });
            await browserCall(pathFor(run) + "/actions", { body: fault(), key: "s6-device-fault-a" });
        } else {
            await api(pathFor(run) + "/inject", { method: "POST", body: inject, key: "fixture-t3-evaluation", status: 204 });
            await api(pathFor(run) + "/actions", { method: "POST", body: fault(), key: "s6-device-fault-a" });
        }
        checkState(await state(run), 0, 1);
    }

    async function waiting(run, visible = true, previous = null) {
        if (!previous) await start(run, visible);
        await plans(run, "wait");
        for (let attempt = 0; attempt < 6; attempt++) {
            if ((await bench(run)).awaitingKnowledgeApproval) break;
            await step(run, `workbench-provoking-device-${attempt}`, visible);
        }
        assert.equal((await bench(run)).awaitingKnowledgeApproval, true);
        const before = checkState(await state(run), 1, 2);
        const events = await log(run);
        const request = single(events, "REASONING_REQUEST_ENQUEUED");
        const approval = single(events, "KNOWLEDGE_APPROVAL_REQUESTED");
        assert.equal(request.simulationTime, 1);
        assert.equal(approval.simulationTime, 1);
        assert.ok(approval.payload.candidateId);
        assert.equal(events.find(row => row.sequence === request.payload.causeEventRef.sequence)
            .payload.version, 2);
        assert.deepEqual(byKind(events, "ACTION_ACCEPTED").map(row => row.payload.actionType), ["FAIL_A", "FAIL_B"]);
        assert.equal(before.entities.some(row => row.id === deviceId), false);
        if (visible) await version(2);
        return { before, request, approval, candidate: approval.payload.candidateId, events };
    }

    async function openCandidate(run, candidate, allowPost = true) {
        await clickButton("审查候选 " + candidate, "Review candidate " + candidate);
        await observeDom(OBJECT, NAME);
        const observed = await api(pathFor(run) + "/knowledge/candidates/" + candidate + "/preview");
        assert.equal(observed.inputVersion, 2);
        assert.equal(observed.batch.coverage.completeness, source.coverageAfterImport);
        assert.equal(observed.batch.entities[0].externalId, source.externalIdentity);
        if (allowPost) await eventually(() => page(`[...document.querySelectorAll('button')].some(button =>
            !button.disabled && ['批准导入','Approve import'].includes(button.textContent.trim()))`), "explicit enabled approval");
        return observed;
    }

    async function pickEntity(id, expected) {
        const picker = `${selectOption(id)}:not([aria-label])`;
        await eventually(() => page(`Boolean(${node(picker)})`), "the actual graph object picker");
        await select(picker, id);
        await observeDom(OBJECT, expected);
    }

    async function approve(run, atWait, visible = true) {
        const priorQueue = (await api(pathFor(run) + "/scheduling")).work;
        if (visible) {
            await openCandidate(run, atWait.candidate);
            await clickButton("批准导入", "Approve import");
            await version(3);
            await pickEntity(deviceId, NAME);
        } else {
            await api(pathFor(run) + "/knowledge/imports", { method: "POST", body: { candidateId: atWait.candidate } });
        }
        const after = checkState(await state(run), 1, 3);
        const events = await log(run);
        const imported = single(events, "WORLD_EXPANDED");
        const resolved = single(events, "KNOWLEDGE_APPROVAL_RESOLVED");
        assert.equal(resolved.payload.decision, "APPROVED");
        assert.equal(resolved.payload.candidateId, atWait.candidate);
        assert.equal(imported.simulationTime, 1);
        assert.equal(after.entities.find(row => row.id === deviceId).properties.status, "STANDBY");
        assert.equal(byKind(events, "ACTION_ACCEPTED").length, 2);
        assert.deepEqual((await api(pathFor(run) + "/scheduling")).work, priorQueue);
        const provenance = await api(pathFor(run) + `/knowledge/provenance?objectId=${deviceId}`);
        assert.ok(provenance.some(row => row.origin === "EXTERNAL" && row.sourceVersion === source.dataRevision));
        return { atWait, after, imported, resolved, provenance };
    }

    async function activate(run, visible = true) {
        await plans(run, "activation");
        await step(run, "workbench-activation", visible);
        if (visible) {
            await version(4);
            await pickEntity(deviceId, NAME);
        }
        const after = checkState(await state(run), 1, 4);
        const activation = byKind(await log(run), "ACTION_ACCEPTED")
            .filter(row => row.payload.actionType === "ACTIVATE_BACKUP_D");
        assert.equal(activation.length, 1);
        assert.equal(after.entities.find(row => row.id === deviceId).properties.status, "ACTIVE");
        return { after, activation: activation[0] };
    }

    async function evaluate(run, expected, visible = true) {
        await plans(run, "evaluation");
        for (let count = 0; count < 7; count++) {
            if ((await api(pathFor(run))).status === "COMPLETED") break;
            await step(run, `workbench-evaluation-${count}`, visible);
        }
        assert.equal((await api(pathFor(run))).status, "COMPLETED");
        const after = checkState(await state(run), 3, expected === "RUNNING" ? 6 : 4);
        assert.equal(after.entities.find(row => row.id === "C").properties.status, expected);
        const events = await log(run);
        const proof = single(events, "OBJECTIVE_COMPLETION_RECORDED");
        const cited = events.find(row => row.sequence === proof.payload.evidenceSequences[0]);
        assert.equal(cited.eventType, "GRAPH_QUERY_RESULT");
        assert.equal(cited.simulationTime, 3);
        assert.equal(cited.payload.result.entities[0].properties.status, expected);
        if (visible) {
            await version(after.version);
            await pickEntity("C", "流程 C");
        }
        return { after, proof, cited, events };
    }

    async function activeSetup() {
        return fixture("create", {});
    }

    async function inspection(run, setup, kind) {
        const atWait = await waiting(run);
        const preview = await openCandidate(run, atWait.candidate);
        assert.deepEqual(await state(run), atWait.before);
        if (kind === "constraint") {
            const response = await browserCall(pathFor(run) + "/actions", {
                body: fault(2, authority.unauthorizedControl), key: "denied-workbench-action", status: 200 });
            assert.equal(response.version, 2);
            const denied = byKind(await log(run), "ACTION_REJECTED");
            assert.equal(denied.at(-1).payload.commandId, "denied-workbench-action");
            assert.deepEqual(await state(run), atWait.before);
        }
        if (kind === "explicit") {
            const attemptedStep = await browserCall(pathFor(run) + "/step", { key: "workbench-awaiting-explicit-approval" });
            assert.deepEqual(attemptedStep, atWait.before);
            assert.equal((await bench(run)).awaitingKnowledgeApproval, true);
            assert.equal(byKind(await log(run), "WORLD_EXPANDED").length, 0);
            await observeDom(OBJECT, NAME);
        }
        if (kind === "request") {
            await selectEvent(atWait.request.sequence);
            await observeDom(WORKFLOW, "request-backup");
            await version(2);
            const tasks = await api(pathFor(run) + "/tasks");
            assert.ok(tasks.some(task => task.agentId === authority.taskMaster));
            assert.equal(JSON.stringify(tasks).includes('"reasoningContent"'), false);
            return { atWait, preview, tasks };
        }
        return { atWait, preview };
    }

    async function decisions(run, setup, kind) {
        if (kind === "stale") await start(run, true);
        const stale = kind === "stale" ? await browserCall(pathFor(run) + "/knowledge/query", { body: backupQuery() }) : null;
        if (stale) assert.equal(stale.inputVersion, 1);
        const atWait = await waiting(run, kind === "stale" ? "stream" : true, stale);
        if (kind === "reject" || kind === "expire" || kind === "stale") {
            await openCandidate(run, atWait.candidate);
            if (kind === "reject") {
                await clickButton("拒绝候选", "Reject candidate");
                await eventually(async () => byKind(await log(run), "KNOWLEDGE_APPROVAL_RESOLVED").length === 1,
                    "the real rejection decision");
            } else {
                const candidate = stale?.id ?? atWait.candidate;
                if (kind === "expire") await fixture("expire", { run, candidate });
                await browserCall(pathFor(run) + "/knowledge/imports", { body: { candidateId: candidate }, status: 409 });
                if (kind === "expire") {
                    await plans(run, "resolve");
                    await step(run, "resolve-expired-workbench-approval", true);
                }
            }
            assert.deepEqual(await state(run), atWait.before);
            const resolved = byKind(await log(run), "KNOWLEDGE_APPROVAL_RESOLVED");
            if (kind !== "stale") assert.equal(resolved[0]?.payload.decision, kind === "reject" ? "REJECTED" : "EXPIRED");
            assert.equal(byKind(await log(run), "WORLD_EXPANDED").length, 0);
            return { atWait, stale, resolved };
        }
        const approved = await approve(run, atWait);
        if (kind === "duplicate") {
            const first = await browserCall(pathFor(run) + "/knowledge/imports", { body: { candidateId: atWait.candidate } });
            const second = await browserCall(pathFor(run) + "/knowledge/imports", { body: { candidateId: atWait.candidate } });
            assert.deepEqual(first, second);
            assert.equal(byKind(await log(run), "WORLD_EXPANDED").length, 1);
            assert.deepEqual(await state(run), approved.after);
            approved.repeatedReceipt = second;
        }
        return approved;
    }

    async function positive(run, setup, milestone) {
        const before = await waiting(run);
        const approved = await approve(run, before);
        if (milestone === "approved") return approved;
        const activated = await activate(run);
        if (milestone === "activated") return { approved, activated };
        const final = await evaluate(run, "RUNNING");
        return { approved, activated, final };
    }

    async function simulatedSource(run, setup) {
        const active = await positive(run, setup, "activated");
        const path = pathFor(run) + "/knowledge";
        const before = await api(`${path}/provenance?objectId=${deviceId}`);
        assert.ok(before.some(entry => entry.origin === "SIMULATED" && entry.fields.includes("properties.status")));
        assert.ok(before.some(entry => entry.origin === "EXTERNAL" && entry.sourceVersion === source.dataRevision));
        const requery = await browserCall(path + "/query", { body: backupQuery() });
        const repeated = await browserCall(path + "/imports", { body: { candidateId: requery.id } });
        assert.equal(repeated.changed, false);
        assert.ok(repeated.conflicts.includes(deviceId));
        assert.deepEqual(await state(run), active.activated.after);
        assert.deepEqual(await api(`${path}/provenance?objectId=${deviceId}`), before);
        await pickEntity(deviceId, NAME);
        return { ...active, before, repeated };
    }

    async function timeouts(run) {
        const before = await waiting(run);
        const fields = await api(pathFor(run) + "/knowledge/settings");
        assert.deepEqual(fields.sources, [source.providerId]);
        await fixture("timeout", { run });
        const operation = selectOption("GET_ENTITY");
        await eventually(() => page(`Boolean(${node(operation)})`), "the authorized external query form");
        await select(operation, "GET_ENTITY");
        await page(`(() => {const input = document.querySelector('[maxlength="300"]');
            input.value = ${JSON.stringify(source.externalIdentity)}; input.dispatchEvent(new Event('input', { bubbles: true })); })()`);
        const cursor = requestCount();
        await clickButton("查询候选", "Query candidates");
        await eventually(() => snapshots(cursor).some(entry => entry.method === "POST" && entry.status >= 400
            && new URL(entry.address).pathname === `/api${pathFor(run)}/knowledge/query`), "the actual local MCP timeout response");
        await eventually(() => page(`Boolean([...document.querySelectorAll('[role="alert"]')]
           .find(node => /failed|timeout|unavailable|失败|超时/i.test(node.textContent)))`), "the operator-facing timeout response");
        assert.deepEqual(await state(run), before.before);
        const events = await log(run);
        assert.equal(byKind(events, "WORLD_EXPANDED").length, 0);
        return { before, events, serviceStatus: await fixture("status", { run }) };
    }

    async function outside(run, setup, approved = false) {
        const atWait = await waiting(run);
        if (approved) await approve(run, atWait);
        const before = await state(run);
        const actions = approved ? ["inspect", "import", "revoke"] : ["query", "inspect"];
        const denied = await Promise.all(actions.map(action => fixture("denied", { run, candidate: atWait.candidate, action })));
        for (const result of denied) {
            assert.equal(result.actor, authority.unauthorizedControl);
            assert.equal(result.status, 400);
            assert.match(result.reply.message, /outside this operator/);
            assert.equal(JSON.stringify(result.reply).includes(source.externalIdentity), false);
            assert.equal(result.before, result.after);
        }
        assert.deepEqual(await state(run), before);
        return { atWait, before, denied };
    }

    async function checkedGrant(run, setup, revoke = false) {
        const atWait = await waiting(run);
        const approved = await approve(run, atWait);
        const role = authority.externalQueryWorker;
        const receipt = await api(pathFor(run) + "/knowledge/imports", { method: "POST", body: { candidateId: atWait.candidate } });
        assert.ok(receipt.readers?.[role]?.includes(deviceId), "The persisted import must grant the approved read role");
        const granted = await api(pathFor(run) + "/knowledge/provenance?objectId=" + deviceId);
        assert.ok(granted.some(entry => entry.origin === "EXTERNAL"));
        const attempt = { agentId: role, expectedVersion: 3, decision: { actionType: "ACTIVATE_BACKUP_D",
            targetKind: "ENTITY", targetId: deviceId, parameters: {}, reason: "Read authority is insufficient for a mutation" } };
        const tombstone = revoke ? await browserCall(pathFor(run) + "/knowledge/grants/revoke", {
            body: { roleId: role, objectId: deviceId } }) : null;
        const action = await browserCall(pathFor(run) + "/actions", { body: attempt, key: "device-read-role-denied-action" });
        assert.equal(action.version, 3);
        const events = await log(run);
        assert.equal(single(events, "ACTION_REJECTED").payload.commandId, "device-read-role-denied-action");
        if (revoke) {
            const revoked = single(events, "EXTERNAL_GRANT_REVOKED");
            assert.equal(revoked.sequence, tombstone.eventSequence);
            assert.equal((await bench(run)).coverage.revision, revoked.sequence);
        }
        assert.deepEqual(await state(run), approved.after);
        await pickEntity(deviceId, NAME);
        return { approved, receipt, granted, tombstone, events };
    }

    async function forkOf(run, sequence, label) {
        return (await fixture("fork", { run, sequence, label })).run;
    }

    async function branchSetup(kind) {
        const base = await fixture("prepare", { phase: "approved" });
        const [expanded] = byKind(await log(base.run), "WORLD_EXPANDED");
        assert.ok(expanded && expanded.payload.version === 3);
        const parent = checkState(await state(base.run), 1, 3);
        const run = await forkOf(base.run, expanded.sequence, "workbench-observed-" + kind);
        const setup = { run, parent, parentRun: base.run, forkSequence: expanded.sequence };
        if (kind === "same") {
            setup.compareTo = await forkOf(base.run, expanded.sequence, "independent-no-intervention");
            await plans(setup.compareTo, "skip");
            await stepDirect(setup.compareTo, "skip-device-intervention");
            setup.control = await evaluate(setup.compareTo, "STOPPED", false);
        }
        if (kind === "coverage") {
            setup.compareTo = await forkOf(base.run, expanded.sequence - 1, "independent-before-import");
            checkState(await state(setup.compareTo), 1, 2);
        }
        return setup;
    }

    async function compare(run, to, comparable) {
        const picker = 'select:is([aria-label="对比运行"], [aria-label="Compare run"])';
        await eventually(() => page(`Boolean(${node(picker)})`), "the workbench comparison selector");
        await select(picker, to);
        await clickButton("比较结果", "Compare results");
        const result = await api(`/runs/compare?left=${run}&right=${to}`);
        assert.equal(result.comparableDataBaseline, comparable);
        if (comparable) {
            assert.deepEqual(new Set(result.entityDifferences.map(row => row.id)), new Set(["C", deviceId]));
        } else {
            await eventually(() => page("/cannot establish the effect of an intervention|外部数据基线不同/.test(document.body.innerText)"),
                "the visible knowledge-baseline comparison warning");
        }
        return result;
    }

    async function branch(run, setup, kind) {
        const initial = checkState(await state(run), 1, 3);
        for (const field of ["entities", "relations"]) assert.deepEqual(initial[field], setup.parent[field]);
        const sources = await api(pathFor(run) + `/knowledge/provenance?objectId=${deviceId}`);
        assert.ok(sources.some(row => row.origin === "EXTERNAL"));
        if (kind === "same") {
            const activated = await activate(run);
            const final = await evaluate(run, "RUNNING");
            const comparison = await compare(run, setup.compareTo, true);
            assert.deepEqual(await state(setup.parentRun), setup.parent);
            return { initial, activated, final, comparison, control: setup.control, sources };
        }
        // Reapplying the already-completed A transition on this branch is a genuine rejected Action.
        const denied = await browserCall(pathFor(run) + "/actions", { body: fault(3), key: "review-branch-already-failed-a" });
        assert.equal(denied.version, 3);
        assert.equal(single(await log(run), "ACTION_REJECTED").payload.commandId, "review-branch-already-failed-a");
        assert.deepEqual(await state(run), initial);
        assert.deepEqual(await state(setup.parentRun), setup.parent);
        if (kind !== "coverage") return { initial, sources, parent: setup.parent, forkSequence: setup.forkSequence };
        const comparison = await compare(run, setup.compareTo, false);
        await pickEntity(deviceId, NAME);
        return { initial, sources, comparison };
    }

    async function switchSetup() {
        const separate = await fixture("prepare", { phase: "approved" });
        const revocation = await api(pathFor(separate.run) + "/knowledge/grants/revoke", { method: "POST",
            body: { roleId: authority.externalQueryWorker, objectId: deviceId } });
        assert.equal((await bench(separate.run)).coverage.revision, revocation.eventSequence);
        return { ...await activeSetup(), previous: separate.run, revocation };
    }

    async function switchPermission(run, setup) {
        const before = await waiting(run);
        const held = await holdResponse(pathFor(setup.previous) + "/workbench");
        await chooseRun(setup.previous);
        await held.captured();
        await chooseRun(run);
        await held.release();
        await version(2);
        await eventually(() => page(`!${node('select:has(option[value=' + JSON.stringify(deviceId) + '])')}
                && !document.body.innerText.includes(${JSON.stringify(NAME)})`), "the previous run's D remains absent");
        assert.deepEqual(await state(run), before.before);
        assert.equal(byKind(await log(run), "WORLD_EXPANDED").length, 0);
        return { current: before, previous: setup.previous, revocation: setup.revocation,
            previousResponseDeliveredAfterSseRunSwitch: true };
    }

    async function recoverBrowser(run, injectedDelivery) {
        const stepMode = injectedDelivery ? "stream" : true;
        const atWait = await waiting(run, stepMode);
        const approved = await approve(run, atWait);
        await fixture("pause-activation", { run });
        const resumed = await browserCall(pathFor(run) + "/resume");
        assert.equal(resumed.status, "RUNNING");
        await eventually(async () => (await fixture("held", { run })).held,
            "the actual eligible Action waiting in the loopback model");
        const paused = await browserCall(pathFor(run) + "/pause");
        assert.equal(paused.status, "PAUSED");
        await fixture("release", { run });
        assert.deepEqual(await state(run), approved.after);
        const pausedEvents = await log(run);
        assert.equal(byKind(pausedEvents, "ACTION_ACCEPTED").length, 2);
        assert.ok(byKind(pausedEvents, "RUN_PAUSED").length);
        const activated = await activate(run, stepMode);
        const relaunch = requestCount();
        const advance = async () => {
            await stepDirect(run, "workbench-offline-propagation");
            checkState(await state(run), 2, 6);
        };
        let streamError;
        if (injectedDelivery) await advance();
        else {
            streamError = await disconnectStream(run, advance);
            await eventually(() => snapshots(relaunch).some(row => row.status === 200
                && new URL(row.address).pathname === `/api${pathFor(run)}/stream`), "the browser reconnecting to the same run");
        }
        await version(6);
        const final = await evaluate(run, "RUNNING", stepMode);
        assert.equal(byKind(final.events, "ACTION_ACCEPTED")
            .filter(row => row.payload.actionType === "ACTIVATE_BACKUP_D").length, 1);
        return { approved, paused, pausedEvents, activated, final, streamError,
            openStreamsAfterDisconnect: snapshots(relaunch).filter(row => new URL(row.address).pathname.endsWith("/stream")) };
    }

    return {
        "e2e-o-observed": { setup: activeSetup, exercise: run => recoverBrowser(run, true) },
        "s6-06-observed": { setup: activeSetup, exercise: simulatedSource },
        "s6-07-observed": { setup: activeSetup, exercise: (run, args) => inspection(run, args, "constraint") },
        "s6-09-observed": { setup: () => branchSetup("history"), exercise: (run, args) => branch(run, args, "history") },
        "s6-10-observed": { setup: activeSetup, exercise: (run, args) => positive(run, args, "evaluated") },
        "s6-27-observed": { setup: activeSetup, exercise: inspection },
        "s6-28-observed": { setup: activeSetup, exercise: decisions },
        "s6-29-observed": { setup: activeSetup, exercise: checkedGrant },
        "s6-30-observed": { setup: activeSetup, exercise: (run, args) => positive(run, args, "activated") },
        "s6-32-observed": { setup: activeSetup, exercise: (run, args) => inspection(run, args, "request") },
        "s6-33-observed": { setup: activeSetup, exercise: (run, args) => positive(run, args, "evaluated") },
        "s6-34-run-switch-and-permission-change": { setup: switchSetup, exercise: switchPermission },
        "s6-36-same-baseline-fork": { setup: () => branchSetup("same"), exercise: (run, args) => branch(run, args, "same") },
        "s6-36-different-coverage-fork": { setup: () => branchSetup("coverage"), exercise: (run, args) => branch(run, args, "coverage") },
        "s6-38-observed": { setup: activeSetup, exercise: run => recoverBrowser(run, false) },
        "s6-27-preview-and-explicit-approval": { setup: activeSetup, exercise: (run, args) => inspection(run, args, "explicit") },
        "s6-27-unauthorized": { setup: activeSetup, exercise: (run, args) => outside(run, args) },
        "s6-27-provider-timeout": { setup: activeSetup, exercise: timeouts },
        "s6-28-approve": { setup: activeSetup, exercise: decisions },
        "s6-28-reject": { setup: activeSetup, exercise: (run, args) => decisions(run, args, "reject") },
        "s6-28-expire": { setup: activeSetup, exercise: (run, args) => decisions(run, args, "expire") },
        "s6-28-duplicate": { setup: activeSetup, exercise: (run, args) => decisions(run, args, "duplicate") },
        "s6-28-version-conflict": { setup: activeSetup, exercise: (run, args) => decisions(run, args, "stale") },
        "s6-29-grant": { setup: activeSetup, exercise: checkedGrant },
        "s6-29-revoke": { setup: activeSetup, exercise: (run, args) => checkedGrant(run, args, true) },
        "s6-29-unauthorized-identity": { setup: activeSetup, exercise: (run, args) => outside(run, args, true) },
    };
}
