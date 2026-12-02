import copy
from datetime import datetime, timezone
import hashlib
import json
import unittest

import stage_gate as gate
import stage6_binding as binding


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


class BindingTest(unittest.TestCase):
    def setUp(self):
        self.base = {
            "stage": 6, "baselineCommit": "a" * 40, "plans": {}, "scope": {},
            "previousStages": [1, 2, 3, 4, 5], "prerequisiteRecords": [],
            "checks": [{"id": "S6-01", "required": True, "expected": "one receipt",
                        "scenario": "one event", "scenarioVariants": ["retry"],
                        "minimumEvidence": "JUnit and real state", "verificationIds": ["REQUEST"]}],
            "conditions": [{"id": "EXTERNAL-MODEL", "enabled": False}],
            "execution": {"budgets": {"maxOutputTokensPerCall": 128, "maxModelRequestsPerRun": 20,
                                      "maxActiveRuntimeSeconds": 60, "enforceTotalOutputReservation": True,
                                      "maxReservedOutputTokensPerRun": 256, "maxReasoningRequestsPerRun": 2,
                                      "maxDelegationsPerReasoningRequest": 1},
                          "reviewPolicy": {"role": "REVIEWER", "independent": True}},
            "verification": [{"id": "REQUEST", "required": True, "target": "candidate",
                              "capture": {"fixtures": None, "argv": ["python", "driver.py"],
                                          "proof": {"assertions": {"case": {"expected": 1}}}}}],
        }
        self.slot = ["verification", 0, "capture", "fixtures"]
        self.approval = {"status": "APPROVED", "approverRole": "项目负责人", "source": "fixture",
                         "approvedAt": "2026-01-01T00:00:00+00:00"}
        self.contract = {"schemaVersion": 1, "stage": 6, "frozenAt": "2026-01-01T01:00:00+00:00",
                         "manifest": self.base, "executionBindings": [self.slot]}
        self.final = copy.deepcopy(self.base)
        self.final["verification"][0]["capture"]["fixtures"] = {"driver.py": "b" * 64}
        self.final["frozenAt"] = "2026-01-01T04:00:00+00:00"
        self.final["approval"] = {"approvedAt": "2026-01-01T03:00:00+00:00"}
        self.reviews = [{"path": self.slot, "reviewerRole": "REVIEWER", "sessionId": "independent",
                         "reviewedAt": "2026-01-01T02:00:00+00:00", "status": "APPROVED",
                         "beforeSha256": digest(None), "afterSha256": digest({"driver.py": "b" * 64})}]

    def verify(self):
        binding.verify_transition(self.contract, self.approval, self.final, self.reviews,
                                  datetime(2026, 1, 1, 1, 30, tzinfo=timezone.utc))

    def test_reviewed_fixture_binding(self):
        self.verify()

    def test_scope_assertion_condition_and_budget_are_immutable(self):
        for edit in (
            lambda x: x["checks"].clear(), lambda x: x["checks"][0]["scenarioVariants"].clear(),
            lambda x: x["checks"][0].update(expected="any receipt"),
            lambda x: x["checks"][0].update(minimumEvidence="note"),
            lambda x: x["checks"][0]["verificationIds"].append("OTHER"),
            lambda x: x["conditions"][0].update(enabled=True),
            lambda x: x["execution"]["budgets"].update(maxModelRequestsPerRun=10),
            lambda x: x["execution"]["reviewPolicy"].update(independent=False),
        ):
            with self.subTest(edit=edit):
                final = copy.deepcopy(self.final)
                edit(self.final)
                with self.assertRaises(gate.GateError):
                    self.verify()
                self.final = final

    def test_contract_cannot_exclude_an_entire_check_or_assertion(self):
        for path in (["checks", 0], ["verification", 0, "capture", "proof", "assertions"]):
            self.contract["executionBindings"] = [path]
            with self.assertRaises(gate.GateError):
                self.verify()

    def test_missing_or_unrelated_review_is_rejected(self):
        saved = copy.deepcopy(self.reviews)
        self.reviews.clear()
        with self.assertRaises(gate.GateError):
            self.verify()
        self.reviews = saved
        self.reviews[0]["afterSha256"] = "c" * 64
        with self.assertRaises(gate.GateError):
            self.verify()

    def test_review_before_first_layer_or_after_second_approval_is_rejected(self):
        for time in ("2026-01-01T00:30:00+00:00", "2026-01-01T03:30:00+00:00"):
            self.reviews[0]["reviewedAt"] = time
            with self.assertRaises(gate.GateError):
                self.verify()

    def test_unauthorized_first_approval_and_chronology(self):
        self.approval["approverRole"] = "REVIEWER"
        with self.assertRaises(gate.GateError):
            self.verify()
        self.approval["approverRole"] = "项目负责人"
        self.approval["approvedAt"] = "2026-01-01T02:00:00+00:00"
        with self.assertRaises(gate.GateError):
            self.verify()

    def test_existing_fixture_or_minimum_junit_method_cannot_be_replaced(self):
        pinned = {"original.py": "a" * 64}
        self.base["verification"][0]["capture"]["fixtures"] = pinned
        self.reviews[0]["beforeSha256"] = digest(pinned)
        with self.assertRaisesRegex(gate.GateError, "existing execution minimum"):
            self.verify()

    def test_only_independently_authorized_claim_amendment_and_trust_migration_can_change(self):
        ids = (
            "e2e-n-observed", "e2e-n-unaffected-E", "s6-35-device-A-B-C-D-E",
            "s6-35-external-import-explicit-approval", "s6-35-observed",
            "s6-36-different-coverage-fork", "s6-38-observed",
        )
        original = {"schemaVersion": 1, "commit": "1" * 40, "files": {"protected.py": "2" * 64}}
        updated = {"schemaVersion": 1, "commit": "3" * 40, "files": {"protected.py": "4" * 64}}
        state = {"kind": "device-state", "cases": {ident: {
            "eventMatch": {"mode": "key-business-events", "required": [],
                           "forbidden": [], "auxiliary": ["MODEL_REQUESTED"]},
            "expected": {"before": {"version": 0}, "after": {"version": 1}},
        } for ident in (*ids, "another-case")}}
        for manifest, pin in ((self.base, original), (self.final, updated)):
            manifest["execution"]["infrastructure"] = pin
            manifest["verification"].append({
                "id": "STAGE6-DEVICE-E2E", "capture": {"proof": {"state": copy.deepcopy(state)}},
            })
        final_cases = self.final["verification"][1]["capture"]["proof"]["state"]["cases"]
        for ident in ids:
            final_cases[ident]["eventMatch"]["auxiliary"].append("REASONING_REQUEST_CLAIMED")
        self.approval.update(contractCommit="5" * 40, contractSha256="6" * 64)
        authorization = {
            "schemaVersion": 1, "stage": 6, "status": "APPROVED", "approverRole": self.approval["approverRole"],
            "source": "isolated owner sample", "approvedAt": "2026-01-01T02:30:00+00:00",
            "baselineCommit": self.base["baselineCommit"], "contractCommit": self.approval["contractCommit"],
            "contractSha256": self.approval["contractSha256"], "previousTrustedCommit": original["commit"],
            "infrastructure": updated, "amendment": "claim-audit-amendment-01",
        }
        time = datetime(2026, 1, 1, 1, 30, tzinfo=timezone.utc)
        with self.assertRaises(gate.GateError):
            self.verify()
        binding.verify_transition(self.contract, self.approval, self.final, self.reviews, time, authorization)
        for change in ("unrelated-case", "expected", "original-approval", "chronology"):
            manifest = copy.deepcopy(self.final)
            owner = copy.deepcopy(authorization)
            cases = manifest["verification"][1]["capture"]["proof"]["state"]["cases"]
            if change == "unrelated-case":
                cases["another-case"]["eventMatch"]["auxiliary"].append("REASONING_REQUEST_CLAIMED")
            elif change == "expected":
                cases[ids[0]]["expected"]["after"]["version"] = 0
            elif change == "original-approval":
                owner["contractSha256"] = "7" * 64
            else:
                owner["approvedAt"] = "2025-12-31T00:00:00+00:00"
            with self.subTest(change=change), self.assertRaises(gate.GateError):
                binding.verify_transition(self.contract, self.approval, manifest, self.reviews, time, owner)

        base_cases = self.base["verification"][1]["capture"]["proof"]["state"]["cases"]
        legacy = {"id": "legacy-import-request", "match": {"eventType": "EXTERNAL_IMPORT_REQUESTED",
                                                           "simulationTime": 1}, "count": 1}
        for ident in ids:
            base_cases[ident]["eventMatch"]["required"].append(copy.deepcopy(legacy))
            final_cases[ident]["eventMatch"]["required"].append(copy.deepcopy(legacy))
            binding.revise_device_lifecycle(final_cases[ident]["eventMatch"], ident)
        owner = {**authorization, "amendment": binding.DEVICE_AMENDMENT,
                 "deviceRulesSha256": binding.checksum({ident: final_cases[ident]["eventMatch"] for ident in ids})}
        binding.verify_transition(self.contract, self.approval, self.final, self.reviews, time, owner)
        with self.assertRaises(gate.GateError):
            binding.verify_transition(self.contract, self.approval, self.final, self.reviews, time, authorization)
        changed = copy.deepcopy(self.final)
        changed_case = changed["verification"][1]["capture"]["proof"]["state"]["cases"][ids[0]]
        changed_case["eventMatch"]["forbidden"].clear()
        with self.assertRaises(gate.GateError):
            binding.verify_transition(self.contract, self.approval, changed, self.reviews, time, owner)

        t3 = copy.deepcopy(self.final)
        cases = t3["verification"][1]["capture"]["proof"]["state"]["cases"]
        for ident in binding.DEVICE_T3_CASES:
            cases[ident]["eventMatch"]["evaluation"] = binding.DEVICE_T3_EVALUATION
        t3_owner = {**owner, "amendment": binding.DEVICE_T3_AMENDMENT,
                    "deviceRulesSha256": binding.checksum({ident: cases[ident]["eventMatch"] for ident in ids})}
        binding.verify_transition(self.contract, self.approval, t3, self.reviews, time, t3_owner)
        with self.assertRaises(gate.GateError):
            binding.verify_transition(self.contract, self.approval, t3, self.reviews, time, owner)
        for case_id, field, value in (("s6-36-different-coverage-fork", "evaluation", binding.DEVICE_T3_EVALUATION),
                                     ("s6-35-observed", "forbidden", [])):
            case = cases[case_id]["eventMatch"]
            before = case.copy()
            case[field] = value
            supplied = {**t3_owner, "deviceRulesSha256": binding.checksum({i: cases[i]["eventMatch"] for i in ids})}
            with self.subTest(case_id=case_id, field=field), self.assertRaises(gate.GateError):
                binding.verify_transition(self.contract, self.approval, t3, self.reviews, time, supplied)
            case.clear()
            case.update(before)
