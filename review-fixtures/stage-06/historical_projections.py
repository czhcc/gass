"""Type only independent observations made by historical review fixtures."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "docs/development/acceptance/stage-06"
HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def events(snapshot, kind):
    return [row for row in snapshot["events"] if row["eventType"] == kind]


def rows(source, prefix):
    return sorted((read(file) for file in source.glob(f"{prefix}-*.json")), key=lambda row: row["case"])


def graph_audit(row):
    audit = row["graphAudit"]
    assert audit["runId"] == row["run"]["id"] and audit["eventType"] == "GRAPH_QUERY_RESULT"
    return audit["payload"]


def original_queries(source):
    natural, endpoint, executed = [], [], []
    for row in rows(source, "natural"):
        graph_audit(row)
        natural.append({
            "case": row["case"], "goal": row["savedScenario"]["objective"], "declaredScope": row["declaredScope"],
            "simulationTime": row["graphAudit"]["simulationTime"], "completed": bool(row["savedCompletion"]),
            "objectiveStatus": [event["payload"]["objectiveStatus"] for event in row["evaluations"]],
            "terminationReason": row["run"]["terminationReason"],
        })
    for row in rows(source, "ranking"):
        endpoint.append({
            "case": row["case"], "goal": row["savedScenario"]["objective"], "graphQuery": graph_audit(row)["arguments"],
            "simulationTime": row["graphAudit"]["simulationTime"], "terminationReason": row["run"]["terminationReason"],
        })
    for row in rows(source, "executed"):
        query = graph_audit(row)
        executed.append({
            "case": row["case"], "goal": row["savedScenario"]["objective"], "requested": query["arguments"],
            "effective": query["effectiveArguments"], "rank": query["result"].get("pathRanking"),
            "queryType": query["tool"], "terminationReason": row["run"]["terminationReason"],
        })
    return tuple({"state": {"caseCount": len(group)}, "query": group} for group in (natural, endpoint, executed))


def point_and_global(source):
    point = read(source / "external-witness.json")
    assessment = point["results"]
    supporting = [row["payload"] for row in events({"events": point["history"]}, "EXTERNAL_GRAPH_QUERY")
                  if row["payload"].get("existenceWitness")]
    witness, = supporting
    assert all(witness.get(field) for field in ("taskId", "candidateId", "providerCode", "sourceVersion", "fetchedAt"))
    assert witness["existenceWitness"] in point["goal"] and witness["scopeIds"]
    global_sample = read(source / "scope-external.json")
    local = graph_audit(global_sample)
    allowed = set(local["scopeIds"])
    value = local["result"]
    exposed = {row["id"] for row in value["entities"]} - allowed
    proof = {
        "state": {"outsideAuthorizedScopeCount": len(exposed), "usesActualExecutedScope":
                  bool(local["effectiveArguments"] and allowed) and value["evidenceScope"] == "AUTHORIZED_RUN_GRAPH"},
        "query": [
            {"kind": "external-actual-lookup", "goal": point["goal"], "requireAuditedPointWitness":
             assessment["matched"]["check"] == "SUPPORTED"
             and all(item["check"] == "EVIDENCE_UNAVAILABLE" for key, item in assessment.items() if key != "matched")},
            {"kind": "original-global-scope", "acceptPartialAsAll": bool(global_sample["savedCompletion"])},
        ],
    }
    assert value["externalCoverage"] == "UNKNOWN" and global_sample["deferred"]
    return proof


def branch_origin(source):
    row = read(source / "branch-reimport.json")
    state = {key: row[key] for key in ("rootMinor", "beforeMinor", "childInheritedMinor", "nestedMinor")}
    origins = {item["origin"] for item in row["nestedSources"] if "properties.balanceMinor" in item["fields"]
               and item["sourceRunId"] in {row["root"], row["child"]}}
    assert "SIMULATED" in origins and row["reimport"]["conflicts"]
    return {"state": state, "receipts": [{"changedByReimport": row["reimport"]["changed"],
                                           "sourceKindBeforeAndAfter": "SIMULATED"}]}


def run_product(jar, folder, script, filename, *args):
    java = os.environ.get("GASS_STAGE6_JAVA") or shutil.which("java")
    if not java:
        raise RuntimeError("Java is required for the historical proof")
    subprocess.run([sys.executable, "-B", str(HERE / script), "--java", java, "--jar", str(jar),
                    "--output", str(folder), *args], cwd=ROOT, check=True)
    return read(folder / filename)


def request_cutovers(jar, output):
    java = os.environ.get("GASS_STAGE6_JAVA") or shutil.which("java")
    path = STAGE / "6a/fixtures/jvm-request-recovery.py"
    specification = importlib.util.spec_from_file_location("original_request_fixture", path)
    fixture = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(fixture)
    output.mkdir()
    product = fixture.Product(java, jar.resolve(), output.resolve(), 1)
    try:
        run = fixture.start_failed_device(product, fixture.seed(product))
        before = product.checkpoint(run)
        product.step(run, "enqueue")
        after = product.checkpoint(run)
        assert not before["requests"] and after["requests"][0]["status"] == "PENDING"
        product.step(run, "finish-before-forking")
        live = product.checkpoint(run)
        assert live["requests"][0]["status"] == "COMPLETED"
        result = {}
        for label, snapshot in (("fork-before-request", before), ("fork-after-request", after)):
            sequence = snapshot["events"][-1]["sequence"]
            child = product.call("POST", f"/runs/{run}/fork",
                                 {"sequence": sequence, "label": label}, key=label)["id"]
            actual = product.checkpoint(child)
            active, = product.rows("SELECT COUNT(*) FROM simulation_agent_request "
                                   "WHERE run_id=? AND lease_sequence IS NOT NULL", (child,))[0]
            assert product.checkpoint(run) == live
            result[label] = {"historical": snapshot, "child": actual, "cutSequence": sequence, "activeLeases": active}
        (output / "request-forks.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result
    finally:
        product.close()


def request_fork_proof(name, evidence):
    at_cut, child = evidence["historical"], evidence["child"]
    assert len(at_cut["requests"]) == len(child["requests"]) <= 1
    fields = ("requestId", "status", "dueSimulationTime", "priority", "sources")
    pending_match = all(all(a[key] == b[key] for key in fields) and not a["taskIds"]
                        for a, b in zip(child["requests"], at_cut["requests"], strict=True))
    no_copied_effect = not child["receipts"] and not any(
        row["eventType"] in {"MODEL_REQUESTED", "ACTION_ACCEPTED", "WORLD_EXPANDED"} for row in child["events"])
    beyond = sum(source["sequence"] > evidence["cutSequence"] for row in child["requests"] for source in row["sources"])
    return {"state": {"inheritedActiveParentLeaseCount": evidence["activeLeases"], "futureParentEventCount": beyond},
            "query": [{"case": name, "matchingHistoricalStateAndQueue": pending_match and no_copied_effect
                       and child["state"] == at_cut["state"] and child["time"] == at_cut["time"]
                       and child["version"] == at_cut["version"]}]}


def effect_count(before, after, action):
    return len([row for row in after["receipts"] if row["action"] == action]) - len(
        [row for row in before["receipts"] if row["action"] == action])


def recovery(values, report):
    first, second = report["jvmDatabaseIdentity"]
    database = (first["device"], first["inode"]) == (second["device"], second["inode"]) and first["inode"] > 0
    pids = first["pid"] != second["pid"]
    faults = [
        ("before-enqueue", "before-enqueue", "BEFORE_ENQUEUE"),
        ("after-enqueue-before-claim", "before-claim", "AFTER_ENQUEUE_BEFORE_CLAIM"),
        ("after-claim-before-start", "before-model", "AFTER_CLAIM_BEFORE_START"),
    ]
    for name, key, point in faults:
        row = report["cases"][key]
        before, final = row["beforeRestart"], row["afterRestart"]
        reopen = report["afterOpenBeforeResume"][before["run"]]
        requests = before["sqliteRequests"]
        if key == "before-enqueue":
            assert not requests and before["version"] == 1
        elif key == "before-claim":
            pending, = requests
            assert pending["status"] == "PENDING" and pending["lease_sequence"] is None
        else:
            running, = requests
            assert running["status"] == "RUNNING" and running["lease_sequence"]
            assert not events(before, "MASTER_TASK_STARTED") and reopen["sqliteRequests"][0]["lease_sequence"] is None
        assert before["run"] == reopen["run"] == final["run"]
        effects = effect_count(before, final, "RESET_DEVICE")
        values[f"s6-18-{name}"] = {
            "state": {"lostWork": int(final["requests"][0]["status"] != "COMPLETED"),
                      "duplicateBusinessEffects": max(effects - 1, 0),
                      "logicalTimeAdvanceOnRestart": reopen["time"] - before["time"],
                      "distinctJvm": pids, "directSameDatabase": database},
            "receipts": [{"case": name, "committedBusinessEffectCount": effects, "observedFaultPoint": point}],
        }
    control = report["noFaultControl"]
    count = len([row for row in control["receipts"] if row["action"] == "RESET_DEVICE"])
    assert not any(row["run"] == control["run"] for row in (report["cases"][k]["beforeRestart"] for _, k, _ in faults))
    values["s6-18-no-fault-control"] = {
        "state": {"lostWork": int(control["requests"][0]["status"] != "COMPLETED"),
                  "duplicateBusinessEffects": max(count - 1, 0),
                  "logicalTimeAdvanceOnRestart": 0, "distinctJvm": False, "directSameDatabase": database},
        "receipts": [{"case": "no-fault-control", "committedBusinessEffectCount": count, "faultInvocationCount": 0}],
    }
    for name, row in [("pause-while-reasoning", report["cases"]["pause-during-model"]),
                      ("restart-after-action-before-completion", report["cases"]["after-action"])]:
        before = row.get("paused", row.get("beforeRestart"))
        after = row.get("continued", row.get("afterRestart"))
        assert before["run"] == after["run"] and after["sqliteRequests"][0]["lease_sequence"] is None
        commands = [item["command_id"] for item in after["sqliteReceipts"]]
        repeated = any(commands.count(item["command_id"]) != 1 for item in before["sqliteReceipts"])
        old = before["sqliteRequests"][0]["claimed_sequence"]
        claims = events(after, "REASONING_REQUEST_CLAIMED")
        assert old and claims[-1]["sequence"] > old
        values[f"s6-19-{name}"] = {
            "state": {"countOfDuplicateEffects": len(commands) - len(set(commands)),
                      "staleLeaseEffects": len(after["sqliteReceipts"]) - len(before["sqliteReceipts"])},
            "receipts": [{"case": name, "committedBeforeRetryActionRepeated": repeated}],
        }


def approvals(values, report):
    assert report["firstPid"] != report["secondPid"] and report["sameDatabase"]
    for decision, label in [("APPROVED", "approval"), ("REJECTED", "reject"), ("EXPIRED", "expire")]:
        item = report["cases"][decision]
        before, reset, final = (item[key] for key in ("beforeRestart", "afterRestart", "afterResolution"))
        req, = events(before, "KNOWLEDGE_APPROVAL_REQUESTED")
        resolved, = events(final, "KNOWLEDGE_APPROVAL_RESOLVED")
        assert resolved["payload"]["candidateId"] == req["payload"]["candidateId"]
        assert resolved["payload"]["decision"] == decision
        verified_imports = events(final, "WORLD_EXPANDED")
        receipt = any(item["payload"].get("receiptId") for item in verified_imports)
        name = f"{label}-after-restart"
        values[f"s6-20-{name}"] = {
            "state": {"pendingApprovalSurvivedRestart": before == reset and before["requests"][0]["status"] == "WAITING_INPUT",
                      "importLogicalTimeDelta": final["time"] - reset["time"],
                      "insertedByUnapprovedRequest": len(events(reset, "WORLD_EXPANDED"))
                      if decision == "APPROVED" else len(verified_imports)},
            "events": [{"case": name, "hasImportReceipt": receipt}],
        }
    for label, row in report["approvalForks"].items():
        child = row["child"]
        request, = child["requests"]
        cut = row["cutSequence"]
        parent = report["cases"]["APPROVED"]
        before = parent["beforeRestart"] if label == "before-import" else parent["afterResolution"]
        previously = parent["beforeRestart"]["requests"][0]
        name = f"fork-{label}"
        values[f"s6-21-{name}"] = {
            "state": {"inheritedActiveParentLeaseCount": row["activeLeases"],
                      "futureParentEventCount": sum(item["sequence"] > cut for item in request["sources"])},
            "query": [{"case": name, "matchingHistoricalStateAndQueue":
                       child["state"] == before["state"] and request["requestId"] == previously["requestId"]
                       and request["sources"] == previously["sources"] and not request["taskIds"]}],
        }


def bank(run):
    initial, changed = run["before"], run["transfer"]
    before = {row["id"]: row["properties"]["balanceMinor"] for row in initial["state"] if row["type"] == "BANK_ACCOUNT"}
    after = {row["id"]: row["properties"]["balanceMinor"] for row in changed["state"] if row["type"] == "BANK_ACCOUNT"}
    actual, = [row for row in events(changed, "ACTION_ACCEPTED") if row["payload"]["actionType"] == "TRANSFER"]
    payload = actual["payload"]
    calls = [entry["arguments"] for entry in run["readOnlyMcp"] if entry["method"] == "tools/call"]
    return {"state": {"senderDeltaMinor": min(after[k]-before[k] for k in before),
                      "receiverDeltaMinor": max(after[k]-before[k] for k in before),
                      "currencyNetDeltaMinor": sum(after.values())-sum(before.values()),
                      "externalWriteCount": sum(item != {"selector": "legacy-C", "depth": 0, "limit": 1} for item in calls)},
            "receipts": [{"sameCommandEffectCount": effect_count(initial, changed, "TRANSFER"),
                          "bindsActualAndExpectedVersion": payload["inputVersion"] == initial["version"]
                          and payload["outputVersion"] == changed["version"]}]}


def device_restart(values, observations):
    read = observations["restarted"]
    final, control = read["final"], observations["protected"]
    accepted = len([row for row in final["receipts"] if row["action"] == "ACTIVATE_BACKUP_D"])
    same = read["sameSqlite"] and read["firstJvm"] != read["secondJvm"]
    receipts = [{"committedEffects": accepted}]
    values["e2e-o-real-jvm-restart"] = {
        "state": {"sameDatabase": same, "distinctJvm": read["firstJvm"] != read["secondJvm"]}, "receipts": receipts,
    }
    semantic = lambda frame: [(row["action"], row["simulationTime"], row["outputVersion"]) for row in frame["receipts"]]
    values["s6-38-actual-restart-and-no-fault-control"] = {
        "state": {"sameDatabase": same, "equivalentToNoFaultControl":
                  final["state"] == control["state"] and semantic(final) == semantic(control)
                  and final["time"] == control["time"] and final["version"] == control["version"]},
        "receipts": receipts,
    }


def bank_history(values, raw):
    pending = read(raw / "pending-import.json")
    before, after = pending["sourcesBefore"], pending["sourcesAfter"]
    simulated = [row for row in before if row["origin"] == "SIMULATED"]

    def normalized_receipt(value):
        normalized = dict(value)
        for field in ("changedFields", "readers", "actionRoles"):
            if field in value:
                normalized[field] = {key: sorted(items) for key, items in value[field].items()}
        return normalized

    values["stage05-002-pending-import-recovery"] = {
        "state": {"simulatedOriginRetained": bool(simulated) and all(row in after for row in simulated),
                  "disabledRelationsRemainDisabled": pending["edge"]["enabled"] is False},
        "receipts": [{"recoveryDuplicatedImportedEffects":
                      len(pending["expansions"]) != 1
                      or normalized_receipt(pending["committed"]) != normalized_receipt(pending["replayed"])}],
    }
    history = read(raw / "historical-read.json")
    unchanged = history["liveBefore"] == history["liveAfter"] and history["journalBefore"] == history["journalAfter"]
    provider_called = history["providerBefore"] != history["providerAfter"]
    values["stage05-002-historical-read-only"] = {
        "state": {"simulatedOriginRetained": any(row["origin"] == "SIMULATED" for row in history["sources"]),
                  "parentRunUnchanged": unchanged},
        "query": [{"historyTriggeredProviderRead": provider_called, "historyTriggeredWrites": not unchanged}],
    }
    values["s6-38-historical-regression"] = {
        "state": {"historicalReadsOnly": unchanged and not provider_called, "parentRunUnchanged": unchanged},
        "query": [{"originalHistoricalExpectationMatched": history["atCut"] == history["historySnapshot"]}],
    }


def leak_ranking(raw):
    audit = read(raw / "executed-all-matched.json")
    query = graph_audit(audit)
    local = query["result"]
    rank = local["pathRanking"]
    allowed = set(query["scopeIds"])
    referenced = {item for route in rank["paths"] for item in route} | {row["id"] for row in local["entities"]}
    completion, = audit["savedCompletion"]
    global_sample = read(raw / "scope-external.json")
    global_query = graph_audit(global_sample)
    assert global_query["result"]["externalCoverage"] != "COMPLETE"
    match = all(rank[field] == query["effectiveArguments"][field] for field in ("from", "to", "rankByType"))
    return {"state": {"offScopeDataExposed": not referenced <= allowed,
                      "externalGlobalGoalCompletedFromLocalProof": bool(global_sample["savedCompletion"])},
            "query": [{"proofRangeMatchesExecutedQuery":
                       match and audit["graphAudit"]["sequence"] in completion["payload"]["evidenceSequences"]}]}


def cancelled(report):
    before, after = report["beforeStop"], report["afterReply"]
    assert report["leaseBeforeStop"] and report["leaseAfterStop"] is None
    assert before["run"] == after["run"] and after["requests"][0]["status"] == "CANCELLED"
    old = [row["sequence"] for row in before["receipts"]]
    new = [row["sequence"] for row in after["receipts"]]
    return {"state": {"countOfDuplicateEffects": len(new) - len(set(new)),
                      "staleLeaseEffects": len(set(new) - set(old))},
            "receipts": [{"case": "expired-lease-after-cancel",
                          "committedBeforeRetryActionRepeated": any(new.count(seq) != 1 for seq in old)}]}


def browser_history(values, measurements):
    evidence = measurements["browser"]["capture"]
    observed = evidence["persistedAfterReconnect"]
    journal = {row["sequence"]: row for row in observed}
    origin = journal[evidence["approvalRequest"]]
    resolved, = [row for row in observed if row["eventType"] == "KNOWLEDGE_APPROVAL_RESOLVED"]
    cause = resolved["payload"]["causeEventRef"]
    task_id = origin["payload"]["taskId"]
    dispatched = [row for row in observed if row["eventType"] == "SUBTASK_DISPATCHED"
                  and row["payload"].get("taskId") == task_id and row["sequence"] < origin["sequence"]]
    receipt, = [row for row in observed if row["eventType"] == "WORLD_EXPANDED"]
    values["e2e-o-browser-task-and-approval"] = {
        "state": {"taskToApprovalCorrelated": len(dispatched) == 1 and cause == {
            "runId": origin["runId"], "sequence": origin["sequence"]}},
        "events": [{"approvalWasExplicit": len(evidence["approvalRequests"]) == 1
                    and evidence["approvalRequests"][0]["method"] == "POST"
                    and resolved["payload"]["decision"] == "APPROVED"
                    and origin["payload"]["candidateId"] == resolved["payload"]["candidateId"] == evidence["approvalCandidate"]
                    and receipt["sequence"] > resolved["sequence"]}],
    }
    prior, final = evidence["timelineBeforeOffline"], evidence["recoveredTimeline"]
    checkpoint, revoked = evidence["observedCheckpoint"], evidence["revoked"]
    cursor = [row for row in evidence["streamCursors"] if row["eventCount"] >= evidence["streamCountBeforeOffline"]
              and int(row.get("lastEventId") or row.get("after") or -1) == checkpoint]
    sse = measurements["browser"]["streams"][evidence["streamCountBeforeOffline"]:]
    resumed = bool(cursor) and any(row["sequence"] == revoked and row["runId"] == origin["runId"] for row in sse)
    result = {
        "state": {"duplicateTimelineRows": len(final) - len(set(final)),
                  "timelineOrdered": final == sorted(final) and final == [row["sequence"] for row in observed]},
        "events": [{"resumedFromObservedCheckpoint":
                    resumed and prior[-1] == checkpoint and checkpoint < revoked
                    and journal[revoked]["eventType"] == "EXTERNAL_GRANT_REVOKED"}],
    }
    values["e2e-o-sse-disconnect"] = result
    values["s6-38-sse-reconnect"] = result


def device_denials(jar, output):
    spec = importlib.util.spec_from_file_location("closed_loop_denials", HERE / "device-closed-loop.py")
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    java = os.environ.get("GASS_STAGE6_JAVA") or shutil.which("java")
    output.mkdir()
    protocol = fixture.Protocol()
    product = None
    try:
        product = fixture.JVM.Product(java, jar.resolve(), output.resolve(), 1)
        model = product.call("POST", "/models", {
            "name": "Same-run negative Action control", "baseUrl": protocol.origin + "/v1",
            "modelName": "fixture", "temperature": 0, "maxTokens": 1024, "timeoutSeconds": 20, "concurrency": 1,
        })["id"]
        original_call = product.call

        def register(method, route, body=None, **kwargs):
            if method == "POST":
                if route == "/worlds":
                    body["entities"].append({"id": "E", "type": "DEVICE", "name": "Unauthorized control E",
                                             "properties": {"status": "NORMAL"}})
                elif route == "/rules":
                    for key in ("grant", "agentRequest"):
                        body[key]["allowedActions"].append("FAIL_DEVICE")
            return original_call(method, route, body, **kwargs)

        product.call = register
        try:
            scenario = fixture.JVM.seed(product, model)
        finally:
            product.call = original_call
        run = fixture.JVM.start_failed_device(product, scenario)
        product.rows("UPDATE simulation_run SET reasoning_limits_json=json_set(reasoning_limits_json, "
                     "'$.actionsPerRequest', 1) WHERE id=?", (run,))
        limit, = product.rows("SELECT json_extract(reasoning_limits_json,'$.actionsPerRequest') "
                              "FROM simulation_run WHERE id=?", (run,))[0]
        assert limit == 1
        product.step(run, "enqueue-negative-controls")
        read = product.checkpoint(run)
        assert product.call("GET", f"/runs/{run}")["status"] == "PAUSED"
        stale = {"agentId": "operator", "expectedVersion": read["version"] - 1,
                 "decision": {"targetKind": "ENTITY", "targetId": "A", "actionType": "RESET_DEVICE",
                              "parameters": {}, "reason": "Independent stale version control"}}
        conflict = product.call("POST", f"/runs/{run}/actions", stale, key="independent-stale-action", status=409)
        stale_outcome = {"case": "stale", "before": read, "after": product.checkpoint(run),
                         "posted": stale, "httpStatus": 409, "response": conflict}
        unauthorized = {"agentId": "operator", "expectedVersion": read["version"],
                        "decision": {"targetKind": "ENTITY", "targetId": "E", "actionType": "FAIL_DEVICE",
                                     "parameters": {}, "reason": "Independent scope denial control"}}
        response = product.call("POST", f"/runs/{run}/actions", unauthorized, key="independent-forbidden-action")
        denied = product.checkpoint(run)
        previous = {row["sequence"] for row in events(read, "ACTION_REJECTED")}
        rejected, = [row["payload"] for row in events(denied, "ACTION_REJECTED") if row["sequence"] not in previous]
        assert rejected["targetId"] == "E" and rejected["commandId"] == "independent-forbidden-action"
        scope_outcome = {"case": "unauthorized", "before": read, "after": denied,
                         "posted": unauthorized, "response": response, "receipt": rejected}
        measured = {}

        def capture(key, arguments):
            def observe():
                measured[key] = product.checkpoint(run)
                return arguments
            return observe

        proposed = [
            ("control", "submit_reset_device", "A", read["version"]),
            ("budget", "submit_fail_device", "A", read["version"] + 1),
        ]
        verbs = []
        for label, tool, target, version in proposed:
            verbs.extend([
                ("operate", {"goal": "Independent budget control A"}),
                (tool, capture(label + "Before", {
                    "targetId": target, "expectedVersion": version, "parameters": {},
                    "reason": "Independent Stage 6 negative Action control",
                })),
                (None, capture(label + "After", None)),
            ])
        verbs.append(("generate_response", {"response": fixture.APPROVAL.REPORT}))
        protocol.script(product, run, "device-denials", verbs)
        fixture.settling(product, run, "test-independent-denials", lambda:
                          product.call("GET", f"/runs/{run}/reasoning-requests")[0]["status"] == "COMPLETED")
        assert not protocol.commands and not protocol.violations
        assert all(before["run"] == run for before in measured.values())
        by_case = {"unauthorized": scope_outcome, "stale": stale_outcome}
        for label, _, target, version in proposed:
            before, after = measured[label + "Before"], measured[label + "After"]
            prior = {row["sequence"] for row in events(before, "ACTION_TASK_RECEIPT")}
            action, = [row["payload"] for row in events(after, "ACTION_TASK_RECEIPT") if row["sequence"] not in prior]
            assert action["targetId"] == target and action["inputVersion"] == version
            by_case[label] = {"case": label, "before": before, "after": after, "receipt": action}
        (output / "denials.json").write_text(json.dumps({"run": run, "cases": by_case}, ensure_ascii=False),
                                              encoding="utf-8")
        decisions = {key: row["receipt"]["code"] for key, row in by_case.items() if "receipt" in row}
        denials = [by_case[key] for key in ("stale", "unauthorized", "budget")]
        assert by_case["control"]["receipt"]["accepted"] and not by_case["budget"]["receipt"]["accepted"]
        assert stale_outcome["before"]["events"] == stale_outcome["after"]["events"]
        return {"state": {"worldVersionUnchangedOnDenial": all(
                            row["before"]["version"] == row["after"]["version"] for row in denials),
                          "unauthorizedWrites": len(by_case["unauthorized"]["after"]["receipts"])
                          - len(by_case["unauthorized"]["before"]["receipts"])},
                "receipts": [{"staleRejected": stale_outcome["httpStatus"] == 409
                              and stale["expectedVersion"] != stale_outcome["before"]["version"],
                              "unauthorizedRejected": decisions["unauthorized"] == "ACTION_TARGET_HIDDEN",
                              "budgetRejected": decisions["budget"] == "ROUND_ACTION_LIMIT"}]}
    finally:
        if product:
            product.close()
        protocol.close()


def guarded_leak_regression(bank_observation, raw):
    transfer = bank(bank_observation)
    history = read(raw / "historical-read.json")
    leak = read(raw / "leak-causal-action.json")
    action, cause = leak["action"], leak["cause"]
    ref = action["payload"]["causeEventRef"]
    reads = int(history["providerBefore"] != history["providerAfter"]
                or history["liveBefore"] != history["liveAfter"] or history["journalBefore"] != history["journalAfter"])
    changed = int(leak["parentBefore"] != leak["parentAfter"] or leak["eventsBefore"] != leak["eventsAfter"])
    return {"state": {"bankCurrencyNetChangeMinor": transfer["state"]["currencyNetDeltaMinor"],
                      "readOnlyReplayMutations": reads, "parentChangesFromFork": changed},
            "receipts": [{"effect": "bank-one-cent", "appliedCount": transfer["receipts"][0]["sameCommandEffectCount"]},
                         {"effect": "leak-action", "hasCausalEvent":
                           ref == {"runId": cause["runId"], "sequence": cause["sequence"]}}]}


def measure(backend, raw, output):
    constructor = {}
    for projected, suffix in zip(original_queries(raw),
                                 ("natural-language-14", "endpoint-domains-6", "executed-proof-19"), strict=True):
        constructor[f"e2e-k-historical-verbatim-{suffix}"] = projected
        constructor[f"stage05-003-{suffix.replace('endpoint-domains', 'endpoint-domain')}"] = projected
    constructor["e2e-k-external-point-lookup-and-original-global-scope"] = point_and_global(raw)
    constructor["stage05-003-external-lookup-and-global-scope"] = constructor["e2e-k-external-point-lookup-and-original-global-scope"]
    constructor["s6-37-reimport-preserves-state"] = branch_origin(raw)
    constructor["stage05-002-non-head-simulated-origin"] = constructor["s6-37-reimport-preserves-state"]
    bank_history(constructor, raw)
    constructor["s6-37-leak-ranking-proof"] = leak_ranking(raw)
    jar, = (backend / "bootstart/target").glob("bootstart-*.jar")
    recovery(constructor, run_product(jar, output / "recovery", "reviewer-recovery.py", "request-recovery.json"))
    approvals(constructor, run_product(jar, output / "approval", "approval-recovery.py", "approval-recovery.json"))
    constructor["s6-19-expired-lease-after-cancel"] = cancelled(
        run_product(jar, output / "cancellation", "cancel-lease.py", "cancel-lease.json"))
    bank_observation = run_product(jar, output / "bank", "bank-compatibility.py", "bank-observations.json")
    constructor["s6-37-bank-one-cent-idempotency"] = bank(bank_observation)
    constructor["g-11-observed"] = guarded_leak_regression(bank_observation, raw)
    device_restart(constructor, run_product(jar, output / "device", "device-closed-loop.py",
                                           "device-observations.json", "--extended"))
    for name, row in request_cutovers(jar, output / "request-cuts").items():
        constructor[f"s6-21-{name}"] = request_fork_proof(name, row)
    browser = os.environ.get("GASS_STAGE6_BROWSER") or shutil.which("chrome")
    built = Path(os.environ.get("GASS_STAGE6_FRONTEND_DIST", ROOT / "frontend/dist"))
    if browser and (built / "index.html").is_file():
        browser_history(constructor, run_product(jar, output / "browser", "workbench-browser.py", "observations.json",
                                                 "--closeout", "--browser", browser, "--dist", str(built)))
    constructor["s6-38-stale-unauthorized-and-budget"] = device_denials(jar, output / "denials")
    return constructor
