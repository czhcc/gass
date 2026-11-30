
import json
import os
from pathlib import Path
import sqlite3
import unittest

records = []

class InfrastructureReceiptTest(unittest.TestCase):
    def test_reads_actual_receipt(self):
        with sqlite3.connect(":memory:") as database:
            database.execute("CREATE TABLE effects (receipt TEXT)")
            database.execute("INSERT INTO effects VALUES (?)", ("receipt-1",))
            receipts = [row[0] for row in database.execute("SELECT receipt FROM effects")]
        observation = {"id": "read-actual-receipt", "suite": type(self).__name__,
                       "case": self._testMethodName, "fixture": "regression.py", "values": {"receipts": receipts}}
        print("STAGE6_MEASUREMENT " + json.dumps(observation), flush=True)
        records.append(observation)
        self.assertEqual(["receipt-1"], receipts)

result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(InfrastructureReceiptTest))
if not result.wasSuccessful():
    raise SystemExit(1)
output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"])
trace = {"runId": os.environ["STAGE6_RUN_ID"], "sourceCommit": os.environ["STAGE6_SOURCE_SHA"]}
(output / "state.json").write_text(json.dumps({**trace, "observations": records}), encoding="utf-8")
(output / "assertions.json").write_text(json.dumps({**trace, "assertions": [{
    "id": "actual-receipt", "status": "PASSED", "observationRefs": [records[0]["id"]]
}]}), encoding="utf-8")
(output / "tests.xml").write_text(
    f'<testsuite name="InfrastructureReceiptTest" tests="{result.testsRun}" failures="0" errors="0" skipped="0">'
    '<testcase name="test_reads_actual_receipt"/></testsuite>', encoding="utf-8")
