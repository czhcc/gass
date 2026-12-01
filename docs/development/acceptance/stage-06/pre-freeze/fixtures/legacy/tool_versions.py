"""Record real tool versions using reviewer-provisioned executable arguments."""

import json
import os
import subprocess
import sys


commands = json.loads(os.environ["GASS_REVIEW_VERSION_TOOLS"])
flags = {"java": "-version", "mvn": "-version", "node": "--version", "pnpm": "--version"}
if set(commands) != flags.keys():
    raise ValueError("version check requires the four approved tool mappings")
for tool, flag in flags.items():
    argv = commands[tool]
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) and arg for arg in argv):
        raise ValueError(f"invalid executable mapping: {tool}")
    subprocess.run([*argv, flag], stderr=subprocess.STDOUT, check=True)
subprocess.run([sys.executable, "--version"], stderr=subprocess.STDOUT, check=True)
