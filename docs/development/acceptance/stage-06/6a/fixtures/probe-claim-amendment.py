"""Read-only check of the seven owner-scoped claim-event changes against the pinned gate."""

import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path("docs/development/acceptance/stage-06")
sys.path.insert(0, "scripts/acceptance")
from stage6_binding import approved_slot, checksum, verify_transition
from stage6_evidence import validate_device_event_match
from stage_gate import GateError, timestamp


def main():
    original_raw = (ROOT / "business-contract.json").read_bytes()
    contract = json.loads(original_raw)
    manifest = contract["manifest"]
    observed = json.loads((ROOT / "6a/evidence/device-audit-compatibility.json").read_bytes())
    assertion_ids = {row["assertionId"] for row in observed["results"]}
    index = next(i for i, row in enumerate(manifest["verification"]) if row["id"] == observed["verificationId"])
    cases = manifest["verification"][index]["capture"]["proof"]["state"]["cases"]
    assert len(assertion_ids) == 7 and assertion_ids <= cases.keys()
    amended = copy.deepcopy(manifest)
    amended_cases = amended["verification"][index]["capture"]["proof"]["state"]["cases"]
    changes = []
    for assertion_id in sorted(assertion_ids):
        source = cases[assertion_id]["eventMatch"]
        proposed = copy.deepcopy(source)
        proposed["auxiliary"].append("REASONING_REQUEST_CLAIMED")
        amended_cases[assertion_id]["eventMatch"] = proposed
        path = ["verification", index, "capture", "proof", "state", "cases", assertion_id, "eventMatch", "auxiliary"]
        validate_device_event_match(source)
        assert path not in contract["executionBindings"] and not approved_slot(path)
        assert all(proposed[key] == source[key] for key in ("mode", "required", "forbidden"))
        try:
            validate_device_event_match(proposed)
        except GateError as failure:
            reason = str(failure)
            assert reason == "invalid frozen device event rules", failure
        else:
            raise AssertionError("The existing trusted matcher unexpectedly supports the proposed event")
        changes.append({
            "assertionId": assertion_id, "path": path,
            "oldAuxiliary": source["auxiliary"], "proposedAuxiliary": proposed["auxiliary"],
            "beforeSha256": checksum(source["auxiliary"]), "proposedSha256": checksum(proposed["auxiliary"]),
            "isExecutionBinding": False, "proposedRejected": reason,
        })
    # Both envelopes exist only in this read-only test of the transition function.
    frozen = contract["frozenAt"]
    approval = {"approvedAt": frozen, "approverRole": "\u9879\u76ee\u8d1f\u8d23\u4eba",
                "status": "APPROVED", "source": "transition control fixture"}
    chronology = {"approval": {"approvedAt": frozen}, "frozenAt": frozen}
    verify_transition(contract, {**approval}, {**manifest, **chronology}, [], timestamp(frozen))
    try:
        verify_transition(contract, {**approval}, {**amended, **chronology}, [], timestamp(frozen))
    except GateError as failure:
        transition = str(failure)
        assert transition == "frozen business contract differs from final manifest", failure
    else:
        raise AssertionError("Protected transition unexpectedly allowed the amendment as an execution binding")
    print(json.dumps({"contractSha256": hashlib.sha256(original_raw).hexdigest(),
                      "unchangedTransitionAccepted": True, "amendedTransitionRejected": transition,
                      "changes": changes}, indent=2))


if __name__ == "__main__":
    main()
