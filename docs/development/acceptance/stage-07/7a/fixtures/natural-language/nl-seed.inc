    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    requests = []
    class LocalModel(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            context = json.loads(data["messages"][1]["content"])
            assert data["model"]=="business-demo" and data["max_tokens"]<=256 and "tools" not in data
            answer = {"kind":"BALANCE"}
            if "无效返回测试" in context["clarification"]: answer["inventedField"]="prohibited"
            requests.append({"path":self.path,"context":context,"answer":answer})
            write_json("model-observations.json",requests)
            body=json.dumps({"choices":[{"message":{"content":json.dumps(answer)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self,*_): pass
    local=ThreadingHTTPServer(("127.0.0.1",0),LocalModel)
    Thread(target=local.serve_forever,daemon=True).start()
    model=product.call("POST","/models",{"name":"7A 本地确定性目标理解","baseUrl":f"http://127.0.0.1:{local.server_port}/v1",
        "modelName":"business-demo","temperature":0,"maxTokens":4096,"timeoutSeconds":10,"concurrency":1})["id"]
    example=product.call("POST","/examples/information-leak",{})
    bank=product.call("POST","/examples/bank-transfer",{})
    types=["DEVICE","SYSTEM","PROCESS"]
    action=device.JVM.action("ENABLE_BACKUP","STANDBY","ACTIVE")
    action["nameZh"]="启用备用设备"
    factory=product.call("POST","/worlds",{
        "name":"7A 设备恢复演示世界","domainCode":"information","entityTypes":types,
        "relationTypes":["DEPENDS"],"version":0,
        "entities":[{"id":i,"type":k,"name":n,"properties":{"status":s}}
            for i,k,n,s in [("A","DEVICE","主设备A","DOWN"),("B","SYSTEM","系统B","DOWN"),
                ("C","PROCESS","流程C","RUNNING"),("D","DEVICE","备用设备D","STANDBY"),("E","PROCESS","隔离流程E","RUNNING")]],
        "relations":[{"id":rid,"sourceId":src,"targetId":dst,"relationType":"DEPENDS","evidence":"SIMULATED","enabled":True,"properties":{}}
            for rid,src,dst in [("a-to-b","A","B"),("b-to-c","B","C")]],
        "ontology":{"version":3,"types":[{"targetKind":"ENTITY","type":k,"actions":[action] if k=="DEVICE" else []} for k in types]}})
    account=next(e for e in bank["entities"] if e["type"]=="BANK_ACCOUNT")
    document=next(e for e in example["entities"] if e["id"]=="document_f")
    profiles=product.call("GET","/scenario-profiles")
    def scenario(world,name,goal,ids=None):
        p=next(p for p in profiles if p["domainCode"]==world["domainCode"])
        ids=[e["id"] for e in world["entities"]] if ids is None else ids
        agents=[{**a,"modelId":model,"visibleEntityIds":ids,"maxDecisions":20} for a in p["agents"]]
        if world["id"]==factory["id"]:
            next(a for a in agents if a["runtime"]["role"]=="ACTION")["allowedActions"]+=["ENABLE_BACKUP"]
        return {"name":name,"worldId":world["id"],"objective":goal,"maxSteps":5,"maxEvents":200,
                "agents":agents,"team":{**p["team"],"conditions":[]}}
    scenes={"bank":scenario(bank,"7A 账户资金观察",f"分析{account['name']}的资金变化情况。"),
        "path":scenario(example,"7A 信息传播路径","找出涉及最多人员的信息传播路径。"),
        "device":scenario(factory,"7A 设备恢复评价","主设备A故障后，比较启用和不启用备用设备D两种方案，判断哪种方案能让流程C恢复运行。"),
        "impact":scenario(example,"7A 传播干预草案","控制哪一个传播节点，可以最大程度减少传播范围？")}
    clarifications={"device":"在 T3 评价。","path":f"从{document['name']}出发，在当前授权图谱内。","bank":"在 T0 核对。"}
    endpoint="/scenario-objectives/business"
    def proposal(scene,clarification="",ask=False,model_id=model):
        request={"scenario":scene,"clarification":clarification,"modelId":model_id,"useLocalModel":ask}
        return request,product.call("POST",endpoint+"/preview",request)
    def ready(key,ask=False):
        request,draft=proposal(scenes[key],clarifications[key],ask)
        assert draft.get("confirmation") and not draft["issues"],(key,draft)
        return request,draft
    bank_request,bank_draft=ready("bank",True)
    assert bank_draft["origin"]=="LOCAL_MODEL" and bank_draft["observations"][0]["groupBy"]=="currency",bank_draft
    _,device_draft=ready("device")
    assert device_draft["kind"]=="STATE_COMPARISON" and len(device_draft["schemes"])==2,device_draft
    narrowed_scene = {**scenes["device"], "agents":[
        {**a,"visibleEntityIds":["A","C"]} if a["runtime"]["role"]=="ACTION" else a
        for a in scenes["device"]["agents"]]}
    narrowed = proposal(narrowed_scene,clarifications["device"])[1]
    assert "COMPARE_SCHEMES" in narrowed["issues"] and not narrowed.get("confirmation"),narrowed
    _,path_draft=ready("path")
    assert path_draft["proofOnly"] and not path_draft.get("tick"),path_draft
    hold=proposal(scenes["path"])[1]
    impact=proposal(scenes["impact"])[1]
    assert "PATH_BOUNDARY" in hold["issues"] and not hold.get("confirmation"),hold
    assert {"IMPACT_DEFINITION","COMPARE_SCHEMES","OBSERVATION_TIME"}.issubset(impact["issues"]),impact
    denied=proposal(scenario(bank,"scope negative",scenes["bank"]["objective"],[]),"在 T0 核对。",True)[1]
    assert "AUTHORIZED_SCOPE" in denied["issues"] and not requests[-1]["context"]["objects"],denied
    wrong=proposal({**scenes["bank"],"objective":"分析不存在的账户的资金变化情况。"},"在 T0 核对。")[1]
    invalid=proposal(scenes["bank"],"在 T0 核对；无效返回测试。",True)[1]
    absent=proposal(scenes["bank"],"在 T0 核对。",True,"no-such-model")[1]
    assert "ACCOUNT_SUBJECT" in wrong["issues"] and not wrong.get("confirmation"),wrong
    assert invalid["notice"]=="MODEL_INVALID" and invalid["origin"]=="DETERMINISTIC",invalid
    assert absent["notice"]=="MODEL_NOT_AVAILABLE" and absent["origin"]=="DETERMINISTIC",absent
    before=len(product.call("GET","/scenarios"))
    try:
        product.call("POST",endpoint+"/create",{"request":{**bank_request,"clarification":"在 T1 核对。"},
            "modelKind":bank_draft["modelKind"],"confirmation":bank_draft["confirmation"]})
        raise RuntimeError("Modified confirmation was accepted")
    except AssertionError:
        pass
    assert len(product.call("GET","/scenarios"))==before
    duplicate=product.call("POST","/worlds",{**{k:v for k,v in bank.items() if k!="id"},"name":"7A duplicate-name account fixture",
        "entities":[*bank["entities"],{**account,"id":"ambiguous-account"}]})
    ambiguous=proposal(scenario(duplicate,"same name",scenes["bank"]["objective"]),"在 T0 核对。")[1]
    assert "AMBIGUOUS_SUBJECT" in ambiguous["issues"] and not ambiguous.get("confirmation"),ambiguous
    def redact(draft): return {k:v for k,v in draft.items() if k!="confirmation"}
    write_json("api-verification.json",{k:redact(v) for k,v in locals().copy().items()
        if k in ("bank_draft","device_draft","path_draft","hold","impact","denied","wrong","invalid","absent","ambiguous","narrowed")})
    config=review/"vite-preview.mjs"
    config.write_text("export default "+json.dumps({"root":str(root/"frontend"),"preview":{
        "host":"127.0.0.1","port":30179,"strictPort":True,"proxy":{"/api":service}}}),encoding="utf-8")
    preview=spawn(["node",str(root/"frontend/node_modules/vite/bin/vite.js"),"preview","--config",str(config)],"preview.log",root/"frontend")
    write_json("inputs.json",{"url":frontend,"worlds":{"device":factory["id"],"path":example["id"],"impact":example["id"],"bank":bank["id"]},
        "model":model,"names":{k:v["name"] for k,v in scenes.items()},"goals":{k:v["objective"] for k,v in scenes.items()},
        "clarifications":clarifications,"account":account,"pathStart":document["id"]})
    while preview.poll() is None and product.process.poll() is None and not (review/"stop-preview").exists(): time.sleep(.4)
finally:
    if preview is not None and preview.poll() is None: preview.terminate()
    product.close()
    protocol.close()
