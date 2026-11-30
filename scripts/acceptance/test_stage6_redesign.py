"""Semantic controls for the Stage 6 evidence contract."""

import copy
import unittest

import stage6_evidence as evidence
import stage6_gate as stage6
import stage_gate as gate


class VersionTest(unittest.TestCase):
    def test_production_requires_exact_version(self):
        stage6.require_evidence_version({"evidenceContractVersion": 2})
        for value in ({}, {"evidenceContractVersion": 1}, {"evidenceContractVersion": 3},
                      {"evidenceContractVersion": "2"}):
            with self.subTest(value=value), self.assertRaisesRegex(gate.GateError, "evidence contract version"):
                stage6.require_evidence_version(value)

    def test_sample_profiles_are_scoped_by_protected_registry(self):
        spec = stage6.load_spec()["profiles"]["STAGE6-REGRESSION-PROOF"]
        sample = {"kind": "sample-receipt", "cases": {"outcome": {
            "suite": "ProofSuite", "case": "observesReceipt", "expected": {"receipts": ["receipt-1"]}
        }}}
        evidence.validate_state(sample, spec["content"], sample=True)
        with self.assertRaisesRegex(gate.GateError, "state profile"):
            evidence.validate_state(sample, spec["content"], sample=False)
        weak = {"kind": "historical-regression", "cases": {"outcome": {
            "suite": "ProofSuite", "case": "observesReceipt", "expected": {"success": True}
        }}}
        with self.assertRaisesRegex(gate.GateError, "state measurement roles"):
            evidence.validate_state(weak, spec["content"], sample=False)


class StateTest(unittest.TestCase):
    def setUp(self):
        self.spec = {"kind": "sample-receipt", "cases": {"receipt": {
            "suite": "Proof", "case": "readReceipt", "expected": {"receipts": ["r"]}
        }}}
        self.actual = [{"id": "read-receipt", "suite": "Proof", "case": "readReceipt",
                        "values": {"receipts": ["r"]}}]

    def test_state_must_agree_with_observation_case_and_expectation(self):
        self.assertEqual({"receipt": {"read-receipt"}},
                         evidence.check_regression_state(self.spec, self.actual, copy.deepcopy(self.actual)))
        for edit in (lambda row: row.update(values={"receipts": ["wrong"]}),
                     lambda row: row.update(case="wrongCase"),
                     lambda row: row.update(id="foreign")):
            with self.subTest(edit=edit):
                reported = copy.deepcopy(self.actual)
                edit(reported[0])
                with self.assertRaisesRegex(gate.GateError, "state trace"):
                    evidence.check_regression_state(self.spec, self.actual, reported)
        wrong = copy.deepcopy(self.actual)
        wrong[0]["values"]["receipts"] = ["wrong"]
        with self.assertRaisesRegex(gate.GateError, "frozen state"):
            evidence.check_regression_state(self.spec, wrong, wrong)

    def test_unrelated_assertion_observation_is_rejected(self):
        facts = {"receipt": {"read-receipt"}}
        evidence.match_facts({"id": "receipt", "observationRefs": ["read-receipt"]}, facts)
        with self.assertRaisesRegex(gate.GateError, "verified observation"):
            evidence.match_facts({"id": "receipt", "observationRefs": ["different-case"]}, facts)

    def test_fixture_identity_is_part_of_the_measured_case(self):
        self.spec["cases"]["receipt"]["fixture"] = "approved.py"
        wrong = [{**self.actual[0], "fixture": "other.py"}]
        with self.assertRaisesRegex(gate.GateError, "no unique measurement"):
            evidence.check_regression_state(self.spec, wrong, wrong)


class ProtocolAssertionTest(unittest.TestCase):
    def test_approved_operation_needs_response_content_and_matching_fields(self):
        chat = {"mode": "REAL_LLM", "protocol": "OPENAI_CHAT"}
        mcp = {"mode": "REAL_MCP"}
        for provider, operation, empty, expected, observed in (
            (chat, "chat/completions", {"model": "approved"}, {"choices": [{"message": {"content": "digest-a"}}]},
             {"choices": [{"index": 0, "message": {"content": "digest-a", "role": "assistant"}}]}),
            (mcp, "tools/call:read", {"result": {"isError": False}}, {"result": {"structuredContent": {"rows": 2}}},
             {"jsonrpc": "2.0", "result": {"structuredContent": {"rows": 2, "revision": "v1"}}}),
        ):
            with self.subTest(operation=operation):
                self.assertFalse(evidence.protocol_result_rule(provider, {"operation": operation, "expected": empty}))
                self.assertTrue(evidence.protocol_result_rule(provider, {"operation": operation, "expected": expected}))
                self.assertTrue(evidence.projection(observed, expected))
                self.assertFalse(evidence.projection(empty, expected))


class BrowserExecutionTest(unittest.TestCase):
    def test_reuse_targets_must_be_distinct_and_earlier(self):
        scenarios = [{"id": "first", "strategy": "distinct", "navigationPath": "/"},
                     {"id": "shared", "strategy": "reuse", "source": "first"}]
        self.assertEqual({"first": "first", "shared": "first"}, evidence.browser_slots(scenarios))
        for bad in (scenarios[::-1], [*scenarios, {"id": "third", "strategy": "reuse", "source": "shared"}],
                    [{**scenarios[1], "navigationPath": "/"}, scenarios[0]]):
            with self.subTest(bad=bad), self.assertRaisesRegex(gate.GateError, "browser scene"):
                evidence.browser_slots(bad)

    def test_real_windows_may_not_reuse_loader_or_cross_boundary(self):
        first = {"start": 1, "end": 8, "navigation": {"sequence": 3, "frame": "frame",
                 "loader": "a", "url": "http://front/"}, "network": []}
        second = {"start": 8, "end": 16, "navigation": {"sequence": 11, "frame": "frame",
                  "loader": "b", "url": "http://front/"}, "network": []}
        evidence.verify_browser_window(first, "http://front/", 0, set())
        for bad in ({**second, "navigation": {**second["navigation"], "loader": "a"}},
                    {**second, "start": 7}):
            with self.subTest(bad=bad), self.assertRaisesRegex(gate.GateError, "browser execution boundary"):
                evidence.verify_browser_window(bad, "http://front/", 8, {"a"})
