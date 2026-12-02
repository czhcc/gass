"""Run the production 6B workbench with the independent local knowledge fixture."""

import argparse
from copy import copy
import http.cookiejar
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import time
import urllib.request


ROOT = Path(__file__).resolve().parents[2]


def load_approval():
    spec = importlib.util.spec_from_file_location("approval_recovery", Path(__file__).with_name("approval-recovery.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def wait_http(url, process):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.2)
    raise RuntimeError("Local browser or production frontend did not start")


def run_browser(product, fixtures, dist, browser, output, setup):
    output.mkdir(exist_ok=True)
    processes = []
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        port, debug = fixtures.free_port(), fixtures.free_port()
        frontend, cdp = f"http://127.0.0.1:{port}", f"http://127.0.0.1:{debug}"
        options = {"configFile": False, "build": {"outDir": str(dist.resolve(strict=True))},
                   "preview": {"host": "127.0.0.1", "port": port, "strictPort": True, "proxy": {"/api": product.address}}}
        processes.append(subprocess.Popen(
            ["node", "--input-type=module", "-e", "import {preview} from 'vite'; await preview(" + json.dumps(options) + ")"],
            cwd=ROOT / "frontend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=no_window))
        wait_http(frontend, processes[-1])
        with (output / "chromium.log").open("wb") as log:
            processes.append(subprocess.Popen(
                [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-background-networking", "--no-sandbox",
                 f"--remote-debugging-port={debug}", f"--user-data-dir={output / 'chromium-profile'}", "about:blank"],
                stdout=log, stderr=subprocess.STDOUT, creationflags=no_window))
            wait_http(cdp + "/json/version", processes[-1])
        jar = next(handler.cookiejar for handler in product.client.handlers if hasattr(handler, "cookiejar"))
        session = next(cookie for cookie in jar if cookie.name == "JSESSIONID")
        result = subprocess.run(["node", str(Path(__file__).with_name("workbench-browser.mjs"))], check=True,
                                capture_output=True, encoding="utf-8", timeout=100, creationflags=no_window,
                                env={**os.environ, "FIXTURE_BROWSER": cdp, "FIXTURE_FRONTEND": frontend,
                                     "FIXTURE_BACKEND": product.address, "FIXTURE_SESSION": session.value, **setup})
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as failure:
        raise RuntimeError(failure.stderr.strip()) from None
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(15)


def closed_authority(product, run, control, candidate):
    """Check an authenticated non-operator and cross-run candidate scope against synthetic local data."""
    outsider = copy(product)
    outsider.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with sqlite3.connect(product.database) as connection:
        connection.execute(
            "INSERT INTO user_account(username,password_hash) SELECT 'fixture-viewer',password_hash "
            "FROM user_account WHERE username='admin'")
    outsider.call("POST", "/auth/login", {"username": "fixture-viewer", "password": "123456"})
    base = f"/runs/{run}/knowledge"
    absent = "00000000-0000-4000-8000-00000000000e"
    runs_before = [product.checkpoint(run), product.checkpoint(control)]
    denied = {}
    for operation, method, path, body in (
        ("settings", "GET", "/settings", None),
        ("preview", "GET", f"/candidates/{candidate}/preview", None),
        ("inspect", "GET", f"/candidates/{candidate}", None),
        ("approve", "POST", "/imports", {"candidateId": candidate}),
        ("reject", "POST", f"/candidates/{candidate}/reject", None),
        ("revoke", "POST", "/grants/revoke", {"roleId": "reader", "objectId": "A"}),
    ):
        actual = outsider.call(method, base + path, body, status=400)
        if operation in {"preview", "inspect", "approve", "reject"}:
            absent_result = outsider.call(method, base + path.replace(candidate, absent),
                                          None if body is None else {"candidateId": absent}, status=400)
            assert actual == absent_result, (operation, actual, absent_result)
        assert "outside this operator" in actual["message"], (operation, actual)
        denied[operation] = {"status": 400, "message": actual["message"]}
    other = f"/runs/{control}/knowledge"
    mismatched = product.call("GET", other + f"/candidates/{candidate}/preview", status=400)
    assert mismatched == product.call("GET", other + f"/candidates/{absent}/preview", status=400)
    assert "Unknown external query batch" in mismatched["message"]
    assert [product.checkpoint(run), product.checkpoint(control)] == runs_before
    return {"authentication": "fixture-viewer", "operatorDenied": denied, "crossRunCandidateStatus": 400,
            "sameResponseForAbsentCandidate": True, "runAndControlPreserved": True}


def exercise(args, output):
    approval = load_approval()
    fixtures = approval.helpers()

    class RejectedProofProtocol(approval.LocalProtocols):
        def model_reply(self, query):
            if self.phase != 4:
                return super().model_reply(query)
            self.phase += 1
            self.number += 1
            data = self.product.checkpoint(self.run)
            witness = approval.single_event(data, "EXTERNAL_GRAPH_QUERY")["sequence"]
            message = {"role": "assistant", "tool_calls": [{
                "id": "insufficient-external-witness", "type": "function",
                "function": {"name": "complete_objective", "arguments": json.dumps({
                    "summary": "The local point query proves the whole graph.", "evidenceSequences": [witness]})}}]}
            return {"id": "insufficient-external-witness", "object": "chat.completion", "created": 1, "model": "local",
                    "choices": [{"index": 0, "finish_reason": "tool_calls", "message": message}]}

    protocol = RejectedProofProtocol() if args.closeout else approval.LocalProtocols()
    product = None
    try:
        config = output / "provider.json"
        config.write_text(json.dumps(protocol.config()), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config)
        product = fixtures.Product(args.java, args.jar.resolve(strict=True), output, 1)
        seeded = copy(product)
        if args.closeout:
            def scenario_with_proof(method, path, body=None, **kwargs):
                if method == "POST" and path == "/scenarios" and "expansionPolicy" in body:
                    body["objective"] = "At tick 3, rank paths in the entire external graph."
                    body["team"]["conditions"] = []
                    body["evaluationPolicy"] = {"mode": "TEXT_ONLY", "objectiveScope": "EXTERNAL_GRAPH",
                                                 "horizonSimulationTime": 3, "completionMode": "HORIZON"}
                return product.call(method, path, body, **kwargs)
            seeded.call = scenario_with_proof
        scene = approval.seed_approval(seeded, protocol, fixtures)
        run = fixtures.start_failed_device(product, scene)
        protocol.run, protocol.product = run, product
        product.step(run, "enqueue")
        product.step(run, "await approval")
        before = product.checkpoint(run)
        approval_event = approval.single_event(before, "KNOWLEDGE_APPROVAL_REQUESTED")
        candidate = approval_event["payload"]["candidateId"]
        control = product.call("POST", f"/scenarios/{scene}/runs", {})["id"]
        authority = closed_authority(product, run, control, candidate) if args.closeout else None
        proof = approval.single_event(before, "OBJECTIVE_COMPLETION_DEFERRED") if args.closeout else None
        if proof:
            assert proof["payload"]["goalScope"] == "EXTERNAL_GRAPH"
            assert not any(item["eventType"] == "OBJECTIVE_COMPLETION_RECORDED" for item in before["events"])
        world = next(item["worldId"] for item in product.call("GET", "/scenarios") if item["id"] == scene)
        browser = run_browser(product, fixtures, args.dist, args.browser, output,
                              {"FIXTURE_RUN": run, "FIXTURE_CONTROL": control, "FIXTURE_CANDIDATE": candidate,
                               "FIXTURE_WORLD": world, "FIXTURE_APPROVAL_SEQUENCE": str(approval_event["sequence"]),
                               "FIXTURE_CLOSEOUT_PROOF": json.dumps(proof)})
        after = product.checkpoint(run)
        assert before["time"] == after["time"] == 1
        assert before["version"] + 1 == after["version"]
        assert protocol.phase == (6 if args.closeout else 5), protocol.phase
        assert len(before["receipts"]) == len(after["receipts"])
        imported = approval.single_event(after, "WORLD_EXPANDED")
        revoke = approval.single_event(after, "EXTERNAL_GRANT_REVOKED")
        relations = {"before": {"sequence": before["events"][-1]["sequence"], "time": before["time"], "version": before["version"]},
                     "after": {"sequence": after["events"][-1]["sequence"], "time": after["time"], "version": after["version"]},
                     "importEvent": imported["sequence"], "revokeEvent": revoke["sequence"],
                     "businessActionReceipts": len(after["receipts"]), "modelRequests": protocol.phase}
        return {"browser": browser, "reconciliation": relations, **(
            {"authority": authority, "deferredProof": proof} if args.closeout else {})}
    finally:
        if product:
            product.close()
        protocol.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--browser", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--closeout", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    observations = exercise(args, output)
    (output / "observations.json").write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
    print(output / "observations.json")
