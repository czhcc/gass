"""Run four actual business reports against an isolated GASS instance."""
from pathlib import Path

root = Path.cwd()
launcher = root / "docs/development/acceptance/stage-07/7b/fixtures/scheme-product.py"
driver = launcher.read_text(encoding="utf-8")
driver = driver.replace("30187", "30197").replace("30387", "30397")
# The 7B launcher replaces the earlier 7A ports; keep those source literals intact.
driver = driver.replace("GASS_7B_SCHEME_RUN", "GASS_7D_REPORT_RUN").replace("7b-review", "7d-review")
body = r'''
    def report(run, coordinate=None, status=200):
        route = f"/runs/{run}/business-report"
        if coordinate is not None:
            route += "?sequence="+str(coordinate)
        return product.call("GET", route, status=status)

    def path_run():
        graph = product.call("POST", "/examples/information-leak", {})
        demo = EvidenceProtocol()
        try:
            config = product.call("POST", "/models", {
                "name":"路径研判本地协议", "baseUrl":demo.origin+"/v1", "modelName":"local", "temperature":0,
                "maxTokens":4096, "timeoutSeconds":15, "concurrency":1})["id"]
            aim="Rank paths from document_f by count of PERSON within the current authorized run graph."
            ids=[e["id"] for e in graph["entities"]]
            role={"goal":aim,"modelId":config,"allowedActions":[],"visibleEntityIds":ids,"maxDecisions":6}
            scene=product.call("POST","/scenarios",{
                "name":"7D 信息路径业务报告", "objective":aim,"worldId":graph["id"],"maxSteps":1,"maxEvents":180,
                "agents":[{**role,"id":"master","name":"Master","runtime":{"role":"MASTER","toolName":"coordinate",
                    "description":"Coordinate work","tools":["reader"]}},
                    {**role,"id":"reader","name":"Reader","runtime":{"role":"QUERY","toolName":"reader",
                    "description":"Read the graph","tools":["graph_path"]}}],
                "team":{"rootAgentId":"master","maxDelegationsPerRound":4,"maxActionsPerRound":2,
                    "inputActions":{},"conditions":[],"mockRules":[]}})
            run=product.call("POST",f"/scenarios/{scene['id']}/runs",{})["id"]
            demo.script(product,run,"paths",[
                ("reader",{"goal":aim}),("graph_query",{"tool":"graph_path","arguments":{
                    "from":"document_f","rankByType":"PERSON","maxDepth":6,"limit":10}}),
                (None,None),("generate_response",{"response":{"summary":"Recorded query.","findings":[],"nextTasks":[]}})])
            step_until_done(run,"path")
            before = journal(run)
            observation=report(run)
            finding=next(f for f in observation["facts"] if f["kind"]=="PATHS")
            assert finding["paths"]["maximum"] == 2 and finding["paths"]["ties"] == 2
            assert len(finding["paths"]["rows"]) == 2 and "EXTERNAL_COVERAGE_UNPROVEN" in finding["limits"]
            assert not any(f["kind"].startswith("ACTION_") for f in observation["facts"])
            assert observation["followups"]==[] and journal(run)==before
            return run, observation, demo.operations
        finally:
            demo.close()

    def bank_run():
        example = product.call("POST", "/examples/bank-transfer", {})
        accounts = [e for e in example["entities"] if e["id"] in ("account_a","account_b")]
        bank = product.call("POST","/worlds",{
            **{k:v for k,v in example.items() if k not in ("id","version","entities","relations","name")},
            "name":"7D 多币种独立演示账本","version":0,"relations":[],
            "entities":[*accounts,*[{**a,"id":a["id"]+"_usd","name":a["name"]+" · USD",
                "properties":{**a["properties"],"currency":"USD"}} for a in accounts]]
        })
        ids=[a["id"] for a in bank["entities"]]
        def role(id, kind, allowed):
            return {"id":id,"name":id,"goal":"Authorized bank observation","modelId":model,
                    "maxDecisions":2,"visibleEntityIds":ids,"allowedActions":allowed,
                    "runtime":{"role":kind,"toolName":id,"description":id,"tools":[]}}
        scene=product.call("POST","/scenarios",{"name":"7D 多币种模拟与转账记录","worldId":bank["id"],
            "maxSteps":1,"maxEvents":200,"agents":[role("lead","MASTER",[]),role("operator","MANUAL",["TRANSFER"])],
            "team":{"rootAgentId":"lead","maxDelegationsPerRound":1,"maxActionsPerRound":1,"mockRules":[],
                    "conditions":[],"inputActions":{}},
            "scheduling":{"contractVersion":1,"mode":"EVENT_DRIVEN","timeUnit":"TICK"},
            "evaluationPolicy":{"mode":"TEXT_ONLY","completionMode":"HORIZON","horizonSimulationTime":1}})
        contract={"revision":0,"objective":"分析模拟账户的分币种资金变化及实际转账。","mode":"ANALYSIS",
            "scope":"SELECTED_OBJECTS","subjectIds":ids,"schemes":[],"tick":1,
            "definitions":[{"id":"balance","revision":0,"name":"分币种余额总额","entityType":"BANK_ACCOUNT",
                "aggregate":"SUM","observation":"SNAPSHOT","field":"balanceMinor","groupBy":"currency",
                "unit":"MINOR","missingPolicy":"UNKNOWN","scale":0,"direction":"OBSERVE"}],
            "criteria":[],
            "limits":"分别核对各币种最小货币单位。"}
        validated=product.call("PUT",f"/scenarios/{scene['id']}/business-evaluation",contract)
        assert not validated["issues"], validated
        run=product.call("POST",f"/scenarios/{scene['id']}/runs?evaluationRevision=1",{})["id"]
        control=product.call("GET",f"/runs/{run}/state")
        for version,currency,suffix,amount in [(0,"CNY","","0.01"),(1,"USD","_usd","2.25")]:
            product.call("POST",f"/runs/{run}/actions",{"agentId":"operator","expectedVersion":version,
                "decision":{"actionType":"TRANSFER","targetKind":"ENTITY","targetId":"account_b"+suffix,
                    "parameters":{"sourceId":"account_a"+suffix,"amount":amount,"currency":currency},
                    "reason":"Independently fixed same-currency transfer"}},key="transfer-"+currency)
        final=step_until_done(run,"bank")
        output=report(run)
        assert len([f for f in output["facts"] if f["kind"]=="ACTION_ACCEPTED"])==2
        assert {m["group"] for m in output["evaluation"]["values"]}=={"CNY","USD"},output["evaluation"]
        sums=lambda frame:{c:sum(e["properties"]["balanceMinor"] for e in frame["entities"]
            if e["type"]=="BANK_ACCOUNT" and e["properties"]["currency"]==c) for c in ("CNY","USD")}
        assert sums(final)==sums(control)
        assert {m["group"]:int(m["value"]) for m in output["evaluation"]["values"]}==sums(control)
        assert output["followups"]==[]
        return run,output,sums(control)

    before=[journal(device_results["parent"]),journal(device_results["pair"]["scheme"])]
    model_count=(len(protocol.operations),len(protocol.mcp))
    parent_report=report(device_results["parent"])
    historical_parent=report(device_results["parent"],device_results["pair"]["cut"])
    device_control=report(device_results["pair"]["control"])
    device_scheme=report(device_results["pair"]["scheme"])
    assert parent_report["followups"][0]["schemeCriteria"]=="CRITERIA_MET",parent_report["followups"]
    assert parent_report["followups"][0]["controlCriteria"]=="CRITERIA_NOT_MET"
    assert historical_parent["followups"]==[]
    assert [f["discovery"] for f in parent_report["facts"] if f["kind"]=="CANDIDATE"]==[
        f["discovery"] for f in historical_parent["facts"] if f["kind"]=="CANDIDATE"]
    effects=[f for f in device_scheme["facts"] if f["kind"]=="STATE_CHANGE"]
    assert any(f["receipt"] and f["cause"] and any(c["after"]=="RUNNING" for c in f["changes"]) for f in effects),effects
    assert {obj["id"] for obj in device_scheme["remaining"]}=={"upstream","service-main"}
    assert before==[journal(device_results["parent"]),journal(device_results["pair"]["scheme"])]
    assert model_count==(len(protocol.operations),len(protocol.mcp))
    propagation_reports=[report(run) for run in propagation_results["runs"]+[propagation_results["pending"]]]
    statuses=[r["evaluation"]["status"] for r in propagation_reports]
    assert statuses[-1]=="NOT_REACHED",statuses
    assert any(f["kind"]=="ACTION_REJECTED" for f in propagation_reports[3]["facts"])
    branch_b=propagation_reports[2]
    fallback=next(f for f in branch_b["facts"] if f["kind"]=="STATE_CHANGE" and
        any(c["object"]=="d" and c["field"]=="properties.affected" for c in f["changes"]))
    referenced=next(f for f in branch_b["facts"] if f["point"]==fallback["cause"])
    assert any(c["object"]=="c" and c["field"]=="properties.affected" for c in referenced["changes"])
    path_id,paths,path_calls=path_run()
    bank_id,bank,balances=bank_run()
    write_json("business-reports.json",{"deviceDiscovery":parent_report,"deviceHistorical":historical_parent,
        "deviceControl":device_control,"deviceScheme":device_scheme,"propagation":propagation_reports,
        "path":paths,"bank":bank,"pathLocalProtocol":path_calls,"independentBalances":balances})
'''
driver = driver.replace("    preview_config=review", body + "\n    preview_config=review", 1)
driver = driver.replace('"pending":propagation_results["pending"]}', '"pending":propagation_results["pending"],"path":path_id,"bank":bank_id}', 1)
exec(compile(driver, str(launcher), "exec"))
