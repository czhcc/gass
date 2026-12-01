from run_review import ROOT,PYTHON,capture,write
from pathlib import Path
from contextlib import contextmanager
import copy,hashlib,json,os,subprocess,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as sample
import stage_gate as gate

@contextmanager
def replace(path,body):
    saved=path.read_bytes()
    path.write_bytes(body)
    try:
        yield
    finally:
        path.write_bytes(saved)

def run():
    root=ROOT/"product-live"
    source=root/"sample-source"
    stage=source/"docs/development/acceptance/stage-06"
    attempt=stage/"attempt-01"
    index_path=attempt/"evidence-index.json"
    index=gate.load_json(index_path)
    candidate=gate.load_json(stage/"candidate.json")
    base=candidate["baselineCommit"]
    meta=next(e for e in index["evidence"] if e["kind"]=="COMMAND_METADATA" and Path(e["path"]).parent.name=="stage6-browser")
    meta_path=Path(meta["path"])
    baseline=gate.load_json(meta_path)
    env=dict(os.environ,GASS_STAGE6_BUSINESS_APPROVAL=str(root/"synthetic-owner-approval.json"))
    out=ROOT/"supplemented-cli"
    out.mkdir()
    entries=[]
    def control(name,change,cause,status=1):
        evidence=copy.deepcopy(baseline)
        observed=evidence["runtime"]["cycles"][0]["observed"]
        win=next(w for w in observed["browserWindows"] if w["id"]=="workbench-delivery")
        modified=change(win,observed)
        capture_bytes=sample.json_bytes(evidence)
        new_index=copy.deepcopy(index)
        sha=hashlib.sha256(capture_bytes).hexdigest()
        next(x for x in new_index["evidence"] if x["id"]==meta["id"])["sha256"]=sha
        index_bytes=sample.json_bytes(new_index)
        control_dir=out/(name+"-input")
        control_dir.mkdir()
        (control_dir/"capture.json").write_bytes(capture_bytes)
        (control_dir/"evidence-index.json").write_bytes(index_bytes)
        write(control_dir/"change.json",modified)
        report=out/(name+".json")
        cmd=[PYTHON,"-B",str(root/"approved-tools/stage_gate.py"),"--stage","6","--attempt","1","--repo",str(source),
             "--trusted-infrastructure-sha",base,"--report",str(report),"--infrastructure-fixture"]
        with replace(meta_path,capture_bytes),replace(index_path,index_bytes),(out/(name+".log")).open("wb") as log:
            log.write(("$ "+subprocess.list2cmdline(cmd)+"\n").encode());log.flush()
            proc=subprocess.run(cmd,stderr=subprocess.STDOUT,stdout=log,env=env)
        verdict=gate.load_json(report)
        assert verdict["exitCode"]==proc.returncode and verdict["nextStageAllowed"] is False
        result={"case":name,"expectedCode":status,"actualCode":proc.returncode,"reason":verdict["reason"],
                "matches":proc.returncode==status and cause in (verdict["reason"] or ""),"changedCaptureSha256":sha}
        entries.append(result)
        print(result,flush=True)
    def missing_client(w,o):
        mark=next(i for i in w["sseClient"] if i["kind"]=="error")
        w["sseClient"].remove(mark)
        return {"removed":mark}
    def wrong_window(w,o):
        connection=w["sseConnections"][0]
        mark=connection["end"]
        former=mark["sequence"]
        mark["sequence"]=w["start"]
        return {"originalEnd":former,"boundary":w["start"]}
    def wrong_run(w,o):
        mark=next(i for i in w["sseClient"] if i["kind"]=="error")
        original=mark["address"]
        from urllib.parse import urlsplit
        authority=urlsplit(original).netloc
        mark["address"]="http://"+authority+"/api/runs/11111111-1111-4111-8111-111111111111/stream?after=0"
        return {"originalSignalAddress":original,"wrongAddress":mark["address"]}
    def wrong_client(w,o):
        mark=next(i for i in w["sseClient"] if i["kind"]=="error")
        original=mark["client"]
        mark["client"]+=1
        return {"originalEventSource":original,"wrongEventSource":mark["client"]}
    def wrong_frame(w,o):
        mark=next(i for i in w["sseClient"] if i["kind"]=="error")
        original=mark["frame"]
        mark["frame"]="not-the-managed-frame"
        return {"observedFrame":original,"differentFrame":mark["frame"]}
    def missing_before_dom(w,o):
        resumed=w["sseConnections"][1]
        i=next(n for n,row in enumerate(w["network"]) if row["value"].get("proxyRef")==resumed["proxyRef"])
        dropped=w["network"].pop(i)["value"]["data"]["sequence"]
        assert dropped in w["dom"]["timeline"]
        assert any(ev["sequence"]==dropped for ev in w["events"]["body"])
        return {"droppedEvent":dropped,"inDom":True,"persisted":True}
    def wrong_terminal(w,o):
        first,second=w["sseConnections"]
        terminal=first["end"]
        record=terminal.copy()
        terminal.update(requestId=second["requestId"],proxyRef=second["proxyRef"])
        return {"originalTerminal":record,"borrowedIdentifiers":terminal}
    cases=[
        ("client-signal-omitted",missing_client,"required SSE disconnect is missing"),
        ("terminal-outside-window",wrong_window,"required SSE disconnect is missing"),
        ("client-disconnect-from-other-run",wrong_run,"required SSE disconnect is missing"),
        ("client-disconnect-from-other-instance",wrong_client,"required SSE disconnect is missing"),
        ("client-signal-from-other-frame",wrong_frame,"client lifecycle crossed its execution window"),
        ("connection-terminal-borrowed",wrong_terminal,"belongs to a different connection"),
        ("missing-delivery-present-in-dom-and-db",missing_before_dom,"reconnect is missing persisted events"),
    ]
    for name,edit,reason in cases:
        control(name,edit,reason)
    write(ROOT/"supplemented-cli-results.json",entries)
    if not all(row["matches"] for row in entries):
        raise SystemExit(1)

if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        raise SystemExit(capture("supplemented-cli",ROOT,[[PYTHON,"-B","supplemented_cli.py","run"]]))
