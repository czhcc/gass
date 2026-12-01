"""Capture the real result of the trusted gate regression suite."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys


def main():
    result = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "scripts/acceptance", "-p", "test_stage*.py"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    print(result.stdout, end="")
    executed = re.search(r"(?m)^Ran (\d+) tests? ", result.stdout)
    if result.returncode or not executed or int(executed[1]) < 101 or not re.search(r"(?m)^OK$", result.stdout):
        return result.returncode or 1
    output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"]).resolve(strict=True) / "assertions.json"
    with output.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump({
            "runId": os.environ["STAGE6_RUN_ID"],
            "sourceCommit": os.environ["STAGE6_SOURCE_SHA"],
            "assertions": [{"id": "g-04-observed", "status": "PASSED", "tests": int(executed[1])}],
        }, stream, indent=2)
        stream.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
