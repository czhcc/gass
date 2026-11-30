from run_review import ROOT,PYTHON,JAVA,capture,write
from pathlib import Path
from contextlib import contextmanager
from threading import Thread
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import copy,hashlib,json,os,secrets,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage_gate as gate
import stage6_gate as s
import stage6_infra_smoke as demo
import capture_stage6 as cap
class Wire(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
  if self.path=="/chat":
   reply={"model":"reviewer-model","id":"response-test",
      "choices":[{"message":{"role":"assistant","content":"measured count is two"}}]}
  else:
   result=({"protocolVersion":"2025-06-18","serverInfo":{"name":"reviewer-readonly"}} if req["method"]=="initialize"
       else {"structuredContent":{"rows":2},"content":[{"type":"text","text":"two"}]})
   reply={"jsonrpc":"2.0","id":req["id"],"result":result}
  out=json.dumps(reply).encode("utf8")
  self.send_response(200)
  self.send_header("Content-Type","application/json")
  self.send_header("Content-Length",str(len(out)))
  self.end_headers();self.wfile.write(out)
DRIVER=r'''
import json,os
from pathlib import Path
from urllib.request import Request,urlopen
env=os.environ
url=env["STAGE6_PROTOCOL_ENDPOINT"]
def send(body):
    with urlopen(Request(url,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"},method="POST")) as res:
        return res.headers["X-Stage6-Transaction"],json.load(res)
if url.endswith("/chat"):
    ident,reply=send({"model":"reviewer-model","messages":[{"role":"user","content":"Count"}]})
    assert reply["choices"][0]["message"]["content"]=="measured count is two"
    observed=[ident]
    verified=ident
else:
    start,_=send({"jsonrpc":"2.0","id":1,"method":"initialize"})
    ident,reply=send({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"read"}})
    assert reply["result"]["structuredContent"]["rows"]==2
    observed=[start,ident]
    verified=ident
where=Path(env["STAGE6_CYCLE_OUTPUT"])
identity={"runId":env["STAGE6_RUN_ID"],"sourceCommit":env["STAGE6_SOURCE_SHA"],"cycle":1,
    "services":{"backend":{"address":env["STAGE6_BACKEND_URL"],"pid":int(env["STAGE6_BACKEND_PID"])}}}
(where/"protocol.json").write_text(json.dumps({**identity,"observations":[{"transactionId":x} for x in observed]}))
(where/"assertions.json").write_text(json.dumps({**identity,
    "assertions":[{"id":"measured-protocol-value","status":"PASSED","observationRefs":[verified]}]}))
'''
@contextmanager
def scratch(p,data):
 before=p.read_bytes()
 try:p.write_bytes(data);yield
 finally:p.write_bytes(before)
def run():
 root=ROOT/"protocol-observer-controls"
 root.mkdir()
 os.environ["SAMPLE_SQLITE_JAR"]=os.environ["GASS_REVIEW_SQLITE_JAR"]
 demo.RESTART=DRIVER
 source,base,pin,fixtures=demo.initialize(root,ROOT/"candidate")
 gate.git(source,"commit","--allow-empty","-qm","Independent protocol fixture candidate")
 candidate=gate.git(source,"rev-parse","HEAD").stdout.strip()
 rows=[]
 def case(label,task,expected):
  try:task();code,reason=0,None
  except gate.GateError as e:code,reason=e.exit_code,str(e)
  row={"case":label,"expected":expected,"code":code,"reason":reason}
  rows.append(row);print(row,flush=True);assert code==expected,row
 tools={"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe")),"python":PYTHON}
 with ThreadingHTTPServer(("127.0.0.1",0),Wire) as service:
  thread=Thread(target=service.serve_forever,daemon=True);thread.start()
  try:
   for suffix,phase,cond in (("LLM","01","EXTERNAL-MODEL"),("MCP","02","EXTERNAL-MCP")):
    started=cap.now()
    ident="STAGE6-LIVE-"+suffix
    check="S6-C"+phase
    endpoint=f"http://127.0.0.1:{service.server_port}/"+("chat" if suffix=="LLM" else "mcp")
    isllm=suffix=="LLM"
    operation="chat/completions" if isllm else "tools/call:read"
    config={"mode":"REAL_"+suffix,"providerId":"approved-independent-fixture","endpoint":endpoint,
            "protocol":"OPENAI_CHAT" if isllm else "MCP_JSON_RPC",
            "operations":[operation] if isllm else ["initialize",operation]}
    if isllm:config["model"]="reviewer-model"
    expected=({"choices":[{"message":{"content":hashlib.sha256(b"measured count is two").hexdigest()}}]} if isllm
              else {"result":{"structuredContent":{"rows":2}}})
    spec=demo.definition_for("STAGE6-JVM-RECOVERY",fixtures)
    spec["runtime"]["cycles"]=1
    spec["runtime"]["builds"]["backend"]["artifact"]="java-build/protocol-"+suffix
    spec["runtime"]["builds"]["backend"]["argv"][2]="java-build/protocol-"+suffix
    spec["outputs"]={"ASSERTIONS":["cycle-1/assertions.json"],"PROTOCOL_TRACE":["cycle-1/protocol.json"]}
    spec["proof"]={"protocol":config,"assertions":{"measured-protocol-value":{"operation":operation,"expected":expected}}}
    verification={"id":ident,"target":"conditional","required":False,"capture":spec}
    s.verify_definition(verification,s.profile_for(ident,s.load_spec()),sample=True)
    request={"mode":"infrastructure","attempt":1,"runId":secrets.token_hex(16),"sessionId":"reviewer-stage6-r3-a3ac",
           "candidateCommit":candidate,"sourceCommit":candidate,"target":"candidate","verificationId":ident,"definition":spec}
    evidence,command=demo.collect(source,root,request,tools,check)
    trace_path=root/ident.lower()/"cycle-1/protocol.json"
    meta_path=root/ident.lower()/"capture.json"
    root_conf={"stage":6,"frozenAt":started,"baselineCommit":base,"candidateCommit":candidate,
               "conditions":[{"id":cond,"enabled":True}],"verification":[verification],
               "checks":[{"id":check,"required":True,"applicability":cond,
                          "verificationIds":[ident],"assertions":{ident:["measured-protocol-value"]}}]}
    result={"attempt":1,"commands":[command],"checks":[{"id":check,"evidenceRefs":command["evidenceRefs"]}],
        "reviewer":{"sessionId":request["sessionId"],"attestedAt":cap.now()},"execution":{"startedAt":started,"runId":request["runId"]}}
    idx={"schemaVersion":1,"candidateCommit":candidate,"baselineCommit":base,"evidenceRoots":[str(root)],"evidence":evidence}
    def verify(cfg=root_conf,assets=idx):
     return s.verify_commands(cfg,result,gate.verify_index(assets,base,candidate),mode="infrastructure")
    case(suffix+"-current-observed-approved-value",verify,0)
    bad=copy.deepcopy(root_conf);rule=bad["verification"][0]["capture"]["proof"]["assertions"]["measured-protocol-value"]
    rule["expected"]=({"choices":[{"message":{"content":"unexpected"}}]} if isllm else {"result":{"structuredContent":{"rows":3}}})
    case(suffix+"-mismatched-business-content",lambda:verify(bad),1)
    def mutate(file,operation):
     data=gate.load_json(file);operation(data)
     meta=gate.load_json(meta_path);index=copy.deepcopy(idx)
     with scratch(file,demo.json_bytes(data)):
      next(x for x in meta["reports"] if x["path"]==str(file))["sha256"]=cap.file_digest(file)
      with scratch(meta_path,demo.json_bytes(meta)):
       for item in index["evidence"]:
        if item["path"] in {str(file),str(meta_path)}:item["sha256"]=cap.file_digest(Path(item["path"]))
       return verify(assets=index)
    case(suffix+"-plain-http-as-live-protocol",lambda:mutate(trace_path,lambda x:x.update(
      observations=[{"transport":"LOCAL_HTTP_ONLY","service":"SYNTHETIC_FIXTURE","externalRequestExecuted":False}])),1)
    if not isllm:
     old=gate.load_json(trace_path)["observations"][0]["transactionId"]
     case("MCP-initialize-does-not-support-read",lambda:mutate(trace_path.with_name("assertions.json"),
        lambda x:x["assertions"][0].update(observationRefs=[old])),1)
    write(root/(suffix.lower()+"-review-bundle.json"),{"manifest":root_conf,"result":result,"index":idx})
  finally:service.shutdown();thread.join()
 write(ROOT/"protocol-observer-controls.json",rows)
if __name__=="__main__":
 if sys.argv[-1]=="run":run()
 else:raise SystemExit(capture("protocol-observer-controls",ROOT,[[PYTHON,"-B","protocol_r3.py","run"]]))
