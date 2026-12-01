import contextlib
import datetime as dt
import http.cookiejar
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).parent
JAVA = os.environ["GASS_REVIEW_JAVA"]
TIMING = {"createdAt", "updatedAt", "startedAt", "endedAt", "completedAt", "finishedAt",
          "activeRuntimeMs", "runtimeMs", "elapsedMs", "activeMillis", "durationMs", "queueWaitMs", "modelTimeMs"}
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
PHASES = ["information", "branch", "bank"]


def now():
    return dt.datetime.now().astimezone().isoformat()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def tcp_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class App:
    def __init__(self, version, case, db):
        self.cwd = ROOT / version
        self.url = f"http://127.0.0.1:{0 if case == 'candidate-reopen' else tcp_port()}"
        self.session = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        reports = ROOT / "baseline" / "backend" / "bootstart" / "target" / "surefire-reports"
        tree = ET.parse(sorted(reports.glob("TEST-*.xml"))[0])
        cp = tree.find("./properties/property[@name='java.class.path']").get("value")
        cp = cp.replace(str(ROOT / "baseline" / "backend"), str(self.cwd / "backend"))
        self.args = [JAVA, f"@{case}-app-arguments.txt"]
        self.out = ROOT / f"{case}-server.log"
        env = os.environ.copy()
        env["STUDIO_ADMIN_PASSWORD"] = os.environ["REVIEWER_FIXTURE_PASSWORD"]
        env["STUDIO_ADMIN_USERNAME"] = "admin"
        self.env = env
        options = [
            "-Dfile.encoding=UTF-8", "-cp", cp.replace("\\", "/"),
            "com.trs.studio.StudioApplication",
            "--spring.profiles.active=dev", f"--server.port={self.url.split(':')[-1]}",
            "--server.address=127.0.0.1", f"--spring.datasource.url=jdbc:sqlite:{db.as_posix()}",
            f"--studio.model-key-file={(self.cwd / f'{case}-fixture-key').as_posix()}",
            "--logging.level.com.trs=INFO",
        ]
        (self.cwd / f"{case}-app-arguments.txt").write_text(
            "\n".join('"' + arg + '"' for arg in options) + "\n", encoding="utf-8"
        )

    def request(self, path, method="GET", data=None):
        headers = {"Content-Type": "application/json"}
        req = urllib.request.Request(self.url + "/api" + path, data=None if data is None else
                                     json.dumps(data).encode(), headers=headers, method=method)
        with self.session.open(req, timeout=50) as response:
            return json.load(response) if response.status != 204 else None

    def __enter__(self):
        self.log = self.out.open("wb")
        self.proc = subprocess.Popen(self.args, cwd=self.cwd, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(160):
            if self.proc.poll() is not None:
                break
            if self.url.endswith(":0"):
                status = self.out.read_text(encoding="utf-8", errors="replace")
                match = re.search(r"Tomcat started on port (\d+)", status)
                if not match:
                    time.sleep(.25)
                    continue
                self.url = f"http://127.0.0.1:{match.group(1)}"
            try:
                self.request("/auth/login", "POST", {"username": "admin", "password": os.environ["REVIEWER_FIXTURE_PASSWORD"]})
                return self
            except (urllib.error.URLError, OSError):
                time.sleep(.25)
        self.__exit__()
        raise RuntimeError(f"Isolated app failed to start. See {self.out}")

    def __exit__(self, *_):
        self.proc.terminate()
        self.proc.wait(timeout=15)
        self.log.close()


def collect(app, runs):
    results = {}
    for kind, run in zip(PHASES, runs):
        url = "/runs/" + run
        data = {path: app.request(url + path) for path in
                ("", "/state", "/events", "/outcome", "/evaluation", "/tasks", "/replay?sequence=0")}
        events = data["/events"]
        data["/replay?sequence=last"] = app.request(url + f"/replay?sequence={events[-1]['sequence']}")
        assert data["/events"] == app.request(url + "/events"), "history reads changed the audit log"
        data["/receiptOrder"] = [
            [event["sequence"], event["simulationTime"], event.get("agentId"),
             event["eventType"], event["payload"]]
            for event in events if event["eventType"] in
            {"ACTION_ACCEPTED", "ACTION_REJECTED", "WORLD_STATE_CHANGED", "SUBTASK_COMPLETED"}
        ]
        results[kind] = data
    return results


def normalize(unparsed):
    ids = {}

    def identity(value):
        return UUID.sub(lambda match: ids.setdefault(match.group(), f"uuid-{len(ids) + 1}"), value)

    def walk(value):
        if isinstance(value, list):
            return [walk(entry) for entry in value]
        if isinstance(value, dict):
            return {identity(key): walk(entry) for key, entry in sorted(value.items())
                    if key not in TIMING}
        if isinstance(value, str):
            return identity(value)
        return value

    return walk(unparsed)


def compare(expected, actual, at="", output=None):
    if output is None:
        output = []
    if type(expected) != type(actual):
        output.append([at, expected, actual])
    elif isinstance(expected, dict):
        for key in expected.keys() | actual.keys():
            if key not in expected or key not in actual:
                output.append([at + "/" + key, expected.get(key), actual.get(key)])
            else:
                compare(expected[key], actual[key], at + "/" + key, output)
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            output.append([at + "/length", len(expected), len(actual)])
        for n, pair in enumerate(zip(expected, actual)):
            compare(*pair, at + f"/{n}", output)
    elif expected != actual:
        output.append([at, expected, actual])
    return output


def run(version):
    database = ROOT / (version + "-isolated.db")
    start = now()
    with App(version, version, database) as app:
        args = [sys.executable, str(app.cwd / "scripts" / "smoke_mock.py"), "--base-url", app.url]
        result = subprocess.run(args, env=app.env, cwd=app.cwd, capture_output=True, encoding="utf-8")
        (ROOT / f"{version}-smoke.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        save(ROOT / f"{version}-smoke-meta.json", {
            "started": start, "ended": now(), "cwd": str(app.cwd), "command": args, "exitCode": result.returncode})
        result.check_returncode()
        smoke = json.loads(result.stdout)
        runs = [smoke[name] for name in ("leakRun", "branchRun", "bankRun")]
        save(ROOT / (version + "-run-ids.json"), runs)
        save(ROOT / (version + "-http-trace.json"), collect(app, runs))
        if version == "baseline":
            with contextlib.closing(sqlite3.connect(database)) as original, \
                    contextlib.closing(sqlite3.connect(ROOT / "baseline-reopen.db")) as copy:
                original.backup(copy)


def reopen():
    historical = json.loads((ROOT / "baseline-http-trace.json").read_text(encoding="utf-8"))
    runs = json.loads((ROOT / "baseline-run-ids.json").read_text(encoding="utf-8"))
    with App("candidate", "candidate-reopen", ROOT / "baseline-reopen-v13.db") as app:
        reopened = collect(app, runs)
    for key in historical:
        historical[key].pop("")
        reopened[key].pop("")
    diffs = compare(historical, reopened)
    save(ROOT / "candidate-reopen-comparison.json", {"differences": diffs, "runs": len(runs)})
    print(f"Baseline database reopened by candidate, verified {len(runs)} historical runs, diffs={len(diffs)}")
    return bool(diffs)


def diff():
    snapshots = [json.loads((ROOT / (version + "-http-trace.json")).read_text(encoding="utf-8"))
                 for version in ("baseline", "candidate")]
    diffs = compare(*(normalize(trace) for trace in snapshots))
    save(ROOT / "http-trace-comparison.json", {"differences": diffs, "ignoredWallClockFields": sorted(TIMING)})
    print(f"Normalized HTTP comparison: {len(diffs)} differences")
    for row in diffs[:20]:
        print(repr(row)[:350])
    return bool(diffs)


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        import runpy
        runpy.run_path(str(ROOT / "stage2_http_compare.py"), run_name="__main__")
    if sys.argv[1] == "reopen":
        sys.exit(reopen())
    run(sys.argv[1])

