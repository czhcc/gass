from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
import copy,json,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage_gate as gate
import stage6_gate as s
import stage6_infra_smoke as demo
def run():
 root=ROOT/"cli-verified"
 source=root/"sample-source"
 area=source/"docs/development/acceptance/stage-06"
 a=area/"attempt-01"
 reg=gate.load_json(area/"candidate.json")
 trust=reg["baselineCommit"]
 idx=gate.load_json(a/"evidence-index.json")
 result=gate.load_json(a/"result.json")
 old=gate.load_json(ROOT/"old-replay/evidence-control-results.json")
 old_live=gate.load_json(ROOT/"old-replay/conditional-mock-results.json")
 assert sum(not row["met"] for row in old)==3 and all(row["actual"]=="ACCEPTED" for row in old_live)
 results=[]
 def invoke(name,reason):
  out=demo.execute_cli(root,source,trust,"cli-reviewer-"+name,reason)
  results.append({"case":name,"exitCode":out["exitCode"],"status":out["status"],"reason":out["reason"]})
  return out
 same=copy.deepcopy(result);same["status"]="FAILED"
 demo.replace_control(a/"result.json",same,lambda:invoke("overall-original","overall decisions differ"))
 for kind,note,reason in (
  ("HTTP_SSE_TRACE","fixture contains no HTTP requests or SSE events","independent DevTools observation"),
  ("STATE_TRACE","no fault or application state observed","does not reconcile")):
  item=next(x for x in idx["evidence"] if x["kind"]==kind)
  demo.rewrite_indexed_output(a/"evidence-index.json",idx,item,lambda p:p.update(observations=[{"note":note}]),
                              lambda:invoke("original-"+kind.lower(),reason))
 report=(a/"review.md").read_text(encoding="utf8")
 demo.replace_control(a/"review.md",(report+"\n## Overall decision\n\nPASSED\n").encode(),
                      lambda:invoke("duplicate-overall-heading","overall decisions differ"))
 missing=copy.deepcopy(result);missing.pop("status")
 demo.replace_control(a/"result.json",missing,lambda:invoke("missing-json-status","reviewer overall status"))
 item=next(x for x in idx["evidence"] if x["kind"]=="HTTP_SSE_TRACE")
 def wrong_state(body):
  first=next(x for x in body["observations"] if x["kind"]=="HTTP")
  first["body"]["rows"]+=10
 demo.rewrite_indexed_output(a/"evidence-index.json",idx,item,wrong_state,
                              lambda:invoke("wrong-http-state","independent DevTools observation"))
 item=next(x for x in idx["evidence"] if x["kind"]=="STATE_TRACE" and "cycle-2" in x["path"])
 def duplicate_receipt(body):
  body["observations"][0]["after"]["receipts"].append("receipt-2")
 demo.rewrite_indexed_output(a/"evidence-index.json",idx,item,duplicate_receipt,
                              lambda:invoke("duplicate-recovery-receipt","does not reconcile"))
 for provider,leaf,mode,protocol,ops,extra in (
    ("LLM","llm","REAL_LLM","OPENAI_CHAT",["chat/completions"],{"model":"sample-model"}),
    ("MCP","mcp","REAL_MCP","MCP_JSON_RPC",["initialize","tools/call:read"],{})):
  old_run=ROOT/"old-replay/conditional-local-controls"
  old_data=gate.load_json(old_run/(leaf+"-synthetic-inputs.json"))
  source_def=old_data["manifest"]["verification"][0]["capture"]
  source_def["proof"]={"protocol":{"mode":mode,"providerId":"synthetic-approval",
          "endpoint":"http://127.0.0.1:11111/model" if provider=="LLM" else "http://127.0.0.1:11111/rpc",
          "protocol":protocol,"operations":ops,**extra}}
  e=old_data["evidenceIndex"]
  try:
   s.verify_commands(old_data["manifest"],old_data["result"],gate.verify_index(e,e["baselineCommit"],e["candidateCommit"]),
                     mode="infrastructure")
  except gate.GateError as error:
   assert "missing independently observed approved service transactions" in str(error)
   results.append({"case":"old-exact-conditional-"+provider,"exitCode":error.exit_code,"reason":str(error)})
  else:raise AssertionError("Accepted first-round mock")
 write(ROOT/"repaired-original-controls.json",results)
 for row in results:print(row["case"],row["exitCode"],row["reason"],flush=True)
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("repaired-controls",ROOT,[[PYTHON,"-B","repaired_controls.py","run"]]))
