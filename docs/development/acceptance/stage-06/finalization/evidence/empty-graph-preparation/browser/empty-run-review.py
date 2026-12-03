"""Inspect both frozen empty workbench scenes using the actual product and a clean local JVM."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import urllib.error
import urllib.request

CASES = ("s6-11-observed", "s6-34-i18n-keyboard-and-errors")
WORLD = {
    "name": "Frozen empty workbench input", "domainCode": "information", "entityTypes": ["PERSON"],
    "relationTypes": [], "entities": [], "relations": [], "version": 0,
}
NATIVE_FIELDS = {"simulation_run": "id",
                 "simulation_snapshot": "run_id", "simulation_event": "run_id", "simulation_command": "run_id",
                 "simulation_task": "run_id", "simulation_agent_request": "run_id", "simulation_work_item": "run_id",
                 "simulation_scheduled_event": "run_id", "simulation_action_receipt": "run_id",
                 "simulation_knowledge_candidate": "run_id", "simulation_knowledge_import": "run_id",
                 "simulation_knowledge_revocation": "run_id", "simulation_agent_request_source": "run_id",
                 "simulation_usage": "run_id", "simulation_reasoning_round": "run_id",
                 "simulation_reasoning_action": "run_id"}


def module(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def save(folder, name, value):
    (folder / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_product_body(product, route):
    with product.client.open(product.address + "/api" + route, timeout=15) as response:
        raw = response.read()
        return {"status": response.status, "rawUtf8": raw.decode("utf-8"), "sha256": hashlib.sha256(raw).hexdigest(),
                "contentType": response.headers.get("Content-Type"), "body": json.loads(raw)}


def sse_origin(product, run):
    with product.client.open(product.address + f"/api/runs/{run}/stream?after=0", timeout=8) as response:
        assert response.status == 200 and "text/event-stream" in response.headers["Content-Type"]
        block = []
        for _ in range(35):
            line = response.readline()
            if not line:
                break
            block.append(line)
            if line == b"\n" and any(part.startswith(b"data:") for part in block):
                break
        raw = b"".join(block)
        decoded = dict(line.decode("utf-8").strip().split(":", 1) for line in block if b":" in line)
        assert decoded["event"] == "simulation"
        return {"status": response.status, "rawBase64": base64.b64encode(raw).decode("ascii"),
                "sha256": hashlib.sha256(raw).hexdigest(), "eventId": decoded["id"],
                "event": json.loads(decoded["data"])}


def snapshot(product, run):
    uri = product.database.as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=10) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        tables = {}
        for table, field in NATIVE_FIELDS.items():
            if table not in names:
                continue
            result = db.execute(f"SELECT * FROM {table} WHERE {field}=? ORDER BY rowid", (run,))
            cols = [col[0] for col in result.description]
            tables[table] = [dict(zip(cols, row)) for row in result]
        counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                  for table in ["model_config", "world_definition", "scenario", "simulation_run"] if table in names}
        return {"tables": tables, "instanceCounts": counts}


def check_point(run, http, durable):
    state = http["state"]["body"]
    assert [state["runId"], state["simulationTime"], state["version"], state["entities"], state["relations"]] == [
        run, 0, 0, [], []]
    assert http["replay"]["body"] == state
    assert http["run"]["body"]["status"] == "READ_ONLY"
    assert http["agents"]["body"] == http["tasks"]["body"] == http["requests"]["body"] == []
    assert http["scheduling"]["body"]["simulationTime"] == 0
    assert http["scheduling"]["body"].get("work", []) == []
    db = durable["tables"]
    assert json.loads(db["simulation_run"][0]["state_json"]) == state
    assert json.loads(db["simulation_snapshot"][0]["state_json"]) == state
    assert len(db["simulation_snapshot"]) == 1 and db["simulation_snapshot"][0]["version"] == 0
    public = http["events"]["body"]
    actual = [(row["sequence_no"], row["event_type"], row["simulation_time"],
               row["agent_id"], json.loads(row["payload_json"])) for row in db["simulation_event"]]
    assert [(row["sequence"], row["eventType"], row["simulationTime"], row.get("agentId"), row["payload"])
            for row in public] == actual
    assert [(row["runId"], row["sequence"], row["eventType"], row["simulationTime"]) for row in public] == [
        (run, 1, "RUN_STARTED", 0)]
    assert all(row["eventType"] not in {"MODEL_REQUESTED", "ACTION_ACCEPTED", "WORLD_STATE_CHANGED", "WORLD_EXPANDED",
                                       "REASONING_REQUEST_ENQUEUED", "SIMULATION_EVENT_SCHEDULED"} for row in public)
    assert all(not value for name, value in db.items() if name not in {
        "simulation_run", "simulation_snapshot", "simulation_event", "simulation_usage"})
    assert all(row["requests"] == row["reserved_tokens"] == 0 for row in db.get("simulation_usage", []))
    assert durable["instanceCounts"].get("model_config") == 0


def sample(product, run):
    path = f"/runs/{run}"
    return {key: parse_product_body(product, path + value) for key, value in {
        "run": "", "state": "/state", "replay": "/replay?sequence=0", "events": "/events",
        "agents": "/agents", "tasks": "/tasks", "requests": "/reasoning-requests", "scheduling": "/scheduling"}.items()}


def execute(args, folder):
    root = args.repo.resolve()
    helper = module("empty_recovery_helper", root / "docs/development/acceptance/stage-06/6a/fixtures/jvm-request-recovery.py")
    browser = module("empty_browser_helper", root / "review-fixtures/stage-06/workbench-browser.py")
    product = helper.Product(args.java, args.jar.resolve(strict=True), folder, 1)
    services = []
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        port, debug_port = helper.free_port(), helper.free_port()
        frontend, debug = f"http://127.0.0.1:{port}", f"http://127.0.0.1:{debug_port}"
        preview = {"configFile": False, "build": {"outDir": str(args.dist.resolve(strict=True))},
                   "preview": {"host": "127.0.0.1", "port": port, "strictPort": True,
                               "proxy": {"/api": product.address}}}
        with (folder / "frontend.log").open("wb") as log:
            services.append(subprocess.Popen(
                ["node", "--input-type=module", "-e",
                 "import {preview} from 'vite'; await preview(" + json.dumps(preview) + ")"],
                cwd=root / "frontend", stdout=log, stderr=subprocess.STDOUT, creationflags=no_window))
        browser.wait_http(frontend, services[-1])
        with (folder / "chromium.log").open("wb") as log:
            services.append(subprocess.Popen(
                [args.browser, "--headless=new", "--disable-gpu", "--disable-background-networking", "--no-first-run",
                 "--no-default-browser-check", "--no-sandbox", f"--remote-debugging-port={debug_port}",
                 f"--user-data-dir={folder / 'isolated-chromium-profile'}", "about:blank"],
                stdout=log, stderr=subprocess.STDOUT, creationflags=no_window))
        browser.wait_http(debug + "/json/version", services[-1])
        jar = next(handler.cookiejar for handler in product.client.handlers if hasattr(handler, "cookiejar"))
        session = next(cookie for cookie in jar if cookie.name == "JSESSIONID")
        results = []
        for ident in CASES:
            scene = folder / ident
            scene.mkdir()
            world_input = {**WORLD, "name": WORLD["name"] + " " + ident}
            world = product.call("POST", "/worlds", world_input)
            scenario_input = {"name": "Legacy empty " + ident, "worldId": world["id"],
                              "agents": [], "maxSteps": 3, "maxEvents": 30}
            save(scene, "seed-request.json", {"world": world_input, "scenario": scenario_input})
            scenario = product.call("POST", "/scenarios", scenario_input)
            if args.via_workspace and ident == CASES[0]:
                env = {**os.environ, "S6_EMPTY_CDP": debug, "S6_EMPTY_FRONTEND": frontend,
                       "S6_EMPTY_SESSION": session.value, "S6_EMPTY_OUTPUT": str(scene),
                       "S6_EMPTY_SCENARIO_ID": scenario["id"], "S6_EMPTY_SCENARIO_NAME": scenario["name"]}
                with (scene / "workspace-create.log").open("wb") as log:
                    subprocess.run(["node", str(Path(__file__).with_name("empty-workspace-create.mjs"))],
                                   env=env, stdout=log, stderr=subprocess.STDOUT, timeout=45, check=True,
                                   creationflags=no_window)
                creation = json.loads((scene / "workspace-create.json").read_text(encoding="utf-8"))
                created = json.loads(creation["creationResponseRaw"])
            else:
                created = product.call("POST", f"/scenarios/{scenario['id']}/runs", {})
            run = created["id"]
            save(scene, "seed-response.json", {"world": world, "scenario": scenario, "run": created})
            before_http, before_sql = sample(product, run), snapshot(product, run)
            save(scene, "before-http.json", before_http)
            save(scene, "before-sqlite.json", before_sql)
            check_point(run, before_http, before_sql)
            native = sse_origin(product, run)
            assert native["event"] == before_http["events"]["body"][0]
            save(scene, "origin-sse.json", native)
            env = {**os.environ, "S6_EMPTY_CDP": debug, "S6_EMPTY_FRONTEND": frontend, "S6_EMPTY_RUN": run,
                   "S6_EMPTY_SCENE": ident, "S6_EMPTY_SESSION": session.value, "S6_EMPTY_OUTPUT": str(scene),
                   "S6_EMPTY_SEQUENCE": str(before_http["events"]["body"][-1]["sequence"])}
            with (scene / "browser-command.log").open("wb") as log:
                closure = subprocess.run(["node", str(Path(__file__).with_name("empty-run-browser.mjs"))],
                                         env=env, stdout=log, stderr=subprocess.STDOUT, timeout=65,
                                         creationflags=no_window)
            after_http, after_sql = sample(product, run), snapshot(product, run)
            save(scene, "after-http.json", after_http)
            save(scene, "after-sqlite.json", after_sql)
            check_point(run, after_http, after_sql)
            assert {key: item["body"] for key, item in before_http.items()} == {
                key: item["body"] for key, item in after_http.items()}
            assert before_sql == after_sql
            evidence = json.loads((scene / "browser-evidence.json").read_text(encoding="utf-8"))
            assert not closure.returncode, (ident, closure.returncode, evidence.get("failure"))
            assert evidence["run"] == run and evidence["scene"] == ident
            assert evidence["native"]["event"] == native["event"]
            results.append({"assertionId": ident, "runId": run, "browserExitCode": closure.returncode,
                            "eventTypes": [event["eventType"] for event in after_http["events"]["body"]],
                            "time": 0, "version": 0, "browserVersion": evidence["browserVersion"],
                            "originSseSha256": native["sha256"], "httpSQLiteUnchanged": True})
        assert len({row["runId"] for row in results}) == len(CASES)
        save(folder, "result.json", {"mode": "INDEPENDENT_ACTUAL_PRODUCT_VALIDATION", "productGit": args.git,
             "jarSha256": hashlib.sha256(args.jar.read_bytes()).hexdigest(), "results": results})
    finally:
        for service in reversed(services):
            if service.poll() is None:
                service.terminate()
                service.wait(10)
        product.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--browser", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--git", required=True)
    parser.add_argument("--via-workspace", action="store_true")
    args = parser.parse_args()
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    execute(args, folder)
