"""Verify the approved seven-case lifecycle against actual read-only device observations."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/acceptance"))

import stage6_binding as binding
import stage6_evidence as evidence
import stage6_product as product
from stage_gate import GateError


def run_journal(connection, run):
    return [{"runId": run, "sequence": sequence, "agentId": actor, "eventType": kind,
             "simulationTime": tick, "payload": json.loads(payload)}
            for sequence, actor, kind, tick, payload in connection.execute(
                "SELECT sequence_no,agent_id,event_type,simulation_time,payload_json"
                " FROM simulation_event WHERE run_id=? ORDER BY sequence_no", (run,))]


def read_case(connection, observed):
    run = observed["run"]
    events = run_journal(connection, run)
    assert [{key: value for key, value in event.items() if key not in {"runId", "agentId"}}
            for event in events] == observed["events"]
    return events, product.request_claim_witness(connection, run), product.device_lifecycle_witness(connection, run)


def check_rejections(events, run, witness):
    def edit(kind, clock, actor=None):
        return next(row for row in journal if row["eventType"] == kind and row["simulationTime"] == clock
                    and (actor is None or row["agentId"] == actor))

    mutations = {
        "wrong-candidate": lambda: edit("KNOWLEDGE_APPROVAL_RESOLVED", 1)["payload"].update(candidateId="other"),
        "unapproved-operator": lambda: edit("KNOWLEDGE_APPROVAL_RESOLVED", 1)["payload"].update(approvedBy="other"),
        "cross-run-approval": lambda: edit("KNOWLEDGE_APPROVAL_RESOLVED", 1)["payload"]["causeEventRef"].update(runId="other"),
        "wrong-external-source-version": lambda: edit("EXTERNAL_GRAPH_QUERY", 1)["payload"].update(sourceVersion="other"),
        "wrong-external-coverage": lambda: edit("EXTERNAL_GRAPH_QUERY", 1)["payload"]["coverage"].update(hasMore=True),
        "wrong-import-origin": lambda: edit("WORLD_EXPANDED", 1)["payload"].update(origin="SIMULATED"),
        "stale-query": lambda: edit("GRAPH_QUERY_RESULT", 1, "s6-action")["payload"]["result"].update(version=2),
        "stale-coverage": lambda: edit("GRAPH_QUERY_RESULT", 1, "s6-action")["payload"]["result"].update(coverageRevision=0),
        "foreign-query-scope": lambda: edit("GRAPH_QUERY_RESULT", 1, "s6-query")["payload"]["scopeIds"].append("E"),
        "wrong-activation-target": lambda: edit("ACTION_TASK_RECEIPT", 1)["payload"].update(targetId="E"),
        "wrong-receipt-actor": lambda: edit("ACTION_TASK_RECEIPT", 1)["payload"].update(actorId="other"),
        "wrong-accepted-action-identity": lambda: edit("ACTION_ACCEPTED", 1, "s6-action")["payload"].update(actionRunId="other"),
        "foreign-request-completed": lambda: edit("REASONING_REQUEST_COMPLETED", 1)["payload"].update(requestId="other"),
        "repeat-terminal": lambda: journal.append(deepcopy(edit("MASTER_TASK_COMPLETED", 1))),
        "repeat-activation": lambda: journal.append(deepcopy(edit("ACTION_ACCEPTED", 1, "s6-action"))),
        "lost-action-permission": lambda: next(role for role in durable["agents"] if role["id"] == "s6-action").update(
            allowedActions=[]),
    }
    result = {}
    for name, mutate in mutations.items():
        journal, durable = deepcopy(events), deepcopy(witness)
        mutate()
        try:
            evidence.verify_device_lifecycle(journal, run, "through-activation", durable)
        except GateError as error:
            result[name] = str(error)
        else:
            raise AssertionError(f"Device lifecycle accepted {name}")
    return result


def check(args):
    data = json.loads(args.observations.read_bytes())
    contract = json.loads(args.first_layer.read_bytes())
    manifest = contract["manifest"]
    definition = next(row for row in manifest["verification"] if row["id"] == "STAGE6-DEVICE-E2E")
    cases = definition["capture"]["proof"]["state"]["cases"]
    result = {"runProofs": {}, "wholeJournalControls": {}}
    with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        for key, mode in (("browserRun", "through-activation"), ("approved", "through-import")):
            actual = data[key]
            run = actual["run"]
            events, claims, witness = read_case(connection, actual)
            evidence.verify_claims(events, claims)
            bound, consumed, identities = evidence.verify_device_lifecycle(events, run, mode, witness)
            result["runProofs"][key] = {"runId": run, "journalSha256": product.journal_digest(events),
                                        "eventCount": len(events), "bound": bound, "consumed": sorted(consumed),
                                        "identities": identities}
            if key == "browserRun":
                result["lifecycleRejectedControls"] = check_rejections(events, run, witness)
            for ident in sorted(ident for ident in binding.CLAIM_CASES if binding.device_lifecycle(ident) == mode):
                rules = deepcopy(cases[ident]["eventMatch"])
                rules["auxiliary"].append(binding.CLAIM_EVENT)
                binding.revise_device_lifecycle(rules, ident)
                try:
                    evidence.check_device_events(rules, events, run, len(events), actual["time"], case_id=ident,
                                                 claim_witness=claims, lifecycle_witness=witness)
                except GateError as error:
                    result["wholeJournalControls"][ident] = {"status": "BLOCKED", "firstReason": str(error)}
                else:
                    result["wholeJournalControls"][ident] = {"status": "MATCHED_THIS_DIAGNOSTIC_WITNESS"}
    result["observationsSha256"] = hashlib.sha256(args.observations.read_bytes()).hexdigest()
    result["firstLayerSha256"] = hashlib.sha256(args.first_layer.read_bytes()).hexdigest()
    result["mode"] = "DEVICE_LIFECYCLE_DIAGNOSTIC"
    args.output.write_bytes((json.dumps(result, indent=2) + "\n").encode())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Device lifecycle checks must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--first-layer", required=True, type=Path)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--observations", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    check(parser.parse_args())
