"""Run the isolated Stage 6 infrastructure sample with real Chromium and SQLite/JVM."""

import argparse
import copy
import os
from pathlib import Path
import secrets

import capture_stage6 as capture
import stage_gate as gate
import stage6_gate as stage6


JAVA = r'''
import com.sun.net.httpserver.HttpServer;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.*;
import java.util.Properties;

class Sample {
    public static void main(String[] args) throws Exception {
        var loader = new URLClassLoader(new URL[]{Path.of(System.getenv("SAMPLE_SQLITE_JAR")).toUri().toURL()});
        var driver = (Driver) loader.loadClass("org.sqlite.JDBC").getConstructor().newInstance();
        int count;
        try (var db = driver.connect("jdbc:sqlite:" + args[1], new Properties());
             var sql = db.createStatement()) {
            sql.execute("CREATE TABLE IF NOT EXISTS proof (id INTEGER PRIMARY KEY)");
            sql.execute("INSERT INTO proof DEFAULT VALUES");
            try (var rows = sql.executeQuery("SELECT COUNT(*) FROM proof")) {
                rows.next();
                count = rows.getInt(1);
            }
        }
        int persisted = count;
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", Integer.parseInt(args[0])), 0);
        server.createContext("/state", exchange -> {
            byte[] body = ("{\"rows\":" + persisted + ",\"pid\":" + ProcessHandle.current().pid() + "}")
                .getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.getResponseHeaders().add("Access-Control-Allow-Origin", "*");
            exchange.sendResponseHeaders(200, body.length);
            try (var stream = exchange.getResponseBody()) { stream.write(body); }
        });
        server.start();
    }
}
'''

HTML = r'''<!doctype html><title>Stage Gate infrastructure sample</title>
<main id="proof">Waiting for the isolated backend</main>
<script>
const endpoint = new URL(location.href).searchParams.get("backend")
fetch(endpoint + "/state").then(res => res.json()).then(data => {
  document.querySelector("#proof").textContent = "Persisted rows: " + data.rows
  document.querySelector("#proof").dataset.backend = String(data.pid)
})
</script>
'''

BROWSER = r'''
import { createHash } from "node:crypto"
import { writeFile } from "node:fs/promises"
import { join } from "node:path"

const env = process.env
const browser = env.STAGE6_BROWSER_URL
const version = await (await fetch(browser + "/json/version")).json()
const tab = await (await fetch(browser + "/json/new?about:blank", { method: "PUT" })).json()
const socket = new WebSocket(tab.webSocketDebuggerUrl)
const pending = new Map()
const responses = []
let id = 0
socket.addEventListener("message", ({data}) => {
  const event = JSON.parse(data)
  if (event.method === "Network.responseReceived") {
    const {url, status} = event.params.response
    responses.push({url, status})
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
try {
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true})
    socket.addEventListener("error", reject, {once: true})
  })
  await call("Network.enable")
  await call("Page.enable")
  const front = env.STAGE6_FRONTEND_URL + "/?backend=" + encodeURIComponent(env.STAGE6_BACKEND_URL)
  await call("Page.navigate", {url: front})
  let outcome
  for (let attempt = 0; attempt < 80; attempt++) {
    const {result} = await call("Runtime.evaluate", {
      expression: "JSON.stringify([document.querySelector('#proof')?.textContent, document.querySelector('#proof')?.dataset.backend])",
      returnByValue: true
    })
    outcome = JSON.parse(result.value ?? "[]")
    if (outcome[0] === "Persisted rows: 1" && outcome[1] === env.STAGE6_BACKEND_PID) break
    await new Promise(resolve => setTimeout(resolve, 150))
  }
  if (outcome[0] !== "Persisted rows: 1" || outcome[1] !== env.STAGE6_BACKEND_PID ||
      !responses.some(row => row.status === 200 && row.url === env.STAGE6_BACKEND_URL + "/state")) {
    throw Error("Browser did not render the managed backend response")
  }
  const screenshot = Buffer.from((await call("Page.captureScreenshot")).data, "base64")
  const output = env.STAGE6_CYCLE_OUTPUT
  const services = Object.fromEntries(["backend", "frontend", "browser"].map(role =>
    [role, {address: env["STAGE6_" + role.toUpperCase() + "_URL"],
            pid: Number(env["STAGE6_" + role.toUpperCase() + "_PID"])}]))
  const trace = {runId: env.STAGE6_RUN_ID, sourceCommit: env.STAGE6_SOURCE_SHA, cycle: 1, services}
  await writeFile(join(output, "screen.png"), screenshot)
  await writeFile(join(output, "browser.json"), JSON.stringify({...trace, observations: [outcome],
    browserVersion: version.Browser, screenshotSha256: createHash("sha256").update(screenshot).digest("hex")}))
  await writeFile(join(output, "http.json"), JSON.stringify({...trace, observations: responses}))
  await writeFile(join(output, "assertions.json"), JSON.stringify({...trace,
    assertions: [{id: "browser-reads-managed-backend", status: "PASSED"}]}))
  console.log("Real browser rendered the isolated service response")
} finally {
  clearTimeout(timeout)
  socket.close()
}
'''

RESTART = r'''
import json
import os
from pathlib import Path
from urllib.request import urlopen

env = os.environ
cycle = int(env["STAGE6_CYCLE"])
address = env["STAGE6_BACKEND_URL"]
with urlopen(address + "/state") as response:
    observed = json.load(response)
assert observed == {"rows": cycle, "pid": int(env["STAGE6_BACKEND_PID"])}, observed
path = Path(env["STAGE6_DATABASE"])
stat = path.stat()
proof = {"runId": env["STAGE6_RUN_ID"], "sourceCommit": env["STAGE6_SOURCE_SHA"], "cycle": cycle,
         "services": {"backend": {"address": address, "pid": observed["pid"]}},
         "observations": [observed], "database": {"path": str(path.resolve()), "device": stat.st_dev, "inode": stat.st_ino}}
output = Path(env["STAGE6_CYCLE_OUTPUT"])
(output / "state.json").write_text(json.dumps(proof), encoding="utf-8")
proof["assertions"] = [{"id": "persisted-rows-" + str(cycle), "status": "PASSED"}]
(output / "assertions.json").write_text(json.dumps(proof), encoding="utf-8")
print("Verified persisted rows:", observed["rows"])
'''

BUILD_FRONT = r'''
import shutil
from pathlib import Path

target = Path("front-build")
target.mkdir()
shutil.copy2("index.html", target / "index.html")
'''


def initialize(root):
    source = root / "sample-source"
    tools = source / "scripts/acceptance"
    tools.mkdir(parents=True)
    gate.git(source, "init", "-q")
    gate.git(source, "config", "user.name", "Infrastructure Fixture")
    gate.git(source, "config", "user.email", "fixture@example.invalid")
    hashes = {}
    for name in stage6.PROTECTED_FILES:
        original = Path(__file__).with_name(name).read_bytes()
        (tools / name).write_bytes(original)
        hashes[f"scripts/acceptance/{name}"] = stage6.digest(original)
    (source / ".gitignore").write_text("/java-build/\n/front-build/\n", encoding="utf-8")
    gate.git(source, "-c", "core.autocrlf=false", "add", ".")
    gate.git(source, "commit", "-qm", "Pin sample infrastructure")
    baseline = gate.git(source, "rev-parse", "HEAD").stdout.strip()
    fixtures = {"Sample.java": JAVA, "index.html": HTML, "browser.mjs": BROWSER,
                "restart.py": RESTART, "build_front.py": BUILD_FRONT}
    for name, code in fixtures.items():
        (source / name).write_bytes(code.encode())
    gate.git(source, "-c", "core.autocrlf=false", "add", ".")
    gate.git(source, "commit", "-qm", "Isolated sample candidate")
    candidate = gate.git(source, "rev-parse", "HEAD").stdout.strip()
    pin = {"schemaVersion": 1, "commit": baseline, "files": hashes}
    stage6.verify_infrastructure(source, baseline, candidate, pin, baseline, Path(__file__).resolve().parent)
    return source, baseline, candidate, {name: capture.file_digest(source / name) for name in fixtures}


def definition_for(ident, fixtures):
    browser = ident == "STAGE6-BROWSER"
    suffix = "browser" if browser else "restart"
    builds = {"backend": {"argv": ["javac", "-d", f"java-build/{suffix}", "Sample.java"],
                          "cwd": ".", "artifact": f"java-build/{suffix}"}}
    services = {"backend": {"argv": ["java", "-cp", "{backendArtifact}", "Sample", "{backendPort}", "{database}"],
                            "readyPath": "/state"}}
    cycles = 1 if browser else 2
    outputs = {"ASSERTIONS": [f"cycle-{i}/assertions.json" for i in range(1, cycles + 1)]}
    if browser:
        builds["frontend"] = {"argv": ["python", "build_front.py"], "cwd": ".", "artifact": "front-build"}
        services["frontend"] = {"argv": ["python", "-m", "http.server", "{frontendPort}", "--bind",
                                         "127.0.0.1", "--directory", "{frontendArtifact}"], "readyPath": "/"}
        services["browser"] = {"argv": ["chrome", "--headless", "--disable-gpu", "--no-first-run",
                                        "--no-default-browser-check", "--disable-background-networking",
                                        "--remote-debugging-port={browserPort}",
                                        "--user-data-dir={browserProfile}", "about:blank"], "readyPath": "/json/version"}
        outputs.update(BROWSER_TRACE=["cycle-1/browser.json"], HTTP_SSE_TRACE=["cycle-1/http.json"],
                       SCREENSHOT=["cycle-1/screen.png"])
    else:
        outputs["STATE_TRACE"] = ["cycle-1/state.json", "cycle-2/state.json"]
    return {"argv": ["node", "browser.mjs"] if browser else ["python", "restart.py"], "cwd": ".",
            "outputs": outputs, "fixtures": fixtures, "runtime": {"cycles": cycles, "builds": builds, "services": services}}


def collect(source, root, request, tools, check_id):
    output = root / request["verificationId"].lower()
    if capture.execute(source, request, output, tools) != 0:
        raise ValueError(f"sample process failed, inspect {output}")
    metadata = output / "capture.json"
    recorded = gate.load_json(metadata)
    paths = [("COMMAND_METADATA", metadata), *[(item["kind"], Path(item["path"])) for item in recorded["reports"]]]
    runtime = recorded["runtime"]
    paths.extend(("COMMAND_LOG", Path(item["log"])) for item in recorded["steps"])
    paths.extend(("PROCESS_LOG", Path(item["command"]["log"])) for item in runtime["builds"].values())
    paths.extend(("PROCESS_LOG", Path(service["log"])) for cycle in runtime["cycles"] for service in cycle["services"].values())
    evidence = [{"id": f"{check_id}-{count:03}", "kind": kind, "path": str(path), "sha256": capture.file_digest(path),
                 "sourceCommits": [request["sourceCommit"]], "candidateCommit": request["candidateCommit"],
                 "checkIds": [check_id]} for count, (kind, path) in enumerate(paths, 1)]
    command = {"id": request["verificationId"] + "-run", "verificationId": request["verificationId"], "target": "candidate",
               "sourceCommit": request["sourceCommit"], "exitCode": recorded["exitCode"], "status": "PASSED",
               "command": " ".join(request["definition"]["argv"]), "startedAt": recorded["started"], "endedAt": recorded["ended"],
               "evidenceRefs": [item["id"] for item in evidence]}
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


def smoke(root, tools):
    if any(part.startswith("attempt-") for part in root.parts):
        raise ValueError("use a dedicated infrastructure directory")
    root.mkdir(parents=True)
    source, baseline, candidate, fixtures = initialize(root)
    manifest = {"stage": 6, "frozenAt": capture.now(), "candidateCommit": candidate, "baselineCommit": baseline,
                "checks": [], "verification": [], "conditions": [],
                "plans": {"development": {"sha256": fixtures["Sample.java"]}, "acceptance": {"sha256": fixtures["browser.mjs"]}}}
    identity = {"mode": "infrastructure", "attempt": 1, "runId": secrets.token_hex(16),
                "sessionId": "developer-infrastructure-selftest", "candidateCommit": candidate,
                "sourceCommit": candidate, "target": "candidate"}
    started = capture.now()
    evidence, commands, actual_checks = [], [], []
    for ident, check_id, cases in [
        ("STAGE6-BROWSER", "S6-04", ["browser-reads-managed-backend"]),
        ("STAGE6-JVM-RECOVERY", "S6-18", ["persisted-rows-1", "persisted-rows-2"]),
    ]:
        definition = definition_for(ident, fixtures)
        manifest["verification"].append({"id": ident, "target": "candidate", "required": True, "capture": definition})
        manifest["checks"].append({"id": check_id, "required": True, "applicability": "ALWAYS",
                                   "verificationIds": [ident], "assertions": {ident: cases}})
        paths, command = collect(source, root, {**identity, "verificationId": ident, "definition": definition}, tools, check_id)
        evidence.extend(paths)
        commands.append(command)
        actual_checks.append({"id": check_id, "required": True, "status": "PASSED",
                              "evidenceRefs": [item["id"] for item in paths]})
    index = {"schemaVersion": 1, "baselineCommit": baseline, "candidateCommit": candidate,
             "evidenceRoots": [str(root)], "evidence": evidence}
    capture.write_json(root / "sample-evidence-index.json", index)
    capture.write_json(root / "sample-configuration.json", manifest)
    manifest_hash = capture.file_digest(root / "sample-configuration.json")
    result = {"schemaVersion": 1, "stage": 6, "attempt": 1, "baselineCommit": baseline, "candidateCommit": candidate,
              "checkManifestSha256": manifest_hash, "planSha256": fixtures["Sample.java"],
              "acceptanceSha256": fixtures["browser.mjs"], "checks": actual_checks, "conditions": [], "issues": [],
              "commands": commands, "execution": {"runId": identity["runId"], "startedAt": started},
              "reviewer": {"role": "REVIEWER", "sessionId": identity["sessionId"], "attestedAt": capture.now()}}
    index_assets = gate.verify_index(index, baseline, candidate)
    table = "\n".join(f"| {entry['id']} | {entry['status']} |" for entry in actual_checks)
    count = gate.verify_review(manifest, result, table, index_assets, manifest_hash, 1)
    commands_checked, _ = stage6.verify_commands(manifest, result, index_assets, mode="infrastructure")
    negative = reject_changed_runtime(root, source, definition_for("STAGE6-JVM-RECOVERY", fixtures))
    negative.append(expect_rejection(lambda: stage6.verify_commands(manifest, result, index_assets),
                                     "capture differs from candidate"))
    capture.write_json(root / "infrastructure-sample-report.json", {
        "schemaVersion": 1, "mode": "infrastructure", "nextStageAllowed": False,
        "sampleValidation": "PASSED", "businessChecks": None, "checkedSampleCases": count,
        "checkedCommandRuns": commands_checked, "sourceCommit": candidate, "infrastructureFixtureCommit": baseline,
        "evidenceIndexSha256": capture.file_digest(root / "sample-evidence-index.json"),
        "runId": identity["runId"], "rejectedNegativeControls": negative,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--java", required=True, type=Path)
    parser.add_argument("--chrome", required=True, type=Path)
    parser.add_argument("--node", required=True, type=Path)
    parser.add_argument("--sqlite-jar", required=True, type=Path)
    args = parser.parse_args()
    os.environ["SAMPLE_SQLITE_JAR"] = str(args.sqlite_jar.resolve())
    java = args.java.resolve()
    javac = java.with_name("javac" + java.suffix)
    smoke(args.output.resolve(), {"java": str(java), "javac": str(javac), "chrome": str(args.chrome), "node": str(args.node)})
    print("Infrastructure sample passed; this report grants no stage admission.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
