"""Run the isolated Stage 6 infrastructure sample with real Chromium and SQLite/JVM."""

import argparse
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import secrets
import subprocess
import sys

import capture_stage6 as capture
import stage_gate as gate
import stage6_binding as binding
import stage6_product as product
import stage6_gate as stage6


JAVA = r'''
import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.*;
import java.util.ArrayList;
import java.util.Properties;
import java.util.concurrent.atomic.AtomicBoolean;

class Sample {
    static void send(com.sun.net.httpserver.HttpExchange exchange, int status, String contentType, String payload) throws java.io.IOException {
        byte[] body = payload.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", contentType);
        exchange.getResponseHeaders().add("Access-Control-Allow-Origin", "*");
        exchange.sendResponseHeaders(status, body.length);
        try (var stream = exchange.getResponseBody()) { stream.write(body); }
    }
    public static void main(String[] args) throws Exception {
        var loader = new URLClassLoader(new URL[]{Path.of(System.getenv("SAMPLE_SQLITE_JAR")).toUri().toURL()});
        var driver = (Driver) loader.loadClass("org.sqlite.JDBC").getConstructor().newInstance();
        var receipts = new ArrayList<String>();
        try (var db = driver.connect("jdbc:sqlite:" + args[1], new Properties());
             var sql = db.createStatement()) {
            sql.execute("CREATE TABLE IF NOT EXISTS proof (id INTEGER PRIMARY KEY)");
            sql.execute("INSERT INTO proof DEFAULT VALUES");
            try (var rows = sql.executeQuery("SELECT id FROM proof ORDER BY id")) {
                while (rows.next()) receipts.add("\"receipt-" + rows.getInt(1) + "\"");
            }
        }
        String state = "{\"rows\":" + receipts.size() + ",\"pid\":" + ProcessHandle.current().pid()
                       + ",\"receipts\":[" + String.join(",", receipts) + "]}";
        String fault = "{\"faultPoint\":\"after-insert-before-commit\",\"rolledBack\":true}";
        var injected = new AtomicBoolean();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", Integer.parseInt(args[0])), 0);
        server.createContext("/state", exchange -> send(exchange, 200, "application/json", state));
        server.createContext("/events", exchange ->
            send(exchange, 200, "text/event-stream", "id: 1\nevent: proof\ndata: " + state + "\n\n"));
        server.createContext("/fault-result", exchange ->
            send(exchange, 200, "application/json", injected.get() ? fault : "{}"));
        server.createContext("/fault", exchange -> {
            if (!exchange.getRequestMethod().equals("POST")) {
                send(exchange, 405, "application/json", "{}");
                return;
            }
            try (var db = driver.connect("jdbc:sqlite:" + args[1], new Properties());
                 var sql = db.createStatement()) {
                db.setAutoCommit(false);
                sql.execute("INSERT INTO proof DEFAULT VALUES");
                db.rollback();
                injected.set(true);
            } catch (SQLException error) {
                send(exchange, 500, "application/json", "{}");
                return;
            }
            send(exchange, 503, "application/json", fault);
        });
        server.start();
    }
}
'''

HTML = r'''<!doctype html><title>Stage Gate infrastructure sample</title>
<main id="proof">Waiting for the isolated backend</main>
<script>
const endpoint = new URL(location.href).searchParams.get("backend")
const source = new EventSource(endpoint + "/events")
const live = new Promise(resolve => source.addEventListener("proof", event => {
  resolve(JSON.parse(event.data))
  source.close()
}))
Promise.all([fetch(endpoint + "/state").then(response => response.json()), live]).then(([http, event]) => {
  if (http.pid !== event.pid || http.rows !== event.rows) return
  document.querySelector("#proof").textContent = "Persisted rows: " + event.rows
  document.querySelector("#proof").dataset.state = JSON.stringify(event)
})
</script>
'''

BROWSER = r'''
import { createHash } from "node:crypto"
import { access, writeFile } from "node:fs/promises"
import { join } from "node:path"

const env = process.env
const browser = env.STAGE6_BROWSER_URL
const version = await (await fetch(browser + "/json/version")).json()
const targets = await (await fetch(browser + "/json/list")).json()
const tab = targets.find(target => target.id === env.STAGE6_BROWSER_TARGET)
if (!tab) throw Error("independent DevTools target not available")
const socket = new WebSocket(tab.webSocketDebuggerUrl)
const pending = new Map()
const responses = new Map()
const messages = []
let id = 0
socket.addEventListener("message", ({data}) => {
  const event = JSON.parse(data)
  if (event.method === "Network.responseReceived") {
    responses.set(event.params.requestId, event.params.response)
  }
  if (event.method === "Network.eventSourceMessageReceived") {
    messages.push(event.params)
  }
  if (pending.has(event.id)) {
    const [resolve, reject] = pending.get(event.id)
    pending.delete(event.id)
    event.error ? reject(Error(event.error.message)) : resolve(event.result)
  }
})
function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const request = ++id
    pending.set(request, [resolve, reject])
    socket.send(JSON.stringify({id: request, method, params}))
  })
}
const timeout = setTimeout(() => process.exit(1), 25000)
const hasFile = path => access(path).then(() => true, () => false)
try {
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true})
    socket.addEventListener("error", reject, {once: true})
  })
  await call("Network.enable")
  await call("Page.enable")
  async function observeScene(number) {
  responses.clear()
  messages.length = 0
  const front = env.STAGE6_FRONTEND_URL + "/?scene=" + number + "&backend=" + encodeURIComponent(env.STAGE6_BACKEND_URL)
  await call("Page.navigate", {url: front})
  let outcome
  for (let attempt = 0; attempt < 80; attempt++) {
    const {result} = await call("Runtime.evaluate", {
      expression: "document.querySelector('#proof')?.dataset.state",
      returnByValue: true
    })
    outcome = JSON.parse(result.value ?? "{}")
    if (outcome.rows === 1 && outcome.pid === Number(env.STAGE6_BACKEND_PID)) break
    await new Promise(resolve => setTimeout(resolve, 150))
  }
  const http = [...responses].find(([, row]) => row.status === 200 && row.url === env.STAGE6_BACKEND_URL + "/state")
  const sse = messages.find(row => row.eventName === "proof" && responses.get(row.requestId)?.url === env.STAGE6_BACKEND_URL + "/events")
  if (outcome.rows !== 1 || outcome.pid !== Number(env.STAGE6_BACKEND_PID) || !http || !sse) {
    throw Error("Browser did not render the managed backend response")
  }
  const [httpID, response] = http
  const httpBody = JSON.parse((await call("Network.getResponseBody", {requestId: httpID})).body)
  const sseResponse = responses.get(sse.requestId)
  const messageID = "message:" + sse.requestId + ":" + sse.eventId
  const checkpoints = env.STAGE6_BROWSER_CHECKPOINTS
  await writeFile(join(checkpoints, "checkpoint-" + (number - 1)), "", {flag: "wx"})
  while (!await hasFile(join(checkpoints, "observed-" + (number - 1)))) {
    await new Promise(resolve => setTimeout(resolve, 30))
  }
  return {httpRef: httpID, sseRef: messageID, rendered: outcome, network: [
    {id: httpID, kind: "HTTP", method: "GET", address: response.url, status: response.status, body: httpBody},
    {id: messageID, kind: "SSE", address: sseResponse.url, status: sseResponse.status,
     mimeType: sseResponse.mimeType, event: sse.eventName, eventId: sse.eventId, requestId: sse.requestId, data: JSON.parse(sse.data)}
  ]}
  }
  const device = process.argv.includes("device")
  const single = process.argv.includes("single-navigation")
  const before = device ? await (await fetch(env.STAGE6_BACKEND_URL + "/state")).json() : null
  const first = await observeScene(1)
  const second = device || single ? first : await observeScene(2)
  const screenshot = Buffer.from((await call("Page.captureScreenshot")).data, "base64")
  const output = env.STAGE6_CYCLE_OUTPUT
  const services = Object.fromEntries(["backend", "frontend", "browser"].map(role =>
    [role, {address: env["STAGE6_" + role.toUpperCase() + "_URL"],
            pid: Number(env["STAGE6_" + role.toUpperCase() + "_PID"])}]))
  const trace = {runId: env.STAGE6_RUN_ID, sourceCommit: env.STAGE6_SOURCE_SHA, cycle: 1, services}
  const firstId = "browser-reads-managed-backend"
  const scenes = [[firstId, first, firstId]]
  if (!device) scenes.push(["browser-navigation-two", second, "browser-navigation-two"], ["browser-shares-first", first, firstId])
  const observations = scenes.map(([id, {httpRef, sseRef, rendered}]) => ({id, httpRef, sseRef, rendered}))
  const assertions = scenes.map(([id, scene, slot]) => ({
    id, status: "PASSED", observationRefs: ["browser:" + slot, scene.httpRef, scene.sseRef, ...(device ? ["state:" + slot] : [])]
  }))
  await writeFile(join(output, "screen.png"), screenshot)
  await writeFile(join(output, "browser.json"), JSON.stringify({...trace,
    observations,
    browserVersion: version.Browser, screenshotSha256: createHash("sha256").update(screenshot).digest("hex")}))
  await writeFile(join(output, "http.json"), JSON.stringify({...trace, observations: first === second ? first.network : [...first.network, ...second.network]}))
  await writeFile(join(output, "assertions.json"), JSON.stringify({...trace, assertions}))
  if (device) {
    const proof = JSON.stringify({...trace, observations: [{id: firstId, before, after: first.rendered}]})
    // Keep the collector's file identity as JSON to preserve Windows 64-bit inode values.
    await writeFile(join(output, "device-state.json"), proof.slice(0, -1) + ',"database":' + env.STAGE6_DATABASE_IDENTITY + "}")
  }
  console.log("Real browser navigations:", first === second ? 1 : 2)
} finally {
  clearTimeout(timeout)
  socket.close()
}
'''

RESTART = r'''
import json
import os
from pathlib import Path
import sqlite3
from urllib.request import urlopen

env = os.environ
cycle = int(env["STAGE6_CYCLE"])
address = env["STAGE6_BACKEND_URL"]
with urlopen(address + "/state") as response:
    observed = json.load(response)
path = Path(env["STAGE6_DATABASE"])
with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
    receipts = [f"receipt-{r[0]}" for r in db.execute("SELECT id FROM proof ORDER BY id").fetchall()]
assert observed == {"rows": cycle, "pid": int(env["STAGE6_BACKEND_PID"]), "receipts": receipts}, observed
assert receipts == [f"receipt-{i}" for i in range(1, cycle + 1)]
states = {"before": observed, "after": observed}
if cycle == 1:
    with urlopen(address + "/fault-result") as response:
        fault = json.load(response)
    assert fault == {"faultPoint": "after-insert-before-commit", "rolledBack": True}
    states["fault"] = {"status": 503, "body": fault}
stat = path.stat()
proof = {"runId": env["STAGE6_RUN_ID"], "sourceCommit": env["STAGE6_SOURCE_SHA"], "cycle": cycle,
         "services": {"backend": {"address": address, "pid": observed["pid"]}},
         "observations": [states], "database": {"path": str(path.resolve()), "device": stat.st_dev, "inode": stat.st_ino}}
output = Path(env["STAGE6_CYCLE_OUTPUT"])
(output / "state.json").write_text(json.dumps(proof), encoding="utf-8")
proof["assertions"] = [{"id": "persisted-rows-" + str(cycle), "status": "PASSED",
                        "observationRefs": ["recovery:" + ("fault" if cycle == 1 else "recovered")]}]
(output / "assertions.json").write_text(json.dumps(proof), encoding="utf-8")
print("Verified persisted rows:", observed["rows"])
'''

BUILD_FRONT = r'''
import shutil
from pathlib import Path
import sys

target = Path("front-build") / sys.argv[1]
target.mkdir(parents=True)
shutil.copy2("index.html", target / "index.html")
'''

REGRESSION = r'''
import json
import os
from pathlib import Path
import sqlite3
import unittest

records = []

class InfrastructureReceiptTest(unittest.TestCase):
    def test_reads_actual_receipt(self):
        with sqlite3.connect(":memory:") as database:
            database.execute("CREATE TABLE effects (receipt TEXT)")
            database.execute("INSERT INTO effects VALUES (?)", ("receipt-1",))
            receipts = [row[0] for row in database.execute("SELECT receipt FROM effects")]
        observation = {"id": "read-actual-receipt", "suite": type(self).__name__,
                       "case": self._testMethodName, "fixture": "regression.py", "values": {"receipts": receipts}}
        print("STAGE6_MEASUREMENT " + json.dumps(observation), flush=True)
        records.append(observation)
        self.assertEqual(["receipt-1"], receipts)

result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(InfrastructureReceiptTest))
if not result.wasSuccessful():
    raise SystemExit(1)
output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"])
trace = {"runId": os.environ["STAGE6_RUN_ID"], "sourceCommit": os.environ["STAGE6_SOURCE_SHA"]}
(output / "state.json").write_text(json.dumps({**trace, "observations": records}), encoding="utf-8")
(output / "assertions.json").write_text(json.dumps({**trace, "assertions": [{
    "id": "actual-receipt", "status": "PASSED", "observationRefs": [records[0]["id"]]
}]}), encoding="utf-8")
(output / "tests.xml").write_text(
    f'<testsuite name="InfrastructureReceiptTest" tests="{result.testsRun}" failures="0" errors="0" skipped="0">'
    '<testcase name="test_reads_actual_receipt"/></testsuite>', encoding="utf-8")
'''


def clone(source, target):
    gate.git(source, "clone", "--quiet", "--shared", "--no-checkout", source.as_posix(), target.as_posix())
    gate.git(target, "-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", "HEAD")


def initialize(root, history, *, real_product=False, device_events=False):
    source = root / "sample-source"
    clone(history, source)
    if real_product or (source / "docs/development/acceptance/stage-06/baseline.json").exists():
        gate.git(source, "-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", stage6.PRODUCT_BASELINE)
    tools = source / "scripts/acceptance"
    gate.git(source, "config", "user.name", "Infrastructure Fixture")
    gate.git(source, "config", "user.email", "fixture@example.invalid")
    hashes = {}
    for name in stage6.PROTECTED_FILES:
        original = Path(__file__).with_name(name).read_bytes()
        (tools / name).write_bytes(original)
        hashes[f"scripts/acceptance/{name}"] = stage6.digest(original)
    with (source / ".gitignore").open("a", encoding="utf-8") as ignored:
        ignored.write("\n/java-build/\n/front-build/\n")
    marker = (stage6.DEVICE_SAMPLE_MARKER if device_events else
              stage6.PRODUCT_SAMPLE_MARKER if real_product else stage6.SAMPLE_MARKER)
    (source / ".stage6-infrastructure-fixture").write_text(marker + "\n", encoding="utf-8")
    if real_product:
        filenames = ("stage6_product_fixture.mjs", "stage6_product_recovery_fixture.py")
        fixtures = {f"scripts/acceptance/{name}": Path(__file__).with_name(name).read_text(encoding="utf-8")
                    for name in filenames}
    else:
        fixtures = {"Sample.java": JAVA, "index.html": HTML, "browser.mjs": BROWSER,
                    "restart.py": RESTART, "build_front.py": BUILD_FRONT, "regression.py": REGRESSION}
    for name, code in fixtures.items():
        (source / name).write_bytes(code.encode())
    gate.git(source, "-c", "core.autocrlf=false", "add", ".")
    gate.git(source, "commit", "-qm", "Pin sample infrastructure and fixture source")
    baseline = gate.git(source, "rev-parse", "HEAD").stdout.strip()
    pin = {"schemaVersion": 1, "commit": baseline, "files": hashes}
    return source, baseline, pin, {name: capture.file_digest(source / name) for name in fixtures}


def definition_for(ident, fixtures, *, single=False):
    if ident == "STAGE6-REGRESSION-PROOF":
        return {"argv": ["python", "regression.py"], "cwd": ".", "fixtures": fixtures,
                "outputs": {"ASSERTIONS": ["assertions.json"], "STATE_TRACE": ["state.json"], "TEST_REPORT": ["tests.xml"]},
                "suites": {"InfrastructureReceiptTest": ["test_reads_actual_receipt"]},
                "proof": {"assertions": {"actual-receipt": {}},
                          "state": {"kind": "sample-receipt", "cases": {"actual-receipt": {
                              "suite": "InfrastructureReceiptTest", "case": "test_reads_actual_receipt",
                              "fixture": "regression.py", "expected": {"receipts": ["receipt-1"]}}}}}}
    device = ident == "STAGE6-DEVICE-E2E"
    browser = ident == "STAGE6-BROWSER" or device
    suffix = "device" if device else "browser" if browser else "restart"
    builds = {"backend": {"argv": ["javac", "-d", f"java-build/{suffix}", "Sample.java"],
                          "cwd": ".", "artifact": f"java-build/{suffix}"}}
    services = {"backend": {"argv": ["java", "-cp", "{backendArtifact}", "Sample", "{backendPort}", "{database}"],
                            "readyPath": "/state"}}
    cycles = 1 if browser else 2
    outputs = {"ASSERTIONS": [f"cycle-{i}/assertions.json" for i in range(1, cycles + 1)]}
    if browser:
        builds["frontend"] = {"argv": ["python", "build_front.py", suffix], "cwd": ".", "artifact": f"front-build/{suffix}"}
        services["frontend"] = {"argv": ["python", "-m", "http.server", "{frontendPort}", "--bind",
                                         "127.0.0.1", "--directory", "{frontendArtifact}"], "readyPath": "/"}
        services["browser"] = {"argv": ["chrome", "--headless", "--disable-gpu", "--no-first-run",
                                        "--no-default-browser-check", "--disable-background-networking",
                                        "--disable-features=ChromeWhatsNewUI", "--no-sandbox",
                                        "--remote-debugging-port={browserPort}",
                                        "--user-data-dir={browserProfile}", "about:blank"], "readyPath": "/json/version"}
        outputs.update(BROWSER_TRACE=["cycle-1/browser.json"], HTTP_SSE_TRACE=["cycle-1/http.json"],
                       SCREENSHOT=["cycle-1/screen.png"])
        first = "browser-reads-managed-backend"
        scenes = [{"id": first, "strategy": "distinct", "navigationPath": "/?scene=1&backend={backendAddress}"}]
        if not device:
            scenes.extend([{"id": "browser-navigation-two", "strategy": "distinct",
                            "navigationPath": "/?scene=2&backend={backendAddress}"},
                           {"id": "browser-shares-first", "strategy": "reuse", "source": first}])
        proof = {"assertions": {scene["id"]: {"scene": scene["id"], "expected": {"rows": 1}} for scene in scenes},
                 "browser": {"statePath": "/state", "httpPath": "/state", "ssePath": "/events",
                             "event": "proof", "stateFields": ["rows", "pid", "receipts"],
                             "dom": {key: {"selector": "#proof", "attribute": "data-state", "jsonField": key}
                                     for key in ("rows", "pid", "receipts")},
                             "scenarios": scenes}}
        if device:
            outputs["STATE_TRACE"] = ["cycle-1/device-state.json"]
            proof["state"] = {"kind": "device-state", "cases": {first: {
                "expected": {"before": {"rows": 1}, "after": {"receipts": ["receipt-1"]}}, "preserve": ["receipts"]}}}
    else:
        outputs["STATE_TRACE"] = ["cycle-1/state.json", "cycle-2/state.json"]
        proof = {"assertions": {"persisted-rows-1": {"phase": "fault"}, "persisted-rows-2": {"phase": "recovered"}},
                 "recovery": {"statePath": "/state", "faultPath": "/fault", "faultPoint": "after-insert-before-commit",
                              "faultStatus": 503, "receiptField": "receipts", "before": ["receipt-1"],
                              "after": ["receipt-1", "receipt-2"], "preserveFields": ["rows", "receipts"],
                              "recoveredFields": {"rows": 2}}}
    argv = (["node", "browser.mjs", *(["device"] if device else ["single-navigation"] if single else [])]
            if browser else ["python", "restart.py"])
    return {"argv": argv, "cwd": ".",
            "outputs": outputs, "proof": proof, "fixtures": fixtures,
            "runtime": {"cycles": cycles, "builds": builds, "services": services}}


def product_definitions(fixtures, *, history_write=False):
    backend = {"argv": ["mvn", "-B", "clean", "package"], "cwd": "backend",
               "artifact": "backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar"}
    live_jvm = {"argv": ["java", "-jar", "{backendArtifact}", "--server.address=127.0.0.1",
                         "--server.port={backendPort}", "--spring.datasource.url=jdbc:sqlite:{database}"],
                "readyPath": "/api/auth/me", "readyStatus": 401}
    scenes = [
        {"id": "workbench", "strategy": "distinct", "boundary": "document", "navigationPath": "/#/studio"},
        {"id": "workbench-reload", "strategy": "distinct", "boundary": "document",
         "navigationPath": "/?refresh=independent#/studio"},
        {"id": "workbench-same-document", "strategy": "distinct", "boundary": "same-document",
         "navigationPath": "/?refresh=independent#/studio"},
        {"id": "workbench-history", "strategy": "distinct", "boundary": "document",
         "navigationPath": "/?refresh=history#/studio", "history": 1},
        {"id": "workbench-delivery", "strategy": "distinct", "boundary": "document",
         "navigationPath": "/?refresh=delivery#/studio", "deliveryFault": product.DELIVERY_FAULT},
        {"id": "workbench-shared", "strategy": "reuse", "source": "workbench"},
    ]
    browser_script = "scripts/acceptance/stage6_product_fixture.mjs"
    browser = {
        "argv": ["node", browser_script, *(["--history-write-control"] if history_write else [])],
        "cwd": ".", "fixtures": {browser_script: fixtures[browser_script]},
        "runtime": {"cycles": 1, "builds": {"backend": backend, "frontend": {
            "argv": ["pnpm", "build"], "cwd": "frontend", "artifact": "frontend/dist"}},
            "services": {"backend": live_jvm, "frontend": {
                "argv": ["python", "scripts/acceptance/stage6_product_proxy.py", "{frontendPort}",
                         "{frontendArtifact}", "{backendPort}"], "readyPath": "/"},
                "browser": definition_for("STAGE6-BROWSER", {})["runtime"]["services"]["browser"]}},
        "outputs": {"ASSERTIONS": ["cycle-1/assertions.json"], "BROWSER_TRACE": ["cycle-1/browser.json"],
                    "HTTP_SSE_TRACE": ["cycle-1/http.json"], "SCREENSHOT": ["cycle-1/screen.png"]},
        "proof": {"browser": {"profile": product.PROFILE, "event": "simulation", "seed": "information-demo",
                              "scenarios": scenes, "dom": {
                                  "runId": {"selector": "select[aria-label]", "property": "value"},
                                  "version": {"selector": "[data-testid=world-version]", "suffixInteger": True},
                                  "cursor": {"selector": "input[type=range]", "property": "value"},
                                  "timeline": {"selector": "[aria-label='Event list'],[aria-label='事件列表']", "timeline": True},
                              }},
                  "assertions": {scene["id"]: {"scene": scene["id"], "expected": {
                      "state": {"simulationTime": clock}}}
                      for scene, clock in zip(scenes, (1, 2, 3, 3, 4, 1), strict=True)}},
    }
    recovery_script = "scripts/acceptance/stage6_product_recovery_fixture.py"
    recovery = {
        "argv": ["python", recovery_script], "cwd": ".", "fixtures": {recovery_script: fixtures[recovery_script]},
        "runtime": {"cycles": 2, "builds": {"backend": backend}, "services": {"backend": live_jvm}},
        "outputs": {"ASSERTIONS": ["cycle-1/assertions.json", "cycle-2/assertions.json"],
                    "STATE_TRACE": ["cycle-1/state.json", "cycle-2/state.json"]},
        "proof": {"recovery": {"profile": product.PROFILE, "commandId": "baseline-recovery",
                               "action": "DISABLE_SYNC", "target": "sync_st", "faultPoint": "action-receipt-insert"},
                  "assertions": {"persisted-rows-1": {"phase": "fault"}, "persisted-rows-2": {"phase": "recovered"}}},
    }
    return browser, recovery


def product_device_definition(browser):
    scenes = ["workbench", "workbench-reload"]
    command = "isolated-device-action"
    required = [
        {"id": event, "match": {"eventType": event, "simulationTime": 0}, "count": 1}
        for event in ("RUN_STARTED", "SIMULATION_EVENT_SCHEDULED", "USER_INTERVENTION", "ACTION_ACCEPTED",
                      "WORLD_STATE_CHANGED")
    ]
    required[-2]["match"]["payload"] = {"commandId": command, "actionType": "DISABLE_SYNC", "targetId": "system_s"}
    required[-1]["match"]["payload"] = {"commandId": command, "version": 1}
    browser["argv"].append("--device-event-control")
    browser["outputs"]["STATE_TRACE"] = ["cycle-1/state.json"]
    browser["proof"]["browser"]["seed"] = None
    browser["proof"]["browser"]["scenarios"] = browser["proof"]["browser"]["scenarios"][:2]
    browser["proof"]["assertions"] = {scene: {"scene": scene, "expected": {"state": {"version": 1, "simulationTime": 0}}}
                                        for scene in scenes}
    case = {
        "expected": {"before": {"version": 0}, "after": {"version": 1}},
        "preserve": ["runId", "simulationTime", "entities"],
        "eventMatch": {"mode": "key-business-events", "required": required,
                       "forbidden": [{"eventType": "ACTION_REJECTED"}], "auxiliary": ["ACTION_PROPOSED"]},
    }
    browser["proof"]["state"] = {"kind": "device-state", "cases": {scene: copy.deepcopy(case) for scene in scenes}}
    return browser


def collect(source, root, request, tools, check_id):
    output = root / request["verificationId"].lower()
    if capture.execute(source, request, output, tools) != 0:
        raise ValueError(f"sample process failed, inspect {output}")
    metadata = output / "capture.json"
    recorded = gate.load_json(metadata)
    paths = [("COMMAND_METADATA", metadata), *[(item["kind"], Path(item["path"])) for item in recorded["reports"]]]
    runtime = recorded["runtime"] or {"builds": {}, "cycles": []}
    paths.extend(("COMMAND_LOG", Path(item["log"])) for item in recorded["steps"])
    paths.extend(("PROCESS_LOG", Path(item["command"]["log"])) for item in runtime["builds"].values())
    paths.extend(("PROCESS_LOG", Path(service["log"])) for cycle in runtime["cycles"] for service in cycle["services"].values())
    evidence = [{"id": f"{check_id}-{count:03}", "kind": kind, "path": str(path), "sha256": capture.file_digest(path),
                 "sourceCommits": [request["sourceCommit"]], "candidateCommit": request["candidateCommit"],
                 "checkIds": [check_id]} for count, (kind, path) in enumerate(paths, 1)]
    command = {"id": request["verificationId"] + "-run", "verificationId": request["verificationId"], "target": request["target"],
               "sourceCommit": request["sourceCommit"], "exitCode": recorded["exitCode"], "status": "PASSED",
               "command": " ".join(request["definition"]["argv"]), "startedAt": recorded["started"], "endedAt": recorded["ended"],
               "evidenceRefs": [item["id"] for item in evidence]}
    if request["verificationId"] == "STAGE6-REGRESSION-PROOF":
        command["testCounts"] = {"total": 1, "failed": 0, "errors": 0, "skipped": 0, "suites": 1}
    return evidence, command


def expect_rejection(operation, expected):
    try:
        operation()
    except gate.GateError as error:
        if expected in str(error):
            return expected
        raise
    raise ValueError(f"negative sample unexpectedly passed: {expected}")


def reject_changed_runtime(root, source, definition):
    output = root / "stage6-jvm-recovery"
    captured = gate.load_json(output / "capture.json")
    verified = []
    for label in ("stale artifact", "listener does not match", "same database"):
        runtime = copy.deepcopy(captured["runtime"])
        cycle = runtime["cycles"][1]
        if label == "stale artifact":
            cycle["services"]["backend"]["artifactSha256"] = "0" * 64
        elif label == "listener does not match":
            cycle["services"]["backend"]["listenerPid"] = cycle["services"]["backend"]["pid"] + 1
        else:
            cycle["databaseBefore"]["inode"] += 1
        verified.append(expect_rejection(
            lambda: stage6.verify_runtime(runtime, definition, captured, source, output), label
        ))
    return verified


def freeze_sample(source, baseline, pin, fixtures, *, single=False, real_product=False, history_write=False,
                  device_events=False):
    browser = definition_for("STAGE6-BROWSER", fixtures, single=single)
    device = definition_for("STAGE6-DEVICE-E2E", fixtures)
    checks = [
        ("G-01", "INPUT", "repo", [], {"argv": ["git", "rev-parse", "HEAD"], "cwd": ".", "fixtures": {}, "outputs": {}}),
        ("S6-04", "STAGE6-BROWSER", "candidate", ["browser-reads-managed-backend", "browser-navigation-two"], browser),
        ("S6-18", "STAGE6-JVM-RECOVERY", "candidate", ["persisted-rows-1", "persisted-rows-2"],
         definition_for("STAGE6-JVM-RECOVERY", fixtures)),
        ("S6-37", "STAGE6-DEVICE-E2E", "candidate", list(device["proof"]["assertions"]), device),
        ("S6-38", "STAGE6-REGRESSION-PROOF", "candidate", ["actual-receipt"], definition_for("STAGE6-REGRESSION-PROOF", fixtures)),
    ]
    shared = "browser-shares-first"
    if real_product:
        browser, recovery = product_definitions(fixtures, history_write=history_write)
        shared = "workbench-shared"
        checks = [checks[0], ("S6-04", "STAGE6-BROWSER", "candidate",
                             [scene for scene in browser["proof"]["assertions"] if scene != shared], browser),
                  ("S6-18", "STAGE6-JVM-RECOVERY", "candidate", ["persisted-rows-1", "persisted-rows-2"], recovery)]
    if device_events:
        device = product_device_definition(browser)
        checks = [checks[0], ("S6-37", "STAGE6-DEVICE-E2E", "candidate", list(device["proof"]["assertions"]), device)]
    area = source / "docs/development/acceptance/stage-06"
    capture.write_json(area / "baseline.json", {"baselineCommit": baseline, "scope": "infrastructure-fixture"})
    frozen = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conditions = []
    for ident, enabled in (("STAGE-GATE", True), ("EXTERNAL-MODEL", False), ("EXTERNAL-MCP", False)):
        conditions.append({"id": ident, "enabled": enabled, "approvalStatus": "APPROVED",
                           "applicability": "REQUIRED" if enabled else "NOT_APPLICABLE",
                           "reason": "Synthetic infrastructure selftest only",
                           "approval": {"approverRole": "项目负责人", "source": "Synthetic fixture approval fixture",
                                        "approvedAt": frozen, "enabled": enabled}})
    guides = sorted((source / "docs").glob("GASS_AI*.md"))
    plans = {role: {"path": path.relative_to(source).as_posix(), "sha256": capture.file_digest(path)}
             for role, path in zip(("development", "acceptance"), guides, strict=True)}
    manifest = {
        "schemaVersion": 1, "manifestVersion": 1, "stage": 6, "status": "FROZEN", "frozenAt": frozen,
        "candidateCommit": None, "baselineCommit": baseline, "retrospective": False, "plans": plans,
        "scope": {"purpose": "Isolated infrastructure fixture only"},
        "execution": {"mode": "infrastructure", "infrastructure": pin, "evidenceContractVersion": 2},
        "previousStages": [1, 2, 3, 4, 5], "prerequisiteRecords": stage6.load_spec()["prerequisites"],
        "baselineRecord": {"path": (area / "baseline.json").relative_to(source).as_posix(),
                           "sha256": capture.file_digest(area / "baseline.json")},
        "checks": [{"id": check_id, "required": True, "applicability": "ALWAYS",
                    "verificationIds": [ident], "assertions": {ident: cases} if cases else {}}
                   for check_id, ident, _, cases, _ in checks],
        "verification": [{"id": ident, "target": target, "required": True, "capture": definition}
                         for _, ident, target, _, definition in checks],
        "conditions": conditions,
    }
    manifest["checks"].append({"id": "G-13", "required": True, "applicability": "ALWAYS", "verificationIds": ["STAGE-GATE"]})
    if not device_events:
        manifest["checks"].append({"id": "S6-05", "required": True, "applicability": "ALWAYS",
                                   "verificationIds": ["STAGE6-BROWSER"],
                                   "assertions": {"STAGE6-BROWSER": [shared]}})
    manifest["verification"].append({"id": "STAGE-GATE", "required": True, "target": "gate"})
    if real_product:
        freeze_product_contract(source, area, manifest)
    draft = {**manifest, "status": "DRAFT", "conditions": [{"id": c["id"], "proposedEnabled": c["enabled"]} for c in conditions]}
    capture.write_json(area / "check-manifest.draft.json", draft)
    manifest["approval"] = {"status": "APPROVED", "approverRole": "项目负责人", "approvedAt": frozen,
                            "source": "Infrastructure fixture only", "statement": "Synthetic end-to-end gate test",
                            "approvedDraftSha256": capture.file_digest(area / "check-manifest.draft.json")}
    if real_product:
        manifest["approval"]["approvedAt"] = manifest["frozenAt"]
    path = area / "check-manifest.json"
    capture.write_json(path, manifest)
    checksum = capture.file_digest(path)
    (area / "check-manifest.sha256").write_text(f"{checksum} check-manifest.json\n", encoding="utf-8")
    gate.git(source, "commit", "-qm", "Register isolated sample candidate", "--allow-empty")
    candidate = gate.git(source, "rev-parse", "HEAD").stdout.strip()
    capture.write_json(area / "candidate.json", {"schemaVersion": 1, "stage": 6, "baselineCommit": baseline,
                                               "candidateCommit": candidate, "checkManifestSha256": checksum,
                                               "registeredAt": capture.now()})
    return area, manifest, checksum, candidate, checks


def freeze_product_contract(source, area, manifest):
    first = manifest["frozenAt"]
    manifest["execution"]["budgets"] = {"maxOutputTokensPerCall": 128, "maxModelRequestsPerRun": 20,
                                        "maxActiveRuntimeSeconds": 60, "enforceTotalOutputReservation": True,
                                        "maxReservedOutputTokensPerRun": 256, "maxReasoningRequestsPerRun": 2,
                                        "maxDelegationsPerReasoningRequest": 1}
    manifest["execution"]["reviewPolicy"] = {"role": "REVIEWER", "independent": True}
    view = binding.manifest_contract_view(manifest)
    path = ["verification", 1, "capture", "fixtures"]
    view["verification"][1]["capture"]["fixtures"] = None
    contract = area / "business-contract.json"
    capture.write_json(contract, {"schemaVersion": 1, "stage": 6, "frozenAt": first,
                                  "manifest": view, "executionBindings": [path]})
    gate.git(source, "-c", "core.autocrlf=false", "add", contract.relative_to(source).as_posix())
    gate.git(source, "commit", "-qm", "Record synthetic first-layer test contract")
    commit = gate.git(source, "rev-parse", "HEAD").stdout.strip()
    digest = capture.file_digest(contract)
    review = area / "execution-binding-reviews.json"
    reviewed = datetime.now(timezone.utc).isoformat(timespec="seconds")
    capture.write_json(review, {"schemaVersion": 1, "businessContractSha256": digest, "reviews": [{
        "path": path, "reviewerRole": "REVIEWER", "sessionId": "synthetic-binding-selftest", "status": "APPROVED",
        "reviewedAt": reviewed, "beforeSha256": binding.checksum(None),
        "afterSha256": binding.checksum(manifest["verification"][1]["capture"]["fixtures"]),
    }]})
    gate.git(source, "-c", "core.autocrlf=false", "add", review.relative_to(source).as_posix())
    manifest["frozenAt"] = reviewed
    manifest["execution"]["businessContract"] = {"path": binding.BUSINESS_FILE, "sha256": digest, "commit": commit,
                                                 "reviews": {"path": review.relative_to(source).as_posix(),
                                                             "sha256": capture.file_digest(review)}}
    approval = source.parent / "synthetic-owner-approval.json"
    capture.write_json(approval, {"schemaVersion": 1, "stage": 6, "contractCommit": commit, "contractSha256": digest,
                                  "status": "APPROVED", "approverRole": "项目负责人",
                                  "source": "isolated synthetic CLI control only", "approvedAt": first})
    os.environ[binding.OWNER_APPROVAL_ENV] = str(approval)


def execute_cli(root, source, trusted, report_name, expected=None, *, fixture=True):
    profile = ["--infrastructure-fixture"] if fixture else []
    output = root / (report_name + ".json")
    argv = [sys.executable, "-B", str(root / "approved-tools/stage_gate.py"), "--stage", "6", "--attempt", "1",
            "--repo", str(source), "--trusted-infrastructure-sha", trusted, "--report", str(output), *profile]
    with (root / (report_name + ".log")).open("xb") as stream:
        process = subprocess.run(argv, stdout=stream, stderr=subprocess.STDOUT, check=False)
    report = gate.load_json(output)
    if report["nextStageAllowed"] or report["exitCode"] != process.returncode or (
            (expected is None and process.returncode != 0) or
            (expected is not None and (process.returncode == 0 or expected not in report["reason"]))):
        raise ValueError(f"infrastructure CLI control failed: {report_name}: {report}")
    return report


def replace_control(path, value, run):
    original = path.read_bytes()
    try:
        path.write_bytes(json_bytes(value) if isinstance(value, dict) else value)
        return run()
    finally:
        path.write_bytes(original)


def product_runtime_controls(root, source, baseline, index_path, index):
    def change_reconnect(runtime, *, remove_end=False, change_cursor=False):
        observed = runtime["cycles"][0]["observed"]
        routes = {item["id"]: item for item in observed["proxyRoutes"]}
        window = next(row for row in observed["browserWindows"] if row["id"] == "workbench-delivery")
        closed, resumed = (routes[item["proxyRef"]] for item in window["sseConnections"])
        if remove_end:
            del closed["disconnectAfterFault"]
        if change_cursor:
            resumed["lastEventId"] -= 1

    controls = (
        ("STAGE6-BROWSER", "scene-reuse", lambda runtime: runtime["cycles"][0]["observed"]["browserWindows"].pop(1),
         "missing distinct product browser execution"),
        ("STAGE6-BROWSER", "untrusted-session", lambda runtime:
         runtime["cycles"][0]["observed"]["productAuthentication"].update(invalidSessionRead=200),
         "authentication and access isolation"),
        ("STAGE6-BROWSER", "wrong-run", lambda runtime:
         runtime["cycles"][0]["observed"]["browserWindows"][0]["dom"].update(runId="another-run"),
         "differs from the actual run"),
        ("STAGE6-BROWSER", "wrong-upstream", lambda runtime:
         runtime["cycles"][0]["observed"]["proxyRoutes"].clear(), "no verified forwarding"),
        ("STAGE6-BROWSER", "missing-history-requests", lambda runtime:
         runtime["cycles"][0]["observed"]["browserWindows"][3]["requestCatalogue"].clear(),
         "history request catalogue missing or incomplete"),
        ("STAGE6-BROWSER", "history-window-mismatch", lambda runtime:
         runtime["cycles"][0]["observed"]["browserWindows"][3]["requestCatalogue"][0].update(frame="outside-history"),
         "history request catalogue crossed its window"),
        ("STAGE6-BROWSER", "sse-t04-missing-disconnect", lambda runtime: change_reconnect(runtime, remove_end=True),
         "required SSE disconnect is missing"),
        ("STAGE6-BROWSER", "sse-t05-wrong-cursor", lambda runtime: change_reconnect(runtime, change_cursor=True),
         "did not reconnect at the observed client checkpoint"),
        ("STAGE6-BROWSER", "sse-t06-missing-disconnect-and-wrong-cursor",
         lambda runtime: change_reconnect(runtime, remove_end=True, change_cursor=True), "required SSE disconnect is missing"),
        ("STAGE6-JVM-RECOVERY", "wrong-database", lambda runtime: runtime["cycles"][1]["databaseBefore"].update(inode=0),
         "same database"),
        ("STAGE6-JVM-RECOVERY", "fault-not-triggered", lambda runtime:
         runtime["cycles"][0]["observed"]["productRecovery"]["action"].update(status=200),
         "fault or transaction rollback was not observed"),
    )
    for ident, label, edit, expected in controls:
        asset = next(row for row in index["evidence"] if row["kind"] == "COMMAND_METADATA"
                     and Path(row["path"]).parent.name == ident.lower())
        path = Path(asset["path"])
        metadata = gate.load_json(path)
        edit(metadata["runtime"])
        changed = copy.deepcopy(index)
        next(row for row in changed["evidence"] if row["id"] == asset["id"])["sha256"] = stage6.digest(json_bytes(metadata))
        replace_control(path, metadata, lambda: replace_control(
            index_path, changed, lambda: execute_cli(root, source, baseline, "cli-product-" + label, expected)))


def json_bytes(value):
    import json
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def rewrite_indexed_output(index_path, index, outcome, edit, run):
    path = Path(outcome["path"])
    captured = next(item for item in index["evidence"] if item["kind"] == "COMMAND_METADATA"
                    and item["checkIds"] == outcome["checkIds"])
    metadata_path = Path(captured["path"])
    metadata = gate.load_json(metadata_path)
    if isinstance(edit, bytes):
        replacement = edit
    else:
        payload = gate.load_json(path)
        edit(payload)
        replacement = json_bytes(payload)
    checksum = stage6.digest(replacement)
    for entry in metadata["reports"]:
        if entry["path"] == outcome["path"]:
            entry["sha256"] = checksum
    revised = copy.deepcopy(index)
    updates = {outcome["id"]: checksum, captured["id"]: stage6.digest(json_bytes(metadata))}
    for entry in revised["evidence"]:
        if entry["id"] in updates:
            entry["sha256"] = updates[entry["id"]]
    return replace_control(path, replacement, lambda: replace_control(
        metadata_path, metadata, lambda: replace_control(index_path, revised, run)
    ))


def smoke(root, tools, history, *, single=False, real_product=False, dependencies=None, history_write=False,
          device_events=False):
    if any(part.startswith("attempt-") for part in root.parts):
        raise ValueError("use a dedicated infrastructure directory")
    root.mkdir(parents=True)
    source, baseline, pin, fixtures = initialize(root, history, real_product=real_product, device_events=device_events)
    area, manifest, manifest_hash, candidate, checks = freeze_sample(
        source, baseline, pin, fixtures, single=single, real_product=real_product, history_write=history_write,
        device_events=device_events)
    runner = root / "runner"
    clone(source, runner)
    (root / "approved-tools").mkdir()
    for name in stage6.PROTECTED_FILES:
        (root / "approved-tools" / name).write_bytes(stage6.git_blob(source, baseline, f"scripts/acceptance/{name}"))
    identity = {"mode": "infrastructure", "attempt": 1, "runId": secrets.token_hex(16),
                "sessionId": "developer-infrastructure-selftest", "candidateCommit": candidate,
                "sourceCommit": candidate, "target": "candidate"}
    started = capture.now()
    evidence, commands, actual_checks = [], [], []
    for check_id, ident, target, _, definition in checks:
        checkout = runner
        if real_product and ident != "INPUT":
            checkout = root / ("source-" + ident.lower())
            clone(source, checkout)
            if ident in {"STAGE6-BROWSER", "STAGE6-DEVICE-E2E"}:
                frontend = checkout / "frontend"
                if dependencies:
                    gate.git(checkout, "check-ignore", "frontend/node_modules/")
                    if os.name == "nt":
                        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(frontend / "node_modules"),
                                        str(dependencies)], check=True, stdout=subprocess.DEVNULL)
                    else:
                        (frontend / "node_modules").symlink_to(dependencies, target_is_directory=True)
                else:
                    subprocess.run([tools["pnpm"], "install", "--frozen-lockfile"], cwd=frontend, check=True)
        paths, command = collect(checkout, root, {**identity, "verificationId": ident, "definition": definition, "target": target},
                                 tools, check_id)
        evidence.extend(paths)
        commands.append(command)
        actual_checks.append({"id": check_id, "required": True, "status": "PASSED",
                              "evidenceRefs": [item["id"] for item in paths]})
    index = {"schemaVersion": 1, "baselineCommit": baseline, "candidateCommit": candidate,
             "evidenceRoots": [str(root)], "evidence": evidence}
    actual_checks.append({"id": "G-13", "required": True, "status": "PASSED", "evidenceRefs": actual_checks[0]["evidenceRefs"]})
    if not device_events:
        actual_checks.append({"id": "S6-05", "required": True, "status": "PASSED",
                              "evidenceRefs": actual_checks[1]["evidenceRefs"]})
    for asset in evidence:
        if "G-01" in asset["checkIds"]:
            asset["checkIds"].append("G-13")
        if "S6-04" in asset["checkIds"]:
            asset["checkIds"].append("S6-05")
    result = {"schemaVersion": 1, "stage": 6, "attempt": 1, "baselineCommit": baseline, "candidateCommit": candidate,
              "status": "PASSED", "checkManifestSha256": manifest_hash,
              "planSha256": manifest["plans"]["development"]["sha256"],
              "acceptanceSha256": manifest["plans"]["acceptance"]["sha256"], "checks": actual_checks,
              "conditions": [{"id": c["id"], "status": "EVALUATED_BY_GATE" if c["enabled"] else "NOT_APPLICABLE"}
                             for c in manifest["conditions"]], "issues": [],
              "commands": commands, "execution": {"runId": identity["runId"], "startedAt": started},
              "reviewer": {"role": "REVIEWER", "sessionId": identity["sessionId"], "attestedAt": capture.now()}}
    report_input = area / "attempt-01"
    report_input.mkdir()
    result_path = report_input / "result.json"
    index_path = report_input / "evidence-index.json"
    capture.write_json(result_path, result)
    capture.write_json(index_path, index)
    table = "\n".join(f"| {entry['id']} | {entry['status']} |" for entry in actual_checks)
    review = report_input / "review.md"
    review.write_text("## Overall decision\n\nPASSED\n\n" + table + "\n", encoding="utf-8")
    if single:
        execute_cli(root, source, baseline, "cli-single-navigation", "browser execution boundary missing")
        return
    if history_write:
        execute_cli(root, source, baseline, "cli-history-write-rejected", "history window contains a business write")
        return
    positive = execute_cli(root, source, baseline, "cli-positive")
    if real_product:
        execute_cli(root, source, baseline, "cli-formal-refusal", "may not be mixed", fixture=False)
        owner = Path(os.environ[binding.OWNER_APPROVAL_ENV])
        replace_control(owner, {**gate.load_json(owner), "contractSha256": "0" * 64},
                        lambda: execute_cli(root, source, baseline, "cli-owner-mismatch", "independently approved"))
        if device_events:
            report = next(asset for asset in index["evidence"] if asset["kind"] == "STATE_TRACE")
            rewrite_indexed_output(index_path, index, report, lambda row: row["observations"][0]["after"]["events"].pop(0),
                                   lambda: execute_cli(root, source, baseline, "cli-device-truncated",
                                                       "lacks actual before/after evidence"))
            observed = next(asset for asset in index["evidence"] if asset["kind"] == "COMMAND_METADATA"
                            and asset["checkIds"] == ["S6-37"])
            path = Path(observed["path"])
            metadata = gate.load_json(path)
            windows = metadata["runtime"]["cycles"][0]["observed"]["browserWindows"]
            if len(windows) != 2 or windows[0]["dom"]["runId"] == windows[1]["dom"]["runId"]:
                raise ValueError("device control requires two independently observed runs")

            def reject_device_capture(label, edit, expected):
                altered = copy.deepcopy(metadata)
                edit(altered["runtime"]["cycles"][0]["observed"]["browserWindows"])
                changed_index = copy.deepcopy(index)
                next(row for row in changed_index["evidence"] if row["id"] == observed["id"])["sha256"] = stage6.digest(
                    json_bytes(altered))
                replace_control(path, altered, lambda: replace_control(
                    index_path, changed_index, lambda: execute_cli(root, source, baseline, label, expected)))

            def wrong_journal(windows):
                for endpoint in ("endPoint", "endPointAfter"):
                    windows[0][endpoint]["eventJournalSha256"] = "0" * 64

            reject_device_capture("cli-device-journal-origin", wrong_journal, "independent SQLite observation")
            reject_device_capture("cli-device-missing-before", lambda rows: rows[0].update(before=None),
                                  "device window before state is missing")
            reject_device_capture("cli-device-foreign-before", lambda rows: rows[1].update(
                before=rows[0]["before"], beforeObservation=rows[0]["beforeObservation"]),
                "device window before state is missing or belongs to another run or window")
        else:
            product_runtime_controls(root, source, baseline, index_path, index)
        return
    negative = reject_changed_runtime(root, runner, definition_for("STAGE6-JVM-RECOVERY", fixtures))
    execute_cli(root, source, baseline, "cli-formal-refusal", "may not be mixed", fixture=False)
    missing = next(item for item in evidence if item["kind"] == "HTTP_SSE_TRACE")
    replace_control(index_path, {**index, "evidence": [item for item in evidence if item != missing]},
                    lambda: execute_cli(root, source, baseline, "cli-missing-evidence", "evidence"))
    replace_control(result_path, {**result, "status": "FAILED"},
                    lambda: execute_cli(root, source, baseline, "cli-overall-mismatch", "overall decisions differ"))
    for decision in ("FAILED", "BLOCKED"):
        text = f"## Overall decision\n\n{decision}\n\n{table}\n".encode()
        replace_control(result_path, {**result, "status": decision}, lambda: replace_control(
            review, text, lambda: execute_cli(root, source, baseline, f"cli-overall-{decision.lower()}",
                                              f"reviewer overall status is {decision}")
        ))
    failed = copy.deepcopy(result)
    failed["checks"][0]["status"] = "FAILED"
    replace_control(result_path, failed, lambda: execute_cli(
        root, source, baseline, "cli-failed-check", "required review check G-01: FAILED"
    ))
    major = {**result, "issues": [{"id": "SAMPLE-MAJOR", "severity": "MAJOR", "status": "OPEN", "checkId": "G-01"}]}
    replace_control(result_path, major, lambda: execute_cli(root, source, baseline, "cli-open-major", "unresolved MAJOR"))
    replace_control(result_path, {**result, "candidateCommit": baseline},
                    lambda: execute_cli(root, source, baseline, "cli-candidate-mismatch", "candidateCommit mismatch"))
    changed = copy.deepcopy(result)
    changed["commands"][1]["command"] += " --different"
    replace_control(result_path, changed, lambda: execute_cli(root, source, baseline, "cli-command-mismatch", "attested execution"))
    controls = [
        ("ASSERTIONS", "assertion-mismatch", lambda p: p["assertions"][0].update(id="different-case"), "observed browser scenario"),
        ("HTTP_SSE_TRACE", "missing-sse", lambda p: p["observations"].pop(1), "required HTTP/SSE observations"),
        ("HTTP_SSE_TRACE", "mock-http", lambda p: p.update(observations=[{"note": "ordinary local test response"}]),
         "independent DevTools observation"),
        ("BROWSER_TRACE", "missing-reconciliation", lambda p: p["observations"][0].pop("rendered"), "state reconciliation"),
        ("STATE_TRACE", "missing-fault", lambda p: p["observations"][0].pop("fault"), "does not reconcile"),
        ("STATE_TRACE", "missing-snapshots", lambda p: p["observations"][0].pop("before"), "does not reconcile"),
    ]
    for kind, name, edit, reason in controls:
        outcome = next(item for item in evidence if item["kind"] == kind)
        rewrite_indexed_output(index_path, index, outcome, edit,
                               lambda: execute_cli(root, source, baseline, "cli-" + name, reason))
    controls = [
        ("S6-38", "STATE_TRACE", "regression-placeholder", b"placeholder", "state trace is not valid JSON"),
        ("S6-38", "STATE_TRACE", "regression-empty", lambda p: p.update(observations=[]), "actual measured state"),
        ("S6-38", "STATE_TRACE", "regression-disagrees", lambda p: p["observations"][0]["values"].update(receipts=["wrong"]),
         "actual measured state"),
        ("S6-38", "ASSERTIONS", "regression-unrelated-assertion", lambda p: p["assertions"][0].update(observationRefs=["other"]),
         "verified observation"),
        ("S6-37", "STATE_TRACE", "device-disagrees", lambda p: p["observations"][0]["after"].update(rows=17),
         "independent before and after"),
        ("S6-37", "HTTP_SSE_TRACE", "device-sse-missing", lambda p: p["observations"].pop(), "required HTTP/SSE observations"),
        ("S6-04", "BROWSER_TRACE", "browser-crossed-scene", lambda p: p["observations"][1].update(
            {key: p["observations"][0][key] for key in ("httpRef", "sseRef")}), "required HTTP/SSE observations"),
    ]
    for check, kind, name, edit, reason in controls:
        outcome = next(item for item in evidence if item["kind"] == kind and check in item["checkIds"])
        rewrite_indexed_output(index_path, index, outcome, edit,
                               lambda: execute_cli(root, source, baseline, "cli-" + name, reason))
    for version in (None, 1, 3):
        changed = copy.deepcopy(manifest)
        if version is None:
            changed["execution"].pop("evidenceContractVersion")
        else:
            changed["execution"]["evidenceContractVersion"] = version
        rewrite_freeze(area, changed, result_path, result,
                       lambda: execute_cli(root, source, baseline, f"cli-evidence-version-{version}",
                                           "evidence contract version"))
    tool_path = root / "approved-tools" / "stage6_verifications.json"
    replace_control(tool_path, tool_path.read_bytes() + b"\n",
                    lambda: execute_cli(root, source, baseline, "cli-protected-content-modified", "executing infrastructure differs"))
    capture.write_json(root / "infrastructure-sample-report.json", {
        "schemaVersion": 1, "mode": "infrastructure", "nextStageAllowed": False,
        "sampleValidation": "PASSED", "businessChecks": None, "checkedSampleCases": positive["requiredChecks"],
        "checkedCommandRuns": positive["requiredCommandRuns"], "sourceCommit": candidate, "infrastructureFixtureCommit": baseline,
        "evidenceIndexSha256": capture.file_digest(index_path), "checkedCLI": len(list(root.glob("cli-*.json"))),
        "runId": identity["runId"], "rejectedNegativeControls": negative,
    })


def rewrite_freeze(area, manifest, result_path, result, run):
    draft_path = area / "check-manifest.draft.json"
    draft = gate.load_json(draft_path)
    draft["execution"] = manifest["execution"]
    draft_data = json_bytes(draft)
    manifest["approval"]["approvedDraftSha256"] = stage6.digest(draft_data)
    manifest_data = json_bytes(manifest)
    checksum = stage6.digest(manifest_data)
    candidate_path = area / "candidate.json"
    candidate = {**gate.load_json(candidate_path), "checkManifestSha256": checksum}
    return replace_control(draft_path, draft_data, lambda: replace_control(
        area / "check-manifest.json", manifest_data, lambda: replace_control(
            area / "check-manifest.sha256", f"{checksum} check-manifest.json\n".encode(), lambda: replace_control(
                candidate_path, candidate, lambda: replace_control(result_path, {**result, "checkManifestSha256": checksum}, run)))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--java", required=True, type=Path)
    parser.add_argument("--chrome", required=True, type=Path)
    parser.add_argument("--node", required=True, type=Path)
    parser.add_argument("--sqlite-jar", type=Path)
    parser.add_argument("--real-product", action="store_true")
    parser.add_argument("--device-events", action="store_true", help="verify a real isolated device journal via CLI")
    parser.add_argument("--history-write-control", action="store_true")
    parser.add_argument("--mvn", type=Path)
    parser.add_argument("--pnpm", type=Path)
    parser.add_argument("--frontend-dependencies", type=Path)
    parser.add_argument("--history-repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--single-navigation", action="store_true", help="run the real one-navigation rejection control")
    args = parser.parse_args()
    if args.history_write_control and not args.real_product:
        parser.error("history write control requires the real product isolation fixture")
    if args.device_events and (not args.real_product or args.history_write_control):
        parser.error("device event control requires its own real product isolation fixture")
    if args.real_product:
        if args.single_navigation or not args.mvn or not args.pnpm:
            parser.error("the real product control requires Maven and pnpm")
    elif not args.sqlite_jar:
        parser.error("the original isolated fixture requires its SQLite JDBC jar")
    else:
        os.environ["SAMPLE_SQLITE_JAR"] = str(args.sqlite_jar.resolve())
    java = args.java.resolve()
    javac = java.with_name("javac" + java.suffix)
    tools = {"java": str(java), "javac": str(javac), "chrome": str(args.chrome), "node": str(args.node)}
    if args.real_product:
        tools.update(mvn=str(args.mvn.resolve()), pnpm=str(args.pnpm.resolve()))
    smoke(args.output.resolve(), tools, args.history_repo.resolve(), single=args.single_navigation,
          real_product=args.real_product, dependencies=args.frontend_dependencies.resolve() if args.frontend_dependencies else None,
          history_write=args.history_write_control, device_events=args.device_events)
    print("Infrastructure control completed; this report grants no stage admission.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
