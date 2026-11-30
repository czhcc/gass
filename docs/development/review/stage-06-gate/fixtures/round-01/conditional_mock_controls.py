from run_review import ROOT,PYTHON,JAVA,capture,write
from pathlib import Path
import os,secrets,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import capture_stage6 as cap
import stage_gate as gate
import stage6_gate as s
import stage6_infra_smoke as demo
def run():
    root=ROOT/"conditional-local-controls"
    root.mkdir()
    os.environ["SAMPLE_SQLITE_JAR"]=os.environ["GASS_REVIEW_SQLITE_JAR"]
    demo.RESTART=r'''
import json,os
from pathlib import Path
from urllib.request import urlopen
e=os.environ
address=e["STAGE6_BACKEND_URL"]
with urlopen(address+"/state") as response:
    local=json.load(response)
assert local["pid"]==int(e["STAGE6_BACKEND_PID"])
record={"runId":e["STAGE6_RUN_ID"],"sourceCommit":e["STAGE6_SOURCE_SHA"],"cycle":1,
        "services":{"backend":{"address":address,"pid":local["pid"]}},
        "observations":[{"transport":"LOCAL_HTTP_ONLY","service":"SYNTHETIC_FIXTURE","externalRequestExecuted":False}]}
where=Path(e["STAGE6_CYCLE_OUTPUT"])
(where/"protocol.json").write_text(json.dumps(record))
(where/"assertions.json").write_text(json.dumps({**record,"assertions":[{"id":"local-process-responded","status":"PASSED"}]}))
print("Negative control: only the local fixture was called; no external protocol transaction.")
'''
    source,base,candidate,fixtures=demo.initialize(root)
    start=cap.now()
    identity={"mode":"infrastructure","attempt":1,"runId":secrets.token_hex(16),"sessionId":"reviewer-stage6-c4e1",
              "candidateCommit":candidate,"sourceCommit":candidate,"target":"candidate"}
    tools={"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe"))}
    outcomes=[]
    for suffix,num,cond in (("LLM","01","EXTERNAL-MODEL"),("MCP","02","EXTERNAL-MCP")):
        ident="STAGE6-LIVE-"+suffix
        cid="S6-C"+num
        spec=demo.definition_for("STAGE6-JVM-RECOVERY",fixtures)
        spec["runtime"]["cycles"]=1
        spec["runtime"]["builds"]["backend"]["artifact"]="java-build/conditional-"+suffix
        spec["runtime"]["builds"]["backend"]["argv"][2]="java-build/conditional-"+suffix
        spec["outputs"]={"ASSERTIONS":["cycle-1/assertions.json"],"PROTOCOL_TRACE":["cycle-1/protocol.json"]}
        evidence,command=demo.collect(source,root,{**identity,"verificationId":ident,"definition":spec},tools,cid)
        m={"stage":6,"frozenAt":start,"candidateCommit":candidate,"baselineCommit":base,
           "verification":[{"id":ident,"target":"conditional","required":False,"capture":spec}],
           "conditions":[{"id":cond,"enabled":True}],
           "checks":[{"id":cid,"required":True,"applicability":cond,"verificationIds":[ident],
                      "assertions":{ident:["local-process-responded"]}}]}
        check={"id":cid,"evidenceRefs":command["evidenceRefs"]}
        r={"attempt":1,"commands":[command],"checks":[check],"reviewer":{"sessionId":identity["sessionId"],"attestedAt":cap.now()},
           "execution":{"startedAt":start,"runId":identity["runId"]}}
        index={"schemaVersion":1,"candidateCommit":candidate,"baselineCommit":base,"evidenceRoots":[str(root)],"evidence":evidence}
        try:
            s.verify_commands(m,r,gate.verify_index(index,base,candidate),mode="infrastructure")
            outcomes.append({"case":ident,"expected":"REJECTED","actual":"ACCEPTED"})
        except gate.GateError as e:outcomes.append({"case":ident,"expected":"REJECTED","actual":"REJECTED","reason":str(e)})
        write(root/(suffix.lower()+"-synthetic-inputs.json"),{"manifest":m,"result":r,"evidenceIndex":index})
    write(ROOT/"conditional-mock-results.json",outcomes)
    print(outcomes)
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("conditional-mock-controls",ROOT,[[PYTHON,"-B","conditional_mock_controls.py","run"]]))
