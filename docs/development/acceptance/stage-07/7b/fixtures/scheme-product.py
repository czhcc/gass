"""Exercise actual deterministic Stage 7B branches and keep an isolated product for review."""
from pathlib import Path

root = Path.cwd()
launcher = root / "docs/development/acceptance/stage-07/7a/fixtures/replacement-discovery.py"
driver = launcher.read_text(encoding="utf-8").split("    variants = [")[0]
driver = driver.replace("30183", "30187").replace("30383", "30387")
driver = driver.replace("GASS_7A_REPLACEMENT_RUN", "GASS_7B_SCHEME_RUN").replace("replacement-review", "7b-review")
driver += r'''
    def step_until_done(run, prefix):
        for i in range(16):
            status = product.call("GET", f"/runs/{run}")["status"]
            if status == "COMPLETED":
                return product.call("GET", f"/runs/{run}/state")
            assert status == "PAUSED", (run, status)
            product.step(run, prefix + str(i))
        raise AssertionError("Run did not reach its finite horizon")

    def journal(run):
        return product.call("GET", f"/runs/{run}/events")

    def properties(snapshot, field):
        return {entity["id"]:entity["properties"].get(field) for entity in snapshot["entities"]}

    def compare(control, alternatives, metric):
        query = "&".join(f"scheme={run}" for run in alternatives)
        return product.call("GET", f"/runs/business-comparison?control={control}&{query}&metric={metric}")

    def restart_after_submission(root_id, pair, input):
        previous = product.process.pid
        before = journal(pair["scheme"])
        product.close()
        product.process = spawn([
            str(Path(os.environ["JAVA_HOME"])/"bin"/"java.exe"),"-jar",str(jar),
            "--server.address=127.0.0.1","--server.port=30387","--spring.datasource.url=jdbc:sqlite:"+product.database.as_posix(),
        ],"backend-restarted.log", review, {**os.environ,"STUDIO_ADMIN_PASSWORD":password,"STUDIO_KNOWLEDGE_PROVIDER_CONFIG":str(provider)})
        for _ in range(160):
            try:
                product.call("POST","/auth/login",{"username":"admin","password":password})
                break
            except (OSError,AssertionError):
                if product.process.poll() is not None: raise
                time.sleep(.25)
        else:
            raise AssertionError("Replacement JVM did not start from the same database")
        replayed = product.call("POST",f"/runs/{root_id}/scheme-validation",input,key="verify-device")
        assert replayed==pair and len(journal(replayed["scheme"]))==len(before)
        return {"beforePid":previous,"afterPid":product.process.pid,"confirmedPair":replayed,
                "actionReceipts":[e for e in before if e["eventType"]=="ACTION_ACCEPTED"],"resubmissionAddedEvents":0}

    def setup_device():
        prepared = make_world("positive", "7B replacement input")
        payload = {key:value for key,value in prepared.items() if key!="id"}
        payload["name"] = "7B 设备故障与替代资源发现"
        for entity in payload["entities"]:
            if entity["id"] == "service-main": entity["properties"]["status"] = "UP"
            if entity["id"] == "workflow": entity["properties"]["status"] = "RUNNING"
        for entry in payload["ontology"]["types"]:
            if entry["type"] == "DEVICE":
                entry["actions"] = [device.JVM.action("ENABLE_RESERVE", "STANDBY", "ACTIVE")]
                entry["actions"][0].update(nameZh="启用替代设备", nameEn="Enable replacement")
                entry["actions"].append(device.JVM.action("FAIL_SERVICE", "UP", "DOWN"))
            if entry["type"] == "PROCESS":
                entry["actions"] = [device.JVM.action("RESTORE_PROCESS", "STOPPED", "RUNNING"),
                                    device.JVM.action("STOP_PROCESS", "RUNNING", "STOPPED")]
        world = product.call("POST", "/worlds", payload)
        rule = product.call("POST", "/rules", {
            "worldId":world["id"],"name":"替代设备激活后恢复依赖流程","scope":"WORLD","priority":10,
            "trigger":{"eventType":"PROPERTY_CHANGED","objectType":"DEVICE","property":"status"},
            "conditionExpression":"event.newValue == 'ACTIVE'",
            "grant":{"visibleEntityIds":["reserve-alpha","service-main","workflow"],"targetTypes":["PROCESS"],
                     "allowedActions":["RESTORE_PROCESS"]},
            "actions":[{"actionType":"RESTORE_PROCESS","targetType":"PROCESS","targetExpression":
                "relations.filter(r, r.enabled && r.relationType == 'DEPENDS_ON' && relations.exists(s, s.enabled && s.relationType == 'SUBSTITUTES_FOR' && s.sourceId == event.objectId && s.targetId == r.targetId)).map(r, r.sourceId)",
                "parameterExpressions":{},"delayExpression":"2"}],
        })
        product.call("POST", f"/rules/{rule['id']}/publish", {})
        propagation_rules = []
        for kind, action, delay in [("DEVICE","FAIL_SERVICE","1"),("PROCESS","STOP_PROCESS","0")]:
            propagation_rule = product.call("POST","/rules",{
                "worldId":world["id"],"name":"故障传播 · "+kind,"scope":"WORLD","priority":20,
                "trigger":{"eventType":"PROPERTY_CHANGED","objectType":"DEVICE","property":"status"},
                "conditionExpression":"event.newValue == 'DOWN'",
                "grant":{"visibleEntityIds":["upstream","service-main","workflow"],"targetTypes":[kind],"allowedActions":[action]},
                "actions":[{"actionType":action,"targetType":kind,
                    "targetExpression":"relations.filter(r, r.enabled && r.relationType == 'DEPENDS_ON' && r.targetId == event.objectId && entities.exists(e,e.id==r.sourceId && e.type == '"+kind+"')).map(r,r.sourceId)",
                    "parameterExpressions":{},"delayExpression":delay}],
            })
            product.call("POST",f"/rules/{propagation_rule['id']}/publish",{})
            propagation_rules.append(propagation_rule["id"])
        ids = [e["id"] for e in world["entities"]]
        roles = [{**agent,"modelId":model,"visibleEntityIds":ids,"maxDecisions":8} for agent in profile["agents"]]
        next(a for a in roles if a["runtime"]["role"]=="ACTION")["allowedActions"] += ["ENABLE_RESERVE","FAIL_SERVICE"]
        raw = {"name":"7B 设备发现与模拟验证","worldId":world["id"],"objective":goal,"maxSteps":3,"maxEvents":200,
               "agents":roles,"team":{**profile["team"],"conditions":[]},"ruleIds":[rule["id"],*propagation_rules],
               "evaluationPolicy":{"earliestSimulationTime":1,"objectiveScope":"RUN_GRAPH"},
               "scheduling":{"contractVersion":1,"mode":"EVENT_DRIVEN","timeUnit":"TICK"}}
        request = {"scenario":raw,"modelId":model,"useLocalModel":False,"clarification":""}
        draft = product.call("POST","/scenario-objectives/business/preview",request)
        scene = product.call("POST","/scenario-objectives/business/create",
                             {"request":request,"confirmation":draft["confirmation"]})
        root_id = product.call("POST",f"/scenarios/{scene['id']}/runs",{})["id"]
        protocol.run=root_id
        protocol.begin=len(protocol.operations)
        manual = next(a["id"] for a in scene["agents"] if a["runtime"]["role"]=="MANUAL")
        product.call("POST", f"/runs/{root_id}/actions",{"agentId":manual,"expectedVersion":0,"decision":{
            "actionType":"FAIL_SERVICE","targetId":"upstream","parameters":{},"targetKind":"ENTITY",
            "reason":"Seed independently expected upstream fault"}},key="initial-fault")
        parent_state=step_until_done(root_id,"discover-reserve")
        assert (parent_state["simulationTime"],parent_state["version"]) == (1,3),parent_state
        assert product.call("GET",f"/runs/{root_id}")["status"] == "COMPLETED"
        graph = next(e for e in journal(root_id) if e["eventType"]=="GRAPH_QUERY_RESULT")
        query = f"/runs/{root_id}/scheme-validation?sequence={graph['sequence']}&candidate=reserve-alpha"
        proposal = product.call("GET",query)
        choice = proposal["choices"][0]
        input={ "evidenceSequence":graph["sequence"],"version":proposal["version"],"candidate":"reserve-alpha",
                "agentId":choice["agentId"],"actionType":choice["capability"]["action"]["actionType"],
                "parameters":{},"tick":3,"restoredState":"RUNNING"}
        assert len(proposal["choices"])==1 and choice["capability"]["available"]
        product.call("GET", query.replace("reserve-alpha","unrelated"), status=409)
        action=f"/runs/{root_id}/scheme-validation"
        product.call("POST",action,{**input,"version":99},key="stale",status=400)
        product.call("POST",action,{**input,"agentId":"invalid-authority"},key="unauthorized",status=409)
        pair=product.call("POST",action,input,key="verify-device")
        assert pair == product.call("POST",action,input,key="verify-device") and pair["interventionAccepted"],pair
        product.call("POST",action,{**input,"tick":4},key="verify-device",status=409)
        recovery=restart_after_submission(root_id,pair,input)
        records = [step_until_done(pair[key], "device-"+key) for key in ("control","scheme")]
        baseline, intervention = records
        assert baseline["simulationTime"]==intervention["simulationTime"]==3
        observed = properties(baseline,"status")
        treated = properties(intervention,"status")
        assert observed=={"upstream":"DOWN","service-main":"DOWN","workflow":"STOPPED","reserve-alpha":"STANDBY","unrelated":"UP"},observed
        assert treated=={**observed,"workflow":"RUNNING","reserve-alpha":"ACTIVE"},treated
        evaluation=compare(pair["control"],[pair["scheme"]],"restored-0")
        untreated,treated = evaluation["schemes"]
        assert [x["comparability"] for x in (untreated,treated)]==["COMPARABLE","COMPARABLE"],evaluation
        assert [x["criteria"] for x in (untreated,treated)]==["CRITERIA_NOT_MET","CRITERIA_MET"]
        assert [x["evaluation"]["legacyOutcome"] for x in (untreated,treated)]==["NO_CONDITIONS"]*2
        assert [[int(m["value"]["value"]) for m in x["measures"]] for x in (untreated,treated)]==[[0,1,1],[1,1,0]]
        assert treated["measures"][0]["change"]["relative"] is None
        assert "MODEL_REQUESTED" not in {e["eventType"] for e in journal(pair["scheme"])}
        variant=product.call("POST",action,{**input,"tick":2},key="different-tick")
        step_until_done(variant["scheme"],"different-horizon")
        different=compare(pair["control"],[variant["scheme"]],"restored-0")["schemes"][1]
        assert different["comparability"]=="NOT_COMPARABLE" and "DIFFERENT_OBSERVATION_TIME" in different["reasons"]
        assert all(m["change"]["relative"] is None for m in different["measures"])
        assert len([e for e in journal(pair["scheme"]) if e["eventType"]=="ACTION_ACCEPTED" and
                    e["payload"]["actionType"]=="ENABLE_RESERVE"])==1
        return {"parent":root_id,"evidence":graph,"proposal":proposal,"pair":pair,"evaluation":evaluation,"recovery":recovery,
                "state":records,"negative":different,"journal":[journal(pair[key]) for key in ("control","scheme")]}

    def operation(name, field):
        action = device.JVM.action(name, "FALSE", "TRUE")
        action["program"]["conditions"][0]["expression"] = f"target.properties.{field} == 'FALSE'"
        action["program"]["operations"][0]["arguments"]["property"] = f"'{field}'"
        return action

    def setup_propagation():
        edges = [("f","a"),("a","b"),("a","c"),("b","d"),("c","d")]
        world=product.call("POST","/worlds",{"name":"7B 独立传播干预","domainCode":"information","version":0,
            "entityTypes":["PERSON"],"relationTypes":["PROPAGATES_TO"],
            "entities":[{"id":i,"type":"PERSON","name":i.upper(),"properties":{"affected":"FALSE","blocked":"FALSE"}} for i in "fabcd"],
            "relations":[{"id":a+b,"sourceId":a,"targetId":b,"relationType":"PROPAGATES_TO","enabled":True,"evidence":"SIMULATED","properties":{}}
                         for a,b in edges],"ontology":{"version":3,"types":[{"targetKind":"ENTITY","type":"PERSON",
                            "actions":[operation("EXPOSE", "affected"),operation("BLOCK_FORWARDING", "blocked")]}]}})
        rule=product.call("POST","/rules",{"worldId":world["id"],"name":"允许的直接传播","scope":"WORLD","priority":10,
                "trigger":{"eventType":"PROPERTY_CHANGED","objectType":"PERSON","property":"affected"},
                "conditionExpression":"event.newValue == 'TRUE' && entities.exists(e, e.id == event.objectId && e.properties.blocked == 'FALSE') && (event.objectId != 'c' || entities.exists(e, e.id == 'b' && e.properties.blocked == 'TRUE'))",
                "grant":{"visibleEntityIds":list("fabcd"),"targetTypes":["PERSON"],"allowedActions":["EXPOSE"]},
                "actions":[{"actionType":"EXPOSE","targetType":"PERSON","targetExpression":
                    "relations.filter(r, r.enabled && r.sourceId == event.objectId && r.relationType == 'PROPAGATES_TO').map(r, r.targetId)",
                    "parameterExpressions":{},"delayExpression":"1"}]})
        product.call("POST",f"/rules/{rule['id']}/publish",{})
        def role(id,kind,tools,actions):
            return {"id":id,"name":id,"goal":"Deterministic propagation fixture","modelId":model,
                    "maxDecisions":2,"visibleEntityIds":list("fabcd"),"allowedActions":actions,
                    "runtime":{"role":kind,"toolName":id,"description":id,"tools":tools}}
        scene=product.call("POST","/scenarios",{"name":"7B 三种传播方案","worldId":world["id"],"maxSteps":1,"maxEvents":600,
           "agents":[role("lead","MASTER",[],[]),role("operator","MANUAL",[],["EXPOSE","BLOCK_FORWARDING"])],
           "team":{"rootAgentId":"lead","maxDelegationsPerRound":1,"maxActionsPerRound":1,"mockRules":[],"conditions":[],"inputActions":{}},
           "scheduling":{"contractVersion":1,"mode":"EVENT_DRIVEN","timeUnit":"TICK"},
           "evaluationPolicy":{"mode":"TEXT_ONLY","completionMode":"HORIZON","horizonSimulationTime":4},"ruleIds":[rule["id"]]})
        metric={"id":"affected","revision":0,"name":"实际曾受影响对象数","entityType":"PERSON","aggregate":"COUNT",
                "observation":"EVER","unit":"objects","filterField":"affected","filterValue":"TRUE","missingPolicy":"UNKNOWN",
                "scale":0,"direction":"MIN"}
        contract={"revision":0,"objective":"控制哪一个传播节点，可以最大程度减少传播范围？","mode":"COMPARE",
                "scope":"SELECTED_OBJECTS","subjectIds":list("abcd"),"schemes":["不干预","控制 A","控制 B"],"tick":4,
                "definitions":[metric],"criteria":[{"metricId":"affected","operator":"LE","threshold":1}],
                "limits":"F为传播源，不计入分母；每个干预分支仅改变一个节点的转发能力。"}
        confirmed=product.call("PUT",f"/scenarios/{scene['id']}/business-evaluation",contract)
        assert confirmed["issues"]==[],confirmed
        parent=product.call("POST",f"/scenarios/{scene['id']}/runs?evaluationRevision=1",{})["id"]
        def action(run,version,action,target,key):
            return product.call("POST",f"/runs/{run}/actions",{"agentId":"operator","expectedVersion":version,
                    "decision":{"actionType":action,"targetId":target,"parameters":{},"reason":"Approved fixture intervention","targetKind":"ENTITY"}},key=key)
        action(parent,0,"EXPOSE","f","start-exposure")
        cut=journal(parent)[-1]["sequence"]
        def fork(label,key):
            return product.call("POST",f"/runs/{parent}/fork",{"sequence":cut,"label":label},key=key)["id"]
        runs=[fork("不干预","control"),fork("控制 A","block-a"),fork("控制 B","block-b"),fork("失败方案","bad")]
        pending=fork("尚未执行","pending")
        action(runs[1],1,"BLOCK_FORWARDING","a","block-a")
        action(runs[2],1,"BLOCK_FORWARDING","b","block-b")
        action(runs[3],1,"EXPOSE","f","already-exposed")
        final=[step_until_done(run,"spread-"+str(i)+"-") for i,run in enumerate(runs)]
        outcomes=compare(runs[0],runs[1:]+[pending],"affected")
        assert [int(s["measures"][0]["value"]["value"]) for s in outcomes["schemes"][:3]]==[4,1,4],outcomes
        assert [s["rank"] for s in outcomes["schemes"]]==[2,1,2,None,None],outcomes
        assert outcomes["schemes"][1]["measures"][0]["change"]["relative"]=="0.750000"
        assert outcomes["schemes"][3]["comparability"]=="LIMITED"
        unfinished=outcomes["schemes"][4]
        assert unfinished["comparability"]=="NOT_COMPARABLE", unfinished
        assert {"RUN_NOT_COMPLETED","OBSERVATION_INSUFFICIENT","DIFFERENT_OBSERVATION_TIME"}<=set(unfinished["reasons"]), unfinished
        expected=[{"a","b","c","d"},{"a"},{"a","b","c","d"}]
        for index, ids in enumerate(expected):
            assert {id for id,value in properties(final[index],"affected").items() if value=="TRUE"}==ids|{"f"}
        replay=fork("重复控制 A","repeat-a")
        action(replay,1,"BLOCK_FORWARDING","a","block-a")
        replayed=step_until_done(replay,"repeat-")
        assert properties(replayed,"affected")==properties(final[1],"affected")
        assert (replayed["simulationTime"],replayed["version"])==(final[1]["simulationTime"],final[1]["version"])
        assert compare(runs[0],[replay],"affected")["schemes"][1]["measures"]==outcomes["schemes"][1]["measures"]
        count=len(journal(replay))
        calls=(len(protocol.operations),len(protocol.mcp))
        snapshot=product.call("GET",f"/runs/{replay}/replay?sequence={count}")
        assert snapshot==replayed and len(journal(replay))==count
        assert calls==(len(protocol.operations),len(protocol.mcp))
        assert not any(e["eventType"]=="MODEL_REQUESTED" for run in runs+[replay] for e in journal(run))
        return {"parent":parent,"cut":cut,"runs":runs,"evaluation":outcomes,"states":final,
                "replay":replay,"pending":pending,"journal":[journal(run) for run in runs+[pending]]}

    device_results=setup_device()
    write_json("device-7b.json",device_results)
    propagation_results=setup_propagation()
    write_json("propagation-7b.json", propagation_results)
    preview_config=review/"vite-preview.mjs"
    preview_config.write_text("export default "+json.dumps({
        "root":str(root/"frontend"),"preview":{"host":"127.0.0.1","port":30187,"strictPort":True,
        "proxy":{"/api":service}}}),encoding="utf-8")
    preview=spawn(["node",str(root/"frontend/node_modules/vite/bin/vite.js"),"preview","--config",str(preview_config)],
        "preview.log",root/"frontend")
    write_json("inputs.json",{"url":frontend,"device":device_results["pair"],"parent":device_results["parent"],
                             "differentTickRun":device_results["negative"]["runId"],
                             "propagation":propagation_results["runs"],"pending":propagation_results["pending"]})
    while preview.poll() is None and product.process.poll() is None and not (review/"stop-preview").exists():
        time.sleep(.35)
finally:
    if preview is not None and preview.poll() is None:
        preview.terminate()
    product.close()
    protocol.close()
'''
driver += "'''\nexec(compile(bootstrap + body, str(launcher), 'exec'))\n"
exec(compile(driver,str(launcher),"exec"))
