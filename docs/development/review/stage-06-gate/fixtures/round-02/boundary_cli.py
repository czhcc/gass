from run_review import ROOT,PYTHON,JAVA,NODE,capture,write
from pathlib import Path
import copy,json,os,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as demo
import stage_gate as gate
import capture_stage6 as cap
def run():
 root=ROOT/"boundary-cli"
 os.environ["SAMPLE_SQLITE_JAR"]=os.environ["GASS_REVIEW_SQLITE_JAR"]
 second="second-navigation-fresh-sse"
 demo.BROWSER=demo.BROWSER.replace(
     'httpRef: httpID, sseRef: messageID, rendered: outcome}],',
     'httpRef: httpID, sseRef: messageID, rendered: outcome},\n'
     '      {id: "'+second+'", httpRef: httpID, sseRef: messageID, rendered: outcome}],')
 demo.BROWSER=demo.BROWSER.replace('status: "PASSED"}]}))',
     'status: "PASSED"}, {id: "'+second+'", status: "PASSED"}]}))')
 assert demo.BROWSER.count(second)==2
 original=demo.definition_for
 def definition(ident,fixtures):
  value=original(ident,fixtures)
  if ident=="STAGE6-BROWSER":
   value["runtime"]["services"]["browser"]["argv"][1:1]=["--no-sandbox","--disable-extensions"]
   value["proof"]["browser"]["scenarios"].append(second)
  return value
 demo.definition_for=definition
 freeze=demo.freeze_sample
 def both_scenarios(source, baseline, pin, fixtures):
  area,manifest,h,candidate,checks=freeze(source,baseline,pin,fixtures)
  row=next(r for r in manifest["checks"] if r["id"]=="S6-04")
  row["assertions"]["STAGE6-BROWSER"].append(second)
  draft=gate.load_json(area/"check-manifest.draft.json")
  draft["checks"]=manifest["checks"]
  write(area/"check-manifest.draft.json",draft)
  manifest["approval"]["approvedDraftSha256"]=cap.file_digest(area/"check-manifest.draft.json")
  write(area/"check-manifest.json",manifest)
  h=cap.file_digest(area/"check-manifest.json")
  (area/"check-manifest.sha256").write_text(f"{h} check-manifest.json\n",encoding="utf8")
  reg=gate.load_json(area/"candidate.json");reg["checkManifestSha256"]=h
  write(area/"candidate.json",reg)
  return area,manifest,h,candidate,checks
 demo.freeze_sample=both_scenarios
 tools={"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe")),"node":NODE,
        "chrome":os.environ["GASS_REVIEW_CHROME"]}
 demo.smoke(root,tools,ROOT/"candidate")
 sample=gate.load_json(root/"cli-positive.json")
 trace=gate.load_json(root/"stage6-browser/cycle-1/browser.json")
 logs=gate.load_json(root/"stage6-browser/ capture.json".replace(" ",""))
 scenarios=trace["observations"]
 assert {x["id"] for x in scenarios}=={"browser-reads-managed-backend",second}
 assert len({(x["httpRef"],x["sseRef"]) for x in scenarios})==1
 runtime=logs["runtime"]["cycles"][0]["observed"]
 assert len(runtime["browserNetwork"])==2
 write(ROOT/"boundary-two-cases.json",{"expected":"reject second navigation without independent execution",
    "actualCli":sample,"frozenScenarios":[x["id"] for x in scenarios],"claimedScenarios":scenarios,
    "observed":runtime["browserNetwork"],"fixturePageNavigations":demo.BROWSER.count('call("Page.navigate"')})
 print("CLI accepted two frozen scenarios citing the same single actually observed HTTP/SSE pair.")
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("boundary-cli",ROOT,[[PYTHON,"-B","boundary_cli.py","run"]]))
