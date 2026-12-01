from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
from contextlib import ExitStack,contextmanager
import copy,hashlib,json,os,subprocess,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage_gate as gate
import stage6_infra_smoke as sample

def run():
    root=ROOT/"product-live"
    source=root/"sample-source"
    area=source/"docs/development/acceptance/stage-06"
    directory=area/"attempt-01"
    index=gate.load_json(directory/"evidence-index.json")
    base=gate.load_json(area/"candidate.json")["baselineCommit"]
    browser=next(row for row in index["evidence"] if row["kind"]=="COMMAND_METADATA" and Path(row["path"]).parent.name=="stage6-browser")
    capture_path=Path(browser["path"])
    raw=gate.load_json(capture_path)
    env=dict(os.environ,GASS_STAGE6_BUSINESS_APPROVAL=str(root/"synthetic-owner-approval.json"))
    destination=ROOT/"browser-controls-repeat"
    destination.mkdir()
    actual=[]
    def execute(name,expect,name_text=None):
        report=destination/(name+".json")
        args=[PYTHON,"-B",str(root/"approved-tools/stage_gate.py"),"--stage","6","--attempt","1","--repo",str(source),
              "--trusted-infrastructure-sha",base,"--report",str(report),"--infrastructure-fixture"]
        with (destination/(name+".log")).open("wb") as logfile:
            logfile.write(("$ "+subprocess.list2cmdline(args)+"\n").encode())
            logfile.flush()
            result=subprocess.run(args,stdout=logfile,stderr=subprocess.STDOUT,env=env)
        verdict=gate.load_json(report)
        assert result.returncode==verdict["exitCode"] and verdict["nextStageAllowed"] is False
        reason=verdict["reason"]
        actual.append({"case":name,"expectedCode":expect,"actualCode":result.returncode,"reason":reason,
            "evidenceIndexSha256":verdict.get("evidenceIndexSha256"),
            "matches":result.returncode==expect and (name_text is None or name_text in (reason or ""))})
        print(actual[-1],flush=True)
    def modify(name,edit,expect=1,reason=None):
        metadata=copy.deepcopy(raw)
        observed=metadata["runtime"]["cycles"][0]["observed"]
        stats=edit(observed)
        encoded=sample.json_bytes(metadata)
        changed=copy.deepcopy(index)
        next(row for row in changed["evidence"] if row["id"]==browser["id"])["sha256"]=hashlib.sha256(encoded).hexdigest()
        inputs=destination/(name+"-inputs")
        inputs.mkdir()
        (inputs/"capture.json").write_bytes(encoded)
        write(inputs/"evidence-index.json",changed)
        write(inputs/"difference.json",stats)
        with ExitStack() as stack:
            stack.enter_context(scratch(capture_path,encoded))
            stack.enter_context(scratch(directory/"evidence-index.json",sample.json_bytes(changed)))
            execute(name,expect,reason)
    def history(observed):
        return next(w for w in observed["browserWindows"] if w["id"]=="workbench-history")
    def delivery(observed):
        return next(w for w in observed["browserWindows"] if w["id"]=="workbench-delivery")
    def reconnect(observed):
        fault=next(row for row in observed["proxyRoutes"] if row.get("fault",{}).get("source")=="reverse-first-pair-repeat")
        events=[row["value"] for row in delivery(observed)["network"] if row["value"]["kind"]=="SSE"]
        connection=next(row for row in observed["proxyRoutes"]
                        if row["id"] in {v["proxyRef"] for v in events if v["delivery"]=="native"}
                        and row["window"]==fault["window"])
        return fault,connection,events
    def lower_cursor(observed,*,missing=False):
        fault,connection,events=reconnect(observed)
        assert fault["disconnectAfterFault"] is True
        old=connection["lastEventId"]
        assert old==fault["fault"]["delivered"][-1]
        minimum=min(e["data"]["sequence"] for e in events if e["proxyRef"]==connection["id"])
        assert minimum>old
        connection["lastEventId"]=old-1
        if missing:
            del fault["disconnectAfterFault"]
        return {"approvedFaultWindow":fault["window"],"reportedDisconnectAfterFault":fault.get("disconnectAfterFault"),
                "lastDeliveredEventBeforeReconnect":old,"observedFirstEventOnReconnect":minimum,
                "originalLastEventId":old,"declaredLastEventId":connection["lastEventId"]}

    def missing_disconnect(observed):
        fault,conn,events=reconnect(observed)
        assert fault.pop("disconnectAfterFault") is True
        return {"faultWindow":fault["window"],"removedDisconnectAfterFault":True,
                "injected":fault["fault"]["delivered"],"retainedLastEventId":conn["lastEventId"]}
    def wrong_injection(observed):
        fault,_,_=reconnect(observed)
        original=fault["fault"]["source"]
        fault["fault"]["source"]="unapproved-reorder"
        return {"original":original,"new":fault["fault"]["source"]}
    def zero_side_effects(observed):
        row=history(observed)
        assert row["historyBefore"]==row["historyAfter"]
        before=row["historyBefore"]["serviceCalls"]["modelRequests"]
        row["historyAfter"]["usage"].append([1,16])
        row["historyAfter"]["serviceCalls"]["modelRequests"]=before+1
        return {"modelRequestsBefore":before,"modelRequestsAfter":before+1,"newReservation":16}
    def external(observed):
        row=history(observed)
        assert row["otherRequests"]
        req=row["otherRequests"][0]
        original=req["origin"]
        req["origin"]="http://127.0.0.1:1"
        return {"from":original,"to":req["origin"],"requestPath":req["path"]}
    def missing_request(observed):
        row=history(observed)["requestCatalogue"].pop()
        return {"removedRef":row["ref"],"preservedIndependentProxyRow":True}
    execute("positive-control",0)
    modify("wrong-reconnect-cursor",lower_cursor,reason="did not reconnect")
    modify("missing-approved-disconnect-observation",missing_disconnect)
    modify("wrong-reconnect-cursor-with-missing-disconnect",lambda obs:lower_cursor(obs,missing=True))
    modify("wrong-injected-source",wrong_injection,reason="injection differs")
    modify("history-model-side-effect",zero_side_effects,reason="changed actual run")
    modify("history-wrong-origin",external,reason="external traffic")
    modify("history-dropped-request",missing_request,reason="incomplete")
    write(ROOT/"browser-controls-repeat.json",actual)

@contextmanager
def scratch(path,during):
    previous=path.read_bytes()
    path.write_bytes(during)
    try:yield
    finally:path.write_bytes(previous)

if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        raise SystemExit(capture("browser-controls-repeat",ROOT,[[PYTHON,"-B","browser_controls_repeat.py","run"]]))
