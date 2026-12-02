"""Observe a full device run restarted at T1/v4 and continued through the real resume API."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
from threading import Event
import time
from urllib.error import URLError


def fixture_module():
    source = Path(__file__).with_name("device-closed-loop.py")
    specification = importlib.util.spec_from_file_location("independent_device_fixture", source)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def receipt_trajectory(frame):
    return [(row["action"], row["simulationTime"], row["outputVersion"]) for row in frame["receipts"]]


def stop_after_committed_activation(product, fixture, protocol, run):
    protocol.reached, protocol.wait_after_action = Event(), Event()
    fixture.activation_script(protocol, product, run)
    with ThreadPoolExecutor(max_workers=1) as pool:
        active = pool.submit(product.step, run, "crash-after-activation")
        try:
            assert protocol.reached.wait(20), "activation did not reach the durable handoff"
            frame = fixture.checkpoint(product, run, "activated")
            assert frame["requests"][0]["status"] == "RUNNING"
            assert receipt_trajectory(frame) == [("FAIL_A", 0, 1), ("FAIL_B", 1, 2), (fixture.ACTIVATION, 1, 4)]
            assert not any(event["eventType"] in {"RUN_RESUMED", "RUN_COMPLETED"} for event in frame["events"])
            work = product.call("GET", f"/runs/{run}/scheduling")["work"]
            assert any(row["dueTime"] == 2 and row["type"] == "AUTO_ACTION" for row in work)
            product.close()
        finally:
            protocol.wait_after_action.set()
        try:
            active.result(timeout=15)
        except (OSError, URLError):
            pass
        else:
            raise AssertionError("the old JVM request completed before the process stopped")
    protocol.commands.clear()
    protocol.wait_after_action = None
    return frame, work


def resume_to_evaluation(product, fixture, protocol, run, prior, boundary):
    # The normal background worker owns all progress after this HTTP request.
    if boundary == "settled-t1":
        fixture.evaluate_script(protocol, product, run)
    else:
        protocol.browser_evaluation = True
        protocol.script(product, run, "activate", [("generate_response", {"response": fixture.APPROVAL.REPORT})])
    route = f"/runs/{run}/resume"
    reply = product.call("POST", route, {})
    assert reply["id"] == run and reply["version"] == 4 and reply["status"] == "RUNNING"
    deadline = time.monotonic() + 30
    while True:
        current = product.checkpoint(run)
        if any(event["eventType"] == "OBJECTIVE_REVIEWED" for event in current["events"]):
            break
        assert time.monotonic() < deadline, ("run did not complete", product.checkpoint(run))
        time.sleep(.1)
    assert product.call("GET", f"/runs/{run}")["status"] == "COMPLETED"
    final = fixture.checkpoint(product, run, "protected")
    assert not protocol.commands and not protocol.violations
    assert final["events"][:len(prior["events"])] == prior["events"]
    edge = fixture.APPROVAL.single_event(final, "RUN_RESUMED")
    clock = fixture.APPROVAL.single_event(final, "RUN_COMPLETED")
    assert edge["simulationTime"] == 1 and clock["simulationTime"] == 3
    assert edge["sequence"] == prior["events"][-1]["sequence"] + 1 < clock["sequence"]
    local = fixture.APPROVAL.single_event(final, "OBJECTIVE_COMPLETION_RECORDED")
    proof = fixture.APPROVAL.single_event(final, "OBJECTIVE_REVIEWED")
    assert local["simulationTime"] == 3 and proof["payload"]["status"] == "AVAILABLE"
    assert proof["payload"]["review"]["evidenceSequences"] == [local["sequence"]]
    stored = product.call("GET", f"/runs/{run}/events")
    assert [{key: event[key] for key in ("sequence", "eventType", "simulationTime", "payload")}
            for event in stored] == final["events"]
    assert receipt_trajectory(final) == [("FAIL_A", 0, 1), ("FAIL_B", 1, 2), (fixture.ACTIVATION, 1, 4),
                                         ("SETTLE_C", 2, 5), ("RESTORE_C", 2, 6)]
    return {"http": {"method": "POST", "path": "/api" + route, "status": 200, "body": reply},
            "persistedResume": edge, "final": final, "persistedHttpJournal": stored}


def completed_t1_handoff(product, fixture, protocol, run):
    frame = fixture.settle_request(product, run, protocol, True)
    assert frame["requests"][0]["status"] == "COMPLETED"
    activated, = [event for event in frame["events"] if event["eventType"] == "SUBTASK_COMPLETED"
                  and event["payload"]["result"].get("agentId") == fixture.ACTOR]
    assert activated["simulationTime"] == 1 and activated["payload"]["status"] == "SUCCEEDED"
    activation, = [event for event in frame["events"] if event["eventType"] == "WORLD_STATE_CHANGED"
                   and event["payload"]["outputVersion"] == 4]
    restore_rule, = [rule for rule in frame["events"] if rule["eventType"] == "RULE_ACTION_SCHEDULED"
                     and rule["simulationTime"] == 1 and rule["payload"]["dueTime"] == 2
                     and rule["payload"]["input"]["decision"]["actionType"] == "RESTORE_C"
                     and rule["payload"]["causeEventRef"] == {"runId": run, "sequence": activation["sequence"]}]
    work = product.call("GET", f"/runs/{run}/scheduling")["work"]
    assert any(item["dueTime"] == 2 and item["id"] == restore_rule["payload"]["scheduledEventId"]
               and item["status"] == "PENDING" for item in work)
    assert receipt_trajectory(frame) == [("FAIL_A", 0, 1), ("FAIL_B", 1, 2), (fixture.ACTIVATION, 1, 4)]
    product.close()
    return frame, work


def drive(java, jar, output, boundary):
    fixture = fixture_module()
    protocol = fixture.Protocol()
    try:
        config = output / "provider.json"
        config.write_text(json.dumps(protocol.config()), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config)
        first = fixture.JVM.Product(java, jar, output, 1)
        try:
            fixture.operator_login(first)
            scene = fixture.seed(first, protocol)["active"]
            control_id = fixture.start(first, scene)
            _, candidate = fixture.wait_for_approval(first, control_id, protocol)
            fixture.approve(first, control_id, candidate)
            fixture.settle_request(first, control_id, protocol, True)
            control = fixture.evaluate(first, control_id, protocol, "protected")
            run = fixture.start(first, scene)
            assert run != control_id
            _, candidate = fixture.wait_for_approval(first, run, protocol)
            fixture.approve(first, run, candidate)
            stat = first.database.stat()
            stop = completed_t1_handoff if boundary == "settled-t1" else stop_after_committed_activation
            at_crash, work = stop(first, fixture, protocol, run)
        finally:
            first.close()
        second = fixture.JVM.Product(java, jar, output, 2)
        try:
            fixture.operator_login(second)
            reopened = second.database.stat()
            assert first.process.pid != second.process.pid and stat.st_ino > 0
            assert (stat.st_dev, stat.st_ino) == (reopened.st_dev, reopened.st_ino)
            at_open = fixture.checkpoint(second, run, "activated")
            assert at_open["receipts"] == at_crash["receipts"]
            assert second.call("GET", f"/runs/{run}/scheduling")["work"] == work
            completed = resume_to_evaluation(second, fixture, protocol, run, at_open, boundary)
            assert completed["final"]["state"] == control["state"]
            assert receipt_trajectory(completed["final"]) == receipt_trajectory(control)
            return {"run": run, "boundary": boundary, "jvmPids": [first.process.pid, second.process.pid],
                    "sqlite": {"device": stat.st_dev, "inode": stat.st_ino},
                    "atCrash": at_crash, "atReopen": at_open, "queueAtBothPoints": work,
                    "noFaultControl": control, **completed}
        finally:
            second.close()
    finally:
        protocol.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Device recovery assertions must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--boundary", choices=("committed-action", "settled-t1"), default="committed-action")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    result = drive(args.java, args.jar.resolve(strict=True), output, args.boundary)
    (output / "device-resume-observations.json").write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print("Real device resume committed once and continued to T3")
