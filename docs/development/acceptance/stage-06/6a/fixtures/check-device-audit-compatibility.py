import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, "scripts/acceptance")
from stage6_evidence import check_device_events
from stage_gate import GateError

root = Path("docs/development/acceptance/stage-06")
frozen = json.loads((root / "business-contract.json").read_bytes())
profile = next(v for v in frozen["manifest"]["verification"] if v["id"] == "STAGE6-DEVICE-E2E")
cases = profile["capture"]["proof"]["state"]["cases"]
observed = json.loads(Path(sys.argv[1]).read_bytes())["cases"]["before-model"]["afterRestart"]
run_id = observed["run"]
new_event = next(e for e in observed["events"] if e["eventType"] == "REASONING_REQUEST_CLAIMED")
reports = []
for case_id, case in cases.items():
    contract = case.get("eventMatch")
    if not contract or not any(r["match"]["eventType"] == "REASONING_REQUEST_ENQUEUED" for r in contract["required"]):
        continue
    journal = []
    coordinates = {}
    for rule in contract["required"]:
        for _ in range(rule["count"]):
            record = copy.deepcopy(rule["match"])
            record.update(runId=run_id, sequence=len(journal) + 1)
            if "causedBy" in rule:
                record.setdefault("payload", {})["causeEventRef"] = {
                    "runId": run_id, "sequence": coordinates[rule["causedBy"]],
                }
            journal.append(record)
        coordinates[rule["id"]] = journal[-1]["sequence"]
    tail = len(journal)
    final_time = max(new_event["simulationTime"], *(event["simulationTime"] for event in journal))
    check_device_events(contract, journal, run_id, tail, final_time)
    journal.append(dict(new_event, runId=run_id, sequence=tail + 1))
    try:
        check_device_events(contract, journal, run_id, tail + 1, final_time)
    except GateError as failure:
        assert str(failure) == "unapproved device event", failure
        reports.append({"assertionId": case_id, "controlAccepted": True, "actualEventRejected": str(failure)})
    else:
        raise AssertionError("Frozen event contract accepted observed request claim")
assert reports
print(json.dumps({"verificationId": profile["id"], "actualSample": new_event,
                  "control": "Synthetic projection of the unchanged frozen requirements; not a 6C business execution.",
                  "results": reports}, indent=2))
