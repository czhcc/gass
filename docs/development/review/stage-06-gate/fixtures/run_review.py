"""Portable execution support for the archived independent fixtures."""

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable
JAVA = os.environ.get("GASS_REVIEW_JAVA")
NODE = os.environ.get("GASS_REVIEW_NODE")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def capture(name, cwd, commands, env=None):
    started = datetime.now().astimezone().isoformat()
    steps = []
    with (ROOT / f"{name}.log").open("xb") as log:
        for argv in commands:
            argv = list(map(str, argv))
            proc = subprocess.run(argv, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
            steps.append({"argv": argv, "exitCode": proc.returncode})
    code = next((step["exitCode"] for step in steps if step["exitCode"]), 0)
    write(ROOT / f"{name}-meta.json", {
        "cwd": str(cwd), "started": started, "ended": datetime.now().astimezone().isoformat(),
        "exitCode": code, "steps": steps,
    })
    return code
