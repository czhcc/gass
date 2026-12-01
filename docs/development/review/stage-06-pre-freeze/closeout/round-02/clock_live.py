from run_review import ROOT,JAVA,PYTHON,capture,write
from pathlib import Path
import copy,hashlib,os,secrets,socket,subprocess,sys,time
import urllib.error,urllib.request
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_product as product
from stage_gate import GateError

def run():
    output=ROOT/"clock-live"
    output.mkdir()
    artifact=ROOT/"candidate/backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar"
    assert artifact.is_file(),artifact
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        port=listener.getsockname()[1]
    origin=f"http://127.0.0.1:{port}"
    db=output/"isolated.sqlite"
    password=secrets.token_urlsafe(24)
    env=dict(os.environ,STUDIO_ADMIN_USERNAME="admin",STUDIO_ADMIN_PASSWORD=password,
             STUDIO_MODEL_KEY_FILE=str(output/"local-key"))
    args=[JAVA,"-jar",str(artifact),"--server.address=127.0.0.1",f"--server.port={port}",
          f"--spring.datasource.url=jdbc:sqlite:{db.as_posix()}"]
    with (output/"backend.log").open("wb") as log:
        proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,cwd=output,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(200):
                if proc.poll() is not None:
                    raise RuntimeError("isolated JVM stopped early")
                try:
                    urllib.request.urlopen(origin+"/api/auth/me",timeout=0.4).close()
                except urllib.error.HTTPError as error:
                    assert error.code==401
                    break
                except (OSError,urllib.error.URLError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("isolated JVM did not start")
            client,_,auth=product.login(origin,password)
            def post(path,body,headers=None,expected=200):
                observed=product.exchange(client,origin,path,body=body,headers=headers)
                if observed["status"]!=expected:
                    raise AssertionError((path,observed))
                return observed["body"]
            model=post("/api/models/mock",{})
            world=post("/api/examples/information-leak",{})
            scenario=post("/api/scenarios",{"name":"Independent clock without write permission","worldId":world["id"],
                "agents":[{"id":"reader","name":"Reader","goal":"Read relations without changing the world","modelId":model["id"],
                           "allowedActions":["ANALYZE_RELATIONS"],"visibleEntityIds":["document_f"],"maxDecisions":3}],
                "maxSteps":10,"maxEvents":300,"scheduling":{"contractVersion":1,"mode":"EVENT_DRIVEN","timeUnit":"TICK","maxWorkPerTime":20}})
            ident=post("/api/scenarios/"+scenario["id"]+"/runs",{})["id"]
            route="/api/runs/"+ident
            for idx,value in enumerate((4,11,18)):
                post(route+"/inject",{"eventType":"USER_NOTE","targetId":"document_f","simulationTime":value,
                          "parameters":{"message":"Independent clock"}},{"Idempotency-Key":f"independent-inject-{idx}"},204)
            independent_before=product.store_point(db,ident)
            rest=product.checked(client,origin,route+"/state")
            independent_after=product.store_point(db,ident)
            for idx in range(2):
                post(route+"/step",{},{"Idempotency-Key":f"independent-step-{idx}"})
            end=product.store_point(db,ident)
            persisted=product.checked(client,origin,route+"/events")
            assert rest["simulationTime"]==0 and end["state"]["simulationTime"]==11
            assert rest["version"]==end["state"]["version"] and rest["entities"]==end["state"]["entities"] and rest["relations"]==end["state"]["relations"]
            def verify(body,before,after,final,history):
                product.verify_rest_point(body,before,after,final,history)
            verify(rest,independent_before,independent_after,end,persisted)
            cases=[]
            def reject(name,body,before,after,final,history):
                try:
                    verify(body,before,after,final,history)
                except GateError as e:
                    cases.append({"case":name,"code":e.exit_code,"reason":str(e)})
                else:
                    raise AssertionError(name)
            reject("different-time-at-same-point",{**rest,"simulationTime":4},independent_before,independent_after,end,persisted)
            reject("unstable-read-bracket",rest,independent_before,{**independent_after,"sequence":independent_after["sequence"]+1},end,persisted)
            reject("drop-actual-progress-event",rest,independent_before,independent_after,end,
                   [ev for ev in persisted if ev["sequence"]!=independent_before["sequence"]+1])
            reject("unrelated-run-branch",rest,independent_before,independent_after,{**end,"parentRunId":"different"},persisted)
            write(output/"clock-proof.json",{"argv":args,"pid":proc.pid,"artifactSha256":hashlib.sha256(artifact.read_bytes()).hexdigest(),
                    "auth":auth,"rest":rest,"independentBefore":independent_before,"independentAfter":independent_after,
                    "windowEnd":end,"actualEvents":persisted,"caseResults":cases})
            print("GASS clock advanced 0 to 11 with unchanged graph version",rest["version"],flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)
if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        raise SystemExit(capture("clock-live",ROOT,[[PYTHON,"-B","clock_live.py","run"]]))
