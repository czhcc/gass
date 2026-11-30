"""Replay the pinned Stage 6 review fixtures in a new local directory."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


MATERIALS = Path(__file__).resolve().parent
REPO = MATERIALS.parents[3]
FIRST = "52b55444f9ae9874614b3f9d710200a2c764b85b"
SECOND = "e76a4f2a25e6d256308fbdaecd0162fe75872fd9"


def git(repo, *argv):
    command = ["git", "-c", f"safe.directory={repo.as_posix()}", *argv]
    return subprocess.run(command, cwd=repo, stdout=subprocess.PIPE, check=True).stdout


def export_tools(destination, revision):
    destination.mkdir(parents=True)
    names = git(REPO, "ls-tree", "--name-only", f"{revision}:scripts/acceptance").decode().splitlines()
    for name in names:
        if Path(name).suffix in {".py", ".json", ".mjs"}:
            (destination / name).write_bytes(git(REPO, "show", f"{revision}:scripts/acceptance/{name}"))


def copy_fixtures(round_name, destination):
    shutil.copy2(MATERIALS / "fixtures/run_review.py", destination / "run_review.py")
    for path in (MATERIALS / "fixtures" / round_name).glob("*.py"):
        shutil.copy2(path, destination / path.name)


def run_fixture(directory, module, env):
    argv = [sys.executable, "-B", module, "run"]
    log = directory / (Path(module).stem + ".replay.log")
    with log.open("xb") as stream:
        result = subprocess.run(argv, cwd=directory, env=env, stdout=stream,
                                stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise RuntimeError(f"{module} exited {result.returncode}. See {log}")
    print(f"{module} exited 0.", flush=True)


def load(path):
    return json.loads(path.read_bytes())


def first_round(root, env):
    save = root / "old-replay"
    save.mkdir()
    export_tools(save / "trusted-tools", FIRST)
    shutil.copytree(save / "trusted-tools", save / "candidate/scripts/acceptance")
    copy_fixtures("round-01", save)
    for module in ("independent_runtime.py", "evidence_negatives.py", "conditional_mock_controls.py"):
        run_fixture(save, module, env)
    original = load(save / "evidence-control-results.json")
    conditional = load(save / "conditional-mock-results.json")
    accepted = {row["case"] for row in original if not row["met"]}
    expected = {
        "failed-overall-result-with-passing-table", "browser-trace-without-backend-http-or-sse",
        "restart-without-fault-state-or-reconciliation",
    }
    if accepted != expected or len(conditional) != 2 or any(row["actual"] != "ACCEPTED" for row in conditional):
        raise RuntimeError("First-round results differ from the archived independent controls.")
    print("Old candidate reproduced all five false acceptances.", flush=True)


def second_round(root, case, env):
    export_tools(root / "trusted-tools", SECOND)
    copy_fixtures("round-02", root)
    if case != "regression":
        candidate = root / "candidate"
        git(REPO, "clone", "--quiet", "--shared", "--no-checkout", str(REPO), str(candidate))
        git(candidate, "-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", SECOND)
    if case in {"positive", "repaired", "all"}:
        run_fixture(root, "cli_new_sample.py", env)
        positive = load(root / "cli-verified/cli-positive.json")
        if (positive["exitCode"], positive["executionMode"], positive["nextStageAllowed"]) != (0, "infrastructure", False):
            raise RuntimeError("The positive CLI sample differs from the recorded outcome.")
    if case in {"repaired", "all"}:
        run_fixture(root, "repaired_controls.py", env)
        result = load(root / "repaired-original-controls.json")
        if len(result) != 9 or any(row["exitCode"] not in {1, 2} for row in result):
            raise RuntimeError("Repaired first-round controls differ from the recorded outcome.")
    if case in {"browser", "all"}:
        run_fixture(root, "boundary_cli.py", env)
        result = load(root / "boundary-two-cases.json")
        if not (result["fixturePageNavigations"] == 1 and len(result["claimedScenarios"]) == 2
                and len(result["observed"]) == 2 and result["actualCli"]["exitCode"] == 0):
            raise RuntimeError("Cross-scenario browser control differs from the recorded false acceptance.")
    if case in {"regression", "all"}:
        run_fixture(root, "regression_trace_boundary.py", env)
        rows = load(root / "regression-trace-boundary.json")
        if [(row["case"], row["actual"]) for row in rows] != [
            ("true-state", "ACCEPTED"), ("placeholder", "ACCEPTED"),
        ]:
            raise RuntimeError("STATE_TRACE controls differ from the recorded outcomes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=("first", "positive", "browser", "regression", "repaired", "all"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--java", default=shutil.which("java"))
    parser.add_argument("--node", default=shutil.which("node"))
    parser.add_argument("--chrome")
    parser.add_argument("--sqlite-jar")
    args = parser.parse_args()
    env = os.environ.copy()
    if args.case != "regression":
        for key, option in (("JAVA", args.java), ("NODE", args.node), ("CHROME", args.chrome),
                            ("SQLITE_JAR", args.sqlite_jar)):
            if not option or not Path(option).is_file():
                parser.error(f"a local {key} file is required for {args.case}")
            env["GASS_REVIEW_" + key] = str(Path(option).resolve())
    output = args.output.resolve()
    if output.is_relative_to(REPO / "docs/development/acceptance"):
        parser.error("choose an output outside the acceptance records")
    output.mkdir(parents=True)
    print(f"Replay output: {output}", flush=True)
    if args.case in {"first", "repaired", "all"}:
        first_round(output, env)
    if args.case != "first":
        second_round(output, args.case, env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
