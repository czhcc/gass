from run_review import ROOT,PYTHON,capture,write
import copy,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as sample
from stage_gate import load_json

def run():
    root=ROOT/"reviewer-cli-final"
    source=root/"sample-source"
    area=source/"docs/development/acceptance/stage-06"
    base=load_json(area/"candidate.json")["baselineCommit"]
    directory=area/"attempt-01"
    idx=directory/"evidence-index.json"
    result_path=directory/"result.json"
    index=load_json(idx)
    result=load_json(result_path)
    asset=next(row for row in index["evidence"] if row["kind"]=="TEST_REPORT")
    rows=[]
    def verify(label,reason):
        row=sample.execute_cli(root,source,base,"cli-command-"+label,reason)
        rows.append({k:row[k] for k in ("exitCode","status","reason","nextStageAllowed")}|{"case":label})
        print(rows[-1],flush=True)
    for label,xml,message in (
        ("junit-missing-suite",'<testsuite name="Unrelated" tests="1"><testcase name="test_reads_actual_receipt"/></testsuite>',"required JUnit suite never ran"),
        ("junit-missing-case",'<testsuite name="InfrastructureReceiptTest" tests="1"><testcase name="different"/></testsuite>',"required JUnit case missing"),
        ("junit-failed",'<testsuite name="InfrastructureReceiptTest" tests="1" failures="1"><testcase name="test_reads_actual_receipt"><failure/></testcase></testsuite>',"JUnit reports failed, errored, or skipped tests"),
        ("junit-skipped",'<testsuite name="InfrastructureReceiptTest" tests="1" skipped="1"><testcase name="test_reads_actual_receipt"><skipped/></testcase></testsuite>',"JUnit reports failed, errored, or skipped tests"),
        ("junit-retried",'<testsuite name="InfrastructureReceiptTest" tests="1"><testcase name="test_reads_actual_receipt"><flakyFailure/></testcase></testsuite>',"retried JUnit case"),
    ):
        sample.rewrite_indexed_output(idx,index,asset,xml.encode(),lambda:verify(label,message))
    cmd=next(row for row in result["commands"] if row["verificationId"]=="STAGE6-REGRESSION-PROOF")
    log=next(row for row in index["evidence"] if row["id"] in cmd["evidenceRefs"] and row["kind"]=="COMMAND_LOG")
    from pathlib import Path
    sample.replace_control(Path(log["path"]),b"PASS\n",lambda:verify("forged-log","evidence hash mismatch"))
    changed=copy.deepcopy(index)
    outside=ROOT/"independent-cli.log"
    target=next(row for row in changed["evidence"] if row["id"]==log["id"])
    target["path"]=str(outside)
    target["sha256"]=sample.capture.file_digest(outside)
    sample.replace_control(idx,changed,lambda:verify("outside-root","invalid or duplicate evidence path"))
    write(ROOT/"reviewer-current-command-controls.json",rows)

if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        raise SystemExit(capture("reviewer-current-command-controls",ROOT,[[PYTHON,"-B","current_command_controls.py","run"]]))
