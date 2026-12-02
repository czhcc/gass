"""Cross-check the independently observed request rows in the managed SQLite database."""

import json
import os
from pathlib import Path
import sqlite3


def main():
    database = Path(os.environ["STAGE6_DATABASE"]).resolve(strict=True)
    runs = json.loads(os.environ["STAGE6_RECOVERY_RUNS"])
    if set(runs) != {"before-enqueue", "before-claim", "before-model", "after-action"} or len(set(runs.values())) != 4:
        raise ValueError("The recovery command requires four distinct managed runs")
    recovered = os.environ["STAGE6_CYCLE"] == "2"
    expected = {"before-enqueue": [], "before-claim": ["PENDING"], "before-model": ["RUNNING"],
                "after-action": ["RUNNING"]}
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as direct:
        for point, run in runs.items():
            rows = direct.execute("SELECT status FROM simulation_agent_request WHERE run_id=?", (run,)).fetchall()
            if [status for status, in rows] != (["COMPLETED"] if recovered else expected[point]):
                raise ValueError(f"Managed request did not reach its checkpoint: {point}")
    print(f"Read-only SQLite cross-check verified {len(runs)} distinct managed runs in cycle {os.environ['STAGE6_CYCLE']}")


if __name__ == "__main__":
    main()
