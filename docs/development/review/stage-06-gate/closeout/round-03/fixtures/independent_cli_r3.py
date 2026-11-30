from run_review import ROOT,PYTHON,JAVA,NODE,capture,write
from pathlib import Path
import os,secrets,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as sample
import capture_stage6 as collect
import stage6_gate as gate6

def run():
    root=ROOT/"reviewer-cli-final"
    root.mkdir()
    source,base,pin,fixtures=sample.initialize(root,ROOT/"candidate")
    session="independent-review-03-"+secrets.token_hex(8)
    define=sample.definition_for
    def scope(ident, fixture_hashes, **kwargs):
        definition=define(ident,fixture_hashes,**kwargs)
        if ident=="STAGE6-BROWSER":
            for scene,value in zip(definition["proof"]["browser"]["scenarios"][:2], ("review-first","review-second")):
                scene["navigationPath"]=scene["navigationPath"].replace("scene=1","scene="+value).replace("scene=2","scene="+value)
        return definition
    sample.definition_for=define
    area,manifest,checksum,candidate,checks=sample.freeze_sample(source,base,pin,fixtures)
    sample.definition_for=define
    runner=root/"runner"
    sample.clone(source,runner)
    tools_root=root/"approved-tools"
    tools_root.mkdir()
    for name in gate6.PROTECTED_FILES:
        (tools_root/name).write_bytes((ROOT/"trusted-tools"/name).read_bytes())
    os.environ["SAMPLE_SQLITE_JAR"]=os.environ["GASS_REVIEW_SQLITE_JAR"]
    commands=[]
    indexes=[]
    decisions=[]
    started=collect.now()
    identity={"mode":"infrastructure","attempt":1,"runId":secrets.token_hex(16),"sessionId":session,
              "candidateCommit":candidate,"sourceCommit":candidate}
    tools={"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe")),"node":NODE,
           "chrome":os.environ["GASS_REVIEW_CHROME"]}
    for check,ident,target,cases,definition in checks:
        items,cmd=sample.collect(runner,root,{**identity,"verificationId":ident,"definition":definition,"target":target},tools,check)
        shared={"S6-04":"S6-05","G-01":"G-13"}.get(check)
        for item in items:
            if shared:
                item["checkIds"].append(shared)
        ref=[item["id"] for item in items]
        decisions.append({"id":check,"required":True,"status":"PASSED","evidenceRefs":ref})
        if shared:
            decisions.append({"id":shared,"required":True,"status":"PASSED","evidenceRefs":ref})
        indexes.extend(items)
        commands.append(cmd)
    directory=area/"attempt-01"
    directory.mkdir()
    idx=directory/"evidence-index.json"
    result_path=directory/"result.json"
    index={"schemaVersion":1,"baselineCommit":base,"candidateCommit":candidate,"evidenceRoots":[str(root)],"evidence":indexes}
    result={"schemaVersion":1,"stage":6,"attempt":1,"baselineCommit":base,"candidateCommit":candidate,"status":"PASSED",
            "checkManifestSha256":checksum,"planSha256":manifest["plans"]["development"]["sha256"],
            "acceptanceSha256":manifest["plans"]["acceptance"]["sha256"],"checks":decisions,"conditions":[
            {"id":item["id"],"status":"EVALUATED_BY_GATE" if item["enabled"] else "NOT_APPLICABLE"} for item in manifest["conditions"]],
            "issues":[],"commands":commands,"execution":{"runId":identity["runId"],"startedAt":started},
            "reviewer":{"role":"REVIEWER","sessionId":session,"attestedAt":collect.now()}}
    collect.write_json(idx,index)
    collect.write_json(result_path,result)
    (directory/"review.md").write_text("## Overall decision\n\nPASSED\n\n"+"\n".join("| "+row["id"]+" | PASSED |" for row in decisions)+"\n",encoding="utf-8")
    print("CLI: ",[PYTHON,"-B",str(tools_root/"stage_gate.py"),"--stage","6","--attempt","1","--repo",str(source),"--trusted-infrastructure-sha",base,"--report",str(root/"cli-independent-positive.json"),"--infrastructure-fixture"],flush=True)
    positive=sample.execute_cli(root,source,base,"cli-independent-positive")
    assert positive["reviewerSessionId"]==session and positive["requiredChecks"]==7 and positive["requiredCommandRuns"]==5
    for kind,note,reason in (
        ("HTTP_SSE_TRACE","fixture contains no HTTP requests or SSE events","independent DevTools observation"),
        ("STATE_TRACE","no fault or application state observed","does not reconcile")):
        asset=next(item for item in indexes if item["kind"]==kind)
        sample.rewrite_indexed_output(idx,index,asset,lambda p:p.update(observations=[{"note":note}]),
            lambda:sample.execute_cli(root,source,base,"cli-original-"+kind.lower(),reason))
    sample.replace_control(result_path,{**result,"status":"FAILED"},
                           lambda:sample.execute_cli(root,source,base,"cli-original-overall","overall decisions differ"))
    from stage_gate import load_json
    browser=load_json(root/"stage6-browser/cycle-1/browser.json")["observations"]
    assert len(browser)==3
    refs=lambda observation: (observation["httpRef"],observation["sseRef"])
    assert refs(browser[0]) != refs(browser[1]) and refs(browser[0]) == refs(browser[2])
    runtime=load_json(root/"stage6-browser/capture.json")["runtime"]
    windows=runtime["cycles"][0]["observed"]["browserWindows"]
    write(ROOT/"independent-cli-summary.json",{"testedCommitFromGit":(sample.gate.git(source,"rev-parse","HEAD~2").stdout.strip()),
        "captureSession":session,"sampleVerdict":positive,"browsingObservationRefs":browser,"actualCDPWindows":windows})
    print("Real CLI, two distinct HTTP/SSE pairs, and allowed shared pair",flush=True)
if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        raise SystemExit(capture("independent-cli",ROOT,[[PYTHON,"-B","independent_cli_r3.py","run"]]))
