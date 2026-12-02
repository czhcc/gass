"""Measure distinct approval and historical-fork runs across two isolated product JVMs."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sqlite3


def approval_fixture():
    source = Path(__file__).with_name("approval-recovery.py")
    spec = importlib.util.spec_from_file_location("local_approval_fixture", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_rows(product, statement, *parameters):
    with sqlite3.connect(product.database.resolve().as_uri() + "?mode=ro", uri=True) as direct:
        direct.row_factory = sqlite3.Row
        return [dict(row) for row in direct.execute(statement, parameters)]


def snapshot(product, run):
    frame = product.checkpoint(run)
    state = product.call("GET", f"/runs/{run}/state")
    rest_events = product.call("GET", f"/runs/{run}/events")
    assert (state["runId"], state["simulationTime"], state["version"], state["entities"]) == (
        run, frame["time"], frame["version"], frame["state"])
    assert [{key: event[key] for key in ("sequence", "eventType", "simulationTime", "payload")}
            for event in rest_events] == frame["events"]
    return {**frame, "relations": state["relations"], "work": product.call("GET", f"/runs/{run}/scheduling")["work"],
            "readerScope": next(row["visibleEntityIds"] for row in product.call("GET", f"/runs/{run}/agents")
                                if row["id"] == "reader"),
            "importRows": read_rows(product, "SELECT candidate_id,provider_code,event_sequence "
                                    "FROM simulation_knowledge_import WHERE run_id=? ORDER BY import_order", run),
            "leases": read_rows(product, "SELECT request_id,lease_sequence FROM simulation_agent_request "
                                "WHERE run_id=? ORDER BY enqueue_order", run)}


def pending(product, fixture, protocol, run):
    protocol.phase, protocol.run, protocol.product = 0, run, product
    product.step(run, "await owner")
    frame = snapshot(product, run)
    request = fixture.single_event(frame, "KNOWLEDGE_APPROVAL_REQUESTED")
    assert frame["requests"][0]["status"] == "WAITING_INPUT" and not frame["importRows"]
    return {"candidate": request["payload"]["candidateId"], "snapshot": frame}


def directive(second, fixture, protocol, record, decision):
    initial = record["snapshot"]
    run, candidate = initial["run"], record["candidate"]
    reopened = snapshot(second, run)
    assert reopened == initial
    view = second.call("GET", f"/runs/{run}/knowledge/candidates/{candidate}")
    assert view["id"] == candidate and view["inputVersion"] == initial["version"]
    if decision == "APPROVED":
        path = f"/runs/{run}/knowledge/imports"
        receipt = second.call("POST", path, {"candidateId": candidate})
        assert receipt["receiptId"] and receipt["simulationTime"] == initial["time"]
        operation = {"method": "POST", "path": path, "status": 200, "receipt": receipt}
    elif decision == "REJECTED":
        path = f"/runs/{run}/knowledge/candidates/{candidate}/reject"
        second.call("POST", path, {})
        operation = {"method": "POST", "path": path, "status": 200}
    else:
        lookup = "SELECT created_at FROM simulation_knowledge_candidate WHERE run_id=? AND candidate_id=?"
        original, = read_rows(second, lookup, run, candidate)
        with sqlite3.connect(second.database) as direct:
            changed = direct.execute("UPDATE simulation_knowledge_candidate SET created_at=0 "
                                     "WHERE run_id=? AND candidate_id=?", (run, candidate)).rowcount
        expired, = read_rows(second, lookup, run, candidate)
        assert changed == 1 and original["created_at"] > expired["created_at"] == 0
        operation = {"sqliteRowsChanged": changed, "before": original, "after": expired}
    protocol.phase, protocol.run, protocol.product = 5, run, second
    second.step(run, "await owner")
    final = snapshot(second, run)
    new_events = final["events"][len(initial["events"]):]
    resolution = fixture.single_event(final, "KNOWLEDGE_APPROVAL_RESOLVED")
    approval = fixture.single_event(initial, "KNOWLEDGE_APPROVAL_REQUESTED")
    assert resolution["payload"]["candidateId"] == candidate
    assert resolution["payload"]["decision"] == decision
    assert resolution["payload"]["causeEventRef"] == {"runId": run, "sequence": approval["sequence"]}
    assert initial["events"] == final["events"][:len(initial["events"])]
    assert final["time"] == initial["time"] and final["receipts"] == initial["receipts"]
    assert final["requests"][0]["status"] == "COMPLETED"
    assert final["requests"][0]["requestId"] == initial["requests"][0]["requestId"]
    assert not any(event["eventType"].startswith("RULE_") for event in new_events)
    assert len(final["importRows"]) == (1 if decision == "APPROVED" else 0)
    assert [row for row in final["state"] if row["id"] == "A"] == initial["state"]
    assert final["version"] == initial["version"] + (1 if decision == "APPROVED" else 0)
    return {"beforeRestart": initial, "reopened": reopened, "candidateView": view,
            "operation": operation, "resolved": final}


def branch_cuts(first, fixture, seed, protocol, scenario):
    run = seed.start_failed_device(first, scenario)
    before_request = snapshot(first, run)
    first.step(run, "enqueue")
    after_request = snapshot(first, run)
    assert not before_request["requests"] and after_request["requests"][0]["status"] == "PENDING"
    await_owner = pending(first, fixture, protocol, run)
    return {"before-request": before_request, "after-request": after_request,
            "before-import": await_owner["snapshot"], "candidate": await_owner["candidate"]}


def fork_historical_cuts(second, fixture, protocol, captured):
    run, candidate = captured["before-import"]["run"], captured["candidate"]
    reopened = snapshot(second, run)
    assert reopened == captured["before-import"]
    second.call("POST", f"/runs/{run}/knowledge/imports", {"candidateId": candidate})
    captured["after-import"] = snapshot(second, run)
    protocol.phase, protocol.run, protocol.product = 5, run, second
    second.step(run, "await owner")
    parent = snapshot(second, run)
    assert parent["requests"][0]["status"] == "COMPLETED"
    before_counts = (protocol.number, len(protocol.mcp))
    results = {}
    for cut in ("before-request", "after-request", "before-import", "after-import"):
        source = captured[cut]
        label = "fork-" + cut
        sequence = source["events"][-1]["sequence"]
        child = second.call("POST", f"/runs/{run}/fork", {"sequence": sequence, "label": label}, key=label)["id"]
        frame = snapshot(second, child)
        branch = fixture.single_event(frame, "BRANCH_CREATED")["payload"]
        assert branch == {"parentRunId": run, "parentSequence": sequence, "label": label}
        assert all(frame[key] == source[key] for key in ("time", "version", "state", "relations", "readerScope"))
        assert len(frame["requests"]) == len(source["requests"])
        for child_request, parent_request in zip(frame["requests"], source["requests"], strict=True):
            assert all(child_request[key] == parent_request[key] for key in ("requestId", "sources", "dueSimulationTime"))
            assert not child_request["taskIds"]
            assert all(row["runId"] == run and row["sequence"] <= sequence for row in child_request["sources"])
        assert all(row["lease_sequence"] is None for row in frame["leases"])
        assert not frame["receipts"] and not any(row["eventType"] in {"ACTION_ACCEPTED", "MODEL_REQUESTED"}
                                                for row in frame["events"])
        unfinished = [row for row in source["work"] if row["status"] != "COMPLETED"]
        work_fields = ("id", "type", "dueTime", "priority", "enqueueSequence")
        assert [[row[field] for field in work_fields] for row in frame["work"]] == [
            [row[field] for field in work_fields] for row in unfinished]
        assert [row["candidate_id"] for row in frame["importRows"]] == [row["candidate_id"] for row in source["importRows"]]
        assert snapshot(second, run) == parent
        results[label] = {"cutSequence": sequence, "source": source, "child": frame}
    after_counts = (protocol.number, len(protocol.mcp))
    assert before_counts == after_counts
    assert len({run, *(item["child"]["run"] for item in results.values())}) == 5
    return {"reopened": reopened, "parentAfter": parent, "cuts": results,
            "protocolCountsBeforeAndAfterForks": [before_counts, after_counts]}


def run(java, jar, output, scenario_kind):
    fixture = approval_fixture()
    seed = fixture.helpers()
    protocol = fixture.LocalProtocols()
    try:
        config = output / "provider-config.json"
        config.write_text(json.dumps(protocol.config()), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config)
        first = seed.Product(java, jar, output, 1)
        try:
            scenario = fixture.seed_approval(first, protocol, seed)
            if scenario_kind == "approval":
                prepared = {}
                for decision in ("APPROVED", "REJECTED", "EXPIRED"):
                    run_id = seed.start_failed_device(first, scenario)
                    first.step(run_id, "enqueue")
                    prepared[decision] = pending(first, fixture, protocol, run_id)
                assert len({row["snapshot"]["run"] for row in prepared.values()}) == 3
            else:
                prepared = branch_cuts(first, fixture, seed, protocol, scenario)
            original_db = first.database.stat()
        finally:
            first.close()
        second = seed.Product(java, jar, output, 2)
        try:
            restored_db = second.database.stat()
            assert first.process.pid != second.process.pid and original_db.st_ino > 0
            assert (original_db.st_dev, original_db.st_ino) == (restored_db.st_dev, restored_db.st_ino)
            if scenario_kind == "approval":
                measured = {decision: directive(second, fixture, protocol, value, decision)
                            for decision, value in prepared.items()}
                assert sum(row["method"] == "tools/call" for row in protocol.mcp) == 3
            else:
                measured = fork_historical_cuts(second, fixture, protocol, prepared)
                assert sum(row["method"] == "tools/call" for row in protocol.mcp) == 1
            return {"scope": scenario_kind, "firstPid": first.process.pid, "secondPid": second.process.pid,
                    "databaseIdentity": {"device": restored_db.st_dev, "inode": restored_db.st_ino},
                    "observations": measured}
        finally:
            second.close()
    finally:
        protocol.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Recovery assertions must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--scope", required=True, choices=("approval", "branch"))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    report = run(args.java, args.jar.resolve(strict=True), output, args.scope)
    (output / "observations.json").write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    print(f"Independently measured {args.scope} recovery across two real product JVMs")
