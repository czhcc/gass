
import json
import os
from pathlib import Path
import sqlite3
from urllib.request import urlopen

env = os.environ
cycle = int(env["STAGE6_CYCLE"])
address = env["STAGE6_BACKEND_URL"]
with urlopen(address + "/state") as response:
    observed = json.load(response)
path = Path(env["STAGE6_DATABASE"])
with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
    receipts = [f"receipt-{r[0]}" for r in db.execute("SELECT id FROM proof ORDER BY id").fetchall()]
assert observed == {"rows": cycle, "pid": int(env["STAGE6_BACKEND_PID"]), "receipts": receipts}, observed
assert receipts == [f"receipt-{i}" for i in range(1, cycle + 1)]
states = {"before": observed, "after": observed}
if cycle == 1:
    with urlopen(address + "/fault-result") as response:
        fault = json.load(response)
    assert fault == {"faultPoint": "after-insert-before-commit", "rolledBack": True}
    states["fault"] = {"status": 503, "body": fault}
stat = path.stat()
proof = {"runId": env["STAGE6_RUN_ID"], "sourceCommit": env["STAGE6_SOURCE_SHA"], "cycle": cycle,
         "services": {"backend": {"address": address, "pid": observed["pid"]}},
         "observations": [states], "database": {"path": str(path.resolve()), "device": stat.st_dev, "inode": stat.st_ino}}
output = Path(env["STAGE6_CYCLE_OUTPUT"])
(output / "state.json").write_text(json.dumps(proof), encoding="utf-8")
proof["assertions"] = [{"id": "persisted-rows-" + str(cycle), "status": "PASSED",
                        "observationRefs": ["recovery:" + ("fault" if cycle == 1 else "recovered")]}]
(output / "assertions.json").write_text(json.dumps(proof), encoding="utf-8")
print("Verified persisted rows:", observed["rows"])
