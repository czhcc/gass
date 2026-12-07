"""Start an isolated Stage 6.1C preview and drive the real AgentScope HTTP protocol."""
from collections import Counter
import hashlib
import http.cookiejar
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
import urllib.request

root = Path.cwd()
out = root / "backend/target/stage61-6c"
review = out / os.environ.get("GASS_61C_PREVIEW_RUN", "preview")
review.mkdir(parents=True, exist_ok=False)
frontend = "http://127.0.0.1:5180"
service = "http://127.0.0.1:18463"
password = secrets.token_urlsafe(18)
(review / "access.local.txt").write_text(f"URL {frontend}\nUsername admin\nPassword {password}\n", encoding="utf-8")
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
jar = review / "gass-review.jar"
shutil.copyfile(root / "backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar", jar)

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

device = load("device", root / "review-fixtures/stage-06/device-closed-loop.py")

class EvidenceProtocol(device.Protocol):
    def __init__(self):
        super().__init__()
        self.completed = []

    def model_reply(self, query):
        if self.mode not in ("paths", "nodes", "subgraph"):
            return super().model_reply(query)
        if "Write a concise final Chinese answer" in json.dumps(query["messages"]):
            journal = self.product.call("GET", f"/runs/{self.run}/events")
            citations = [row["sequence"] for row in journal if row["eventType"] == "GRAPH_QUERY_RESULT"]
            assert citations, journal
            result = {"conclusion":"The persisted, authorized graph query supports this analysis.",
                      "history":"Read the persisted graph query.", "finalState":"No simulated state was changed.",
                      "evidenceSequences":citations, "limitations":"Only the current authorized simulation graph."}
            self.completed.append({"run":self.run, "citations":citations})
            tools = {tool["function"]["name"] for tool in query.get("tools", [])}
            return self.reply("generate_response", {"response":result}) if "generate_response" in tools \
                else self.reply(None, None, json.dumps(result))
        if not self.commands:
            configured = {tool["function"]["name"] for tool in query.get("tools", [])}
            if "generate_response" in configured:
                return self.reply("generate_response", {"response":{"summary":"Recorded results.", "findings":[], "nextTasks":[]}})
            return self.reply(None, None, "Recorded results.")
        return super().model_reply(query)

def spawn(args, logfile, cwd=root, env=None):
    with (review/logfile).open("wb") as log:
        return subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)

product = device.JVM.Product.__new__(device.JVM.Product)
product.database = review / "review.db"
product.work = review
product.address = service
product.client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
protocol=EvidenceProtocol()
provider = review / "provider.json"
provider.write_text(json.dumps(protocol.config()), encoding="utf-8")

def write_json(name, value):
    path = review / name
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    temp.replace(path)

product.process = spawn([str(Path(os.environ["JAVA_HOME"]) / "bin" / "java.exe"), "-jar", str(jar), "--server.address=127.0.0.1",
                         "--server.port=18463", "--spring.datasource.url=jdbc:sqlite:"+product.database.as_posix()],
                         "backend.log", review, {**os.environ, "STUDIO_ADMIN_PASSWORD":password, "STUDIO_KNOWLEDGE_PROVIDER_CONFIG": str(provider)})
preview=None
try:
    for _ in range(100):
        try:
            product.call("POST","/auth/login",{"username":"admin","password":password})
            break
        except (OSError,AssertionError):
            if product.process.poll() is not None: raise
            time.sleep(.25)
    else: raise RuntimeError("Backend did not accept login")
    example=product.call("POST","/examples/information-leak",{})
    edges=example["relations"]
    original=next(edge for edge in edges if edge["sourceId"]=="document_f" and edge["targetId"]=="person_a")
    world=product.call("POST","/worlds",{
        **{k:v for k,v in example.items() if k not in ("id","relations")},
        "name":"Authorized graph evidence fixture",
        "relations":[*edges,{**original,"id":"parallel_file_access"}]})
    model=product.call("POST","/models",{"name":"6.1B deterministic local model","baseUrl":protocol.origin+"/v1",
        "modelName":"local","temperature":0,"maxTokens":4096,"timeoutSeconds":10,"concurrency":1})["id"]
    roles={"goal":"Read the authorized graph","modelId":model,"allowedActions":[],
           "visibleEntityIds":[row["id"] for row in world["entities"]],"maxDecisions":6}
    scenarios=[
        ("paths","Rank paths from document_f by count of PERSON within the current authorized run graph.",
         "graph_path",{"from":"document_f","rankByType":"PERSON","maxDepth":6,"limit":10},"PATH_RANKING"),
        ("nodes","Analyze key nodes in the current authorized run graph.",
         "graph_metrics",{},"NODE_RANKING"),
        ("subgraph","Analyze the two-hop relationships of document_f in the current authorized run graph.",
         "graph_subgraph",{"entityId":"document_f","depth":2,"limit":3},"SUBGRAPH"),
    ]
    actual={}
    for key, aim, tool, arguments, kind in scenarios:
        scene=product.call("POST","/scenarios",{
            "name":"6.1B "+key, "objective":aim, "worldId":world["id"], "maxSteps":1, "maxEvents":100,
            "agents":[{**roles,"id":"master","name":"Master","runtime":{
                "role":"MASTER","toolName":"coordinate","description":"Coordinate work","tools":["reader"]}},
                {**roles,"id":"reader","name":"Graph reader","runtime":{
                "role":"QUERY","toolName":"reader","description":"Read the graph","tools":[tool]}}],
            "team":{"rootAgentId":"master","maxDelegationsPerRound":4,"maxActionsPerRound":2,
                    "inputActions":{},"conditions":[],"mockRules":[]}})
        run=product.call("POST",f"/scenarios/{scene['id']}/runs",{})["id"]
        requests=[("reader",{"goal":aim}),("graph_query",{"tool":tool,"arguments":arguments})]
        if key=="paths":
            requests.append(("graph_query",{"tool":"graph_path","arguments":{"from":"document_f","to":"person_c"}}))
        requests.extend([(None,None),("generate_response",{"response":{"summary":"Recorded the authorized query.","findings":[],"nextTasks":[]}})])
        protocol.script(product,run,key,requests)
        product.step(run,"stage61b-"+key)
        events=product.call("GET",f"/runs/{run}/events")
        query=next(e for e in events if e["eventType"]=="GRAPH_QUERY_RESULT")
        final=next(e for e in events if e["eventType"]=="OBJECTIVE_REVIEWED")
        assert final["payload"]["status"]=="AVAILABLE", final
        result=product.call("GET",f"/runs/{run}/graph-evidence?sequence={query['sequence']}")
        assert result["type"]==kind and result["eventSequence"]==query["sequence"],result
        assert query["sequence"] in final["payload"]["review"]["evidenceSequences"], (key,final)
        actual[key]={"run":run,"sequence":query["sequence"],"query":query,"finalReview":final,"view":result}
        if key=="paths":
            other = [e for e in events if e["eventType"]=="GRAPH_QUERY_RESULT"][1]
            shortest=product.call("GET",f"/runs/{run}/graph-evidence?sequence={other['sequence']}")
            assert shortest["type"]=="PATH",shortest
            actual[key]["shortest"]=shortest
    assert actual["paths"]["view"]["result"]["pathRanking"]["maxCount"] == 2
    assert actual["paths"]["view"]["result"]["pathRanking"]["tieCount"] == 2
    assert "AMBIGUOUS_RELATION" in actual["paths"]["view"]["limits"]
    assert "RESULT_TRUNCATED" in actual["subgraph"]["view"]["limits"]
    for key,result in actual.items():
        before=product.call("GET",f"/runs/{result['run']}/events")
        foreign=next(v for v in actual.values() if v["run"]!=result["run"])["run"]
        product.call("GET",f"/runs/{result['run']}/graph-evidence?origin={foreign}&sequence={result['sequence']}",status=404)
        product.call("GET",f"/runs/{result['run']}/graph-evidence?version=21&sequence={result['sequence']}",status=404)
        assert before==product.call("GET",f"/runs/{result['run']}/events")
    options={"configFile":False,"build":{"outDir":str(root/"frontend/dist")},
             "preview":{"host":"127.0.0.1","port":5180,"strictPort":True,"proxy":{"/api":service}}}
    preview=spawn(["node","--input-type=module","-e","import {preview} from 'vite'; await preview("+json.dumps(options)+");"],
                  "frontend.log",root/"frontend")
    record={"frontend":frontend,"cases":actual,"mockCalls":protocol.operations,"finalResponseCitations":protocol.completed,
            "statusControls":{"foreignRun":404,"mismatchedVersion":404},"database":product.database.name,
            "backendJarSha256":hashlib.sha256(jar.read_bytes()).hexdigest()}
    with device.sqlite3.connect(product.database) as db:
        db.execute("INSERT OR IGNORE INTO user_account(username,password_hash) SELECT ?,password_hash FROM user_account WHERE username='admin'",
                   (device.AUTHORITY["operator"],))
    product.call("POST", "/auth/login", {"username": device.AUTHORITY["operator"], "password": password})
    (review / "access.local.txt").write_text(f"URL {frontend}\nUsername {device.AUTHORITY['operator']}\nPassword {password}\n", encoding="utf-8")
    scenes = device.seed(product, protocol)
    pure = device.start(product, scenes["pure"])
    calls_before = (len(protocol.operations), len(protocol.mcp))
    device.settling(product, pure, "61c-pure", lambda: product.call("GET", f"/runs/{pure}")["status"] == "COMPLETED")
    assert calls_before == (len(protocol.operations), len(protocol.mcp))
    pure_result = device.checkpoint(product, pure, "pure-eca")
    parent = device.start(product, scenes["active"])
    waiting, candidate = device.wait_for_approval(product, parent, protocol)
    comparison_pre_import = device.fork(product, parent, waiting["events"][-1]["sequence"], "Pre-import basis")
    approval_queue = product.call("GET", f"/runs/{parent}/scheduling")["work"]
    candidate_preview = product.call("GET", f"/runs/{parent}/knowledge/candidates/{candidate}/preview")
    record["device"] = {"parent": parent, "candidate": candidate, "pure": pure, "objectD": device.D,
                        "preImport": comparison_pre_import, "operator": device.AUTHORITY["operator"], "actor": device.ACTOR,
                        "pendingCoordinate": waiting["events"][-1]["sequence"]}
    write_json("runs.json", record)
    browser_result = {}
    while preview.poll() is None and product.process.poll() is None:
        try:
            imported = product.call("GET", f"/runs/{parent}/state")["version"] >= 3
            if imported and "approved" not in browser_result:
                approved = device.checkpoint(product, parent, "approved")
                import_event = device.APPROVAL.single_event(approved, "WORLD_EXPANDED")
                assert product.call("GET", f"/runs/{parent}/scheduling")["work"] == approval_queue
                origin = product.call("GET", f"/runs/{parent}/knowledge/provenance?objectId={device.D}")
                assert origin[0]["origin"] == "EXTERNAL"
                browser_result.update(waiting=waiting, candidatePreview=candidate_preview, approved=approved,
                                      importSequence=import_event["sequence"], provenance=origin)
                write_json("approval.json", {"sequence": import_event["sequence"], "version": approved["version"],
                                             "time": approved["time"], "queueUnchanged": True})
            branches = {row["label"]: row for row in product.call("GET", "/branches")
                        if row["parent_run_id"] == parent}
            if all(label in branches for label in ("Intervention 6.1C", "Control 6.1C")) and "branches" not in browser_result:
                left = branches["Intervention 6.1C"]["run_id"]
                right = branches["Control 6.1C"]["run_id"]
                cut = browser_result["importSequence"]
                assert branches["Intervention 6.1C"]["parent_sequence"] == branches["Control 6.1C"]["parent_sequence"] == cut
                a = product.call("GET", f"/runs/{left}/state")
                b = product.call("GET", f"/runs/{right}/state")
                assert a["simulationTime"] == b["simulationTime"] == 1
                assert b["version"] == 3
                if a["version"] == 4 and (review / "continue-device").is_file():
                    activation = device.checkpoint(product, left, "activated")
                    assert [(r["action"], r["origin"]) for r in activation["receipts"]] == [(device.ACTIVATION, "USER_INTERVENTION")]
                    for child in (left, right):
                        protocol.script(product, child, "settle-human-branches", [("generate_response", {"response": device.APPROVAL.REPORT})])
                        device.settling(product, child, "61c-settle", lambda:
                            product.call("GET", f"/runs/{child}/reasoning-requests")[0]["status"] == "COMPLETED")
                        assert not protocol.commands
                    protected = device.evaluate(product, left, protocol, "protected")
                    control = device.evaluate(product, right, protocol, "skip-intervention")
                    comparison = product.call("GET", f"/runs/compare?left={right}&right={left}")
                    different = product.call("GET", f"/runs/compare?left={left}&right={comparison_pre_import}")
                    assert {entry["id"] for entry in comparison["entityDifferences"]} == {"C", device.D}
                    assert comparison["comparableDataBaseline"] is True and different["comparableDataBaseline"] is False
                    assert product.checkpoint(parent) == browser_result["approved"]
                    assert [r["action"] for r in protected["receipts"]] == [device.ACTIVATION, "SETTLE_C", "RESTORE_C"]
                    assert [r["action"] for r in control["receipts"]] == ["SETTLE_C"]
                    more = {"branches": branches, "protected": protected, "control": control, "pureEca": pure_result,
                            "activation": activation, "comparison": comparison, "differentKnowledge": different,
                            "modelCalls": protocol.operations, "mcpCalls": protocol.mcp}
                    browser_result.update(more)
                    write_json("device-http-sqlite.json", browser_result)
                    write_json("device-result.json", {"left": left, "right": right, "preImport": comparison_pre_import})
        except Exception:
            import traceback
            traceback.print_exc()
            raise
        time.sleep(.4)
finally:
    if preview is not None and preview.poll() is None: preview.terminate()
    product.close()
    protocol.close()
