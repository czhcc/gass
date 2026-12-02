import json
from pathlib import Path
import socketserver
import sys
import tempfile
import unittest

import capture_stage6 as capture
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


if __name__ == "__main__":
    unittest.main()
