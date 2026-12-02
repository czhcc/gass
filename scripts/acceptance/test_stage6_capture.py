import json
from pathlib import Path
import socketserver
import sys
import tempfile
import unittest

import capture_stage6 as capture
import stage6_product as product
import stage6_product_proxy as proxy
from stage_gate import GateError
from test_stage6_gate import commit, initialize


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "source"
        self.repo.mkdir()
        initialize(self.repo)
        (self.repo / "one.txt").write_bytes(b"candidate")
        self.sha = commit(self.repo)
        self.request = {"mode": "infrastructure", "candidateCommit": self.sha, "sourceCommit": self.sha,
                        "attempt": 1, "sessionId": "infra-test", "runId": "9" * 32,
                        "verificationId": "SAMPLE", "target": "candidate",
                        "definition": {"argv": ["python", "-c", "print('executed')"], "cwd": ".",
                                       "fixtures": {}, "outputs": {}}}

    def execute(self, name):
        return capture.execute(self.repo, self.request, self.root / name, {"python": sys.executable})

    def test_independent_command_executed_and_bound(self):
        self.assertEqual(self.execute("fresh"), 0)
        proof = json.loads((self.root / "fresh" / "capture.json").read_bytes())
        self.assertEqual(self.sha, proof["sourceCommit"])
        self.assertIn("executed", (self.root / "fresh" / "command.log").read_text())
        with self.assertRaises(FileExistsError):
            self.execute("fresh")

    def test_wrong_or_dirty_source_alias_rejected(self):
        self.request["sourceCommit"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "source SHA"):
            self.execute("wrong")
        self.request["sourceCommit"] = self.sha
        (self.repo / "one.txt").write_text("edited")
        with self.assertRaisesRegex(ValueError, "source checkout"):
            self.execute("dirty")

    def test_cannot_relabel_prior_output_or_write_formal_attempt(self):
        with self.assertRaisesRegex(ValueError, "formal acceptance"):
            self.execute("docs/development/acceptance/stage-06/attempt-01")
        self.request["definition"]["outputs"] = {"ASSERTIONS": ["missing.json"]}
        with self.assertRaisesRegex(ValueError, "missing output"):
            self.execute("missing")

    def test_exit_code_is_from_process(self):
        self.request["definition"]["argv"] = ["python", "-c", "raise SystemExit(7)"]
        self.assertEqual(self.execute("failure"), 7)
        proof = json.loads((self.root / "failure" / "capture.json").read_bytes())
        self.assertEqual(proof["exitCode"], 7)

    def test_old_listener_is_rejected_before_launch(self):
        with socketserver.TCPServer(("127.0.0.1", 0), None) as server:
            with self.assertRaisesRegex(ValueError, "already listening"):
                capture.require_free_listener(server.server_address[1])

    def test_artifact_change_and_database_replacement_are_detected(self):
        jar = self.root / "sample.jar"
        jar.write_bytes(b"old build")
        old = capture.artifact_digest(jar)
        jar.write_bytes(b"new build")
        with self.assertRaisesRegex(ValueError, "artifact digest"):
            capture.verify_artifact(jar, old)
        db = self.root / "fixture.db"
        db.write_bytes(b"stable")
        original = capture.database_identity(db)
        self.assertEqual(original, capture.database_identity(db))
        substitute = self.root / "same-bytes.db"
        substitute.write_bytes(b"stable")
        substitute.replace(db)
        self.assertNotEqual(original, capture.database_identity(db))

    def test_existing_report_or_build_is_refused_before_execution(self):
        (self.repo / ".gitignore").write_text("/isolated/\n")
        self.sha = commit(self.repo)
        self.request.update(candidateCommit=self.sha, sourceCommit=self.sha)
        output = self.repo / "isolated"
        output.mkdir()
        (output / "old-report.xml").write_text("old report")
        self.request["definition"]["checkoutOutputs"] = {"isolated/old-report.xml": "fresh-report.xml"}
        with self.assertRaisesRegex(ValueError, "old test report"):
            self.execute("old-report")
        del self.request["definition"]["checkoutOutputs"]
        (output / "old-artifact.jar").write_bytes(b"old")
        self.request["definition"]["runtime"] = {
            "builds": {"backend": {"artifact": "isolated/old-artifact.jar"}}, "services": {}, "cycles": 1,
        }
        with self.assertRaisesRegex(ValueError, "old build artifact"):
            self.execute("old-build")


class BrowserProxyRouteTest(unittest.TestCase):
    run_id = "9f54cc3e-a177-47bc-a4bf-b3e34b16545d"
    candidate_id = "3216dee7-2d9f-4788-8ab4-43a34949c160"

    def test_frozen_scenario_and_run_workflow_reaches_authenticated_product(self):
        run = f"/api/runs/{self.run_id}"
        for method, path in (
            ("POST", "/api/scenario-objectives/preview"), ("POST", f"/api/scenarios/{self.run_id}/runs"),
            ("POST", run + "/pause"), ("POST", run + "/resume"), ("POST", run + "/fork"),
            ("POST", run + "/knowledge/imports"),
            ("POST", run + f"/knowledge/candidates/{self.candidate_id}/reject"),
            ("POST", run + "/knowledge/grants/revoke"), ("POST", run + "/knowledge/query"),
            ("GET", run + f"/knowledge/candidates/{self.candidate_id}/preview"),
            ("GET", run + "/causality?sequence=23&depth=2&limit=10"),
            ("GET", run + "/stream?after=9"), ("GET", run + "/replay?sequence=10"),
        ):
            with self.subTest(method=method, path=path):
                self.assertTrue(proxy.approved_product_route(method, path, {}))

    def test_history_refuses_business_writes_and_management_stays_out_of_scope(self):
        run = f"/api/runs/{self.run_id}"
        self.assertTrue(proxy.approved_product_route("GET", run + "/replay?sequence=1", {"history": 1}))
        for method, path, slot in (
            ("POST", run + "/step", {"history": 1}), ("POST", "/api/auth/logout", {"history": 1}),
            ("POST", run + "/knowledge/imports", {"history": 1}),
            ("POST", run + "/knowledge/unknown", {}), ("GET", "/api/management/health", {}),
            ("POST", "/api/models", {}), ("DELETE", run, {}),
            ("POST", run + "/step?unexpected=1", {}), ("GET", "https://example.test/api/runs", {}),
        ):
            with self.subTest(method=method, path=path):
                self.assertFalse(proxy.approved_product_route(method, path, slot))

    def test_business_write_proof_requires_same_browser_window_route_and_product_body(self):
        path = f"/api/runs/{self.run_id}/knowledge/imports"
        authority = "d" * 64
        backend = "http://127.0.0.1:8100"
        row = {"ref": "seen-route", "requestSequence": 41, "responseSequence": 47, "loader": "loader-7",
               "frame": "frame-2", "method": "POST", "path": path, "status": 200}
        observed = {"window": "device-approval", "authority": authority, "forwarded": True,
                    "method": "POST", "path": path, "status": 200, "upstream": backend + path,
                    "businessExchange": {"request": proxy.observed_body(b'{"candidateId":"test"}'),
                                         "response": proxy.observed_body(b'{"version":3}')}}
        window = {"id": "device-approval", "start": 40, "end": 48, "writeRequests": [row],
                  "navigation": {"frame": "frame-2", "loader": "loader-7"}}
        product.verify_browser_operations(window, {"seen-route": observed}, self.run_id, authority, backend)
        for patch in ({"authority": "c" * 64}, {"window": "other"}, {"forwarded": False},
                      {"upstream": "http://127.0.0.1:8101" + path},
                      {"businessExchange": {"request": {"sha256": "0" * 64, "base64": "e30="},
                                            "response": observed["businessExchange"]["response"]}}):
            with self.subTest(patch=patch), self.assertRaises(GateError):
                product.verify_browser_operations(window, {"seen-route": {**observed, **patch}},
                                                  self.run_id, authority, backend)
        with self.assertRaises(GateError):
            product.verify_browser_operations({**window, "writeRequests": []}, {"seen-route": observed},
                                              self.run_id, authority, backend)

    def test_unchanged_rest_state_accounts_for_interleaved_non_state_audit(self):
        state = {"runId": self.run_id, "version": 2, "simulationTime": 1, "entities": [], "relations": []}
        before = {"runId": self.run_id, "parentRunId": None, "forkSequence": None, "sequence": 9, "state": state}
        after = {**before, "sequence": 10}
        audit = {"runId": self.run_id, "sequence": 10, "simulationTime": 1, "eventType": "MODEL_REQUESTED"}
        product.verify_rest_point(state, before, after, after, [audit])
        for events in ([], [{**audit, "runId": self.candidate_id}], [{**audit, "eventType": "WORLD_STATE_CHANGED"}],
                       [{**audit, "simulationTime": 2}]):
            with self.subTest(events=events), self.assertRaises(GateError):
                product.verify_rest_point(state, before, after, after, events)
        terminal = {**audit, "eventType": "SUBTASK_COMPLETED", "payload": {
            "result": {"inputVersion": 2, "outputVersion": 2, "receipts": [], "queryResults": [{"version": 2}]}}}
        product.verify_rest_point(state, before, after, after, [terminal])
        terminal["payload"]["result"]["receipts"] = [{"action": "unexpected"}]
        with self.assertRaises(GateError):
            product.verify_rest_point(state, before, after, after, [terminal])
        lookup = {**audit, "eventType": "EXTERNAL_GRAPH_QUERY", "payload": {
            "inputVersion": 2, "providerCode": "s6-device-readonly-fixture",
            "coverage": {"queryScope": "AUTHORIZED_EXTERNAL_TASK"}}}
        product.verify_rest_point(state, before, after, after, [lookup])
        lookup["payload"]["providerCode"] = "unapproved-provider"
        with self.assertRaises(GateError):
            product.verify_rest_point(state, before, after, after, [lookup])


if __name__ == "__main__":
    unittest.main()
