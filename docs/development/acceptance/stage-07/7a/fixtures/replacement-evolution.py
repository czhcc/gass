"""Exercise fault submission and ECA independently of the read-only proposal investigation."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import argparse
import http.cookiejar
import json
import urllib.request

parser = argparse.ArgumentParser()
parser.add_argument("workspace", type=Path)
args = parser.parse_args()
settings = dict(line.split(" ", 1) for line in (args.workspace / "access.local.txt").read_text(encoding="utf-8").splitlines())
inputs = json.loads((args.workspace / "inputs.json").read_text(encoding="utf-8"))
spec = spec_from_file_location("fixture", Path("docs/development/acceptance/stage-06/6a/fixtures/jvm-request-recovery.py"))
fixture = module_from_spec(spec)
spec.loader.exec_module(fixture)
product = fixture.Product.__new__(fixture.Product)
product.address = settings["URL"]
product.client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
product.call("POST", "/auth/login", {"username": settings["Username"], "password": settings["Password"]})

original = product.call("GET", f"/worlds/{inputs['worldId']}")
objects = original["entities"]
states = {"service-main": "UP", "workflow": "RUNNING"}
for item in objects:
    if item["id"] in states:
        item["properties"]["status"] = states[item["id"]]
definitions = original["ontology"]["types"]
for entry in definitions:
    if entry["type"] == "DEVICE":
        entry["actions"] = [fixture.action("FAIL_SERVICE", "UP", "DOWN")]
    elif entry["type"] == "PROCESS":
        entry["actions"] = [fixture.action("STOP_DEPENDENT", "RUNNING", "STOPPED")]
payload = {key: value for key, value in original.items() if key != "id"}
payload["name"] = "7A 设备故障与 ECA 传播实测"
world = product.call("POST", "/worlds", payload)
rule = product.call("POST", "/rules", {
    "worldId": world["id"], "name": "故障使直接依赖的流程停机", "scope": "WORLD", "priority": 10,
    "trigger": {"eventType": "PROPERTY_CHANGED", "objectType": "DEVICE", "property": "status"},
    "conditionExpression": "event.newValue == 'DOWN'",
    "grant": {"visibleEntityIds": ["service-main", "workflow"], "targetTypes": ["PROCESS"],
              "allowedActions": ["STOP_DEPENDENT"]},
    "actions": [{"actionType": "STOP_DEPENDENT", "targetType": "PROCESS",
                 "targetExpression": "relations.filter(r, r.enabled && r.targetId == event.objectId && r.relationType == 'DEPENDS_ON').map(r, r.sourceId)",
                 "parameterExpressions": {}, "delayExpression": "1"}],
})
revision = product.call("POST", f"/rules/{rule['id']}/publish", {})
model = product.call("POST", "/models/mock", {})["id"]
scene = product.call("POST", "/scenarios", {
    "name": "7A 设备 B 故障传播对照", "worldId": world["id"], "maxSteps": 3, "maxEvents": 100,
    "scheduling": {"contractVersion": 1, "mode": "EVENT_DRIVEN", "timeUnit": "TICK"},
    "ruleIds": [rule["id"]],
    "agents": [{"id": "operator","name": "模拟操作员","goal": "Only establish the independent fixture fault.",
                "modelId": model,"visibleEntityIds": [e["id"] for e in objects],
                "allowedActions": ["FAIL_SERVICE"],"maxDecisions": 1}],
})
run = product.call("POST", f"/scenarios/{scene['id']}/runs", {})["id"]
before = product.call("GET", f"/runs/{run}/state")
fault = product.call("POST", f"/runs/{run}/actions", {
    "agentId": "operator", "expectedVersion": 0,
    "decision": {"actionType": "FAIL_SERVICE", "targetId": "service-main", "parameters": {},
                 "reason": "独立测试注入故障", "targetKind": "ENTITY"},
}, key="fail-service-confirmed-by-fixture")
scheduled = product.step(run, "consume-failure-event")
after = product.step(run, "propagate-failure-to-dependents")
journal = product.call("GET", f"/runs/{run}/events")

def statuses(snapshot):
    return {entity["id"]: entity["properties"]["status"] for entity in snapshot["entities"]}

assert (before["simulationTime"], before["version"]) == (0, 0) and statuses(before) == {
    "upstream":"UP", "service-main":"UP", "workflow":"RUNNING", "reserve-alpha":"STANDBY", "unrelated":"UP"}
assert (fault["simulationTime"], fault["version"]) == (0, 1) and statuses(fault) == {
    **statuses(before), "service-main": "DOWN"}
assert scheduled["simulationTime"] == 0 and statuses(scheduled) == statuses(fault)
assert (after["simulationTime"], after["version"]) == (1, 2) and statuses(after) == {
    **statuses(fault), "workflow": "STOPPED"}
assert [e["payload"].get("actionType") for e in journal if e["eventType"] == "ACTION_ACCEPTED"] == [
    "FAIL_SERVICE", "STOP_DEPENDENT"]
rule_match = next(e for e in journal if e["eventType"] == "RULE_MATCH_RECORDED")
assert rule_match["payload"]["ruleId"] == rule["id"] and rule_match["payload"]["code"] == "MATCHED"
assert not any(e["eventType"] in ("AGENT_STARTED", "GRAPH_QUERY_RESULT") for e in journal)
result = {"run":run,"rule":revision,"before":before,"fault":fault,"after":after,"events":journal}
(args.workspace / "evolution.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",
                                               encoding="utf-8",newline="\n")
print(run)
