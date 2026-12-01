"""Check the isolated receipt store during both real product JVM lifetimes."""

import os
from pathlib import Path
import sqlite3


database = Path(os.environ["STAGE6_DATABASE"]).resolve()
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as client:
    total, = client.execute(
        "SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND origin='USER_INTERVENTION'",
        (os.environ["STAGE6_GASS_RUN"],),
    ).fetchone()
expected = int(os.environ["STAGE6_CYCLE"]) - 1
if total != expected:
    raise ValueError("isolated database receipt count differed during managed JVM lifetime")
print(f"Measured user intervention receipts: {total}")
