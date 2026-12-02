import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from stage_gate import GateError
import stage6_gate as gate


ROOT = Path(__file__).resolve().parents[2]
CANDIDATE = "a" * 40
BASELINE = "b" * 40
RUN_ID = "1" * 32


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={repo.as_posix()}", *args], cwd=repo
    ).decode().strip()


def initialize(repo):
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Acceptance Fixture")
    git(repo, "config", "user.email", "fixture@example.invalid")


def commit(repo):
    git(repo, "-c", "core.autocrlf=false", "add", ".")
    git(repo, "commit", "-qm", "Isolated acceptance fixture")
    return git(repo, "rev-parse", "HEAD")


def digest(data):
    return hashlib.sha256(data).hexdigest()


class InfrastructurePinTest(unittest.TestCase):
    def test_migration_uses_two_pins_without_moving_original_business_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            initialize(repo)
            tools = repo / "scripts/acceptance"
            tools.mkdir(parents=True)
            for name in gate.PROTECTED_FILES:
                (tools / name).write_bytes(name.encode())
            original = commit(repo)
            (repo / "original-business").write_text("before development")
            baseline = commit(repo)
            (repo / "first-freeze").write_text("frozen before development")
            frozen = commit(repo)
            (repo / "business-implementation").write_text("after freeze")
            commit(repo)
            (tools / "stage6_binding.py").write_bytes(b"limited migration")
            migrated = commit(repo)
            pin = {"schemaVersion": 1, "commit": migrated, "files": {
                f"scripts/acceptance/{name}": digest((tools / name).read_bytes()) for name in gate.PROTECTED_FILES}}
            approval = {"baselineCommit": baseline, "previousTrustedCommit": original,
                        "contractCommit": frozen, "infrastructure": pin,
                        "approvedAt": "2099-01-01T00:00:00+00:00"}
            (repo / "later-evidence").write_text("proof")
            candidate = commit(repo)
            gate.verify_infrastructure(repo, baseline, candidate, pin, migrated, tools, approval)
            with self.assertRaises(GateError):
                gate.verify_infrastructure(repo, baseline, candidate, pin, migrated, tools)
            with self.assertRaises(GateError):
                gate.verify_infrastructure(repo, migrated, candidate, pin, migrated, tools, approval)
            with self.assertRaises(GateError):
                gate.verify_infrastructure(repo, baseline, candidate, pin, candidate, tools, approval)
            with self.assertRaisesRegex(GateError, "approval predates"):
                gate.verify_infrastructure(repo, baseline, candidate, pin, migrated, tools,
                                           {**approval, "approvedAt": "2000-01-01T00:00:00+00:00"})

    def test_trusted_commit_pins_tools_and_both_candidate_revisions(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            initialize(repo)
            tools = repo / "scripts/acceptance"
            tools.mkdir(parents=True)
            hashes = {}
            for name in gate.PROTECTED_FILES:
                data = name.encode()
                (tools / name).write_bytes(data)
                hashes[f"scripts/acceptance/{name}"] = digest(data)
            anchor = commit(repo)
            pin = {"schemaVersion": 1, "commit": anchor, "files": hashes}
            gate.verify_infrastructure(repo, anchor, anchor, pin, anchor, tools)
            with self.assertRaisesRegex(GateError, "independently trusted"):
                gate.verify_infrastructure(repo, anchor, anchor, pin, BASELINE, tools)
            (tools / "stage_gate.py").write_bytes(b"modified")
            with self.assertRaisesRegex(GateError, "executing"):
                gate.verify_infrastructure(repo, anchor, anchor, pin, anchor, tools)
            changed = commit(repo)
            (tools / "stage_gate.py").write_bytes(b"stage_gate.py")
            with self.assertRaisesRegex(GateError, "candidate"):
                gate.verify_infrastructure(repo, anchor, changed, pin, anchor, tools)
            reduced = {**pin, "files": {key: value for key, value in hashes.items() if "test_" not in key}}
            with self.assertRaisesRegex(GateError, "protected file set"):
                gate.verify_infrastructure(repo, anchor, anchor, reduced, anchor, tools)

    def test_cli_routes_only_an_independent_export_and_writes_blocked_for_missing_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root / "candidate"
            candidate.mkdir()
            output = root / "not-an-acceptance-result.json"
            args = [sys.executable, "-B", str(ROOT / "scripts/acceptance/stage_gate.py"), "--stage", "6",
                    "--attempt", "1", "--report", str(output), "--trusted-infrastructure-sha", CANDIDATE]
            blocked = subprocess.run([*args, "--repo", str(candidate)], capture_output=True, check=False)
            self.assertEqual(2, blocked.returncode)
            report = json.loads(output.read_bytes())
            self.assertEqual(("BLOCKED", False), (report["status"], report["nextStageAllowed"]))
            self.assertIn("check-manifest", report["reason"])
            output.unlink()
            refused = subprocess.run([*args, "--repo", str(ROOT)], capture_output=True, check=False)
            self.assertEqual(2, refused.returncode)
            self.assertIn(b"independent export", refused.stderr)
            self.assertFalse(output.exists())


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.spec = gate.load_spec()
        historical = gate.historical_coverage(ROOT, git(ROOT, "rev-parse", "HEAD"), self.spec)
        self.catalog = gate.required_coverage(self.spec, historical)
        self.checks = {
            ident: {"id": ident, "required": True, "applicability": gate.check_condition(ident),
                    "verificationIds": sorted(profiles)}
            for ident, profiles in self.catalog.items()
        }

    def test_every_specialized_prior_e2e_and_closed_defect_is_present(self):
        gate.verify_coverage(self.checks, self.catalog)
        self.assertTrue({*(f"S6-{i:02}" for i in range(1, 39)), "E2E-N", "E2E-O", "S5-15",
                         "STAGE05-003", "STAGE01-001"} <= self.catalog.keys())
        for ident in ("S6-38", "G-05", "E2E-O", "S5-15", "STAGE05-003"):
            with self.subTest(ident=ident), self.assertRaisesRegex(GateError, ident):
                gate.verify_coverage({key: val for key, val in self.checks.items() if key != ident}, self.catalog)

    def test_browser_cannot_be_swapped_and_closed_defect_cannot_be_optional(self):
        with self.assertRaisesRegex(GateError, "S6-24"):
            checks = copy.deepcopy(self.checks)
            checks["S6-24"]["verificationIds"] = ["BROWSER"]
            gate.verify_coverage(checks, self.catalog)
        with self.assertRaisesRegex(GateError, "STAGE05-003"):
            checks = copy.deepcopy(self.checks)
            checks["STAGE05-003"]["required"] = False
            gate.verify_coverage(checks, self.catalog)

    def test_conditions_are_independent_and_count_only_approved_executions(self):
        for llm in (False, True):
            for mcp in (False, True):
                with self.subTest(llm=llm, mcp=mcp):
                    manifest = {"conditions": [{"id": "EXTERNAL-MODEL", "enabled": llm},
                                                {"id": "EXTERNAL-MCP", "enabled": mcp}]}
                    self.assertEqual(llm, gate.check_enabled(manifest, self.checks["S6-C01"]))
                    self.assertEqual(mcp, gate.check_enabled(manifest, self.checks["S6-C02"]))
                    self.assertEqual(mcp, gate.check_enabled(manifest, self.checks["S5-C01"]))


class CommandBindingTest(unittest.TestCase):
    def setUp(self):
        self.identity = {"mode": "acceptance", "candidateCommit": CANDIDATE, "sourceCommit": CANDIDATE,
                         "attempt": 1, "sessionId": "independent-session", "runId": RUN_ID,
                         "verificationId": "STAGE6-BROWSER", "target": "candidate"}
        self.definition = {"argv": ["node", "browser.mjs"], "cwd": ".", "fixtures": {}}
        self.capture = {**self.identity, "schemaVersion": 1, "argv": self.definition["argv"],
                        "relativeCwd": ".", "fixtures": {}, "exitCode": 0,
                        "started": "2026-11-30T14:00:00+08:00", "ended": "2026-11-30T14:01:00+08:00"}

    def test_fresh_exact_capture_accepted(self):
        gate.verify_capture_binding(self.capture, self.definition, self.identity)

    def test_wrong_candidate_old_capture_and_different_command_rejected(self):
        for key, different in (("candidateCommit", BASELINE), ("sourceCommit", BASELINE),
                               ("sessionId", "another-review"), ("runId", "2" * 32),
                               ("mode", "infrastructure"), ("attempt", 2), ("exitCode", 1),
                               ("relativeCwd", "backend"), ("argv", ["node", "anything.mjs"])):
            with self.subTest(key=key), self.assertRaises(GateError):
                gate.verify_capture_binding({**self.capture, key: different}, self.definition, self.identity)

    def test_missing_browser_assertions_are_not_substitutable_by_screenshot(self):
        with self.assertRaises(GateError):
            gate.require_profile_evidence("STAGE6-BROWSER", gate.load_spec(), {"SCREENSHOT"})


if __name__ == "__main__":
    unittest.main()
