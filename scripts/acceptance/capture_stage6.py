"""Capture Stage 6 command, build and service evidence in an isolated checkout."""

import argparse
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

import stage_gate as gate
import stage6_observe as observe
import stage6_product as product


IDENTITY_FIELDS = ("mode", "candidateCommit", "sourceCommit", "attempt", "sessionId",
                   "runId", "verificationId", "target")
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirect())


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def scoped(root, relative):
    path = Path(relative)
    resolved = (root / path).resolve()
    if path.is_absolute() or not resolved.is_relative_to(root) or ".." in path.parts:
        raise ValueError(f"path escapes the capture directory: {relative}")
    return resolved


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def artifact_digest(path):
    if path.is_symlink():
        raise ValueError("artifact must not contain symlinks")
    if path.is_file():
        return file_digest(path)
    if not path.is_dir():
        raise ValueError(f"missing build artifact: {path}")
    files = []
    for item in sorted(path.rglob("*"), key=lambda item: item.as_posix()):
        if item.is_symlink():
            raise ValueError("artifact must not contain symlinks")
        if item.is_file():
            files.append([item.relative_to(path).as_posix(), file_digest(item)])
    if not files:
        raise ValueError("build artifact directory is empty")
    return hashlib.sha256(json.dumps(files, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def verify_artifact(path, expected):
    if artifact_digest(path) != expected:
        raise ValueError(f"artifact digest changed: {path}")


def database_identity(path):
    stat = path.stat()
    if not path.is_file() or not stat.st_ino:
        raise ValueError("isolated database identity unavailable")
    return {"path": str(path.resolve()), "device": stat.st_dev, "inode": stat.st_ino}


def check_source(repo, expected, fixtures):
    found = gate.git(repo, "rev-parse", "HEAD").stdout.strip()
    if not gate.HEX_40.fullmatch(expected) or found != expected:
        raise ValueError("source SHA does not match the isolated checkout")
    tracked = gate.git(repo, "diff", "--name-only", "-z", "HEAD").stdout
    staged = gate.git(repo, "diff", "--cached", "--name-only", "-z", "HEAD").stdout
    untracked = gate.git(repo, "ls-files", "--others", "--exclude-standard", "-z").stdout
    if tracked or staged or set(untracked.split("\0")) - {""} - fixtures.keys():
        raise ValueError("source checkout differs from the candidate or approved fixture overlay")
    for relative, digest in fixtures.items():
        if file_digest(scoped(repo, relative)) != digest:
            raise ValueError(f"fixture digest differs: {relative}")


def require_free_listener(port):
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise ValueError(f"service already listening at port {port}")


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def owns_listener(pid, port):
    if os.name == "nt":
        output = subprocess.check_output(["netstat", "-ano", "-p", "tcp"], errors="replace", text=True)
        return any(len(row) >= 5 and row[1] == f"127.0.0.1:{port}" and row[2] == "0.0.0.0:0"
                   and row[-1] == str(pid) for row in (line.split() for line in output.splitlines()))
    inodes = set()
    for row in Path("/proc/net/tcp").read_text().splitlines()[1:]:
        fields = row.split()
        if fields[1] == f"0100007F:{port:04X}" and fields[3] == "0A":
            inodes.add(f"socket:[{fields[9]}]")
    for fd in Path(f"/proc/{pid}/fd").glob("*"):
        try:
            if os.readlink(fd) in inodes:
                return True
        except FileNotFoundError:
            continue
    return False


def actual_argv(template, values, tools):
    # Substitution is limited to known whole placeholders in an argument, without shell expansion.
    args = [re.sub(r"\{([A-Za-z][A-Za-z0-9]*)\}", lambda match: str(values[match[1]]), arg) for arg in template]
    driver = args[0]
    if driver not in {"python", "java", "javac", "jar", "node", "mvn", "pnpm", "git", "jdeps", "chrome"}:
        raise ValueError(f"unsupported executable alias: {driver}")
    executable = tools.get(driver) or (sys.executable if driver == "python" else shutil.which(driver))
    if not executable:
        raise ValueError(f"executable unavailable: {driver}")
    if os.name == "nt" and Path(executable).suffix.lower() in {".cmd", ".bat"}:
        if any(re.search(r'[&|<>^%!"\r\n]', arg) for arg in args[1:]):
            raise ValueError("shell metacharacter in Windows launcher arguments")
    return [str(Path(executable).resolve()), *args[1:]]


def run(template, cwd, log, values, tools, env):
    args = actual_argv(template, values, tools)
    start = now()
    with log.open("xb") as stream:
        exit_code = subprocess.run(args, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                   timeout=1800, check=False).returncode
    return {"argv": args, "cwd": str(cwd), "started": start, "ended": now(),
            "exitCode": exit_code, "log": str(log), "logSha256": file_digest(log)}


def probe_service(proc, port, path, status, timeout):
    if not path.startswith("/") or path.startswith("//"):
        raise ValueError("readiness path must belong to the managed loopback service")
    url = f"http://127.0.0.1:{port}{path}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and proc.poll() is None:
        try:
            if owns_listener(proc.pid, port):
                with HTTP.open(url, timeout=2) as response:
                    if response.status == status:
                        return response.read(1024 * 1024)
        except HTTPError as error:
            if error.code == status:
                return error.read(1024 * 1024)
        except (URLError, TimeoutError, FileNotFoundError):
            pass
        time.sleep(0.2)
    raise ValueError(f"started process {proc.pid} did not own and answer {url}")


@contextmanager
def launch(role, definition, repo, output, values, tools, env, suffix):
    port = values[f"{role}Port"]
    require_free_listener(port)
    args = actual_argv(definition["argv"], values, tools)
    cwd = scoped(repo, definition.get("cwd", "."))
    log = output / f"{role}-{suffix}.log"
    start = now()
    with log.open("xb") as stream:
        proc = subprocess.Popen(args, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            payload = probe_service(proc, port, definition["readyPath"], definition.get("readyStatus", 200), 45)
            record = {"role": role, "pid": proc.pid, "started": start, "readyAt": now(), "argv": args,
                      "cwd": str(cwd), "address": f"http://127.0.0.1:{port}", "listenerPid": proc.pid,
                      "readyPath": definition["readyPath"], "readyBodySha256": hashlib.sha256(payload).hexdigest()}
            if role == "frontend" and record["readyBodySha256"] != file_digest(values["frontendArtifact"] / "index.html"):
                raise ValueError("served frontend index does not match the candidate build")
            if role == "browser":
                version = json.loads(payload)
                if not version.get("Browser", "").startswith(("Chrome/", "HeadlessChrome/", "Edg/")):
                    raise ValueError("started browser did not report a Chromium version")
                record["browserVersion"] = version["Browser"]
            yield record
            if proc.poll() is not None or not owns_listener(proc.pid, port):
                raise ValueError(f"managed {role} stopped or was replaced during capture")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)
    record.update(ended=now(), processExitCode=proc.returncode, log=str(log), logSha256=file_digest(log))


@contextmanager
def browser_observer(output, browser, backend, contract, tools, env, *, device=False):
    output.mkdir()
    (output / "requests").mkdir()
    write_json(output / "dom-contract.json", contract["dom"])
    product_mode = contract.get("profile") == product.PROFILE
    write_json(output / "scene-contract.json", {
        "slots": [row["id"] for row in contract["scenarios"] if row["strategy"] == "distinct"],
        "boundaries": {row["id"]: row["boundary"] for row in contract["scenarios"]
                       if product_mode and row["strategy"] == "distinct"},
        "scenes": {row["id"]: row for row in contract["scenarios"]
                   if product_mode and row["strategy"] == "distinct"},
        "state": None if product_mode else backend + contract["statePath"],
        "device": device,
    })
    args = actual_argv(["node", str(Path(__file__).with_name("stage6_browser_observe.mjs")),
                        browser, str(output), "" if product_mode else backend + contract["httpPath"],
                        "" if product_mode else backend + contract["ssePath"]], {}, tools)
    log = output / "observer.log"
    with log.open("xb") as stream:
        process = subprocess.Popen(args, cwd=output, env=env, stdout=stream, stderr=subprocess.STDOUT)
        try:
            target_path = output / "target.json"
            limit = time.monotonic() + 20
            while not target_path.is_file() and process.poll() is None and time.monotonic() < limit:
                time.sleep(0.05)
            if not target_path.is_file():
                raise ValueError(f"DevTools capture did not start: {log}")
            yield gate.load_json(target_path)["id"]
            (output / "done").touch(exist_ok=False)
            if process.wait(timeout=15) != 0:
                raise ValueError(f"DevTools capture failed: {log}")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)


def runtime_steps(repo, source, definition, output, values, tools, env, perform):
    extension = product.approval_recovery_setup(repo, output, definition)
    try:
        device_browser = product.device_browser_setup(repo, output, definition)
        try:
            device_recovery = product.device_recovery_setup(repo, output, definition, extension)
            try:
                return runtime_cycles(repo, source, definition, output, values, tools, env, perform, extension,
                                      device_browser, device_recovery)
            finally:
                if device_recovery:
                    product.device_recovery_close(device_recovery)
        finally:
            if device_browser:
                device_browser["protocol"].close()
    finally:
        if extension:
            extension["protocol"].close()


def runtime_cycles(repo, source, definition, output, values, tools, env, perform, extension, device_browser=None,
                   device_recovery=None):
    runtime = definition["runtime"]
    contract = definition.get("proof", {})
    product_browser = contract.get("browser", {}).get("profile") == product.PROFILE
    product_recovery = contract.get("recovery", {}).get("profile") == product.PROFILE
    reasoning_recovery = product.uses_reasoning_recovery(definition)
    if product_browser or product_recovery:
        from secrets import token_hex
        local_password = token_hex(24)
    recovery_run = intervention = previous_reasoning = previous_device = None
    late_gateway = None
    record = {"schemaVersion": 1, "builds": {}, "cycles": []}
    for role, config in runtime["builds"].items():
        path = scoped(repo, config["artifact"])
        if path.exists():
            raise ValueError(f"old build artifact at {path}")
        step = run(config["argv"], scoped(repo, config["cwd"]), output / f"build-{role}.log", values, tools, env)
        if step["exitCode"] != 0:
            raise ValueError(f"{role} build failed, see {step['log']}")
        values[f"{role}Artifact"] = path
        record["builds"][role] = {"sourceCommit": source, "path": str(path),
                                  "sha256": artifact_digest(path), "command": step}
        if role == "backend" and reasoning_recovery and "s6-19-fault" in contract["assertions"]:
            late_gateway = product.late_gateway_during_build(repo, definition, record["builds"][role])
    db = output / "isolated.sqlite"
    values["database"] = db
    values["browserProfile"] = output / "browser-profile"
    exit_code = 0
    for number in range(1, runtime["cycles"] + 1):
        cycle = {"number": number, "services": {}, "databaseBefore": database_identity(db) if db.exists() else None}
        values["cycle"] = number
        values["cycleOutput"] = output / f"cycle-{number}"
        values["cycleOutput"].mkdir()
        cycle_env = {**env, "STAGE6_CYCLE": str(number), "STAGE6_CYCLE_OUTPUT": str(values["cycleOutput"]),
                     "STAGE6_DATABASE": str(db)}
        if product_browser:
            cycle_env["STAGE6_PROXY_OBSERVATIONS"] = str(values["cycleOutput"] / "proxy")
            cycle_env["STAGE6_PROXY_WINDOW"] = str(values["cycleOutput"] / "active-window.json")
            # The key remains in the harness and the recorder's environment.
            recorder_key = token_hex(24)
        with ExitStack() as services:
            transactions = []
            if "protocol" in contract:
                ledger = values["cycleOutput"] / "transaction-ids"
                endpoint, transactions = services.enter_context(observe.protocol_proxy(
                    HTTP, contract["protocol"], ledger, env.get("STAGE6_UPSTREAM_TOKEN")
                ))
                cycle_env.update(STAGE6_PROTOCOL_ENDPOINT=endpoint, STAGE6_PROTOCOL_LEDGER=str(ledger))
            for role in ("backend", "frontend", "browser"):
                if role not in runtime["services"]:
                    continue
                config = runtime["services"][role]
                if role in record["builds"]:
                    build = record["builds"][role]
                    verify_artifact(Path(build["path"]), build["sha256"])
                values[f"{role}Port"] = free_port()
                service_env = cycle_env
                if role == "backend" and (product_browser or product_recovery):
                    service_env = {**cycle_env, "STUDIO_ADMIN_PASSWORD": local_password,
                                   "STUDIO_MODEL_KEY_FILE": str(output / "isolated.model.key")}
                    if provider := device_recovery or extension or device_browser:
                        service_env["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(provider["configuration"])
                if role == "frontend" and product_browser:
                    service_env = {**cycle_env, "STAGE6_AUTHORITY_KEY": recorder_key}
                service = services.enter_context(launch(role, config, repo, output, values, tools, service_env, number))
                cycle["services"][role] = service
                cycle_env[f"STAGE6_{role.upper()}_URL"] = service["address"]
                cycle_env[f"STAGE6_{role.upper()}_PID"] = str(service["pid"])
                if role in record["builds"]:
                    service["artifactSha256"] = record["builds"][role]["sha256"]
            backend = cycle_env["STAGE6_BACKEND_URL"]
            observations = {}
            if reasoning_recovery:
                client, _cookie, authenticated = product.login(backend, local_password)
                observations["productAuthentication"] = authenticated
                product.validate_recovery(contract["recovery"])
                measured = product.reasoning_recovery_cycle(repo, client, backend, db, previous_reasoning)
                if late_gateway:
                    measured["lateGateway"] = late_gateway
                if extension:
                    previous_extension = previous_reasoning["extended"] if previous_reasoning else None
                    measured["extended"] = product.approval_recovery_cycle(client, backend, db, extension, previous_extension)
                if device_recovery:
                    device_client, _device_cookie, _device_auth = product.device_operator_login(backend, local_password, db)
                    previous_device = product.managed_device_recovery_cycle(device_client, backend, db, device_recovery,
                                                                            previous_device)
                    observations["deviceRestartDiagnostic"] = previous_device
                observations["productReasoningRecovery"] = measured
                cycle_env["STAGE6_RECOVERY_RUNS"] = json.dumps({key: row["run"] for key, row in measured["cases"].items()})
                previous_reasoning = measured
            elif product_recovery:
                client, _cookie, authenticated = product.login(backend, local_password)
                observations["productAuthentication"] = authenticated
                measured, recovery_run, intervention = product.recovery_step(
                    client, backend, db, contract["recovery"], recovery_run, intervention)
                observations["productRecovery"] = measured
                cycle_env["STAGE6_GASS_RUN"] = recovery_run
            elif "recovery" in contract:
                recovery = contract["recovery"]
                observations["before"] = observe.snapshot(HTTP, backend, recovery["statePath"])
                if number == 1:
                    observations["fault"] = observe.json_exchange(HTTP, backend + recovery["faultPath"], "POST")
            if "browser" in contract:
                devtools = values["cycleOutput"] / "devtools"
                observer_env = cycle_env
                fixture_browser_env = {}
                if product_browser:
                    if device_browser:
                        client, cookie, authenticated = product.device_operator_login(backend, local_password, db)
                        denied_client, _denied_cookie, _denied_auth = product.device_operator_login(
                            backend, local_password, db, product.DEVICE_UNRELATED)
                        fixture = device_browser["control"](device_browser["device"],
                                                             product.ManagedDeviceApi(client, backend, db),
                                                             device_browser["protocol"],
                                                             product.ManagedDeviceApi(denied_client, backend, db))
                        services.callback(fixture.close)
                        fixture_browser_env = {"STAGE6_DEVICE_FIXTURE_ORIGIN": fixture.origin,
                                               "STAGE6_DEVICE_FIXTURE_TOKEN": fixture.token}
                    else:
                        client, cookie, authenticated = product.login(backend, local_password)
                    observations["productAuthentication"] = authenticated
                    run_id = product.seed_information(client, backend) if contract["browser"].get("seed") == "information-demo" else ""
                    cycle_env["STAGE6_GASS_RUN"] = run_id
                    credential = "=".join(cookie)
                    observations["browserAuthority"] = product.authority(recorder_key, credential)
                    observer_env = {**cycle_env, "STAGE6_GASS_BROWSER": "1", "STAGE6_GASS_COOKIE": credential,
                                    "STAGE6_GASS_AUTHORITY": observations["browserAuthority"],
                                    "STAGE6_OBSERVER_PYTHON": sys.executable}
                with browser_observer(devtools, cycle_env["STAGE6_BROWSER_URL"], backend, contract["browser"],
                                      tools, observer_env, device=product_browser and "state" in contract) as target:
                    browser_env = {**cycle_env, **fixture_browser_env, "STAGE6_BROWSER_TARGET": target,
                                   "STAGE6_BROWSER_CHECKPOINTS": str(devtools / "requests")}
                    if "state" in contract:
                        browser_env["STAGE6_DATABASE_IDENTITY"] = json.dumps(database_identity(db))
                    step = perform(values, browser_env, output / f"command-{number}.log")
                observations["browserWindows"] = gate.load_json(devtools / "windows.json")
                if device_browser and fixture.fork_comparisons:
                    observations["deviceForkComparisons"] = fixture.fork_comparisons
                if product_browser:
                    observations["proxyRoutes"] = [gate.load_json(path) for path in
                                                   sorted(Path(cycle_env["STAGE6_PROXY_OBSERVATIONS"]).glob("*.json"))]
            else:
                step = perform(values, cycle_env, output / f"command-{number}.log")
            if "recovery" in contract and not product_recovery:
                observations["after"] = observe.snapshot(HTTP, backend, contract["recovery"]["statePath"])
            if "protocol" in contract:
                observations["transactions"] = list(transactions)
            if observations:
                cycle["observed"] = observations
            cycle["command"] = step
            exit_code = step["exitCode"]
        cycle["databaseAfter"] = database_identity(db) if db.exists() else None
        if number > 1 and cycle["databaseBefore"] != record["cycles"][-1]["databaseAfter"]:
            raise ValueError("JVM restart did not use the previous isolated database")
        record["cycles"].append(cycle)
        if exit_code:
            break
    if not exit_code and device_recovery:
        product.verify_device_restart_diagnostics(*record["cycles"], device_recovery["cases"])
    return exit_code, record


def execute(repo, request, output, tools):
    repo, output = repo.resolve(), output.resolve()
    if output.is_relative_to(repo):
        raise ValueError("evidence output must be outside the isolated source checkout")
    identity = {key: request[key] for key in IDENTITY_FIELDS}
    if identity["mode"] not in {"acceptance", "infrastructure"}:
        raise ValueError("unknown capture mode")
    if identity["mode"] == "infrastructure" and any(re.fullmatch(r"attempt-\d+", part, re.I) for part in output.parts):
        raise ValueError("infrastructure samples cannot write to formal acceptance attempt directories")
    if not gate.HEX_40.fullmatch(identity["candidateCommit"]) or not re.fullmatch(r"[0-9a-f]{32}", identity["runId"]):
        raise ValueError("candidate SHA or capture run ID invalid")
    definition = request["definition"]
    comparison = None
    if identity["target"] == "comparison":
        comparison = Path(request["baselineCheckout"]).resolve()
        check_source(comparison, request["baselineCommit"], {})
    check_source(repo, identity["sourceCommit"], definition["fixtures"])
    output.mkdir(parents=True)
    checkout_outputs = definition.get("checkoutOutputs", {})
    for relative in checkout_outputs:
        if scoped(repo, relative).exists():
            raise ValueError(f"old test report in the isolated checkout: {relative}")
    env = {**os.environ, "STAGE6_SOURCE_SHA": identity["sourceCommit"], "STAGE6_RUN_ID": identity["runId"],
           "STAGE6_CAPTURE_OUTPUT": str(output)}
    env.pop("GASS_STAGE6_BUSINESS_APPROVAL", None)
    env.pop("GASS_STAGE6_FINALIZATION_APPROVAL", None)
    if comparison:
        env["STAGE6_BASELINE_CHECKOUT"] = str(comparison)
    cwd = scoped(repo, definition["cwd"])
    values = {"checkout": repo, "output": output}

    def perform(args, command_env, log):
        return run(definition["argv"], cwd, log, args, tools, command_env)

    started = now()
    if "runtime" in definition:
        exit_code, runtime = runtime_steps(repo, identity["sourceCommit"], definition, output, values, tools, env, perform)
        steps = [cycle["command"] for cycle in runtime["cycles"]]
        if exit_code == 0 and product.uses_reasoning_recovery(definition):
            assertions = definition["proof"]["assertions"]
            if not product.reasoning_assertions_supported(assertions):
                cycles = {cycle["number"]: cycle for cycle in runtime["cycles"]}
                measurable = product.supported_recovery_rules(assertions)
                if measurable:
                    product.reasoning_recovery_facts(measurable, cycles, runtime["builds"]["backend"])
                else:
                    product.verify_reasoning_recovery(cycles)
                print("Managed recovery observations captured. Assertions without their distinct managed evidence remain blocked.")
                exit_code = 2
        if exit_code == 0:
            product.write_reports(identity, definition, runtime, output, write_json, file_digest)
    else:
        step = perform(values, env, output / "command.log")
        exit_code, steps, runtime = step["exitCode"], [step], None
    check_source(repo, identity["sourceCommit"], definition["fixtures"])
    if comparison:
        check_source(comparison, request["baselineCommit"], {})
    reports = []
    if exit_code == 0:
        for relative, destination in checkout_outputs.items():
            target = scoped(output, destination)
            target.parent.mkdir(parents=True, exist_ok=True)
            with scoped(repo, relative).open("rb") as source, target.open("xb") as target_file:
                shutil.copyfileobj(source, target_file)
        for kind, paths in definition["outputs"].items():
            for relative in paths:
                path = scoped(output, relative)
                if not path.is_file():
                    raise ValueError(f"missing output: {relative}")
                reports.append({"kind": kind, "path": str(path), "sha256": file_digest(path)})
    metadata = {**identity, "schemaVersion": 1, "argv": definition["argv"], "relativeCwd": definition["cwd"],
                "fixtures": definition["fixtures"], "started": started, "ended": now(), "exitCode": exit_code,
                "checkout": str(repo), "steps": steps, "reports": reports, "runtime": runtime}
    if comparison:
        metadata.update(baselineCommit=request["baselineCommit"], baselineCheckout=str(comparison))
    write_json(output / "capture.json", metadata)
    return exit_code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--tool", action="append", default=[], metavar="ALIAS=PATH")
    args = parser.parse_args()
    try:
        tools = dict(item.split("=", 1) for item in args.tool)
        return execute(args.repo, gate.load_json(args.request), args.output, tools)
    except (gate.GateError, ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(f"Capture stopped: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
