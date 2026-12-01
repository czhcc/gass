"""Exercise the real GASS API in two successive JVMs against one isolated SQLite file."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import http.cookiejar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sqlite3
import subprocess
import threading
import time
import urllib.error
import urllib.request


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Product:
    def __init__(self, java, jar, work, number):
        self.work = work
        self.database = work / "recovery.db"
        self.address = f"http://127.0.0.1:{free_port()}"
        self.client = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        port = self.address.rsplit(":", 1)[-1]
        with (work / f"jvm-{number}.log").open("wb") as log:
            self.process = subprocess.Popen(
                [
                    java, "-jar", str(jar), f"--server.port={port}",
                    f"--spring.datasource.url=jdbc:sqlite:{self.database.as_posix()}",
                ],
                cwd=work, stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        stop = time.monotonic() + 45
        try:
            while time.monotonic() < stop and self.process.poll() is None:
                try:
                    self.call("POST", "/auth/login", {"username": "admin", "password": "123456"})
                    return
                except (OSError, AssertionError):
                    time.sleep(0.4)
            raise RuntimeError(f"JVM {number} failed startup, inspect log")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(15)

    def call(self, method, path, body=None, *, key=None, status=200):
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        request = urllib.request.Request(
            self.address + "/api" + path,
            data=None if body is None else json.dumps(body).encode(),
            headers=headers, method=method,
        )
        try:
            result = self.client.open(request, timeout=25)
        except urllib.error.HTTPError as failure:
            result = failure
        with result:
            payload = result.read()
            assert result.status == status, (method, path, result.status, payload.decode())
        return json.loads(payload) if payload else None

    def step(self, run, key, status=200):
        return self.call("POST", f"/runs/{run}/step", key=key, status=status)

    def rows(self, sql, parameters=()):
        with sqlite3.connect(self.database, timeout=10) as connection:
            return connection.execute(sql, parameters).fetchall()

    def checkpoint(self, run):
        requests = self.call("GET", f"/runs/{run}/reasoning-requests")
        events = self.rows(
            "SELECT sequence_no,event_type,simulation_time,payload_json FROM simulation_event "
            "WHERE run_id=? ORDER BY sequence_no",
            (run,),
        )
        receipts = []
        for sequence, event, clock, payload in events:
            if event == "ACTION_ACCEPTED":
                data = json.loads(payload)
                receipts.append({
                    "sequence": sequence, "action": data["actionType"], "origin": data["actionOrigin"],
                    "outputVersion": data.get("outputVersion"), "simulationTime": clock,
                })
        state = json.loads(self.rows("SELECT state_json FROM simulation_run WHERE id=?", (run,))[0][0])
        return {
            "run": run, "time": state["simulationTime"], "version": state["version"],
            "state": state["entities"], "requests": requests, "receipts": receipts,
            "events": [
                {"sequence": sequence, "eventType": event, "simulationTime": clock, "payload": json.loads(payload)}
                for sequence, event, clock, payload in events
            ],
        }


def action(name, required, value):
    return {
        "actionType": name, "nameZh": name, "nameEn": name, "description": name,
        "parametersSchema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        "preconditions": [], "effect": "CUSTOM",
        "program": {
            "version": 1,
            "conditions": [{"expression": f"target.properties.status == '{required}'",
                            "messageZh": "State changed", "messageEn": "State changed"}],
            "operations": [{"op": "SET_PROPERTY",
                            "arguments": {"object": "target.id", "property": "'status'", "value": f"'{value}'"}}],
            "parameterOptions": {},
        },
    }


def seed(product, model=None):
    mock = model or product.call("POST", "/models/mock", {})["id"]
    world = product.call("POST", "/worlds", {
        "name": "Isolated request checkpoint fixture", "domainCode": "information",
        "entityTypes": ["DEVICE"], "relationTypes": [],
        "version": 0,
        "entities": [{"id": "A", "type": "DEVICE", "name": "Device A", "properties": {"status": "NORMAL"}}],
        "relations": [],
        "ontology": {"version": 3, "types": [{"targetKind": "ENTITY", "type": "DEVICE", "actions": [
            action("FAIL_DEVICE", "NORMAL", "FAILED"), action("RESET_DEVICE", "FAILED", "NORMAL"),
        ]}]},
    })["id"]
    rule = product.call("POST", "/rules", {
        "worldId": world, "name": "Reassess failure", "scope": "WORLD", "priority": 10,
        "trigger": {"eventType": "PROPERTY_CHANGED", "objectType": "DEVICE", "property": "status"},
        "conditionExpression": "event.newValue == 'FAILED'", "actions": [], "responseType": "REQUEST_AGENT",
        "grant": {"visibleEntityIds": ["A"], "allowedActions": ["RESET_DEVICE"], "targetTypes": []},
        "agentRequest": {"targetAgentId": "master", "objective": "Restore device A",
                         "scopeIds": ["A"], "allowedActions": ["RESET_DEVICE"], "delayTicks": 1},
    })["id"]
    product.call("POST", f"/rules/{rule}/publish", {})
    profiles = [
        ("master", "MASTER", "coordinate", ["operator"], []),
        ("operator", "ACTION", "operate", ["graph_metrics"], ["FAIL_DEVICE", "RESET_DEVICE"]),
    ]
    return product.call("POST", "/scenarios", {
        "name": "Isolated checkpoint fixture", "worldId": world, "maxSteps": 8, "maxEvents": 200,
        "scheduling": {"contractVersion": 1, "mode": "EVENT_DRIVEN", "timeUnit": "TICK", "maxWorkPerTime": 30},
        "ruleIds": [rule],
        "agents": [
            {"id": role, "name": role, "goal": "Inspect device A", "modelId": mock, "maxDecisions": 8,
             "allowedActions": allowed, "visibleEntityIds": ["A"],
             "runtime": {"role": kind, "toolName": tool, "description": tool, "tools": tools}}
            for role, kind, tool, tools, allowed in profiles
        ],
        "team": {
            "rootAgentId": "master", "maxDelegationsPerRound": 5, "maxActionsPerRound": 4,
            "inputActions": {},
            "conditions": [{"id": "restored", "nameZh": "Restored", "nameEn": "Restored", "expression": "false"}],
            "mockRules": [{"actionType": "RESET_DEVICE", "whenExpression": "true"}],
        },
    })["id"]


FAULTS = {
    "before-enqueue": ("simulation_agent_request", "1=1"),
    "before-claim": (None, None),
    "before-model": ("simulation_task", "1=1"),
    "after-action": ("simulation_event", "NEW.event_type='MASTER_TASK_COMPLETED'"),
}


class DelayedModel:
    def __init__(self):
        self.arrived = threading.Event()
        self.release = threading.Event()
        self.armed = False
        self.max_tokens_observed = []
        fixture = self

        class Protocol(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fixture.max_tokens_observed.append(body.get("max_tokens"))
                if fixture.armed:
                    fixture.armed = False
                    fixture.arrived.set()
                    fixture.release.wait(30)
                content = json.dumps({
                    "summary": "Local deterministic review", "findings": [], "nextTasks": [],
                })
                payload = json.dumps({
                    "id": "local-fixture", "object": "chat.completion", "created": 1, "model": "fixture",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": content}}],
                }).encode()
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except OSError:
                    pass  # The interrupted client closed its transport.

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Protocol)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def configure(self, product):
        return product.call("POST", "/models", {
            "name": "Loopback timing fixture", "baseUrl": f"http://127.0.0.1:{self.server.server_port}/v1",
            "modelName": "fixture", "temperature": 0, "maxTokens": 8192,
            "timeoutSeconds": 25, "concurrency": 1,
        })["id"]

    def arm(self):
        self.arrived.clear()
        self.release.clear()
        self.armed = True

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


def start_failed_device(product, scenario):
    run = product.call("POST", f"/scenarios/{scenario}/runs", {})["id"]
    product.call(
        "POST", f"/runs/{run}/actions", {
            "agentId": "operator", "expectedVersion": 0, "decision": {
                "actionType": "FAIL_DEVICE", "targetId": "A", "parameters": {},
                "reason": "Fault injection fixture", "targetKind": "ENTITY",
            },
        }, key="fail-device",
    )
    return run


def run_fixture(java, jar, work):
    delayed = DelayedModel()
    try:
        return run_product_restarts(java, jar, work, delayed)
    finally:
        delayed.close()


def run_product_restarts(java, jar, work, delayed):
    first = Product(java, jar, work, 1)
    before = {}
    first_pid = first.process.pid
    try:
        scenario = seed(first)
        for index, (case, (table, predicate)) in enumerate(FAULTS.items()):
            run = start_failed_device(first, scenario)
            if case != "before-enqueue":
                first.step(run, "enqueue")
            if table:
                first.rows(
                    f"CREATE TRIGGER injected_{index} BEFORE INSERT ON {table} "
                    f"WHEN NEW.run_id='{run}' AND {predicate} "
                    "BEGIN SELECT RAISE(ABORT,'injected checkpoint'); END"
                )
                first.step(run, "fault", status=500)
            before[case] = first.checkpoint(run)
            observed = before[case]
            if case == "before-enqueue":
                assert (observed["time"], observed["version"], observed["requests"]) == (0, 1, []), observed
            elif case == "before-claim":
                assert (observed["time"], observed["version"]) == (0, 1), observed
                assert observed["requests"][0]["status"] == "PENDING", observed
            elif case == "before-model":
                assert (observed["time"], observed["version"]) == (1, 1), observed
                assert observed["requests"][0]["status"] == "RUNNING", observed
                assert not any(event["eventType"] == "MODEL_REQUESTED" for event in observed["events"]), observed
            else:
                assert (observed["time"], observed["version"]) == (1, 2), observed
                assert observed["requests"][0]["status"] == "RUNNING", observed

        timing = seed(first, delayed.configure(first))
        run = start_failed_device(first, timing)
        first.step(run, "enqueue")
        with ThreadPoolExecutor(max_workers=1) as client:
            delayed.arm()
            pending = client.submit(first.step, run, "pause-during-model")
            try:
                assert delayed.arrived.wait(8), "local protocol never observed a model request"
                first.call("POST", f"/runs/{run}/pause", {})
            finally:
                delayed.release.set()
            pending.result(10)
        paused = first.checkpoint(run)
        assert (paused["time"], paused["version"]) == (1, 1), paused
        assert paused["requests"][0]["status"] == "RUNNING", paused
        first.step(run, "pause-during-model")
        continued = first.checkpoint(run)
        assert continued["requests"][0]["status"] == "COMPLETED", continued
        assert continued["requests"][0]["requestId"] == paused["requests"][0]["requestId"], continued

        run = start_failed_device(first, timing)
        first.step(run, "enqueue")
        with ThreadPoolExecutor(max_workers=1) as client:
            delayed.arm()
            pending = client.submit(first.step, run, "restart-during-model")
            try:
                assert delayed.arrived.wait(8), "local protocol never observed the interrupted call"
                first.call("POST", f"/scenarios/{timing}/runs", {})
                before["during-model"] = first.checkpoint(run)
                first.close()
            finally:
                delayed.release.set()
            try:
                pending.result(10)
            except OSError:
                pass
            else:
                raise AssertionError("The sleeping model call unexpectedly completed before the JVM stopped")
    finally:
        first.close()

    with sqlite3.connect(first.database) as connection:
        for index in range(len(FAULTS)):
            connection.execute(f"DROP TRIGGER IF EXISTS injected_{index}")
    second = Product(java, jar, work, 2)
    try:
        assert second.process.pid != first_pid
        result = {"firstPid": first_pid, "secondPid": second.process.pid,
                  "cases": {"pause-during-model": {"paused": paused, "continued": continued}}}
        for case, interrupted in before.items():
            run = interrupted["run"]
            if case == "before-enqueue":
                second.step(run, "fault")
                second.step(run, "finish")
            elif case == "during-model":
                second.step(run, "restart-during-model")
            else:
                second.step(run, "fault")
            resumed = second.checkpoint(run)
            final_version = 1 if case == "during-model" else 2
            assert (resumed["time"], resumed["version"]) == (1, final_version), resumed
            actions = ["FAIL_DEVICE"] if case == "during-model" else ["FAIL_DEVICE", "RESET_DEVICE"]
            assert [item["action"] for item in resumed["receipts"]] == actions, resumed
            request = resumed["requests"][0]
            assert request["status"] == "COMPLETED" and len(resumed["requests"]) == 1, resumed
            if interrupted["requests"]:
                assert request["requestId"] == interrupted["requests"][0]["requestId"], resumed
                assert request["sources"] == interrupted["requests"][0]["sources"], resumed
            expected_status = "FAILED" if case == "during-model" else "NORMAL"
            assert resumed["state"][0]["properties"]["status"] == expected_status, resumed
            result["cases"][case] = {"beforeRestart": interrupted, "afterRestart": resumed}
        assert delayed.max_tokens_observed and all(value == 4096 for value in delayed.max_tokens_observed)
        result["localProtocolMaxOutputTokens"] = delayed.max_tokens_observed
        return result
    finally:
        second.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    report = run_fixture(args.java, args.jar.resolve(strict=True), destination)
    (destination / "request-recovery.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Real JVM restart verified:", ", ".join(report["cases"]))
