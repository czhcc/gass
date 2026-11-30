from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
import os,secrets,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage_gate as gate
import stage6_gate as s
import capture_stage6 as cap
import stage6_infra_smoke as demo
def run():
 root=ROOT/"regression-trace-boundary"
 root.mkdir()
 source=root/"sample"
 source.mkdir()
 gate.git(source,"init","-q")
 gate.git(source,"config","user.name","Reviewer evidence fixture")
 gate.git(source,"config","user.email","fixture@example.invalid")
 fixture=source/"regression_fixture.py"
 fixture.write_text(r'''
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
''',encoding="utf8")
 gate.git(source,"-c","core.autocrlf=false","add",".")
 gate.git(source,"commit","-qm","Isolated required regression report shape")
 base=gate.git(source,"rev-parse","HEAD").stdout.strip()
 gate.git(source,"commit","-qm","Current sample candidate","--allow-empty")
 candidate=gate.git(source,"rev-parse","HEAD").stdout.strip()
 started=cap.now()
 rows=[]
 for variant in ("true-state","placeholder"):
  ident="STAGE6-REGRESSION-PROOF"
  test={"argv":["python",fixture.name]+(["state"] if variant=="true-state" else []),
        "cwd":".","fixtures":{fixture.name:cap.file_digest(fixture)},"suites":{"ReceiptProof":["test_current_receipt"]},
        "outputs":{"ASSERTIONS":["assertions.json"],"STATE_TRACE":["state.json"],"TEST_REPORT":["junit.xml"]}}
  verification={"id":ident,"target":"candidate","required":True,"capture":test}
  s.verify_definition(verification,s.profile_for(ident,s.load_spec()))
  chk={"id":"E2E-K","required":True,"applicability":"ALWAYS","verificationIds":[ident],
       "assertions":{ident:["observed-effect-receipt"]}}
  manifest={"stage":6,"frozenAt":started,"baselineCommit":base,"candidateCommit":candidate,
            "conditions":[],"checks":[chk],"verification":[verification]}
  request={"mode":"acceptance","attempt":1,"runId":secrets.token_hex(16),"sessionId":"reviewer-regression-boundary",
           "candidateCommit":candidate,"sourceCommit":candidate,"target":"candidate",
           "verificationId":ident,"definition":test}
  sample_root=root/variant
  assets,command=demo.collect(source,sample_root,request,{"python":PYTHON},"E2E-K")
  command["testCounts"]={"total":1,"failed":0,"errors":0,"skipped":0,"suites":1}
  r={"attempt":1,"commands":[command],"checks":[{"id":"E2E-K","evidenceRefs":command["evidenceRefs"]}],
     "reviewer":{"sessionId":request["sessionId"],"attestedAt":cap.now()},"execution":{"runId":request["runId"],"startedAt":started}}
  idx={"schemaVersion":1,"candidateCommit":candidate,"baselineCommit":base,
       "evidenceRoots":[str(sample_root)],"evidence":assets}
  try:
   count,stats=s.verify_commands(manifest,r,gate.verify_index(idx,base,candidate))
  except gate.GateError as error:
   actual,reason="REJECTED",str(error)
  else:
   actual,reason="ACCEPTED",None
  rows.append({"case":variant,"expected":"ACCEPTED" if variant=="true-state" else "REJECTED",
               "actual":actual,"reason":reason,"source":candidate})
  write(sample_root/"fixture-review-bundle.json",{"manifest":manifest,"result":r,"index":idx})
 write(ROOT/"regression-trace-boundary.json",rows)
 print(rows)
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("regression-trace-boundary",ROOT,[[PYTHON,"-B","regression_trace_boundary.py","run"]]))
