"""Run the production 6B workbench with the independent local knowledge fixture."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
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


def exercise(args, output):
    approval = load_approval()
    fixtures = approval.helpers()
    protocol = approval.LocalProtocols()
    product = None
    processes = []
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        config = output / "provider.json"
        config.write_text(json.dumps(protocol.config()), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config)
        product = fixtures.Product(args.java, args.jar.resolve(strict=True), output, 1)
        scene = approval.seed_approval(product, protocol, fixtures)
        run = fixtures.start_failed_device(product, scene)
        protocol.run, protocol.product = run, product
        product.step(run, "enqueue")
        product.step(run, "await approval")
        before = product.checkpoint(run)
        approval_event = approval.single_event(before, "KNOWLEDGE_APPROVAL_REQUESTED")
        candidate = approval_event["payload"]["candidateId"]
        control = product.call("POST", f"/scenarios/{scene}/runs", {})["id"]
        world = next(item["worldId"] for item in product.call("GET", "/scenarios") if item["id"] == scene)
        port, debug = fixtures.free_port(), fixtures.free_port()
        frontend = f"http://127.0.0.1:{port}"
        cdp = f"http://127.0.0.1:{debug}"
        options = {"configFile": False, "build": {"outDir": str(args.dist.resolve(strict=True))},
                   "preview": {"host": "127.0.0.1", "port": port, "strictPort": True, "proxy": {"/api": product.address}}}
        processes.append(subprocess.Popen(
            ["node", "--input-type=module", "-e", "import {preview} from 'vite'; await preview(" + json.dumps(options) + ")"],
            cwd=ROOT / "frontend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=no_window))
        wait_http(frontend, processes[-1])
        with (output / "chromium.log").open("wb") as log:
            processes.append(subprocess.Popen(
                [args.browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-background-networking", "--no-sandbox",
                 f"--remote-debugging-port={debug}", f"--user-data-dir={output / 'chromium-profile'}", "about:blank"],
                stdout=log, stderr=subprocess.STDOUT, creationflags=no_window))
            wait_http(cdp + "/json/version", processes[-1])
        jar = next(handler.cookiejar for handler in product.client.handlers if hasattr(handler, "cookiejar"))
        session = next(cookie for cookie in jar if cookie.name == "JSESSIONID")
        result = subprocess.run(["node", str(Path(__file__).with_name("workbench-browser.mjs"))], check=True,
                                capture_output=True, encoding="utf-8", timeout=100, creationflags=no_window,
                                env={**os.environ, "FIXTURE_BROWSER": cdp, "FIXTURE_FRONTEND": frontend,
                                     "FIXTURE_BACKEND": product.address, "FIXTURE_SESSION": session.value,
                                     "FIXTURE_RUN": run, "FIXTURE_CONTROL": control, "FIXTURE_CANDIDATE": candidate,
                                     "FIXTURE_WORLD": world, "FIXTURE_APPROVAL_SEQUENCE": str(approval_event["sequence"])})
        browser = json.loads(result.stdout)
        after = product.checkpoint(run)
        assert before["time"] == after["time"] == 1
        assert before["version"] + 1 == after["version"]
        assert protocol.phase == 5, protocol.phase
        assert len(before["receipts"]) == len(after["receipts"])
        imported = approval.single_event(after, "WORLD_EXPANDED")
        revoke = approval.single_event(after, "EXTERNAL_GRANT_REVOKED")
        relations = {"before": {"sequence": before["events"][-1]["sequence"], "time": before["time"], "version": before["version"]},
                     "after": {"sequence": after["events"][-1]["sequence"], "time": after["time"], "version": after["version"]},
                     "importEvent": imported["sequence"], "revokeEvent": revoke["sequence"],
                     "businessActionReceipts": len(after["receipts"]), "modelRequests": protocol.phase}
        return {"browser": browser, "reconciliation": relations}
    except subprocess.CalledProcessError as failure:
        raise RuntimeError(failure.stderr.strip()) from None
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(15)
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
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    observations = exercise(args, output)
    (output / "observations.json").write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
    print(output / "observations.json")
