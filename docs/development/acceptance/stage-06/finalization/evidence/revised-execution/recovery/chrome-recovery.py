"""Independent local Chrome, HTTP, SSE, JVM and SQLite recovery observations."""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
from secrets import token_hex
import subprocess
import sys
from threading import Lock, Thread
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


REVIEW = Path(__file__).resolve().parent
ROOT = REVIEW.parents[2]
sys.path.insert(0, str(ROOT / "scripts/acceptance"))

import capture_stage6 as capture
import stage6_product as product
from stage6_product_proxy import approved_product_route


ASSERTIONS = {
    "e2e-o": ("e2e-o-fault", "e2e-o-recovered"),
    "s6-38": ("s6-38-fault", "s6-38-recovered"),
}
HTTP = build_opener(ProxyHandler({}))
WINDOWLESS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def millis():
    return time.time_ns() // 1_000_000


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())


def until(check, label, seconds=25):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(.1)
    raise RuntimeError("Timed out waiting for " + label)


class Proxy:
    """Switch the local origin between two real backends without rewriting streams."""

    def __init__(self, dist):
        self.lock = Lock()
        self.upstream = self.cookie = None
        self.exchanges = {}
        self.transitions = []
        self.key = token_hex(24)
        wrapper = self

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=dist, **kwargs)

            def log_message(self, *_args):
                pass

            def do_GET(self):
                if self.path.startswith("/api/"):
                    self.forward()
                else:
                    super().do_GET()

            def do_POST(self):
                self.forward()

            def forward(self):
                if not approved_product_route(self.command, self.path, "device-restart-review"):
                    self.send_error(405)
                    return
                path = urlsplit(self.path).path
                stream = path.endswith("/stream")
                credential = self.headers.get("Cookie", "")
                auth = product.authority(wrapper.key, credential)
                with wrapper.lock:
                    upstream = wrapper.upstream
                    credential_current = wrapper.cookie == auth
                    ref = token_hex(12)
                    row = {"ref": ref, "method": self.command, "path": self.path, "started": millis(),
                           "upstream": None if upstream is None else upstream.address,
                           "pid": None if upstream is None else upstream.process.pid, "authority": auth}
                    wrapper.exchanges[ref] = row
                cursor = self.headers.get("Last-Event-ID")
                if cursor and cursor.isdigit():
                    row["lastEventId"] = int(cursor)
                if upstream is None or stream and not credential_current:
                    self.close_connection = True
                    row.update(closed=millis(), transport="connection withdrawn during JVM/auth handoff")
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 1024 * 1024:
                    self.send_error(400)
                    return
                payload = self.rfile.read(length) if length else None
                headers = {name: self.headers[name] for name in
                           ("Cookie", "Accept", "Content-Type", "Last-Event-ID", "Idempotency-Key")
                           if name in self.headers}
                connection = HTTPConnection("127.0.0.1", upstream.port, timeout=28)
                raw = bytearray()
                try:
                    connection.request(self.command, self.path, body=payload, headers=headers)
                    with connection.getresponse() as response:
                        row.update(status=response.status, mediaType=response.getheader("Content-Type", "").split(";")[0],
                                   received=millis())
                        if stream:
                            self.send_response(response.status)
                            self.send_header("Content-Type", response.getheader("Content-Type", "text/plain"))
                            self.send_header("X-Review-Exchange", ref)
                            self.end_headers()
                            while content := response.read1(65536):
                                if len(raw) + len(content) > product.LIMIT:
                                    raise ValueError("oversized observation")
                                raw.extend(content)
                                self.wfile.write(content)
                                self.wfile.flush()
                                row["raw"] = raw.decode("utf-8")
                        else:
                            body = response.read(product.LIMIT + 1)
                            if len(body) > product.LIMIT:
                                raise ValueError("oversized REST observation")
                            if path == "/api/auth/login" and response.status == 200:
                                identity = json.loads(body)["username"]
                                assert identity == product.DEVICE_OPERATOR
                                cookie = SimpleCookie(response.getheader("Set-Cookie"))
                                rotated = "JSESSIONID=" + cookie["JSESSIONID"].value
                                with wrapper.lock:
                                    assert wrapper.upstream is upstream
                                    wrapper.cookie = product.authority(wrapper.key, rotated)
                                row.update(user=identity, issuedAuthority=wrapper.cookie)
                            elif self.command == "POST" or path.endswith(("/auth/me", "/state", "/workbench")):
                                if body and row["mediaType"] == "application/json":
                                    row["body"] = json.loads(body)
                                if payload and self.command == "POST":
                                    row["requestBody"] = json.loads(payload)
                            self.send_response(response.status)
                            for name, value in response.getheaders():
                                if name.lower() in {"content-type", "set-cookie", "cache-control"}:
                                    self.send_header(name, value)
                            self.send_header("Content-Length", str(len(body)))
                            self.send_header("X-Review-Exchange", ref)
                            self.end_headers()
                            self.wfile.write(body)
                        row["transport"] = "backend response closed"
                except OSError as failed:
                    row["transport"] = type(failed).__name__
                    self.close_connection = True
                finally:
                    connection.close()
                    row["closed"] = millis()

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.origin = f"http://127.0.0.1:{self.http.server_port}"
        self.thread = Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def select(self, backend):
        with self.lock:
            self.upstream, self.cookie = backend, None
            self.transitions.append({"time": millis(), "pid": backend.process.pid if backend else None,
                                     "origin": backend.address if backend else None})

    def close(self):
        self.http.shutdown()
        self.thread.join()
        self.http.server_close()


class LabJvm(product.ManagedDeviceApi):
    def __init__(self, args, output, cycle, password, provider):
        self.port = capture.free_port()
        self.address = f"http://127.0.0.1:{self.port}"
        self.database = output / "isolated.sqlite"
        self.log = output / f"backend-{cycle}.log"
        with self.log.open("xb") as log:
            self.process = subprocess.Popen(
                [args.java, "-jar", str(args.jar), "--server.address=127.0.0.1", f"--server.port={self.port}",
                 f"--spring.datasource.url=jdbc:sqlite:{self.database.as_posix()}"],
                stdout=log, stderr=subprocess.STDOUT, creationflags=WINDOWLESS, cwd=output,
                env={**os.environ, "STUDIO_ADMIN_PASSWORD": password, "STUDIO_KNOWLEDGE_PROVIDER_CONFIG": str(provider),
                     "STUDIO_MODEL_KEY_FILE": str(output / "ephemeral-model-key")})
        try:
            capture.probe_service(self.process, self.port, "/api/auth/me", 401, 40)
            client, _cookie, self.authentication = product.device_operator_login(self.address, password, self.database)
            assert capture.owns_listener(self.process.pid, self.port)
        except BaseException:
            self.close()
            raise
        super().__init__(client, self.address, self.database)
        self.closed = None
        self.before_close = None

    def point(self, run):
        return product.reasoning_snapshot(self.client, self.address, self.database, run)

    def close(self):
        if self.process.poll() is not None:
            return
        hook = getattr(self, "before_close", None)
        self.before_close = None
        if hook:
            hook()
        self.process.kill()
        self.process.wait(15)
        self.closed = millis()


class Browser:
    def __init__(self, args, output, frontend, run):
        port = capture.free_port()
        debug = f"http://127.0.0.1:{port}"
        with (output / "chrome.log").open("xb") as log:
            self.chrome = subprocess.Popen(
                [args.chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-background-networking",
                 "--disable-features=ChromeWhatsNewUI", "--no-sandbox", f"--remote-debugging-port={port}",
                 f"--user-data-dir={output / 'private-chromium-profile'}", "about:blank"],
                stdout=log, stderr=subprocess.STDOUT, creationflags=WINDOWLESS)
        self.inspector = None
        try:
            def debug_ready():
                try:
                    with HTTP.open(debug + "/json/version", timeout=1) as response:
                        return json.load(response)
                except OSError:
                    return False
            self.version = until(debug_ready, "Chrome DevTools")
            assert capture.owns_listener(self.chrome.pid, port)
            with (output / "devtools.log").open("xb") as log:
                self.inspector = subprocess.Popen([args.node, str(REVIEW / "chrome-recovery.mjs"), debug, frontend, run],
                                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                                                  encoding="utf-8", creationflags=WINDOWLESS)
            ready = self.receive()
            assert ready["ready"]
            self.target = ready["target"]
        except BaseException:
            self.close()
            raise

    def receive(self):
        line = self.inspector.stdout.readline()
        if not line:
            raise RuntimeError("independent Chrome inspector disconnected")
        reply = json.loads(line)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply

    def action(self, op, **payload):
        self.inspector.stdin.write(json.dumps({"op": op, **payload}) + "\n")
        self.inspector.stdin.flush()
        return self.receive().get("result")

    def login(self, password):
        record = self.action("login", credentials={"username": product.DEVICE_OPERATOR, "password": password})
        assert record == {"status": 200, "identity": 200, "user": product.DEVICE_OPERATOR}
        return record

    def close(self):
        try:
            if self.chrome.poll() is None:
                self.chrome.terminate()
                self.chrome.wait(15)
        finally:
            if self.inspector and self.inspector.poll() is None:
                try:
                    self.inspector.stdin.write('{"op":"finish"}\n')
                    self.inspector.stdin.close()
                    self.inspector.wait(5)
                except (OSError, subprocess.TimeoutExpired):
                    self.inspector.kill()
                    self.inspector.wait(10)


def verify_handoff(case, before, reopened):
    """Require only attributable recovery audits at the live interruption boundary."""
    if case == "s6-38":
        assert before["events"] == reopened["events"]
        active, = before["sqliteRequests"]
        assert active["status"] == "COMPLETED" and active["lease_sequence"] is None
        assert any(row["eventType"] == "SUBTASK_COMPLETED" and row["agentId"] == "s6-action"
                   and row["payload"]["status"] == "SUCCEEDED" for row in before["events"])
        assert sum(row["type"] == "AUTO_ACTION" and row["dueTime"] == 2 and row["status"] == "PENDING"
                   for row in before["work"]) == 2
        return
    original = before["events"]
    assert original == reopened["events"][:len(original)]
    completed = {event["payload"]["taskId"] for event in original
                 if event["eventType"] in {"MASTER_TASK_COMPLETED", "SUBTASK_COMPLETED"}}
    end_kind = {"MASTER_TASK_STARTED": "MASTER_TASK_COMPLETED", "SUBTASK_DISPATCHED": "SUBTASK_COMPLETED"}
    interrupted = {(end_kind[event["eventType"]], event["agentId"], event["payload"]["taskId"])
                   for event in original if event["eventType"] in end_kind and event["payload"]["taskId"] not in completed}
    assert {entry[1] for entry in interrupted} == {"s6-master", "s6-action"}
    appended = reopened["events"][len(original):]
    assert len(appended) == len(interrupted) == 2
    for actual in appended:
        key = (actual["eventType"], actual["agentId"], actual["payload"]["taskId"])
        assert key in interrupted and actual["simulationTime"] == 1
        assert actual["payload"]["status"] == "CANCELLED"
        assert actual["payload"]["result"]["message"] == "Task cancelled after application restart"
        prior_receipts = [event["payload"] for event in original if event["eventType"] == "ACTION_TASK_RECEIPT"
                          and event["payload"].get("taskId") == key[2]]
        assert len(prior_receipts) == int(key[1] == "s6-action")
        assert actual["payload"]["result"]["receipts"] == prior_receipts
        interrupted.remove(key)
    old_request, = before["sqliteRequests"]
    reopened_request, = reopened["sqliteRequests"]
    assert old_request["request_id"] == reopened_request["request_id"] and old_request["status"] == "RUNNING"
    assert old_request["lease_sequence"] is not None and reopened_request["lease_sequence"] is None


def audit_pairs(run, before, after, browser, paths, first, second):
    route = f"/api/runs/{run}"
    streams = {ref: row for ref, row in paths.items() if row["path"].startswith(route + "/stream?") and row.get("status") == 200}
    frames = browser["frames"]
    cdp_streams = {request: info for request, info in browser["routes"].items()
                   if info.get("ref") in streams and info.get("status") == 200}
    latest = before["events"][-1]["sequence"]
    first_row, = {frame["request"] for frame in frames if frame["id"] == latest
                  and cdp_streams.get(frame["request"], {}).get("ref") in streams
                  and streams[cdp_streams[frame["request"]]["ref"]]["pid"] == first.process.pid}
    second_row, = {frame["request"] for frame in frames if frame["id"] == after["events"][-1]["sequence"]}
    old = streams[cdp_streams[first_row]["ref"]]
    new = streams[cdp_streams[second_row]["ref"]]
    assert old["pid"] == first.process.pid and new["pid"] == second.process.pid
    assert old["closed"] >= first.stop_requested and old["closed"] < new["received"]
    assert new["lastEventId"] == latest and new["authority"] != old["authority"]
    assert cdp_streams[first_row]["loader"] == cdp_streams[second_row]["loader"] == browser["navigation"][-1]["loader"]
    tail = after["events"][latest:]
    observed = [frame["journal"] for frame in frames if frame["request"] == second_row]
    assert observed == tail
    assert product.parse_device_stream(new["raw"]) == tail
    assert product.parse_device_stream(old["raw"])[-1] == before["events"][-1]
    assert all(row["runId"] == run for row in tail)
    for phase, upstream in ((old, first), (new, second)):
        identity, = [entry for entry in paths.values() if entry.get("user") == product.DEVICE_OPERATOR
                     and entry.get("issuedAuthority") == phase["authority"] and entry["pid"] == upstream.process.pid]
        assert identity["status"] == 200
    resumed, = [row for row in paths.values() if row["path"] == route + "/resume" and row.get("status") == 200]
    assert resumed["pid"] == second.process.pid and resumed["authority"] == new["authority"]
    assert resumed["body"]["id"] == run and resumed["body"]["version"] == 4
    return {"from": old["ref"], "to": new["ref"], "cursor": latest, "final": tail[-1]["sequence"],
            "replayed": len(tail), "nativeRequestIds": [first_row, second_row], "browserResume": resumed["ref"]}


def exercise(args):
    output = REVIEW / args.output
    output.mkdir()
    files = {"repoCommit": capture.gate.git(ROOT, "rev-parse", "HEAD").stdout.strip(),
             "jarSha256": digest(args.jar), "reviewDriverSha256": {"python": digest(Path(__file__)),
                                                                  "node": digest(REVIEW / "chrome-recovery.mjs")}}
    setup = {"fixtures": product.DEVICE_RUNTIME_FIXTURES}
    fixture = product.load_device_runtime(ROOT, setup)
    legacy_path = "review-fixtures/stage-06/device-resume-recovery.py"
    legacy_sha = digest(ROOT / legacy_path)
    boundary = product.load_pinned_recovery_module(ROOT, legacy_path, legacy_sha)
    password = token_hex(24)
    trace = {}
    with ExitStack() as stack:
        protocol = fixture.Protocol()
        stack.callback(protocol.close)
        provider = output / "local-provider.json"
        write(provider, protocol.config())
        first = LabJvm(args, output, 1, password, provider)
        stack.callback(first.close)
        proxy = Proxy(args.dist)
        stack.callback(proxy.close)
        proxy.select(first)
        scene = fixture.seed(first, protocol)["active"]
        control_run = fixture.start(first, scene)
        _, candidate = fixture.wait_for_approval(first, control_run, protocol)
        fixture.approve(first, control_run, candidate)
        fixture.settle_request(first, control_run, protocol, True)
        fixture.evaluate(first, control_run, protocol, "protected")
        control = first.point(control_run)
        run = fixture.start(first, scene)
        waiting, candidate = fixture.wait_for_approval(first, run, protocol)
        assert run != control_run
        browser = Browser(args, output, proxy.origin, run)
        stack.callback(browser.close)
        browser.action("navigate", path="/")
        login_first = browser.login(password)
        browser.action("navigate", path="/?independent-review=1#/studio")
        browser.action("pick-run")
        browser.action("version", version=2)
        browser.action("click", names=["审查候选 " + candidate, "Review candidate " + candidate])
        browser.action("candidate", name=fixture.SOURCE["name"])
        preview = browser.action("dom")
        assert preview["candidate"] == fixture.SOURCE["name"]
        browser.action("click", names=["批准导入", "Approve import"])
        browser.action("version", version=3)
        online_approved = first.point(run)
        assert len(online_approved["receipts"]) == 2 and online_approved["state"]["simulationTime"] == 1
        identity_before = capture.database_identity(first.database)

        def on_stop():
            handoff = first.point(run)
            browser.action("tail", sequence=handoff["events"][-1]["sequence"])
            browser.action("version", version=4)
            browser.action("object", object="C")
            browser.action("screenshot", path=str(output / "at-fault.png"))
            trace["before"] = handoff
            trace["domBefore"] = browser.action("dom")
            first.stop_requested = millis()
            proxy.select(None)
        first.before_close = on_stop
        if args.case == "e2e-o":
            reached, _queue = boundary.stop_after_committed_activation(first, fixture, protocol, run)
        else:
            reached, _queue = boundary.completed_t1_handoff(first, fixture, protocol, run)
        assert reached["run"] == run and trace["before"]["state"]["version"] == 4 and first.closed
        second = LabJvm(args, output, 2, password, provider)
        stack.callback(second.close)
        identity_after = capture.database_identity(second.database)
        assert identity_after == identity_before and second.process.pid != first.process.pid
        reopened = second.point(run)
        assert all(reopened[key] == trace["before"][key] for key in ("state", "work", "receipts"))
        verify_handoff(args.case, trace["before"], reopened)
        proxy.select(second)
        login_second = browser.login(password)
        browser.action("after-restart")
        if args.case == "e2e-o":
            protocol.browser_evaluation = True
            protocol.script(second, run, "activate", [("generate_response", {"response": fixture.APPROVAL.REPORT})])
        else:
            fixture.evaluate_script(protocol, second, run)
        resume = browser.action("resume")
        assert resume["status"] == 200 and resume["body"]["status"] == "RUNNING"
        until(lambda: any(row["eventType"] == "OBJECTIVE_REVIEWED" for row in second.call("GET", f"/runs/{run}/events")),
              "the original run's committed T3 review")
        final = second.point(run)
        assert product.device_recovery_effects(final) == product.device_recovery_effects(control)
        assert all(final["state"][key] == control["state"][key] for key in ("simulationTime", "version", "entities", "relations"))
        assert final["state"]["version"] == 6 and final["state"]["simulationTime"] == 3
        assert len(final["sqliteRequests"]) == 1 and final["sqliteRequests"][0]["status"] == "COMPLETED"
        assert final["sqliteRequests"][0]["request_id"] == trace["before"]["sqliteRequests"][0]["request_id"]
        assert final["sqliteRequests"][0]["lease_sequence"] is None
        assert not protocol.commands and not protocol.violations
        browser.action("tail", sequence=final["events"][-1]["sequence"])
        browser.action("version", version=6)
        browser.action("object", object="C")
        browser.action("screenshot", path=str(output / "after-recovery.png"))
        dom = browser.action("dom")
        assert dom["run"] == trace["domBefore"]["run"] == run and dom["object"] == trace["domBefore"]["object"]
        cdp = browser.action("trace")
        assert cdp["target"] == browser.target
        assert browser.chrome.poll() is None
        writes = [item for item in proxy.exchanges.values()
                  if item["path"] == f"/api/runs/{run}/knowledge/imports" and item.get("status") == 200]
        assert len(writes) == 1 and writes[0]["requestBody"] == {"candidateId": candidate}
        write(output / "chrome-cdp.json", cdp)
        write(output / "http-proxy.json", {"routes": proxy.exchanges, "switches": proxy.transitions})
        linked = audit_pairs(run, trace["before"], final, cdp, proxy.exchanges, first, second)
        write(output / "recovery-observations.json", {
            **files, "case": args.case, "assertionsReviewed": ASSERTIONS[args.case], "run": run,
            "isolatedSqliteBeforeAndAfter": identity_after, "chromePid": browser.chrome.pid, "chromeTarget": browser.target,
            "firstJvm": {"pid": first.process.pid, "address": first.address, "stopped": first.closed,
                         "exitCode": first.process.returncode},
            "secondJvm": {"pid": second.process.pid, "address": second.address},
            "browserSession": [login_first, login_second], "beforeApproval": waiting, "preview": preview,
            "before": trace["before"], "domBefore": trace["domBefore"], "reopened": reopened,
            "after": final, "domAfter": dom, "noFaultControl": control, "sse": linked,
            "fixture": {"path": legacy_path, "sha256": legacy_sha, "runtimeSources": setup["fixtures"]},
        })
        print(json.dumps({"case": args.case, "run": run, "jvms": [first.process.pid, second.process.pid],
                          "chrome": browser.chrome.pid, "eventSource": linked, "assertions": ASSERTIONS[args.case]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True, choices=ASSERTIONS)
    parser.add_argument("--output", required=True)
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", required=True, type=lambda value: Path(value).resolve(strict=True))
    parser.add_argument("--dist", required=True, type=lambda value: Path(value).resolve(strict=True))
    parser.add_argument("--node", required=True)
    parser.add_argument("--chrome", required=True)
    if not __debug__:
        raise RuntimeError("independent proof assertions must remain enabled")
    exercise(parser.parse_args())
