import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";

const env = process.env;
const info = await (await fetch(env.FIXTURE_BROWSER + "/json/version")).json();
const [target] = (await (await fetch(env.FIXTURE_BROWSER + "/json/list")).json()).filter(row => row.type === "page");
const socket = new WebSocket(target.webSocketDebuggerUrl);
const pending = new Map();
const responses = [];
const streams = [];
const requests = [];
const streamCursors = new Map();
let count = 0;

await new Promise((resolve, reject) => {
  socket.addEventListener("open", resolve, { once: true });
  socket.addEventListener("error", reject, { once: true });
});
socket.addEventListener("message", ({ data }) => {
  const incoming = JSON.parse(data);
  if (incoming.method === "Network.requestWillBeSent") {
    const { url, method, headers } = incoming.params.request;
    const parsed = new URL(url);
    const path = parsed.pathname;
    if (path.startsWith("/api/")) requests.push({ path, method });
    if (path.endsWith("/stream")) {
      const entry = streamCursors.get(incoming.params.requestId) ?? {};
      Object.assign(entry, { path, after: parsed.searchParams.get("after"), eventCount: streams.length });
      for (const [key, value] of Object.entries(headers)) {
        if (key.toLowerCase() === "last-event-id") entry.lastEventId = value;
      }
      streamCursors.set(incoming.params.requestId, entry);
    }
  }
  if (incoming.method === "Network.requestWillBeSentExtraInfo") {
    const header = Object.entries(incoming.params.headers).find(([key]) => key.toLowerCase() === "last-event-id");
    if (header) {
      const entry = streamCursors.get(incoming.params.requestId) ?? {};
      entry.lastEventId = header[1];
      streamCursors.set(incoming.params.requestId, entry);
    }
  }
  if (incoming.method === "Network.responseReceived") {
    const response = incoming.params.response;
    const path = new URL(response.url).pathname;
    if (path.startsWith("/api/")) responses.push({ path, status: response.status });
  }
  if (incoming.method === "Network.eventSourceMessageReceived" && incoming.params.eventName === "simulation") {
    const event = JSON.parse(incoming.params.data);
    streams.push({ runId: event.runId, sequence: event.sequence, eventType: event.eventType,
      ...(env.FIXTURE_DEVICE ? { eventId: incoming.params.eventId, data: incoming.params.data } : {}) });
  }
  const call = pending.get(incoming.id);
  if (call) {
    pending.delete(incoming.id);
    if (incoming.error) call.reject(new Error(incoming.error.message));
    else call.resolve(incoming.result);
  }
});
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++count;
    pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
}
async function page(expression) {
  const value = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (value.exceptionDetails) throw new Error(value.result.description ?? "Page evaluation failed");
  return value.result.value;
}
async function until(expression, label) {
  for (let i = 0; i < 200; i++) {
    if (await page(expression)) return;
    await delay(100);
  }
  throw new Error("Timed out waiting for " + label);
}
function button(text, mode = "exact") {
  const matching = mode === "prefix" ? "startsWith" : mode === "contains" ? "includes" : null;
  return "[...document.querySelectorAll('button')].find(b => !b.disabled && b.textContent.trim()"
    + (matching ? "." + matching + "(" + JSON.stringify(text) + ")" : " === " + JSON.stringify(text)) + ")";
}
async function click(text, mode) {
  const query = button(text, mode);
  await until("Boolean(" + query + ")", "button " + text);
  await page(query + ".click()");
}
async function select(query, value) {
  await until("Boolean(document.querySelector(" + JSON.stringify(query) + "))", query);
  await page("((element, value) => { element.value=value; element.dispatchEvent(new Event('change',{bubbles:true})); })"
    + "(document.querySelector(" + JSON.stringify(query) + ")," + JSON.stringify(value) + ")");
}
function apiExpression(path) {
  return "fetch(" + JSON.stringify("/api" + path) + ").then(x => x.ok ? x.json() : Promise.reject(new Error('HTTP '+x.status)))";
}
function dom(selector) {
  return "document.querySelector(" + JSON.stringify(selector) + ")";
}
async function deviceBrowser(path) {
  const timeline = dom('[aria-label="Event list"]');
  const readState = () => page(apiExpression(path + "/state"));
  const readEvents = () => page(apiExpression(path + "/events"));
  const verify = (state, time, version) => {
    assert.equal(state.simulationTime, time);
    assert.equal(state.version, version);
    assert.equal(state.entities.find(item => item.id === "E").properties.status, "UP");
  };
  const awaiting = await readState();
  verify(awaiting, 1, 2);
  await until("document.body.innerText.includes('Waiting for knowledge import approval.')", "device approval wait");
  await click("Review candidate " + env.FIXTURE_CANDIDATE);
  await until("document.body.innerText.includes('Candidate and mapping preview')", "device mapping");
  await click("Approve import");
  await until("document.body.innerText.includes('Import receipt')", "device approval result");
  const imported = await readState();
  verify(imported, 1, 3);
  assert.equal(imported.entities.find(item => item.id === env.FIXTURE_DEVICE).properties.status, "STANDBY");
  await click("Compute one step");
  await until("document.querySelector('[data-testid=world-version]')?.innerText.endsWith('4')", "activation shown");
  verify(await readState(), 1, 4);
  const sendOffline = (offline) => send("Network.emulateNetworkConditions", {
    offline, latency: 0, downloadThroughput: offline ? 0 : -1, uploadThroughput: offline ? 0 : -1,
  });
  await sendOffline(true);
  const step = await fetch(env.FIXTURE_BACKEND + "/api" + path + "/step", {
    method: "POST", headers: { Cookie: "JSESSIONID=" + env.FIXTURE_SESSION, "Idempotency-Key": "device-browser-offline-t2" },
  });
  assert.equal(step.status, 200);
  verify(await step.json(), 2, 6);
  await sendOffline(false);
  await until("document.querySelector('[data-testid=world-version]')?.innerText.endsWith('6')", "SSE recovery through restoration");
  assert.ok(await page(timeline + "?.innerText.includes('Graph state updated')"));
  await click("Compute one step");
  await until("document.body.innerText.includes('Text objective status') && document.body.innerText.includes('ANSWERED')",
    "the engine's proven T3 verdict");
  const finalState = await readState();
  verify(finalState, 3, 6);
  assert.equal(finalState.entities.find(item => item.id === "C").properties.status, "RUNNING");
  const logged = await readEvents();
  const proof = logged.find(event => event.eventType === "OBJECTIVE_COMPLETION_RECORDED");
  const cited = logged.find(event => event.sequence === proof.payload.evidenceSequences[0]);
  assert.equal(cited.payload.result.entities[0].id, "C");
  assert.equal(cited.payload.result.entities[0].properties.status, "RUNNING");
  const shots = await send("Page.captureScreenshot", { format: "png", fromSurface: true });
  writeFileSync(env.FIXTURE_SCREENSHOT, Buffer.from(shots.data, "base64"));
  const afterVerdict = (await readEvents()).map(event => event.sequence);
  const captureFrom = requests.length;
  await click("#1 ", "prefix");
  await until("document.body.innerText.includes('Viewing recorded historical state.')", "device history T0");
  verify(await page(apiExpression(path + "/replay?sequence=1")), 0, 0);
  assert.deepEqual((await readEvents()).map(event => event.sequence), afterVerdict);
  assert.ok(requests.slice(captureFrom).every(row => row.method === "GET"));
  await click("Show live state");
  await select('[aria-label="Compare run"]', env.FIXTURE_CONTROL);
  await click("Compare results");
  await until("document.body.innerText.includes('Branch comparison (simulated)')", "rendered branch comparison");
  if (env.FIXTURE_OTHER_KNOWLEDGE) {
    await select('[aria-label="Compare run"]', env.FIXTURE_OTHER_KNOWLEDGE);
    await click("Compare results");
    await until("document.body.innerText.includes('cannot establish the effect of an intervention')", "different knowledge basis warning");
  }
  assert.ok(streams.length > 0 && streams.every((row, index) => row.runId === env.FIXTURE_RUN
    && (index === 0 || streams[index - 1].sequence < row.sequence)), "SSE events must stay ordered and within the active run");
  return { browserVersion: info.Browser, run: env.FIXTURE_RUN, approved: imported,
    finalState, proof, cited, offlineStepStatus: step.status, historical: { sequence: 1, simulationTime: 0, version: 0 },
    comparisonRun: env.FIXTURE_CONTROL, differentKnowledgeWarning: Boolean(env.FIXTURE_OTHER_KNOWLEDGE),
    requests, responses, streams };
}
const path = "/runs/" + env.FIXTURE_RUN;
const deferred = JSON.parse(env.FIXTURE_CLOSEOUT_PROOF ?? "null");
const timer = setTimeout(() => process.exit(2), 90000);
try {
  await send("Network.enable");
  await send("Page.enable");
  await send("Network.setCookie", {
    url: env.FIXTURE_FRONTEND + "/", name: "JSESSIONID", value: env.FIXTURE_SESSION, httpOnly: true,
  });
  await send("Page.navigate", { url: env.FIXTURE_FRONTEND + "/#/studio" });
  await click("English");
  const runSelect = '[aria-label="Run / branch"]';
  await select(runSelect, env.FIXTURE_RUN);
  if (env.FIXTURE_DEVICE) {
    console.log(JSON.stringify(await deviceBrowser(path)));
  } else {
  await until("Boolean(" + button("Review candidate " + env.FIXTURE_CANDIDATE) + ")", "pending external candidate");
  const pendingRun = await page(apiExpression(path + "/workbench"));
  assert.equal(pendingRun.awaitingKnowledgeApproval, true);
  let historical;
  if (deferred) {
    const incoming = "[aria-label=\"Completion verification\"]";
    await click("#" + deferred.sequence + " ", "prefix");
    await until(dom(incoming) + "?.innerText.includes(" + JSON.stringify(deferred.payload.reasonCode) + ")", "actual deferred proof reason");
    const proofText = await page(dom(incoming) + ".innerText");
    assert.match(proofText, /EXTERNAL_GRAPH/);
    if (deferred.payload.remediation) assert.ok(proofText.includes(deferred.payload.remediation));
    const before = await page("Promise.all([" + ["/state", "/events", "/tasks", "/usage", "/workbench"]
      .map(endpoint => apiExpression(path + endpoint)).join(",") + "])");
    const start = requests.length;
    await click("#1 ", "prefix");
    await until("document.body.innerText.includes('Viewing recorded historical state.')", "explicit historical mode");
    const frame = await page(apiExpression(path + "/replay?sequence=1"));
    assert.equal(frame.version, 0);
    assert.equal(frame.simulationTime, 0);
    const after = await page("Promise.all([" + ["/state", "/events", "/tasks", "/usage", "/workbench"]
      .map(endpoint => apiExpression(path + endpoint)).join(",") + "])");
    assert.deepEqual(after, before);
    const observedRequests = requests.slice(start);
    assert.ok(observedRequests.some(row => row.path.endsWith("/replay")));
    assert.ok(observedRequests.every(row => row.method === "GET"), observedRequests);
    historical = { sequence: 1, eventCount: after[1].length, stateVersion: frame.version,
      simulationTime: frame.simulationTime, observedRequests, unchanged: true, proofText };
    await click("Show live state");
  }
  await click("Review candidate " + env.FIXTURE_CANDIDATE);
  await until("document.body.innerText.includes('Candidate and mapping preview')", "mapped candidate");
  const preview = await page(dom('[aria-label="External knowledge"] article') + ".innerText");
  assert.match(preview, /Mapping revision 1/);
  await click("Approve import");
  await until("document.body.innerText.includes('Import receipt')", "import receipt");
  const liveState = await page(apiExpression(path + "/state"));
  const added = liveState.entities.find(entity => entity.id !== "A");
  assert.ok(added);
  await select('label select:has(option[value=' + JSON.stringify(added.id) + '])', added.id);
  const provenanceQuery = dom('[aria-label="Field provenance"]');
  await until(provenanceQuery + "?.innerText.includes('EXTERNAL')", "external field provenance");
  const provenance = await page(provenanceQuery + ".innerText");
  if (historical) {
    const events = await page(apiExpression(path + "/events"));
    const [imported] = events.filter(row => row.eventType === "WORLD_EXPANDED");
    const byObject = path + "/knowledge/provenance?objectId=" + encodeURIComponent(added.id);
    const old = await page(apiExpression(byObject + "&sequence=" + (imported.sequence - 1)));
    const now = await page(apiExpression(byObject + "&sequence=" + imported.sequence));
    assert.deepEqual(old, []);
    assert.ok(now.some(row => row.origin === "EXTERNAL" && row.eventSequence === imported.sequence
      && row.fields.includes("status")));
    assert.deepEqual(await page(apiExpression(path + "/events")), events);
    historical.importProvenance = { before: old, atImport: now };
  }
  await click("#" + env.FIXTURE_APPROVAL_SEQUENCE + " ", "prefix");
  await click("Trace causes and effects");
  await until("Boolean(" + button("Effect #", "prefix") + ")", "persisted approval resolution link");
  const causal = await page("[...document.querySelectorAll('button')].filter(x=>/^Selected event|^Effect #|^Cause #/.test(x.innerText)).map(x=>x.innerText.trim())");
  await click("Show live state");
  await until("Boolean(" + dom('[aria-label="External knowledge"]') + ")", "live workbench");
  const sequences = "[...document.querySelectorAll('[aria-label=\"Event list\"] > button')].map(el=>Number(el.innerText.trim().match(/^#([0-9]+)/)[1]))";
  const selectAll = await page("[...document.querySelectorAll('label select')].some(el=>[...el.options].some(o=>o.value==='all'))");
  assert.ok(selectAll, "all-event timeline scope is absent");
  await select('label select:has(option[value="all"])', "all");
  const beforeOffline = await page(apiExpression(path + "/workbench"));
  await until(sequences + ".at(-1)===" + beforeOffline.eventSequence, "timeline checkpoint before disconnect");
  const timelineBeforeOffline = await page(sequences);
  const streamCountBeforeOffline = streams.length;
  await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
  const revoke = await fetch(env.FIXTURE_BACKEND + "/api" + path + "/knowledge/grants/revoke", {
    method: "POST", headers: { Cookie: "JSESSIONID=" + env.FIXTURE_SESSION, "Content-Type": "application/json" },
    body: JSON.stringify({ roleId: "reader", objectId: added.id }),
  });
  assert.equal(revoke.status, 200);
  const revokeBody = await revoke.json();
  await send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await until("Boolean(" + button("#" + revokeBody.eventSequence + " ", "prefix") + ")", "replayed persisted revocation");
  const recovered = await page(apiExpression(path + "/workbench"));
  assert.equal(recovered.coverage.revision, revokeBody.eventSequence);
  assert.equal(recovered.stateVersion, beforeOffline.stateVersion);
  const recoveredTimeline = await page(sequences);
  const persistedAfterReconnect = await page(apiExpression(path + "/events"));
  assert.deepEqual(recoveredTimeline, persistedAfterReconnect.map(event => event.sequence));
  const relevantCursors = [...streamCursors.values()].filter(entry => entry.path === "/api" + path + "/stream");
  const capture = { timelineBeforeOffline, recoveredTimeline, streamCountBeforeOffline,
    streamCursors: relevantCursors, revoked: revokeBody.eventSequence, recovered: recovered.eventSequence,
    observedCheckpoint: beforeOffline.eventSequence, persistedAfterReconnect,
    approvalRequest: Number(env.FIXTURE_APPROVAL_SEQUENCE), approvalCandidate: env.FIXTURE_CANDIDATE,
    approvalRequests: requests.filter(row => row.path === "/api" + path + "/knowledge/imports") };
  await select(runSelect, env.FIXTURE_CONTROL);
  await until(dom(runSelect) + "?.value === "
    + JSON.stringify(env.FIXTURE_CONTROL) + " && document.body.innerText.includes('No reasoning requests.')", "isolated run");
  const control = await page(apiExpression("/runs/" + env.FIXTURE_CONTROL + "/workbench"));
  assert.equal(control.pendingReasoning, 0);
  assert.equal(await page("Boolean(" + button("#" + revokeBody.eventSequence + " ", "prefix") + ")"), false);
  await page("location.hash='#/scenarios'");
  await select('label select:has(option[value=' + JSON.stringify(env.FIXTURE_WORLD) + '])', env.FIXTURE_WORLD);
  const objective = "At tick 0, rank paths within the current authorized run graph.";
  await page("((el, val) => {el.value=val;el.dispatchEvent(new Event('input',{bubbles:true}))})"
    + "(" + dom('textarea[maxlength="2000"]') + "," + JSON.stringify(objective) + ")");
  await select('label select:has(option[value="EXTERNAL_GRAPH"])', "EXTERNAL_GRAPH");
  await click("Preview objective contract");
  const resolution = dom('[data-testid="proof-resolution"]');
  await until(resolution + "?.innerText.includes('CONFLICT')", "conflicting objective scopes");
  const conflict = await page(resolution + ".innerText");
  console.log(JSON.stringify({ browserVersion: info.Browser, primaryRun: env.FIXTURE_RUN, controlRun: env.FIXTURE_CONTROL,
    preview, provenance, causal, conflict, approvedAtVersion: liveState.version,
    initialPending: pendingRun.pendingReasoning, resumedCoverageRevision: recovered.coverage.revision,
    reboundControlVersion: control.stateVersion, responses, streams, historical, capture }));
  }
} finally {
  clearTimeout(timer);
  socket.close();
}
