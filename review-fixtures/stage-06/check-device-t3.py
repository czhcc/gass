"""Reconcile an actual product journal and reject violations of the five T3 amendments."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/acceptance"))

import stage6_binding as binding
import stage6_evidence as evidence
from stage_gate import GateError


def check(case, rules, event_capture):
    events = event_capture["events"]
    evidence.check_device_events(rules, events, event_capture["runId"], len(events), 3, case_id=case,
                                 claim_witness=event_capture["claims"], lifecycle_witness=event_capture["lifecycle"])


def rejection_controls(case, rules, event_capture):
    def find(record, name, tick=3):
        return next(row for row in record["events"] if row["eventType"] == name and row["simulationTime"] == tick)

    def mutate(record, event, changes, tick=3):
        find(record, event, tick)["payload"].update(changes)

    def round_collision(record):
        earlier = find(record, "REASONING_ROUND_FINISHED", 1)["payload"]["round"]
        for kind in ("REASONING_ROUND_STARTED", "REASONING_ROUND_FINISHED", "OBJECTIVE_COMPLETION_RECORDED",
                     "OBJECTIVE_REVIEWED"):
            mutate(record, kind, {"round": earlier})
        find(record, "SCENARIO_EVALUATED")["payload"]["outcome"]["evaluatedRound"] = earlier
        for task in record["lifecycle"]["tasks"]:
            if task["input"] == 6:
                task["round"] = earlier

    def foreign_delivery(record):
        delivery = next(row for row in record["events"] if row["eventType"] == "DOMAIN_EVENT_PROCESSED"
                        and row["simulationTime"] == 1 and row["payload"].get("stateVersion") == 4)
        delivery["payload"]["actionRunId"] = "foreign"

    controls = {
        "wrong-evaluation-actor": lambda record: find(record, "SUBTASK_DISPATCHED").update(agentId="s6-action"),
        "premature-evaluation": lambda record: find(record, "SCENARIO_EVALUATED").update(simulationTime=2),
        "wrong-proof-scope": lambda record: mutate(record, "OBJECTIVE_COMPLETION_RECORDED", {"goalScope": "EXTERNAL_GRAPH"}),
        "wrong-proof-reference": lambda record: mutate(record, "OBJECTIVE_COMPLETION_RECORDED", {"evidenceSequences": [1]}),
        "foreign-delivery": foreign_delivery,
        "tasks-reuse-activation-round": round_collision,
        "unfinished-queue": lambda record: mutate(record, "SCENARIO_EVALUATED", {"queueState": "PENDING"}),
        "misstated-outcome": lambda record: find(record, "SCENARIO_EVALUATED")["payload"]["outcome"].update(result="MET"),
        "stale-coverage": lambda record: find(record, "GRAPH_QUERY_RESULT")["payload"]["result"].update(coverageRevision=-1),
        "evaluation-with-effect": lambda record: record["lifecycle"]["actions"].append({"time": 3, "actionRunId": "extra"}),
        "duplicate-proof": lambda record: duplicate_proof(record, find(record, "OBJECTIVE_COMPLETION_RECORDED")),
    }
    results = {}
    for label, mutate_record in controls.items():
        probe = deepcopy(event_capture)
        mutate_record(probe)
        try:
            check(case, rules, probe)
        except GateError as error:
            results[label] = str(error)
        else:
            raise ValueError(f"Invalid device observation accepted: {label}")
    return results


def duplicate_proof(record, evidence_row):
    duplicate = deepcopy(evidence_row)
    duplicate["sequence"] = len(record["events"]) + 1
    record["events"].append(duplicate)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("first_layer", type=Path)
    parser.add_argument("observation", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--assertion", choices=sorted(binding.DEVICE_T3_CASES), default="e2e-n-observed")
    args = parser.parse_args()
    frozen = json.loads(args.first_layer.read_bytes())
    capture = json.loads(args.observation.read_bytes())
    device = next(row for row in frozen["manifest"]["verification"] if row["id"] == "STAGE6-DEVICE-E2E")
    cases = device["capture"]["proof"]["state"]["cases"]
    amended = {}
    results = {"runId": capture["runId"], "caseResults": {}, "mode": "ACTUAL_SQLITE_JOURNAL_DIAGNOSTIC"}
    for case in sorted(binding.CLAIM_CASES):
        rules = deepcopy(cases[case]["eventMatch"])
        rules["auxiliary"].append(binding.CLAIM_EVENT)
        binding.revise_device_lifecycle(rules, case)
        if case in binding.DEVICE_T3_CASES:
            rules["evaluation"] = binding.DEVICE_T3_EVALUATION
            try:
                check(case, rules, capture)
            except GateError as error:
                results["caseResults"][case] = str(error)
            else:
                results["caseResults"][case] = "MATCHED_THIS_DIAGNOSTIC_WITNESS"
        amended[case] = rules
    results["deviceRulesSha256"] = binding.checksum(amended)
    case = args.assertion
    check(case, amended[case], capture)
    results["rejectedControls"] = rejection_controls(case, amended[case], capture)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
