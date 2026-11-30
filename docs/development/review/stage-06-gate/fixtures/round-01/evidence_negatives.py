from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
from contextlib import contextmanager
import copy,hashlib,json,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage_gate as gate
import stage6_gate as s
import capture_stage6 as cap
folder=ROOT/"independent-runtime"
out=ROOT/"evidence-controls"
results=[]
def load(p):return json.loads(p.read_text(encoding="utf8"))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def case(name,operation,expected):
 try:
  operation()
  observed,reason=0,None
 except gate.GateError as error:
  observed,reason=error.exit_code,str(error)
 except Exception as error:
  observed,reason=3,type(error).__name__+": "+str(error)
 row={"case":name,"expected":expected,"actual":observed,"reason":reason,"met":expected==observed}
 results.append(row)
 print(json.dumps(row,ensure_ascii=True),flush=True)
 return row
@contextmanager
def edit(path,new):
 before=path.read_bytes()
 try:
  path.write_bytes(json.dumps(new,ensure_ascii=False).encode("utf8") if not isinstance(new,bytes) else new)
  yield
 finally:path.write_bytes(before)
def verify():
 out.mkdir(exist_ok=True)
 m=load(folder/"sample-configuration.json")
 result=load(folder/"sample-result.json")
 idx=load(folder/"sample-evidence-index.json")
 md="\n".join(f"| {c['id']} | {c['status']} |" for c in result["checks"])
 def approved(ix=idx):return gate.verify_index(ix,m["baselineCommit"],m["candidateCommit"])
 def check_review(res=result,text=md,ix=idx,source=m):
  return gate.verify_review(source,res,text,approved(ix),result["checkManifestSha256"],1)
 def check(res=result,ix=idx,mode="infrastructure",source=m):
  return s.verify_commands(source,res,approved(ix),mode=mode)
 def update_index(index,path):
  for i in index["evidence"]:
   if Path(i["path"])==path:i["sha256"]=digest(path)
 def edit_capture(label,edit_config):
  command_entry=next(x for x in result["commands"] if x["verificationId"]==label)
  meta_asset=next(e for e in idx["evidence"] if e["id"] in command_entry["evidenceRefs"] and e["kind"]=="COMMAND_METADATA")
  meta=Path(meta_asset["path"])
  config=load(meta)
  edit_config(config)
  control=copy.deepcopy(idx)
  with edit(meta,config):
   update_index(control,meta)
   return check(ix=control)
 def edit_report(label,kind,cycle,change,rehash=True):
  command_entry=next(x for x in result["commands"] if x["verificationId"]==label)
  entries=[e for e in idx["evidence"] if e["id"] in command_entry["evidenceRefs"]]
  meta=Path(next(e for e in entries if e["kind"]=="COMMAND_METADATA")["path"])
  path=next(Path(e["path"]) for e in entries if e["kind"]==kind and Path(e["path"]).parent.name==f"cycle-{cycle}")
  altered=load(path)
  change(altered)
  bytes=path.read_bytes()
  (out/(kind.lower()+f"-{cycle}-original.json")).write_bytes(bytes)
  config=load(meta)
  control=copy.deepcopy(idx)
  with edit(path,altered):
   if not rehash:return check(ix=control)
   for item in config["reports"]:
    if Path(item["path"])==path:item["sha256"]=digest(path)
   with edit(meta,config):
    update_index(control,path)
    update_index(control,meta)
    return check(ix=control)
 browser="STAGE6-BROWSER"
 jvm="STAGE6-JVM-RECOVERY"
 case("real-browser-and-jvm-command-chain",check,0)
 case("infrastructure-evidence-disallowed-as-formal",lambda:check(mode="acceptance"),1)
 for key,value in [("candidateCommit","0"*40),("sourceCommit","0"*40),("runId","9"*32),("sessionId","previous-session"),
                   ("exitCode",7),("argv",["python","other_fixture.py"])]:
  case("capture-"+key,lambda k=key,v=value:edit_capture(browser,lambda c:c.update({k:v})),1)
 case("old-artifact",lambda:edit_capture(jvm,lambda c:c["runtime"]["cycles"][0]["services"]["backend"].update(artifactSha256="0"*64)),1)
 case("wrong-listening-pid",lambda:edit_capture(browser,lambda c:c["runtime"]["cycles"][0]["services"]["browser"].update(listenerPid=9999)),1)
 case("changed-isolated-inode",lambda:edit_capture(jvm,lambda c:c["runtime"]["cycles"][1]["databaseBefore"].update(inode=9999)),1)
 case("unexecuted-command",lambda:check({**result,"commands":result["commands"][:-1]}),2)
 c=copy.deepcopy(result)
 c["commands"][0]["evidenceRefs"]=[i for i in c["commands"][0]["evidenceRefs"] if
      next(a["kind"] for a in idx["evidence"] if a["id"]==i)!="COMMAND_METADATA"]
 case("passes-without-capture-rejected",lambda:check(c),2)
 for sev in ("BLOCKER","MAJOR"):
  r=copy.deepcopy(result);r["issues"]=[{"id":"INFRA-TEST","checkId":"S6-18","severity":sev,"status":"OPEN"}]
  case("open-"+sev,lambda r=r:check_review(r),1)
 c=copy.deepcopy(result);c["checks"][0]["status"]="NOT_APPLICABLE"
 case("unapproved-N-A",lambda:check_review(c),1)
 c=copy.deepcopy(result);c["checks"][0]["required"]=False
 case("review-required-changed",lambda:check_review(c),1)
 case("markdown-rows-disagree",lambda:check_review(text=md.replace("PASSED","FAILED",1)),1)
 case("failed-overall-result-with-passing-table",lambda:check_review({**result,"status":"FAILED"}),1)
 case("trace-bytes-changed-without-index",lambda:edit_report(browser,"HTTP_SSE_TRACE",1,
                 lambda x:x.update(observations=[{"ignored":True}]),rehash=False),1)
 case("browser-trace-without-backend-http-or-sse",lambda:edit_report(browser,"HTTP_SSE_TRACE",1,
                 lambda x:x.update(observations=[{"note":"fixture contains no HTTP requests or SSE events"}])),1)
 case("unrelated-screenshot-without-http-trace",lambda:check({**result,"commands":[
    {**c,"evidenceRefs":[i for i in c["evidenceRefs"] if next(a["kind"] for a in idx["evidence"] if a["id"]==i)!="HTTP_SSE_TRACE"]}
    if c["verificationId"]==browser else c for c in result["commands"]]}),2)
 case("restart-without-fault-state-or-reconciliation",lambda:edit_report(jvm,"STATE_TRACE",1,
                 lambda x:x.update(observations=[{"note":"no fault or application state observed"}])),1)
 case("trace-report-wrong-source",lambda:edit_report(jvm,"STATE_TRACE",1,lambda x:x.update(sourceCommit="0"*40)),1)
 body="""<testsuite name="reviewer.fixture.VerifiedCase" tests="1" failures="0" errors="0" skipped="0"><testcase name="verified"/></testsuite>"""
 path=out/"junit.xml";path.write_text(body,encoding="utf8")
 shape={"testCounts":{"total":1,"failed":0,"errors":0,"skipped":0,"suites":1}}
 suites={"reviewer.fixture.VerifiedCase":["verified"]}
 case("junit-minimal-positive",lambda:s.verify_suite([path],suites,shape),0)
 case("missing-suite",lambda:s.verify_suite([path],{"absent":["x"]},shape),2)
 case("missing-case",lambda:s.verify_suite([path],{"reviewer.fixture.VerifiedCase":["different"]},shape),2)
 for label,changed in (
  ("failed-test",body.replace('failures="0"','failures="1"').replace("/>","><failure/></testcase>",1)),
  ("skipped-test",body.replace('skipped="0"','skipped="1"').replace("/>","><skipped/></testcase>",1)),
  ("retried-test",body.replace("/>","><flakyFailure/></testcase>",1))):
  with edit(path,changed.encode("utf8")):case(label,lambda:s.verify_suite([path],suites,shape),1)
 assert check()==(2,{})
 write(ROOT/"evidence-control-results.json",results)
if __name__=="__main__":
 if sys.argv[-1]=="run":verify()
 else:raise SystemExit(capture("evidence-controls",ROOT,[[PYTHON,"-B","evidence_negatives.py","run"]]))
