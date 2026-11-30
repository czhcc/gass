from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
from contextlib import contextmanager
import copy,json,secrets,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage_gate as gate
import stage6_gate as s
import capture_stage6 as cap
import stage6_infra_smoke as demo
def run():
 root=ROOT/"formal-state-boundary"
 source=root/"source"
 source.mkdir(parents=True)
 gate.git(source,"init","-q")
 gate.git(source,"config","user.name","Reviewer fixture")
 gate.git(source,"config","user.email","fixture@example.invalid")
 fixture=source/"receipt_fixture.py"
 fixture.write_text(r'''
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
''',encoding="utf8")
 gate.git(source,"-c","core.autocrlf=false","add",".")
 gate.git(source,"commit","-qm","Pin independent receipt fixture")
 baseline=gate.git(source,"rev-parse","HEAD").stdout.strip()
 gate.git(source,"commit","--allow-empty","-qm","Distinct fixture candidate")
 candidate=gate.git(source,"rev-parse","HEAD").stdout.strip()
 ident="STAGE6-REGRESSION-PROOF"
 bound={"fixture":fixture.name,"suite":"ReceiptProof","case":"test_bound",
        "expected":{"state":{"balance":49},"receipts":["transfer-1"]}}
 labels=("balance-and-receipt","same-receipt-for-compatibility")
 definition={"argv":["python",fixture.name],"cwd":".","fixtures":{fixture.name:cap.file_digest(fixture)},
   "suites":{"ReceiptProof":["test_bound","test_unrelated"]},
   "outputs":{"ASSERTIONS":["assertions.json"],"STATE_TRACE":["state.json"],"TEST_REPORT":["junit.xml"]},
   "proof":{"state":{"kind":"historical-regression","cases":{i:bound for i in labels}},
            "assertions":{i:{} for i in labels}}}
 started=cap.now()
 request={"mode":"acceptance","attempt":1,"runId":secrets.token_hex(16),"sessionId":"reviewer-stage6-r3-a3ac",
       "candidateCommit":candidate,"sourceCommit":candidate,"target":"candidate","verificationId":ident,"definition":definition}
 evidence,command=demo.collect(source,root,request,{"python":PYTHON},"E2E-K")
 command["testCounts"]={"total":2,"failed":0,"errors":0,"skipped":0,"suites":1}
 check={"id":"E2E-K","required":True,"applicability":"ALWAYS","verificationIds":[ident],"assertions":{ident:list(labels)}}
 v={"id":ident,"target":"candidate","required":True,"capture":definition}
 s.verify_definition(v,s.profile_for(ident,s.load_spec()))
 m={"stage":6,"execution":{"evidenceContractVersion":2},"frozenAt":started,"candidateCommit":candidate,"baselineCommit":baseline,
       "conditions":[],"checks":[check],"verification":[v]}
 result={"attempt":1,"commands":[command],"checks":[{"id":"E2E-K","evidenceRefs":command["evidenceRefs"]}],
       "reviewer":{"sessionId":request["sessionId"],"attestedAt":cap.now()},"execution":{"runId":request["runId"],"startedAt":started}}
 idx={"schemaVersion":1,"candidateCommit":candidate,"baselineCommit":baseline,"evidenceRoots":[str(root)],"evidence":evidence}
 def verify(manifest=m,index=idx,r=result):
  return s.verify_commands(manifest,r,gate.verify_index(index,baseline,candidate))
 rows=[]
 def case(name,op,expected):
  try:op();code,diag=0,None
  except gate.GateError as e:code,diag=e.exit_code,str(e)
  record={"case":name,"code":code,"expected":expected,"reason":diag}
  rows.append(record)
  print(record,flush=True)
  assert code==expected,record
 def vary(kind,name,change):
  outcome=next(x for x in idx["evidence"] if x["kind"]==kind)
  path=Path(outcome["path"])
  meta=Path(next(x["path"] for x in idx["evidence"] if x["kind"]=="COMMAND_METADATA"))
  doc=gate.load_json(path)
  value=change(doc)
  if value is None:value=doc
  raw=value if isinstance(value,bytes) else demo.json_bytes(value)
  metadata=gate.load_json(meta)
  clean=copy.deepcopy(idx)
  with scratch(path,raw):
   next(x for x in metadata["reports"] if x["path"]==outcome["path"])["sha256"]=cap.file_digest(path)
   with scratch(meta,demo.json_bytes(metadata)):
    for asset in clean["evidence"]:
     if asset["path"] in {str(path),str(meta)}:asset["sha256"]=cap.file_digest(Path(asset["path"]))
    write(root/(name+"-control.json"),{"trace":value.decode(errors="replace") if isinstance(value,bytes) else value,"index":clean})
    return verify(index=clean)
 case("formal-bound-and-legal-shared-receipt",verify,0)
 case("original-non-json-placeholder",lambda:vary("STATE_TRACE","plain",lambda x:b"NO APPLICATION STATE OBSERVATION IN THIS FILE"),1)
 case("valid-json-no-state",lambda:vary("STATE_TRACE","empty",lambda x:x.update(observations=[])),2)
 case("changed-state",lambda:vary("STATE_TRACE","changed",lambda x:x["observations"][0]["values"]["state"].update(balance=80)),1)
 case("previous-run-state",lambda:vary("STATE_TRACE","old-run",lambda x:x.update(runId="0"*32)),1)
 case("unrelated-passed-junit-test",lambda:vary("ASSERTIONS","other-case",
      lambda x:x["assertions"][0].update(observationRefs=["other-receipt"])),1)
 altered=copy.deepcopy(m)
 altered["verification"][0]["capture"]["proof"]["state"]["cases"][labels[0]]["expected"]["state"]["balance"]=50
 case("observed-state-does-not-match-frozen-expectation",lambda:verify(altered),1)
 detached=copy.deepcopy(result)
 src=next(x["id"] for x in idx["evidence"] if x["kind"]=="STATE_TRACE")
 detached["checks"][0]["evidenceRefs"].remove(src)
 case("review-references-assertion-without-verified-state",lambda:verify(r=detached),2)
 write(root/"bundle.json",{"manifest":m,"result":result,"index":idx})
 write(ROOT/"formal-state-controls.json",rows)
@contextmanager
def scratch(p,data):
 before=p.read_bytes()
 try:p.write_bytes(data);yield
 finally:p.write_bytes(before)
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("formal-state-controls",ROOT,[[PYTHON,"-B","formal_state_r3.py","run"]]))
