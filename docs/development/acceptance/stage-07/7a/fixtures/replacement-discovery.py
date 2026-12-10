"""Run a real product and a deterministic local protocol for replacement discovery."""
from pathlib import Path
import re

root = Path.cwd()
launcher = root / "docs/development/acceptance/stage-06-1/6.1c/fixtures/preview.py"
bootstrap = launcher.read_text(encoding="utf-8").split('    example=product.call("POST","/examples/information-leak",{})')[0]
for old, new in [("5180", "30183"), ("18463", "30383"), ("stage61-6c", "stage7a"),
                 ('os.environ.get("GASS_61C_PREVIEW_RUN", "preview")',
                  'os.environ.get("GASS_7A_REPLACEMENT_RUN", "replacement-review")')]:
    bootstrap = bootstrap.replace(old, new)

body = r'''
    class DiscoveryProtocol(device.Protocol):
        generic_only = False
        begin = 0

        def model_reply(self, request):
            functions = {t["function"]["name"] for t in request.get("tools", [])}
            messages = request["messages"]
            content = " ".join(str(message.get("content", "")) for message in messages).replace('\\"', '"')
            if "graph_query" in functions:
                match = re.search(r'frozen subject id "([^"]+)"', content)
                if not match:
                    write_json("fixture-binding-diagnostic.json", {"messages": messages})
                    raise AssertionError("Subject binding missing")
                if not any(m.get("role") == "tool" for m in messages):
                    tool = "graph_neighbors" if self.generic_only else "graph_replacement_options"
                    return self.reply("graph_query", {"tool": tool, "arguments": {"entityId": match[1]}})
                return self.reply(None, None, "Read-only results were recorded.")
            delegates = sorted(x for x in functions if x not in ("complete_objective", "generate_response"))
            subject = re.search(r'frozen subject id "([^"]+)"', content)
            calls = self.operations[self.begin:]
            if delegates and subject and not any(x["name"] == "graph_query" for x in calls):
                return self.reply(delegates[0], {"goal": f'Investigate replacement options for frozen subject id "{subject[1]}"'})
            if "complete_objective" in functions and not any(x["name"] == "complete_objective" for x in calls):
                run = self.run or find_browser_run()
                journal = product.call("GET", f"/runs/{run}/events")
                citation = next(x["sequence"] for x in reversed(journal) if x["eventType"] == "GRAPH_QUERY_RESULT")
                return self.reply("complete_objective", {"summary": "Recorded query observations.", "evidenceSequences": [citation]})
            if "generate_response" in functions:
                return self.reply("generate_response", {"response": {
                    "summary": "Read-only queries were recorded.", "findings": [], "nextTasks": []}})
            return self.reply(None, None, "Read-only queries were recorded.")

    protocol.close()
    protocol = DiscoveryProtocol()
    protocol.run = None
    protocol.mode = "discovery"
    model = product.call("POST", "/models", {
        "name": "7A 替代研判 · 确定性本地协议", "baseUrl": protocol.origin + "/v1", "modelName": "local",
        "temperature": 0, "maxTokens": 4096, "timeoutSeconds": 20, "concurrency": 1})["id"]
    profile = next(row for row in product.call("GET", "/scenario-profiles") if row["domainCode"] == "information")
    goal = "设备 B 故障后，有什么处理方案？"
    subject = "service-main"
    world_title = "7A 设备故障与替代资源发现"
    browser_scene = "设备故障与替代资源发现 · 界面实测"

    def find_browser_run():
        candidates = {item["id"] for item in product.call("GET", "/scenarios") if item["name"] == browser_scene}
        return next(run["id"] for run in product.call("GET", "/runs") if run["scenarioId"] in candidates)

    def make_world(variant, title=None, replacement="reserve-alpha", reserve_name="设备 D"):
        main_status = "UP" if variant == "hypothetical" else "DOWN"
        process_status = "RUNNING" if variant == "hypothetical" else "STOPPED"
        standby_status = {"down": "DOWN", "unverified": "UNKNOWN"}.get(variant, "STANDBY")
        objects = [
            ("upstream", "DEVICE", "设备 A", "UP"),
            (subject, "DEVICE", "设备 B", main_status),
            ("workflow", "PROCESS", "流程 C", process_status),
            (replacement, "DEVICE", reserve_name, standby_status),
            ("unrelated", "DEVICE", "设备 E", "UP"),
        ]
        edges = [("upstream-link", subject, "upstream", "DEPENDS_ON"),
                 ("service-dependency", "workflow", subject, "DEPENDS_ON")]
        if variant != "missing":
            edges.append(("explicit-ability", replacement, subject, "SUBSTITUTES_FOR"))
        if variant == "multiple":
            objects.append(("reserve-beta", "DEVICE", "另一台备用设备", "AVAILABLE"))
            edges.append(("second-ability", "reserve-beta", subject, "SUBSTITUTES_FOR"))
        return product.call("POST", "/worlds", {
            "name": title or "7A replacement " + variant,
            "domainCode": "information", "entityTypes": ["DEVICE", "PROCESS"],
            "relationTypes": ["DEPENDS_ON", "SUBSTITUTES_FOR"], "version": 0,
            "entities": [{"id": i, "type": t, "name": n, "properties": {"status": s}} for i,t,n,s in objects],
            "relations": [{"id": i,"sourceId": a,"targetId": b,"relationType": t,"enabled": True,
                           "evidence": "SIMULATED","properties": {}} for i,a,b,t in edges],
            "ontology": {"version": 3, "types": [
                {"targetKind": "ENTITY", "type": t, "actions": []} for t in ("DEVICE", "PROCESS")]},
        })

    def configure(world, variant):
        scope = [entity["id"] for entity in world["entities"] if variant != "hidden" or entity["id"] != "reserve-alpha"]
        scene = {"name": "7A replacement " + variant, "worldId": world["id"], "objective": goal,
                 "maxSteps": 1, "maxEvents": 200,
                 "agents": [{**agent, "modelId": model, "visibleEntityIds": scope, "maxDecisions": 8}
                            for agent in profile["agents"]],
                 "team": {**profile["team"], "conditions": []}}
        request = {"scenario": scene, "modelId": model, "useLocalModel": False, "clarification": ""}
        draft = product.call("POST", "/scenario-objectives/business/preview", request)
        assert draft.get("confirmation") and not draft["issues"] and draft["subjects"] == [{"name":"设备 B","type":"DEVICE"}], draft
        saved = product.call("POST", "/scenario-objectives/business/create",
                             {"request":request,"confirmation":draft["confirmation"]})
        assert saved["evaluationPolicy"]["objectiveContract"]["binding"]["entityId"] == subject
        assert saved["objective"] == goal
        assert all(not role["allowedActions"] and role["runtime"]["role"] != "ACTION" for role in saved["agents"])
        return saved

    def inspect(run, variant, expected):
        events = product.call("GET", f"/runs/{run}/events")
        info = product.call("GET", f"/runs/{run}")
        state = product.call("GET", f"/runs/{run}/state")
        queries = [e for e in events if e["eventType"]=="GRAPH_QUERY_RESULT"]
        final = next(e for e in reversed(events) if e["eventType"]=="OBJECTIVE_REVIEWED")
        assert info["status"]=="COMPLETED", info
        assert final["payload"]["status"] == "AVAILABLE", final
        assert not any(e["eventType"] in ("ACTION_ACCEPTED", "ACTION_TASK_RECEIPT", "EXTERNAL_GRAPH_QUERY") for e in events)
        assert state["version"]==0 and state["simulationTime"]==0, state
        assert queries and final["payload"]["review"]["conclusion"]
        if variant=="generic_only":
            assert "证据不足" in final["payload"]["review"]["conclusion"], final
            assert all("replacementAnalysis" not in q["payload"]["result"] for q in queries)
            return {"run":run, "queries":queries, "review":final, "state":state,
                    "completionEvents":[e for e in events if "OBJECTIVE_COMPLETION" in e["eventType"]]}
        query = next(q for q in queries if q["payload"]["tool"]=="graph_replacement_options")
        view = product.call("GET", f"/runs/{run}/graph-evidence?sequence={query['sequence']}")
        analysis = view["result"]["replacementAnalysis"]
        assert query["sequence"] in final["payload"]["review"]["evidenceSequences"], final
        assert analysis["subjectId"]==subject and analysis["dependents"]==["workflow"], analysis
        assert analysis["finding"] == expected, analysis
        assert all(c["id"] in view["entityIds"] for c in analysis["candidates"]), view
        assert "service-dependency" in view["relationIds"] and "unrelated" not in view["entityIds"], view
        assert view["result"].get("externalCoverage", "UNKNOWN")=="UNKNOWN", view
        assert "EXTERNAL_COVERAGE_UNPROVEN" in view["limits"], view
        assert analysis["incident"] == ("HYPOTHETICAL" if variant=="hypothetical" else "OBSERVED_FAILURE"), analysis
        assert variant != "hidden" or "reserve-alpha" not in json.dumps(query), query
        return {"run":run,"queries":queries,"review":final,"state":state,"highlight":view,
                "tasks":[e for e in events if e["eventType"] in ("SUBTASK_COMPLETED","MASTER_REVIEW")],
                "completionEvents":[e for e in events if "OBJECTIVE_COMPLETION" in e["eventType"]]}

    variants = [
        ("renamed", "SUPPORTED_CANDIDATES"), ("missing", "NO_CANDIDATES"),
        ("down", "NO_AVAILABLE_CANDIDATES"), ("multiple", "SUPPORTED_CANDIDATES"),
        ("unverified", "CANDIDATES_NEED_CHECK"), ("hidden", "NO_CANDIDATES"),
        ("hypothetical", "SUPPORTED_CANDIDATES"), ("generic_only", None),
    ]
    results = {}
    for variant, expected in variants:
        world = make_world(variant, replacement="alt-version-29" if variant=="renamed" else "reserve-alpha",
                           reserve_name="替换资源 Ω" if variant=="renamed" else "设备 D")
        scene = configure(world, variant)
        run = product.call("POST", f"/scenarios/{scene['id']}/runs", {})["id"]
        protocol.run = run
        protocol.begin = len(protocol.operations)
        protocol.generic_only = variant == "generic_only"
        product.step(run, "verify-" + variant)
        results[variant] = inspect(run, variant, expected)
        if variant == "renamed":
            assert "替换资源 Ω" in results[variant]["review"]["payload"]["review"]["conclusion"]
        if variant == "multiple":
            assert len(results[variant]["highlight"]["result"]["replacementAnalysis"]["candidates"])==2
    write_json("reverse-cases.json", results)
    ready_world = make_world("positive", world_title)
    protocol.run = None
    protocol.begin = len(protocol.operations)
    protocol.generic_only = False
    config = review / "vite-preview.mjs"
    config.write_text("export default " + json.dumps({
        "root":str(root/"frontend"),"preview":{"host":"127.0.0.1","port":30183,"strictPort":True,
        "proxy":{"/api":service}}}), encoding="utf-8")
    preview=spawn(["node",str(root/"frontend/node_modules/vite/bin/vite.js"),"preview","--config",str(config)],
                  "preview.log",root/"frontend")
    write_json("inputs.json", {"url":frontend,"worldId":ready_world["id"],"model":model,
                              "scenario":browser_scene,"goal":goal})
    captured = set()
    while preview.poll() is None and product.process.poll() is None and not (review/"stop-preview").exists():
        candidates = {item["id"] for item in product.call("GET","/scenarios") if item["name"] == browser_scene}
        runs = [run for run in product.call("GET","/runs")
                if run["scenarioId"] in candidates and run["status"]=="COMPLETED" and run["id"] not in captured]
        for run in runs:
            journal = product.call("GET", f"/runs/{run['id']}/events")
            if not any(e["eventType"]=="OBJECTIVE_REVIEWED" for e in journal):
                continue
            data = inspect(run["id"], "positive", "SUPPORTED_CANDIDATES")
            assert "设备 D" in data["review"]["payload"]["review"]["conclusion"]
            assert set(data["highlight"]["entityIds"]) == {subject, "workflow", "reserve-alpha"}
            assert set(data["highlight"]["relationIds"]) == {"explicit-ability", "service-dependency"}
            write_json("positive.json", data)
            write_json("protocol-operations.json", protocol.operations)
            captured.add(run["id"])
            protocol.begin = len(protocol.operations)
        time.sleep(.35)
finally:
    if preview is not None and preview.poll() is None:
        preview.terminate()
    product.close()
    protocol.close()
'''
exec(compile(bootstrap + body, str(Path(__file__)), "exec"))
