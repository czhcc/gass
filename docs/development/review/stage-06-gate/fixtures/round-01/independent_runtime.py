from run_review import ROOT,PYTHON,JAVA,NODE,capture as record
from pathlib import Path
import copy,json,os,secrets,sys
sys.path.insert(0,str(ROOT/"candidate/scripts/acceptance"))
import stage_gate as gate
import capture_stage6 as cap
import stage6_gate as s
import stage6_infra_smoke as demo

def adjust_sample():
    demo.JAVA=demo.JAVA.replace('        server.start();',r'''
        server.createContext("/events", exchange -> {
            byte[] body = ("id: 1\nevent: proof\ndata: {\"rows\":" + persisted + ",\"pid\":" +
                           ProcessHandle.current().pid() + "}\n\n").getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "text/event-stream");
            exchange.getResponseHeaders().add("Access-Control-Allow-Origin", "*");
            exchange.sendResponseHeaders(200, body.length);
            try (var stream = exchange.getResponseBody()) { stream.write(body); }
        });
        server.createContext("/fault", exchange -> {
            try (var db = driver.connect("jdbc:sqlite:" + args[1], new Properties());
                 var sql = db.createStatement()) {
                db.setAutoCommit(false);
                sql.execute("INSERT INTO proof DEFAULT VALUES");
                db.rollback();
                byte[] body = "{\"faultPoint\":\"after-insert-before-commit\",\"rolledBack\":true}".getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.sendResponseHeaders(503, body.length);
                try (var stream = exchange.getResponseBody()) { stream.write(body); }
            } catch (SQLException error) { throw new java.io.IOException(error); }
        });
        server.start();
''')
    demo.HTML=demo.HTML.replace('fetch(endpoint', '''const events = new EventSource(endpoint + "/events")
events.addEventListener("proof", event => {
  const message = JSON.parse(event.data)
  document.querySelector("#proof").dataset.stream = event.lastEventId + ":" + message.rows + ":" + message.pid
  events.close()
})
fetch(endpoint''')
    demo.BROWSER=demo.BROWSER.replace('  if (pending.has(event.id)) {','''  if (event.method === "Network.eventSourceMessageReceived") {
    const {eventName,eventId,data} = event.params
    responses.push({eventName,eventId,data})
  }
  if (pending.has(event.id)) {''').replace("document.querySelector('#proof')?.dataset.backend])", "document.querySelector('#proof')?.dataset.backend, document.querySelector('#proof')?.dataset.stream])")
    demo.BROWSER=demo.BROWSER.replace('outcome[1] === env.STAGE6_BACKEND_PID) break','outcome[1] === env.STAGE6_BACKEND_PID && outcome[2]) break').replace('!responses.some(row => row.status === 200 && row.url === env.STAGE6_BACKEND_URL + "/state"))','''outcome[2] !== "1:1:" + env.STAGE6_BACKEND_PID ||
      !responses.some(row => row.status === 200 && row.url === env.STAGE6_BACKEND_URL + "/state") ||
      !responses.some(row => row.status === 200 && row.url === env.STAGE6_BACKEND_URL + "/events") ||
      !responses.some(row => row.eventName === "proof" && row.eventId === "1" && 
          JSON.parse(row.data).pid === Number(env.STAGE6_BACKEND_PID)))''')
    demo.RESTART=demo.RESTART.replace('from urllib.request import urlopen','from urllib.request import urlopen\nfrom urllib.error import HTTPError\nimport sqlite3')
    demo.RESTART=demo.RESTART.replace('path = Path', '''fault = None
if cycle == 1:
    try:
        urlopen(address + "/fault")
        raise AssertionError("must return injected failure")
    except HTTPError as error:
        assert error.code == 503
        fault = json.load(error)
        assert fault == {"faultPoint": "after-insert-before-commit", "rolledBack": True}
path = Path''').replace('stat = path.stat()','''with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
    persisted = db.execute("select count(*) from proof").fetchone()[0]
assert persisted == cycle
stat = path.stat()
observed.update({"sqliteRows": persisted, "fault": fault})''')
    original=demo.definition_for
    def config(ident,fixtures):
        spec=original(ident,fixtures)
        if ident=="STAGE6-BROWSER":
            args=spec["runtime"]["services"]["browser"]["argv"]
            args[1:1]=["--no-sandbox","--disable-extensions"]
        return spec
    demo.definition_for=config

def verify():
    adjust_sample()
    folder=ROOT/"independent-runtime"
    os.environ["SAMPLE_SQLITE_JAR"]=os.environ["GASS_REVIEW_SQLITE_JAR"]
    chrome=os.environ["GASS_REVIEW_CHROME"]
    tools={"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe")),"chrome":chrome,"node":NODE}
    folder.mkdir()
    source,base,candidate,fixtures=demo.initialize(folder)
    identity={"mode":"infrastructure","attempt":1,"runId":secrets.token_hex(16),"sessionId":"reviewer-stage6-c4e1",
              "candidateCommit":candidate,"sourceCommit":candidate,"target":"candidate"}
    manifest={"stage":6,"baselineCommit":base,"candidateCommit":candidate,"frozenAt":cap.now(),
              "plans":{"development":{"sha256":fixtures["Sample.java"]},"acceptance":{"sha256":fixtures["restart.py"]}},
              "checks":[],"verification":[],"conditions":[]}
    start=cap.now()
    all_evidence=[]
    commands=[]
    checked=[]
    for ident,cid,cases in [("STAGE6-JVM-RECOVERY","S6-18",["persisted-rows-1","persisted-rows-2"]),
                            ("STAGE6-BROWSER","S6-04",["browser-reads-managed-backend"])]:
        definition=demo.definition_for(ident,fixtures)
        manifest["verification"].append({"id":ident,"target":"candidate","required":True,"capture":definition})
        manifest["checks"].append({"id":cid,"required":True,"applicability":"ALWAYS",
                                  "verificationIds":[ident],"assertions":{ident:cases}})
        e,cmd=demo.collect(source,folder,{**identity,"verificationId":ident,"definition":definition},tools,cid)
        all_evidence.extend(e)
        commands.append(cmd)
        checked.append({"id":cid,"required":True,"status":"PASSED","evidenceRefs":cmd["evidenceRefs"]})
    index={"schemaVersion":1,"baselineCommit":base,"candidateCommit":candidate,
           "evidenceRoots":[str(folder)],"evidence":all_evidence}
    mpath=folder/"sample-configuration.json"
    cap.write_json(mpath,manifest)
    result={"schemaVersion":1,"stage":6,"attempt":1,"baselineCommit":base,"candidateCommit":candidate,
            "checkManifestSha256":cap.file_digest(mpath),"planSha256":fixtures["Sample.java"],
            "acceptanceSha256":fixtures["restart.py"],"checks":checked,"issues":[],"conditions":[],"commands":commands,
            "reviewer":{"role":"REVIEWER","sessionId":identity["sessionId"],"attestedAt":cap.now()},
            "execution":{"runId":identity["runId"],"startedAt":start}}
    text="\n".join(f"| {row['id']} | PASSED |" for row in checked)
    cap.write_json(folder/"sample-evidence-index.json",index)
    cap.write_json(folder/"sample-result.json",result)
    assets=gate.verify_index(index,base,candidate)
    cases=gate.verify_review(manifest,result,text,assets,cap.file_digest(mpath),1)
    verified,_=s.verify_commands(manifest,result,assets,mode="infrastructure")
    cap.write_json(folder/"infrastructure-sample-report.json", {"mode":"infrastructure","sampleValidation":"PASSED",
                   "nextStageAllowed":False,"candidate":candidate,"reviewer":identity["sessionId"],
                   "checkedCases":cases,"checkedCommandRuns":verified})
    print("Matched browser renderer, actual HTTP and SSE event, backend PID; tested rolled-back insert and SQLite rows across JVMs.")
if __name__=="__main__":
    if sys.argv[-1]=="run":verify()
    else:raise SystemExit(record("independent-runtime",ROOT,[[PYTHON,"-B","independent_runtime.py","run"]]))
