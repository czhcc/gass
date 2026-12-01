"""Recompute current review input hashes before the Reviewer signs the final index."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys


if sys.argv[1:] != ["SHA-256"]:
    raise ValueError("expected SHA-256")
index_path = Path(os.environ["GASS_REVIEW_INPUT_EVIDENCE_INDEX"])
index = json.loads(index_path.read_bytes())
roots = [Path(root).resolve(strict=True) for root in index["evidenceRoots"]]
items = index["evidence"]
if not roots or not items:
    raise ValueError("the current review index contains no evidence")
paths = set()
for entry in items:
    original = Path(entry["path"])
    resolved = original.resolve(strict=True)
    if not original.is_absolute() or resolved in paths or not any(resolved.is_relative_to(root) for root in roots):
        raise ValueError(f"invalid evidence path: {entry['id']}")
    paths.add(resolved)
    if sha256(resolved.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"evidence hash mismatch: {entry['id']}")
print(json.dumps({"inputIndexSha256": sha256(index_path.read_bytes()).hexdigest(), "verifiedFiles": len(paths)}))
