"""Exercise the frozen device closed loop through the packaged application."""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from threading import Event
from urllib.error import URLError

from importlib.util import module_from_spec, spec_from_file_location


ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "docs/development/acceptance/stage-06"
ORACLE_PATH = STAGE / "business-contract-precheck/device-scenario.json"
ORACLE = json.loads(ORACLE_PATH.read_text(encoding="utf-8"))
AUTHORITY = ORACLE["authority"]
SOURCE = ORACLE["externalSource"]
PROVIDER = SOURCE["providerId"]
ACTIVATION = "ACTIVATE_BACKUP_D"
MASTER = AUTHORITY["taskMaster"]
LOCAL = AUTHORITY["queryWorker"]
READER = AUTHORITY["externalQueryWorker"]
ACTOR = AUTHORITY["actionWorker"]
OBSERVATION = ORACLE["clockAndEvaluation"]["scheduledObservation"]
QUERY = {"operation": "GET_ENTITY", "selector": SOURCE["externalIdentity"], "depth": 0, "limit": 1}
D = "kg_" + hashlib.sha256(json.dumps(
    ["node", PROVIDER, SOURCE["externalIdentity"]], separators=(",", ":")).encode()).hexdigest()
CHECKPOINTS = {row["id"]: row for row in ORACLE["checkpoints"]}


def load(name, filename):
    spec = spec_from_file_location(name, Path(__file__).with_name(filename))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


APPROVAL = load("approval_recovery", "approval-recovery.py")
JVM = APPROVAL.helpers()


class Protocol(APPROVAL.LocalProtocols):
    def __init__(self):
        super().__init__()
        self.commands = deque()
        self.operations = []
        self.mode = "initial"
        self.reached = None
        self.wait_after_action = None
        self.wait_before_action = None
        self.violations = []
        self.browser_evaluation = False

    def script(self, product, run, mode, commands):
        assert not self.commands, self.commands
        self.product, self.run, self.mode = product, run, mode
        self.commands.extend(commands)

    def model_reply(self, query):
        configured = {tool["function"]["name"] for tool in query.get("tools", [])}
        if self.browser_evaluation and not self.commands and self.mode == "activate" and "local_query" in configured:
            assert self.product.checkpoint(self.run)["time"] == 3
            evaluate_script(self, self.product, self.run)
        # The engine's final explanatory review is separate from the proven result.
        if self.mode == "evaluation" and not configured.intersection({"local_query", "graph_query", "complete_objective"}):
            token = self.observation()
            text = {"conclusion": "The persisted observation establishes C's committed status.",
                    "history": "Read the recorded scope at T3.", "finalState": "See the local proof result.",
                    "evidenceSequences": [token], "limitations": "Only the authorized simulation graph."}
            if "generate_response" in configured:
                return self.reply("generate_response", {"response": text})
            return self.reply(None, None, json.dumps(text))
        if not self.commands:
            self.violations.append(("unexpected model call", self.mode, sorted(configured)))
            raise AssertionError(self.violations[-1])
        tool, arguments = self.commands.popleft()
        if tool and tool not in configured:
            self.violations.append(("tool not exposed in approved context", tool, sorted(configured)))
            raise AssertionError(self.violations[-1])
        if callable(arguments):
            arguments = arguments()
        if self.wait_before_action and self.mode == "activate" and tool == "submit_activate_backup_d":
            self.reached.set()
            self.wait_before_action.wait(30)
        if self.wait_after_action and self.mode == "activate" and tool is None:
            rows = self.product.checkpoint(self.run)["receipts"]
            if any(item["action"] == ACTIVATION for item in rows):
                self.reached.set()
                self.wait_after_action.wait(30)
        return self.reply(tool, arguments)

    def reply(self, tool, arguments, content="Tool results recorded."):
        self.number += 1
        self.operations.append({"run": self.run, "phase": self.mode, "name": tool, "arguments": arguments})
        message = {"role": "assistant", "content": content if not tool else None}
        if tool:
            message["tool_calls"] = [{"id": f"device-{self.number}", "type": "function",
                                      "function": {"name": tool, "arguments": json.dumps(arguments)}}]
        return {"id": f"device-{self.number}", "object": "chat.completion", "created": 1, "model": "local",
                "choices": [{"index": 0, "finish_reason": "tool_calls" if tool else "stop", "message": message}]}

    def candidate(self):
        pending = self.product.checkpoint(self.run)
        return APPROVAL.single_event(pending, "EXTERNAL_GRAPH_QUERY")["payload"]["candidateId"]

    def observation(self):
        return next(item["sequence"] for item in reversed(self.product.checkpoint(self.run)["events"])
                    if item["eventType"] == "GRAPH_QUERY_RESULT" and item["simulationTime"] == 3)

    def mcp_reply(self, query):
        method = query["method"]
        self.mcp.append({"method": method, "arguments": query.get("params", {}).get("arguments")})
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}}
        elif method == "tools/list":
            result = {"tools": [{"name": "readonly_device_expansion", "annotations": {"readOnlyHint": True}}]}
        elif method == "tools/call":
            assert query["params"] == {
                "name": "readonly_device_expansion", "arguments": {"selector": "backup-D", "depth": 0, "limit": 1}}
            relation = SOURCE["relation"]
            result = {"structuredContent": {
                "sourceVersion": SOURCE["dataRevision"], "fetchedAt": "2026-01-01T00:00:00Z",
                "coverage": {"queryScope": "backup-D-and-link", "completeness": SOURCE["coverageAfterImport"],
                             "truncated": False, "hasMore": False},
                "entities": [{"externalId": SOURCE["externalIdentity"], "type": "device", "name": SOURCE["name"],
                              "properties": {"status": SOURCE["status"]}}],
                "relations": [{"externalId": relation["id"], "type": "backup_for", "sourceId": relation["sourceId"],
                               "targetId": relation["targetId"], "properties": {}}]}}
        else:
            self.violations.append(("unexpected MCP request", method))
            raise AssertionError(self.violations[-1])
        return {"jsonrpc": "2.0", "id": query["id"], "result": result}

    def config(self):
        return {"sources": [{"providerCode": PROVIDER, "endpoint": self.origin + "/mcp",
                             "readOnlyTools": {"GET_ENTITY": "readonly_device_expansion"},
                             "timeoutMilliseconds": 3000, "maximumBytes": 262144}]}


def seed(product, protocol):
    model = product.call("POST", "/models", {
        "name": "Frozen device deterministic local model", "baseUrl": protocol.origin + "/v1", "modelName": "local",
        "temperature": 0, "maxTokens": 4096, "timeoutSeconds": 20, "concurrency": 1})["id"]
    transitions = {
        "DEVICE": [("FAIL_A", "UP", "DOWN"), (ACTIVATION, "STANDBY", "ACTIVE")],
        "SYSTEM": [("FAIL_B", "UP", "DOWN")],
        "PROCESS": [("SETTLE_C", "RUNNING", "STOPPED"), ("RESTORE_C", "STOPPED", "RUNNING")],
    }
    world = product.call("POST", "/worlds", {
        "name": ORACLE["fixtureId"], "domainCode": "information", "entityTypes": list(transitions),
        "relationTypes": ["DEPENDS", "BACKUP_FOR"], "version": 0,
        "entities": [{"id": item["id"], "type": item["kind"], "name": item["name"],
                      "properties": {"status": item["status"]}} for item in ORACLE["initial"]["objects"]],
        "relations": [{"id": item["id"], "sourceId": item["sourceId"], "targetId": item["targetId"],
                       "relationType": "DEPENDS", "enabled": True, "evidence": "SIMULATED", "properties": {}}
                      for item in ORACLE["initial"]["relations"]],
        "ontology": {"version": 3, "types": [
            {"targetKind": "ENTITY", "type": kind, "actions": [JVM.action(*transition) for transition in actions]}
            for kind, actions in transitions.items()]}})["id"]
    rules = {}
    independent_rules = {row["id"]: row for row in ORACLE["rules"]}

    def publish(name, kind, condition, scope, action=None, target=None, target_kind=None, external=False):
        oracle = independent_rules[name]
        grant = {"visibleEntityIds": scope, "targetTypes": [target_kind] if action else [],
                 "allowedActions": [action] if action else [ACTIVATION]}
        if external:
            grant["externalIds"] = {PROVIDER: [SOURCE["externalIdentity"]]}
        request = {
            "worldId": world, "name": name, "scope": "WORLD", "priority": oracle.get("priority", 10),
            "trigger": {"eventType": "PROPERTY_CHANGED", "objectType": kind, "property": "status"},
            "conditionExpression": condition, "grant": grant,
            "actions": [{"actionType": action, "targetType": target_kind, "targetExpression": target,
                         "parameterExpressions": {}, "delayExpression": str(oracle["delay"])}] if action else [],
        }
        if not action:
            request.update({"responseType": "REQUEST_AGENT", "agentRequest": {
                "targetAgentId": MASTER, "objective": "Investigate the service loss and available backup",
                "scopeIds": scope, "allowedActions": [ACTIVATION], "delayTicks": oracle["delay"],
                "externalIds": {PROVIDER: [SOURCE["externalIdentity"]]}}})
        rule = product.call("POST", "/rules", request)["id"]
        saved = product.call("POST", f"/rules/{rule}/publish", {})
        assert saved["revision"] == oracle["revision"], saved
        rules[name] = rule

    publish("propagate-b", "DEVICE", "event.objectId == 'A' && event.newValue == 'DOWN'", ["A", "B"],
            "FAIL_B", "relations.filter(r, r.enabled && r.sourceId == event.objectId && r.relationType == 'DEPENDS').map(r, r.targetId)", "SYSTEM")
    publish("request-backup", "SYSTEM", "event.objectId == 'B' && event.newValue == 'DOWN' && "
            "relations.exists(r, r.enabled && r.sourceId == 'A' && r.targetId == event.objectId)", ["A", "B", "C"])
    publish("settle-c", "SYSTEM", "event.objectId == 'B' && event.newValue == 'DOWN'", ["B", "C"],
            "SETTLE_C", "relations.filter(r, r.enabled && r.sourceId == event.objectId && r.relationType == 'DEPENDS').map(r, r.targetId)", "PROCESS")
    publish("restore-c", "DEVICE", "event.newValue == 'ACTIVE'", ["C"], "RESTORE_C",
            "relations.filter(r, r.enabled && r.sourceId == event.objectId && r.relationType == 'BACKUP_FOR').map(r, r.targetId)", "PROCESS", external=True)

    def role(id, kind, tool, scope, actions, tools):
        return {"id": id, "name": id, "goal": "Read or act only within the frozen authority.", "modelId": model,
                "maxDecisions": 20, "visibleEntityIds": scope, "allowedActions": actions,
                "runtime": {"role": kind, "toolName": tool, "description": tool, "tools": tools}}

    scenario = {
        "name": "Frozen device dependency closed loop", "worldId": world, "maxSteps": 10, "maxEvents": 600,
        "scheduling": {"contractVersion": 1, "mode": "EVENT_DRIVEN", "timeUnit": "TICK", "maxWorkPerTime": 50},
        "evaluationPolicy": {"mode": "TEXT_ONLY", "objectiveScope": "RUN_GRAPH",
                             "completionMode": "HORIZON", "horizonSimulationTime": OBSERVATION["time"]},
        "objective": "At tick 3, observe C in the current authorized run graph.",
        "agents": [
            role(MASTER, "MASTER", "coordinate", ["A", "B", "C", "E"], [],
                 [LOCAL, READER, ACTOR, AUTHORITY["operator"], AUTHORITY["unauthorizedControl"]]),
            role(LOCAL, "QUERY", "local_query", AUTHORITY["queryWorkerScope"], [], ["graph_subgraph", "graph_get_entity"]),
            role(READER, "QUERY", "provider_query", ["C"], [], ["graph_get_entity"]),
            role(ACTOR, "ACTION", "activate", ["C"], [ACTIVATION], ["graph_subgraph"]),
            role(AUTHORITY["operator"], "ACTION", "fault", ["A"], ["FAIL_A"], ["graph_metrics"]),
            role(AUTHORITY["unauthorizedControl"], "QUERY", "unrelated", ["E"], [], ["graph_subgraph"]),
        ],
        "team": {"rootAgentId": MASTER, "maxDelegationsPerRound": 5, "maxActionsPerRound": 4,
                 "inputActions": {OBSERVATION["eventType"]: []}, "conditions": [], "mockRules": []},
        "ruleIds": list(rules.values()),
        "expansionPolicy": {"operators": [AUTHORITY["operator"]], "maxCalls": 24, "maxDepth": 2, "maxEntitiesPerCall": 50,
                            "maxRelationsPerCall": 100, "maxTotalImported": 50, "sources": {PROVIDER: {
            "initialIdentities": {"entities": {"process-C": "C"}, "relations": {}},
            "readersByExternalId": {"backup-D": [MASTER, READER, ACTOR], "process-C": [MASTER, READER]},
            "actionRolesByExternalId": {"backup-D": [ACTOR]},
            "workerQueries": {READER: [QUERY]},
            "mapping": {"providerCode": PROVIDER, "revision": 1,
                        "entities": {"device": {"internalType": "DEVICE", "fields": {
                            "status": {"internalName": "status", "unit": "VALUE"}}}},
                        "relations": {"backup_for": {"internalType": "BACKUP_FOR", "reverse": False, "fields": {}}}},
        }}},
    }
    active = product.call("POST", "/scenarios", scenario)["id"]
    from copy import deepcopy
    pure = deepcopy(scenario)
    del pure["expansionPolicy"]
    del pure["objective"]
    pure["name"] = "Frozen device pure ECA control"
    pure["ruleIds"] = [rules["propagate-b"], rules["settle-c"]]
    pure["evaluationPolicy"] = {"mode": "CONDITIONS", "completionMode": "HORIZON", "horizonSimulationTime": 3}
    pure["team"]["conditions"] = [{"id": "C-stopped", "nameZh": "C stopped", "nameEn": "C stopped",
                                 "expression": "entities.exists(e, e.id == 'C' && e.properties.status == 'STOPPED')"},
                                {"id": "no-action-required", "nameZh": "No unhandled input", "nameEn": "No unhandled input",
                                 "expression": "metrics.unhandledInputs == 0", "evidenceExpression": "metrics.unhandledInputs"}]
    no_model = product.call("POST", "/scenarios", pure)["id"]
    return {"world": world, "active": active, "pure": no_model, "rules": rules}


def checkpoint(product, run, stage):
    actual = product.checkpoint(run)
    expected = CHECKPOINTS[stage]
    names = {("D" if item["id"] == D else item["id"]): item["properties"]["status"] for item in actual["state"]}
    assert (actual["time"], actual["version"], names) == (
        expected["time"], expected["version"], expected["statuses"]), (stage, actual, names)
    return actual


def start(product, scene):
    run = product.call("POST", f"/scenarios/{scene}/runs", {})["id"]
    checkpoint(product, run, "initial")
    product.call("POST", f"/runs/{run}/inject", {
        "eventType": OBSERVATION["eventType"], "targetId": OBSERVATION["target"],
        "simulationTime": OBSERVATION["time"], "parameters": {}}, key="fixture-t3-evaluation", status=204)
    fault = {"agentId": AUTHORITY["operator"], "expectedVersion": 0, "decision": {
        "actionType": "FAIL_A", "targetKind": "ENTITY", "targetId": "A", "parameters": {}, "reason": "T0 fault"}}
    receipt = product.call("POST", f"/runs/{run}/actions", fault, key="s6-device-fault-a")
    assert product.call("POST", f"/runs/{run}/actions", fault, key="s6-device-fault-a") == receipt
    checkpoint(product, run, "fault")
    return run


def settling(product, run, label, goal):
    for step in range(8):
        if goal():
            return
        product.step(run, f"{label}-{step}")
    assert goal(), (label, product.checkpoint(run))


def wait_for_approval(product, run, protocol):
    protocol.script(product, run, "waiting-approval", [
        ("local_query", {"goal": ORACLE["mock"]["taskGoals"][LOCAL]}),
        ("graph_query", {"tool": "graph_subgraph", "arguments": {}}), (None, None),
        ("provider_query", {"goal": ORACLE["mock"]["taskGoals"][READER]}),
        ("external_graph_query", {"provider": PROVIDER, **QUERY}),
        ("world_request_import", lambda: {"candidateId": protocol.candidate()}),
        (None, None), ("generate_response", {"response": APPROVAL.REPORT}),
    ])
    settling(product, run, "request", lambda: product.call("GET", f"/runs/{run}/workbench")["awaitingKnowledgeApproval"])
    assert not protocol.commands, protocol.commands
    state = checkpoint(product, run, "wait")
    assert len(state["requests"]) == 1 and state["requests"][0]["status"] == "WAITING_INPUT"
    assert [(item["action"], item["simulationTime"]) for item in state["receipts"]] == [("FAIL_A", 0), ("FAIL_B", 1)]
    source = APPROVAL.single_event(state, "REASONING_REQUEST_ENQUEUED")
    ref = source["payload"]["causeEventRef"]
    assert ref["runId"] == run and source["simulationTime"] == 1
    trigger = next(item for item in state["events"] if item["sequence"] == ref["sequence"])
    assert trigger["eventType"] == "WORLD_STATE_CHANGED" and trigger["payload"]["outputVersion"] == 2
    local = APPROVAL.single_event(state, "GRAPH_QUERY_RESULT")
    assert set(local["payload"]["scopeIds"]) == {"A", "B", "C"} and local["simulationTime"] == 1
    approval = APPROVAL.single_event(state, "KNOWLEDGE_APPROVAL_REQUESTED")
    return state, approval["payload"]["candidateId"]


def approve(product, run, candidate):
    before = product.call("GET", f"/runs/{run}/scheduling")["work"]
    preview = product.call("GET", f"/runs/{run}/knowledge/candidates/{candidate}/preview")
    assert preview["batch"]["coverage"]["completeness"] == "PARTIAL"
    request = {"candidateId": candidate}
    reply = product.call("POST", f"/runs/{run}/knowledge/imports", request)
    assert product.call("POST", f"/runs/{run}/knowledge/imports", request) == reply
    assert product.call("GET", f"/runs/{run}/scheduling")["work"] == before
    state = checkpoint(product, run, "approved")
    imported = APPROVAL.single_event(state, "WORLD_EXPANDED")
    assert imported["simulationTime"] == 1 and imported["payload"]["version"] == 3
    assert len(state["receipts"]) == 2
    origin = product.call("GET", f"/runs/{run}/knowledge/provenance?objectId={D}")
    assert origin[0]["origin"] == "EXTERNAL" and origin[0]["sourceVersion"] == SOURCE["dataRevision"]
    return state, imported["sequence"]


def activation_script(protocol, product, run):
    protocol.script(product, run, "activate", [
        ("activate", {"goal": ORACLE["mock"]["taskGoals"][ACTOR]}),
        ("graph_query", {"tool": "graph_subgraph", "arguments": {}}),
        ("submit_activate_backup_d", {"targetId": D, "expectedVersion": 3, "parameters": {}, "reason": "Enable approved backup D"}),
        (None, None), ("generate_response", {"response": APPROVAL.REPORT}),
    ])


def settle_request(product, run, protocol, activate):
    if activate:
        activation_script(protocol, product, run)
    else:
        protocol.script(product, run, "skip-intervention", [("generate_response", {"response": APPROVAL.REPORT})])
    settling(product, run, "settle-request",
             lambda: product.call("GET", f"/runs/{run}/reasoning-requests")[0]["status"] == "COMPLETED")
    assert not protocol.commands, protocol.commands
    return checkpoint(product, run, "activated" if activate else "approved")


def evaluate_script(protocol, product, run):
    protocol.script(product, run, "evaluation", [
        ("local_query", {"goal": "Observe committed C at T3"}),
        ("graph_query", {"tool": "graph_get_entity", "arguments": {"entityId": "C"}}),
        (None, None),
        ("complete_objective", lambda: {"summary": "Report the observed local service status of C.",
                                        "evidenceSequences": [protocol.observation()]}),
    ])


def evaluate(product, run, protocol, stage):
    evaluate_script(protocol, product, run)
    settling(product, run, "evaluate", lambda: product.call("GET", f"/runs/{run}")["status"] == "COMPLETED")
    assert not protocol.commands, protocol.commands
    result = checkpoint(product, run, stage)
    proof = APPROVAL.single_event(result, "OBJECTIVE_COMPLETION_RECORDED")
    sequence = protocol.observation()
    assert proof["simulationTime"] == 3 and proof["payload"]["evidenceSequences"] == [sequence]
    observed = next(item for item in result["events"] if item["sequence"] == sequence)["payload"]["result"]
    assert observed["version"] == result["version"] and observed["evidenceScope"] == "AUTHORIZED_RUN_GRAPH"
    assert [(item["id"], item["properties"]["status"]) for item in observed["entities"]] == [
        ("C", CHECKPOINTS[stage]["statuses"]["C"])]
    evaluation = APPROVAL.single_event(result, "SCENARIO_EVALUATED")
    assert evaluation["simulationTime"] == 3 and evaluation["payload"]["objectiveStatus"] == "ANSWERED"
    assert evaluation["payload"]["outcome"]["result"] == "NO_CONDITIONS"
    review = APPROVAL.single_event(result, "OBJECTIVE_REVIEWED")
    assert review["payload"]["status"] == "AVAILABLE"
    assert review["payload"]["review"]["evidenceSequences"] == [proof["sequence"]]
    return result


def fork(product, run, sequence, label):
    return product.call("POST", f"/runs/{run}/fork", {"sequence": sequence, "label": label}, key=label)["id"]


def rule_read_ceiling(product, scenes, protocol):
    scenario = json.loads(product.rows("SELECT definition_json FROM scenario WHERE id=?", (scenes["active"],))[0][0])
    scenario.update(id=None, name="Explicit external rule read boundary")
    trial = {
        "worldId": scenes["world"], "name": "Negative control for rule write ceiling",
        "scope": "WORLD", "priority": 30,
        "trigger": {"eventType": "PROPERTY_CHANGED", "objectType": "DEVICE", "property": "status"},
        "conditionExpression": "event.newValue == 'ACTIVE'",
        "grant": {"visibleEntityIds": ["C"], "targetTypes": ["DEVICE"], "allowedActions": [ACTIVATION],
                  "externalIds": {PROVIDER: [SOURCE["externalIdentity"]]}},
        "actions": [{"actionType": ACTIVATION, "targetType": "DEVICE", "targetExpression": "event.objectId",
                     "parameterExpressions": {}, "delayExpression": "1"}],
    }
    rule = product.call("POST", "/rules", trial)["id"]
    product.call("POST", f"/rules/{rule}/publish", {})
    scenario["ruleIds"] += [rule]
    missing = {key: value for key, value in scenario.items() if key != "expansionPolicy"}
    missing["ruleIds"] = [rule]
    denial = product.call("POST", "/scenarios", missing, status=400)
    assert "requires a frozen source policy" in denial["message"]
    variant = product.call("POST", "/scenarios", scenario)["id"]
    run = start(product, variant)
    _, candidate = wait_for_approval(product, run, protocol)
    approve(product, run, candidate)
    settle_request(product, run, protocol, True)
    evidence = evaluate(product, run, protocol, "protected")
    assert not any(item["eventType"] == "RULE_ACTION_SCHEDULED" and item["payload"].get("ruleId") == rule
                   for item in evidence["events"])
    attempted = [item for item in evidence["events"] if item["eventType"] == "RULE_MATCH_RECORDED"
                 and item["payload"].get("ruleId") == rule and item["payload"]["code"] == "RULE_EVALUATION_FAILED"]
    assert len(attempted) == 1 and attempted[0]["simulationTime"] == 1
    return {"rule": rule, "reservation": "no scheduled task", "withoutSourceStatus": 400,
            "negativeMatch": attempted[0], "final": evidence}


def approval_negative(product, scene, protocol, decision):
    run = start(product, scene)
    waiting, candidate = wait_for_approval(product, run, protocol)
    if decision == "REJECTED":
        product.call("POST", f"/runs/{run}/knowledge/candidates/{candidate}/reject", {})
    else:
        with sqlite3.connect(product.database) as db:
            db.execute("UPDATE simulation_knowledge_candidate SET created_at=0 WHERE run_id=? AND candidate_id=?",
                       (run, candidate))
    product.call("POST", f"/runs/{run}/knowledge/imports", {"candidateId": candidate}, status=409)
    protocol.script(product, run, "resolve " + decision, [("generate_response", {"response": APPROVAL.REPORT})])
    settling(product, run, "resolution", lambda: product.call(
        "GET", f"/runs/{run}/reasoning-requests")[0]["status"] == "COMPLETED")
    after = checkpoint(product, run, "wait")
    assert after["receipts"] == waiting["receipts"] and not protocol.commands
    event = APPROVAL.single_event(after, "KNOWLEDGE_APPROVAL_RESOLVED")
    assert event["payload"]["decision"] == decision and event["payload"]["candidateId"] == candidate
    assert all(item["eventType"] != "WORLD_EXPANDED" for item in after["events"])
    return after


def paused_or_cancelled(product, run, protocol, cancel=False):
    protocol.reached, protocol.wait_before_action = Event(), Event()
    activation_script(protocol, product, run)
    with ThreadPoolExecutor(max_workers=1) as pool:
        step = pool.submit(product.step, run, "interrupted-activation")
        try:
            assert protocol.reached.wait(20), "activation submission was not reached"
            before = checkpoint(product, run, "approved")
            command = "stop" if cancel else "pause"
            product.call("POST", f"/runs/{run}/{command}", {})
        finally:
            protocol.wait_before_action.set()
        step.result(timeout=20)
    protocol.wait_before_action = None
    protocol.commands.clear()
    interrupted = checkpoint(product, run, "approved")
    assert interrupted["receipts"] == before["receipts"]
    if cancel:
        assert product.call("GET", f"/runs/{run}")["status"] == "STOPPED"
        assert interrupted["requests"][0]["status"] == "CANCELLED"
        return {"beforeStop": before, "afterStop": interrupted}
    settle_request(product, run, protocol, True)
    return {"beforePause": before, "afterPause": interrupted, "resumed": evaluate(product, run, protocol, "protected")}


def restart_after_activation(product, run, protocol, java, jar, output):
    protocol.reached, protocol.wait_after_action = Event(), Event()
    activation_script(protocol, product, run)
    with ThreadPoolExecutor(max_workers=1) as pool:
        command = pool.submit(product.step, run, "crash-after-activation")
        try:
            assert protocol.reached.wait(20), "committed activation was not observed"
            first = checkpoint(product, run, "activated")
            assert first["requests"][0]["status"] == "RUNNING"
            assert [row["action"] for row in first["receipts"]] == [ACTIVATION]
            before_queue = product.call("GET", f"/runs/{run}/scheduling")["work"]
            identity = product.database.stat()
            product.close()
        finally:
            protocol.wait_after_action.set()
        try:
            command.result(timeout=15)
            raise AssertionError("interrupted HTTP request unexpectedly completed")
        except (OSError, URLError):
            pass
    protocol.commands.clear()
    protocol.wait_after_action = None
    resumed = JVM.Product(java, jar, output, 2)
    try:
        operator_login(resumed)
        stat = resumed.database.stat()
        assert (stat.st_dev, stat.st_ino) == (identity.st_dev, identity.st_ino)
        assert resumed.process.pid != product.process.pid
        second = checkpoint(resumed, run, "activated")
        assert second["receipts"] == first["receipts"]
        assert resumed.call("GET", f"/runs/{run}/scheduling")["work"] == before_queue
        protocol.script(resumed, run, "resume after committed activation",
                        [("generate_response", {"response": APPROVAL.REPORT})])
        settling(resumed, run, "crash-after-activation",
                 lambda: resumed.call("GET", f"/runs/{run}/reasoning-requests")[0]["status"] == "COMPLETED")
        assert not protocol.commands
        final = evaluate(resumed, run, protocol, "protected")
        assert len([receipt for receipt in final["receipts"] if receipt["action"] == ACTIVATION]) == 1
        return {"firstJvm": product.process.pid, "secondJvm": resumed.process.pid, "sameSqlite": True,
                "atCrash": first, "atReopen": second, "queueAtCrashAndReopen": before_queue, "final": final}
    finally:
        resumed.close()


def operator_login(product):
    username = AUTHORITY["operator"]
    with sqlite3.connect(product.database) as db:
        db.execute("INSERT OR IGNORE INTO user_account(username,password_hash) SELECT ?,password_hash "
                   "FROM user_account WHERE username='admin'", (username,))
    # The isolated default account exists only in this fresh fixture database.
    product.call("POST", "/auth/login", {"username": username, "password": "123456"})


def drive(java, jar, output, extended=False, browser=None, dist=None):
    protocol = Protocol()
    product = None
    try:
        provider = output / "provider.json"
        provider.write_text(json.dumps(protocol.config()), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(provider)
        product = JVM.Product(java, jar, output, 1)
        operator_login(product)
        scenes = seed(product, protocol)
        run = start(product, scenes["active"])
        waiting, candidate = wait_for_approval(product, run, protocol)
        approved, sequence = approve(product, run, candidate)
        left = fork(product, run, sequence, "protected")
        right = fork(product, run, sequence, "no intervention")
        pre_import = fork(product, run, waiting["events"][-1]["sequence"], "pre import coverage")
        assert product.call("GET", f"/runs/{pre_import}/knowledge/provenance?objectId={D}") == []
        assert product.call("GET", f"/runs/{left}/knowledge/provenance?objectId={D}")[0]["origin"] == "EXTERNAL"
        for branch in (left, right):
            baseline = checkpoint(product, branch, "approved")
            scheduling = product.call("GET", f"/runs/{branch}/scheduling")["work"]
            assert any(work["dueTime"] == 2 and work["type"] == "AUTO_ACTION" for work in scheduling)
            assert baseline["requests"][0]["requestId"] == approved["requests"][0]["requestId"]
            settle_request(product, branch, protocol, branch == left)
        protected = evaluate(product, left, protocol, "protected")
        skipped = evaluate(product, right, protocol, "skip-intervention")
        assert product.checkpoint(run) == approved
        assert [(row["action"], row["simulationTime"]) for row in protected["receipts"]] == [
            (ACTIVATION, 1), ("SETTLE_C", 2), ("RESTORE_C", 2)]
        assert [(row["action"], row["simulationTime"]) for row in skipped["receipts"]] == [("SETTLE_C", 2)]
        compared = product.call("GET", f"/runs/compare?left={left}&right={right}")
        assert compared["comparableDataBaseline"] is True
        assert {row["id"] for row in compared["entityDifferences"]} == {"C", D}
        different = product.call("GET", f"/runs/compare?left={left}&right={pre_import}")
        assert different["comparableDataBaseline"] is False
        control = start(product, scenes["pure"])
        model_and_mcp = (len(protocol.operations), len(protocol.mcp))
        settling(product, control, "pure", lambda: product.call("GET", f"/runs/{control}")["status"] == "COMPLETED")
        pure = checkpoint(product, control, "pure-eca")
        assert (len(protocol.operations), len(protocol.mcp)) == model_and_mcp
        assert product.call("GET", f"/runs/{control}/outcome")["result"] == "SUCCEEDED"
        more = {}
        if browser:
            browser_run = start(product, scenes["active"])
            _, browser_candidate = wait_for_approval(product, browser_run, protocol)
            protocol.browser_evaluation = True
            try:
                activation_script(protocol, product, browser_run)
                launcher = load("workbench_browser", "workbench-browser.py")
                more["browser"] = launcher.run_browser(product, JVM, dist, browser, output / "browser", {
                    "FIXTURE_RUN": browser_run, "FIXTURE_CONTROL": right, "FIXTURE_CANDIDATE": browser_candidate,
                    "FIXTURE_DEVICE": D, "FIXTURE_OTHER_KNOWLEDGE": pre_import,
                    "FIXTURE_SCREENSHOT": str(output / "browser" / "verdict.png")})
                more["browserRun"] = checkpoint(product, browser_run, "protected")
            finally:
                protocol.browser_evaluation = False
        if extended:
            more["ruleReadCeiling"] = rule_read_ceiling(product, scenes, protocol)
            more["rejected"] = approval_negative(product, scenes["active"], protocol, "REJECTED")
            more["expired"] = approval_negative(product, scenes["active"], protocol, "EXPIRED")
            paused = fork(product, run, sequence, "pause before backup activation")
            stopped = fork(product, run, sequence, "cancel before backup activation")
            fault = fork(product, run, sequence, "crash with committed activation")
            more["paused"] = paused_or_cancelled(product, paused, protocol)
            more["cancelled"] = paused_or_cancelled(product, stopped, protocol, cancel=True)
            more["restarted"] = restart_after_activation(product, fault, protocol, java, jar, output)
            for continued in (more["restarted"]["final"], more["paused"]["resumed"]):
                assert continued["state"] == protected["state"]
                assert [(row["action"], row["simulationTime"], row["outputVersion"]) for row in continued["receipts"]] == [
                    (row["action"], row["simulationTime"], row["outputVersion"]) for row in protected["receipts"]]
        assert not protocol.violations, protocol.violations
        return {"oracleSha256": hashlib.sha256(ORACLE_PATH.read_bytes()).hexdigest(), "registered": scenes,
                "operator": AUTHORITY["operator"],
                "waiting": waiting, "approved": approved, "protected": protected, "skipped": skipped,
                "comparison": compared, "differentCoverage": different, "pureEca": pure,
                "protocol": {"model": protocol.operations, "mcp": protocol.mcp}, **more}
    finally:
        if product:
            product.close()
        protocol.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--browser")
    parser.add_argument("--dist", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    if bool(args.browser) != bool(args.dist):
        parser.error("--browser and --dist must be supplied together")
    evidence = drive(args.java, args.jar.resolve(strict=True), output, args.extended, args.browser, args.dist)
    (output / "device-observations.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output / "device-observations.json")
