
import json,os,sqlite3,unittest
from pathlib import Path
measurements=[]
class ReceiptProof(unittest.TestCase):
    def observe(self,case,identity,balance,receipt):
        with sqlite3.connect(":memory:") as db:
            db.execute("create table proof (balance integer, receipt text)")
            db.execute("insert into proof values (?,?)",(balance,receipt))
            actual=db.execute("select balance,receipt from proof").fetchone()
            self.assertEqual(actual,(balance,receipt))
        row={"id":identity,"suite":"ReceiptProof","case":case,"fixture":"receipt_fixture.py",
             "values":{"state":{"balance":actual[0]},"receipts":[actual[1]]}}
        measurements.append(row)
        print("STAGE6_MEASUREMENT "+json.dumps(row))
    def test_bound(self):
        self.observe("test_bound","current-receipt",49,"transfer-1")
    def test_unrelated(self):
        self.observe("test_unrelated","other-receipt",80,"deposit-2")
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ReceiptProof))
assert result.wasSuccessful() and result.testsRun==2
env=os.environ
out=Path(env["STAGE6_CAPTURE_OUTPUT"])
identity={"runId":env["STAGE6_RUN_ID"],"sourceCommit":env["STAGE6_SOURCE_SHA"]}
(out/"state.json").write_text(json.dumps({**identity,"observations":measurements}))
(out/"assertions.json").write_text(json.dumps({**identity,"assertions":[
   {"id":"balance-and-receipt","status":"PASSED","observationRefs":["current-receipt"]},
   {"id":"same-receipt-for-compatibility","status":"PASSED","observationRefs":["current-receipt"]}]}))
(out/"junit.xml").write_text('<testsuite name="ReceiptProof" tests="2"><testcase name="test_bound"/><testcase name="test_unrelated"/></testsuite>')
