from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
from contextlib import ExitStack,contextmanager
from datetime import timedelta
import copy,hashlib,json,os,subprocess,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as sample
import stage_gate as gate
import stage6_binding as binding

def run():
    root=ROOT/"product-live"
    source=root/"sample-source"
    area=source/"docs/development/acceptance/stage-06"
    owner=root/"synthetic-owner-approval.json"
    directory=area/"attempt-01"
    index=gate.load_json(directory/"evidence-index.json")
    result_path=directory/"result.json"
    result=gate.load_json(result_path)
    candidate=gate.load_json(area/"candidate.json")
    manifest=gate.load_json(area/"check-manifest.json")
    baseline=candidate["baselineCommit"]
    browser=next(row for row in index["evidence"] if row["kind"]=="COMMAND_METADATA" and Path(row["path"]).parent.name=="stage6-browser")
    browser_path=Path(browser["path"])
    trace=next(row for row in index["evidence"] if row["kind"]=="HTTP_SSE_TRACE")
    trace_path=Path(trace["path"])
    rows=[]
    cases=root/"independent-rerun"
    cases.mkdir()
    def execute(label,expected,env=None,reason=None):
        report=cases/(label+".json")
        args=[PYTHON,"-B",str(root/"approved-tools/stage_gate.py"),"--stage","6","--attempt","1","--repo",str(source),
              "--trusted-infrastructure-sha",baseline,"--report",str(report),"--infrastructure-fixture"]
        env=dict(os.environ, GASS_STAGE6_BUSINESS_APPROVAL=str(owner)) if env is None else env
        with (cases/(label+".log")).open("wb") as log:
            log.write(("$ "+subprocess.list2cmdline(args)+"\n").encode())
            log.flush()
            proc=subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,env=env)
        verdict=gate.load_json(report)
        assert proc.returncode==verdict["exitCode"] and not verdict["nextStageAllowed"]
        rows.append({"case":label,"expected":expected,"actual":proc.returncode,"reason":verdict.get("reason"),
                     "matches":(proc.returncode==expected and (reason is None or reason in (verdict.get("reason") or "")))})
        print(rows[-1],flush=True)
    with scratch(result_path,{**result,"reviewer":{**result["reviewer"]}}):
        execute("positive-repeat",0)
    env=dict(os.environ)
    env.pop(binding.OWNER_APPROVAL_ENV,None)
    execute("missing-outside-owner",1,env,"independently supplied")
    owned_in_checkout=dict(env,GASS_STAGE6_BUSINESS_APPROVAL=str(area/"candidate.json"))
    execute("self-approval-in-candidate-tree",1,owned_in_checkout,"outside the candidate")
    for name,mutate,reason in (
        ("unapproved-owner",lambda obj:obj.update(approverRole="REVIEWER"),"independent owner approval"),
        ("owner-treated-approval-after-freeze",lambda obj:obj.update(approvedAt="2030-01-01T00:00:00+00:00"),"invalid two-layer freeze chronology"),
        ("different-first-layer-sha",lambda obj:obj.update(contractSha256="0"*64),"does not match independently approved"),
    ):
        record=gate.load_json(owner)
        mutate(record)
        with scratch(owner,record):
            execute(name,1,reason=reason)
    with scratch(area/"candidate.json",{**candidate,"registeredAt":"2026-01-01T00:00:00+00:00"}):
        execute("candidate-registration-before-freeze",1,reason="does not match the frozen manifest")
    for label,change,reason in (
        ("stage6-old-evidence-version",lambda execution:execution.update(evidenceContractVersion=1),"evidence contract version 2"),
        ("missing-first-layer-reference",lambda execution:execution.pop("businessContract"),"businessContract"),
        ("changed-review-digest",lambda execution:execution["businessContract"]["reviews"].update(sha256="0"*64),"review digest differs")
    ):
        changed=copy.deepcopy(manifest)
        change(changed["execution"])
        sample.rewrite_freeze(area,changed,result_path,result,lambda:execute(label,1,reason=reason))

    def check_content(label,modifier,expected=1,reason=None):
        capture_data=gate.load_json(browser_path)
        http=gate.load_json(trace_path)
        fact=modifier(capture_data["runtime"]["cycles"][0]["observed"],http["observations"])
        encoded_http=sample.json_bytes(http)
        trace_digest=hashlib.sha256(encoded_http).hexdigest()
        for entry in capture_data["reports"]:
            if entry["path"]==trace["path"]:
                entry["sha256"]=trace_digest
        encoded_capture=sample.json_bytes(capture_data)
        changed=copy.deepcopy(index)
        for entry in changed["evidence"]:
            if entry["id"]==trace["id"]:
                entry["sha256"]=trace_digest
            if entry["id"]==browser["id"]:
                entry["sha256"]=hashlib.sha256(encoded_capture).hexdigest()
        write(cases/(label+"-delta.json"),fact)
        if label in {"rest-conflicting-version-time","sse-reversed-persisted-order"}:
            saved=cases/(label+"-input")
            saved.mkdir()
            (saved/"capture.json").write_bytes(encoded_capture)
            (saved/"http.json").write_bytes(encoded_http)
            (saved/"evidence-index.json").write_bytes(sample.json_bytes(changed))
        with ExitStack() as contexts:
            for p,doc in ((trace_path,encoded_http),(browser_path,encoded_capture),(directory/"evidence-index.json",changed)):
                contexts.enter_context(scratch(p,doc))
            execute(label,expected,reason=reason)
    def cross_frame(observed,trace):
        row=observed["browserWindows"][0]["network"][0]
        before=row["frame"]
        row["frame"]="unrelated-frame"
        return {"originalFrame":before,"changedFrame":row["frame"]}
    check_content("cross-window-frame",cross_frame,reason="crossed its window")
    def wrong_dom(observed,trace):
        window=observed["browserWindows"][0]
        current=window["dom"]["version"]
        window["dom"]["version"]=str(int(current)+100)
        return {"originalDOMVersion":current,"changedDOMVersion":window["dom"]["version"]}
    check_content("wrong-dom-version",wrong_dom,reason="differs from the actual run")
    def contradictory_rest(observed,report):
        for window in observed["browserWindows"]:
            for row in window["network"]:
                entry=row["value"]
                if entry["kind"]!="HTTP":continue
                baked=entry["body"]["simulationTime"]
                final=window["state"]["body"]["simulationTime"]
                if baked==final and baked==0:continue
                different=baked+1 if baked<final else baked-1
                entry["body"]["simulationTime"]=different
                next(item for item in report if item["id"]==entry["id"])["body"]["simulationTime"]=different
                original=window["restStates"][entry["id"]]["body"]["simulationTime"]
                assert original==baked
                return {"scenario":window["id"],"requestId":entry["id"],"version":entry["body"]["version"],
                        "independentSnapshotSimulationTime":original,"claimedRESTSimulationTime":different,
                        "endSimulationTime":final}
        raise AssertionError("no actual state with a distinct within-range simulated time")
    check_content("rest-conflicting-version-time",contradictory_rest,reason="REST state differs")
    def wrong_cursor(observed,report):
        window=observed["browserWindows"][0]
        row=next(item["value"] for item in window["network"] if item["value"]["kind"]=="SSE")
        last=max(item["value"]["data"]["sequence"] for item in window["network"] if item["value"]["kind"]=="SSE")
        ledger=next(item for item in observed["proxyRoutes"] if item["id"]==row["proxyRef"])
        old=ledger["upstream"]
        prefix,_,_=old.partition("?after=")
        ledger["lastEventId"]=last
        return {"query":old,"lastEventId":last,"firstEventSequence":row["data"]["sequence"]}
    check_content("sse-stale-cursor-with-invalid-delivery",wrong_cursor,reason="cursor or persisted event")
    def reversed_delivery(observed,report):
        window=observed["browserWindows"][0]
        events=sorted((r for r in window["network"] if r["value"]["kind"]=="SSE"),key=lambda r:r["sequence"])
        a,b=next((x,y) for x,y in zip(events,events[1:]) if x["value"]["requestId"]==y["value"]["requestId"]
                 and x["value"]["data"]["sequence"]<y["value"]["data"]["sequence"])
        old=[a["sequence"],b["sequence"]]
        a["sequence"],b["sequence"]=b["sequence"],a["sequence"]
        return {"scenario":window["id"],"requestId":a["value"]["requestId"],"originalDevToolsOrder":old,
                "claimedDevToolsOrder":[a["sequence"],b["sequence"]],
                "persistedSequences":[a["value"]["data"]["sequence"],b["value"]["data"]["sequence"]]}
    check_content("sse-reversed-persisted-order",reversed_delivery,reason="event")
    write(ROOT/"independent-rerun-results.json",rows)

@contextmanager
def scratch(path,value):
    original=path.read_bytes()
    path.write_bytes(sample.json_bytes(value) if isinstance(value,dict) else value)
    try:
        yield
    finally:
        path.write_bytes(original)

if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        raise SystemExit(capture("independent-rerun-results",ROOT,[[PYTHON,"-B","product_controls_repeat.py","run"]]))
