"""Replay archived Stage 6 independent v2 fixtures with the exact verified tools."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ARCHIVE = Path(__file__).resolve().parent
REPOSITORY = ARCHIVE.parents[4]
FIXTURES = {
    "positive": "independent_cli_r3.py",
    "regression": "formal_state_r3.py",
    "protocol": "protocol_r3.py",
}


def git(repository, *args):
    return subprocess.run(
        ["git", "-c", f"safe.directory={repository.as_posix()}", *args],
        cwd=repository, stdout=subprocess.PIPE, check=True,
    ).stdout


def prepare(output, index):
    candidate = index["passedCandidateCommit"]
    checkout = output / "candidate"
    git(REPOSITORY, "clone", "--quiet", "--shared", "--no-checkout", str(REPOSITORY), str(checkout))
    git(checkout, "-c", "core.autocrlf=false", "checkout", "--quiet", "--detach", candidate)
    tools = output / "trusted-tools"
    tools.mkdir()
    for path, expected in index["trustedFilesSha256"].items():
        blob = git(checkout, "show", f"{candidate}:{path}")
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError(f"Protected Git blob does not match independent review: {path}")
        (tools / Path(path).name).write_bytes(blob)
    shutil.copy2(ARCHIVE.parent / "fixtures/run_review.py", output / "run_review.py")


def run_fixture(output, name, env):
    relative = f"round-03/fixtures/{name}"
    content = (ARCHIVE / relative).read_bytes()
    index = json.loads((ARCHIVE / "archive-index.json").read_bytes())
    path = (ARCHIVE / relative).relative_to(REPOSITORY).as_posix()
    record = next(item for item in index["artifacts"] if item["archive"] == path)
    if hashlib.sha256(content).hexdigest() != record["archiveSha256"]:
        raise ValueError(f"Archived fixture differs: {name}")
    (output / name).write_bytes(content)
    subprocess.run([sys.executable, "-B", name], cwd=output, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=(*FIXTURES, "all"), default="all")
    parser.add_argument("--output", type=Path, required=True)
    for name in ("java", "node", "chrome", "sqlite-jar"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    acceptance = REPOSITORY / "docs/development/acceptance"
    if output.is_relative_to(acceptance):
        parser.error("use an isolated directory outside formal acceptance records")
    env = os.environ.copy()
    for name in ("java", "node", "chrome", "sqlite_jar"):
        path = getattr(args, name).resolve()
        if not path.is_file():
            parser.error(f"tool not found: {name}")
        env[f"GASS_REVIEW_{name.upper()}"] = str(path)
    output.mkdir(parents=True)
    index = json.loads((ARCHIVE / "archive-index.json").read_bytes())
    prepare(output, index)
    for name in FIXTURES.values() if args.case == "all" else (FIXTURES[args.case],):
        run_fixture(output, name, env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
