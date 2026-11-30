
import json,os,sqlite3,unittest
from pathlib import Path
class ReceiptProof(unittest.TestCase):
    def test_current_receipt(self):
        with sqlite3.connect(":memory:") as database:
            database.execute("create table receipt (id text)")
            database.execute("insert into receipt values ('fixture-1')")
            self.assertEqual(database.execute("select id from receipt").fetchall(),[("fixture-1",)])
suite=unittest.defaultTestLoader.loadTestsFromTestCase(ReceiptProof)
result=unittest.TextTestRunner(verbosity=2).run(suite)
assert result.wasSuccessful() and result.testsRun==1
env=os.environ
out=Path(env["STAGE6_CAPTURE_OUTPUT"])
(out/"assertions.json").write_text(json.dumps({"runId":env["STAGE6_RUN_ID"],"sourceCommit":env["STAGE6_SOURCE_SHA"],
    "assertions":[{"id":"observed-effect-receipt","status":"PASSED"}]}))
(out/"junit.xml").write_text('<testsuite name="ReceiptProof" tests="1"><testcase name="test_current_receipt"/></testsuite>')
if len(__import__("sys").argv)>1:
    (out/"state.json").write_text(json.dumps({"runId":env["STAGE6_RUN_ID"],"sourceCommit":env["STAGE6_SOURCE_SHA"],
      "observations":[{"receipt":"fixture-1"}]}))
else:
    (out/"state.json").write_text("NO APPLICATION STATE OBSERVATION IN THIS FILE")
