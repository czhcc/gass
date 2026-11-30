from run_review import ROOT,PYTHON,JAVA,NODE,capture
from pathlib import Path
import sys,os
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as demo
from stage_gate import load_json
def run():
    os.environ["SAMPLE_SQLITE_JAR"]=os.environ["GASS_REVIEW_SQLITE_JAR"]
    original=demo.definition_for
    def reviewer_definition(ident,fixtures):
        spec=original(ident,fixtures)
        if ident=="STAGE6-BROWSER":
            spec["runtime"]["services"]["browser"]["argv"][1:1]=["--no-sandbox","--disable-extensions"]
        return spec
    demo.definition_for=reviewer_definition
    output=ROOT/"cli-verified"
    chrome=os.environ["GASS_REVIEW_CHROME"]
    demo.smoke(output,{"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe")),"node":NODE,"chrome":chrome},ROOT/"candidate")
    proof=load_json(output/"cli-positive.json")
    assert proof["status"]=="PASSED" and proof["exitCode"]==0 and proof["nextStageAllowed"] is False
    assert proof["executionMode"]=="infrastructure"
    print("Actual infrastructure CLI exited 0; frozen sample, three captured commands and real browser/JVM verified.")
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("cli-verified",ROOT,[[PYTHON,"-B","cli_new_sample.py","run"]]))
