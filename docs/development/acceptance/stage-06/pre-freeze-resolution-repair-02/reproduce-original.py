"""Replay the Reviewer's original input bytes in its existing isolated CLI sample."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def run(archive, output):
    output.mkdir(parents=True, exist_ok=False)
    checksums = read(archive / "exported-source-sha256.json")
    original_log = (archive / "browser-controls-repeat" / "wrong-reconnect-cursor-with-missing-disconnect.log")
    # The original CLI sample binds paths and executable bytes. Use that sample,
    # preserving the byte-exact originals and restoring its positive input on exit.
    import re

    command = original_log.read_text(encoding="utf-8").splitlines()[0]
    root = Path(re.search(r' --repo "?([^"]+?)[\\/]sample-source"? --trusted', command)[1])
    source = root / "sample-source"
    area = source / "docs/development/acceptance/stage-06"
    index_path = area / "attempt-01" / "evidence-index.json"
    index = read(index_path)
    browser = next(item for item in index["evidence"] if item["kind"] == "COMMAND_METADATA"
                   and Path(item["path"]).parent.name == "stage6-browser")
    capture_path = Path(browser["path"])
    for path in (root / "approved-tools").glob("*"):
        if path.name in checksums:
            assert checksums[path.name] == digest(path.read_bytes()), path.name
    assert digest((root / "approved-tools/stage6_product.py").read_bytes()) == checksums["stage6_product.py"]
    baseline = read(area / "candidate.json")["baselineCommit"]
    results = []
    originals = {path: path.read_bytes() for path in (capture_path, index_path)}
    try:
        for name, expected in (("wrong-reconnect-cursor", 1), ("missing-approved-disconnect-observation", 0),
                               ("wrong-reconnect-cursor-with-missing-disconnect", 0)):
            inputs = archive / "browser-controls-repeat" / (name + "-inputs")
            raw_capture, raw_index = ((inputs / file).read_bytes() for file in ("capture.json", "evidence-index.json"))
            entry = next(item for item in json.loads(raw_index)["evidence"] if item["id"] == browser["id"])
            assert entry["sha256"] == digest(raw_capture)
            capture_path.write_bytes(raw_capture)
            index_path.write_bytes(raw_index)
            report = output / (name + ".json")
            argv = [sys.executable, "-B", str(root / "approved-tools/stage_gate.py"), "--stage", "6", "--attempt", "1",
                    "--repo", str(source), "--trusted-infrastructure-sha", baseline,
                    "--report", str(report), "--infrastructure-fixture"]
            env = dict(os.environ, GASS_STAGE6_BUSINESS_APPROVAL=str(root / "synthetic-owner-approval.json"))
            with (output / (name + ".log")).open("wb") as stream:
                code = subprocess.run(argv, env=env, stdout=stream, stderr=subprocess.STDOUT, check=False).returncode
            verdict = read(report)
            assert code == verdict["exitCode"] == expected and verdict["nextStageAllowed"] is False, verdict
            results.append({"case": name, "requiredExitCode": 1, "actualExitCode": code,
                            "reason": verdict["reason"], "captureSha256": digest(raw_capture),
                            "indexSha256": digest(raw_index)})
    finally:
        for path, raw in originals.items():
            path.write_bytes(raw)
            assert digest(path.read_bytes()) == digest(raw)
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
