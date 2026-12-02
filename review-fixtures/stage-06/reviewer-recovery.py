"""Replay the existing 6A recovery fixture with process and durable row observations."""

import argparse
import importlib.util
import json
from pathlib import Path
import sqlite3


ORIGINAL = Path("docs/development/acceptance/stage-06/6a/fixtures/jvm-request-recovery.py")


def replay(java, jar, output):
    spec = importlib.util.spec_from_file_location("request_recovery", ORIGINAL)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    launches = []
    controls = []
    before_stop = {}
    reopened = {}
    writers = []

    class ObservedProduct(fixture.Product):
        def __init__(self, executable, artifact, work, number):
            super().__init__(executable, artifact, work, number)
            self.number = number
            identity = self.database.stat()
            launches.append({"pid": self.process.pid, "device": identity.st_dev, "inode": identity.st_ino})
            try:
                if number == 2:
                    reopened.update((run, self.checkpoint(run)) for run in before_stop)
            except BaseException:
                self.close()
                raise

        def checkpoint(self, run):
            checkpoint = super().checkpoint(run)
            with sqlite3.connect(self.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
                db.row_factory = sqlite3.Row
                requests = db.execute(
                    "SELECT request_id, due_time, status, round, claimed_sequence, lease_sequence, "
                    "completed_sequence, input_version, coverage_revision, attempts "
                    "FROM simulation_agent_request WHERE run_id=? ORDER BY enqueue_order", (run,),
                ).fetchall()
                receipts = db.execute(
                    "SELECT origin, command_id, action_run_id, state_version, simulation_time "
                    "FROM simulation_action_receipt WHERE run_id=? ORDER BY state_version, command_id", (run,),
                ).fetchall()
            assert [(row["request_id"], row["status"], row["attempts"]) for row in requests] == [
                (row["requestId"], row["status"], row["attempts"]) for row in checkpoint["requests"]
            ]
            assert [row["state_version"] for row in receipts] == [row["outputVersion"] for row in checkpoint["receipts"]]
            observed = {**checkpoint, "sqliteRequests": [dict(row) for row in requests],
                        "sqliteReceipts": [dict(row) for row in receipts]}
            if self.number == 1:
                before_stop[run] = observed
            return observed

        def call(self, method, path, body=None, **kwargs):
            if method == "POST" and path.startswith("/runs/") and path.endswith("/pause"):
                run = path.split("/")[2]
                snapshot = self.checkpoint(run)
                pending, = snapshot["sqliteRequests"]
                assert pending["status"] == "RUNNING" and pending["lease_sequence"] is not None
                with sqlite3.connect(self.database, timeout=1) as writer:
                    writer.execute("BEGIN IMMEDIATE")
                    writer.execute("CREATE TABLE IF NOT EXISTS reviewer_write_probe(run_id TEXT PRIMARY KEY)")
                    writer.execute("INSERT INTO reviewer_write_probe VALUES (?)", (run,))
                with sqlite3.connect(self.database.resolve().as_uri() + "?mode=ro", uri=True) as observer:
                    assert observer.execute("SELECT run_id FROM reviewer_write_probe WHERE run_id=?", (run,)).fetchall() == [(run,)]
                writers.append({"run": run, "requestId": pending["request_id"],
                                "leaseSequence": pending["lease_sequence"], "committed": True})
            return super().call(method, path, body, **kwargs)

    original_seed = fixture.seed

    def seed_with_control(product, model=None):
        scenario = original_seed(product, model)
        if model is None:
            run = fixture.start_failed_device(product, scenario)
            product.step(run, "enqueue")
            product.step(run, "uninterrupted")
            controls.append(product.checkpoint(run))
        return scenario

    fixture.Product = ObservedProduct
    fixture.seed = seed_with_control
    result = fixture.run_fixture(java, jar, output)
    first, second = launches
    assert first["pid"] != second["pid"] and (first["pid"], second["pid"]) == (result["firstPid"], result["secondPid"])
    assert first["inode"] > 0 and (first["device"], first["inode"]) == (second["device"], second["inode"])
    cases = result["cases"]
    writer, = writers
    paused = cases["pause-during-model"]["paused"]
    assert writer["run"] == paused["run"] and writer["requestId"] == paused["requests"][0]["requestId"]
    runs = {case["afterRestart"]["run"] for case in cases.values() if "afterRestart" in case}
    assert len(runs) == len(cases) - 1
    control, = controls
    assert control["run"] not in runs and control["requests"][0]["status"] == "COMPLETED"
    for key in ("before-enqueue", "before-claim", "before-model"):
        actual = cases[key]["afterRestart"]
        assert (actual["time"], actual["version"], actual["state"]) == (
            control["time"], control["version"], control["state"]
        )
        assert [row["action"] for row in actual["receipts"]] == [row["action"] for row in control["receipts"]]
    assert not cases["before-enqueue"]["beforeRestart"]["sqliteRequests"]
    pending, = cases["before-claim"]["beforeRestart"]["sqliteRequests"]
    assert pending["status"] == "PENDING" and pending["lease_sequence"] is None
    old, = cases["before-model"]["beforeRestart"]["sqliteRequests"]
    at_open, = reopened[cases["before-model"]["beforeRestart"]["run"]]["sqliteRequests"]
    restarted, = cases["before-model"]["afterRestart"]["sqliteRequests"]
    claims = [row for row in cases["before-model"]["afterRestart"]["events"]
              if row["eventType"] == "REASONING_REQUEST_CLAIMED"]
    assert len(claims) == 2 and old["lease_sequence"] == claims[0]["sequence"] < claims[1]["sequence"]
    assert all(row["payload"]["requestId"] == old["request_id"] == restarted["request_id"]
               and row["payload"]["round"] == old["round"] == restarted["round"]
               for row in claims)
    assert restarted["lease_sequence"] is None and restarted["attempts"] == 2
    assert at_open["request_id"] == old["request_id"] and at_open["lease_sequence"] is None
    assert at_open["attempts"] == old["attempts"] and at_open["round"] == old["round"]
    for case in cases.values():
        if "afterRestart" not in case:
            continue
        before, after = case["beforeRestart"], case["afterRestart"]
        assert before["run"] == after["run"] and after["events"][:len(before["events"])] == before["events"]
        assert after["sqliteReceipts"][:len(before["sqliteReceipts"])] == before["sqliteReceipts"]
        at_open = reopened[before["run"]]
        assert (at_open["time"], at_open["version"], at_open["sqliteReceipts"]) == (
            before["time"], before["version"], before["sqliteReceipts"]
        )
    return {**result, "jvmDatabaseIdentity": launches, "noFaultControl": control,
            "afterOpenBeforeResume": reopened, "independentWriterDuringModel": writer}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Recovery assertions must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    result = replay(args.java, args.jar.resolve(strict=True), args.output.resolve())
    (args.output / "request-recovery.json").write_bytes((json.dumps(result, indent=2) + "\n").encode())
