"""Content contracts for Stage 6 evidence. Captured observations precede assertions."""

import hashlib
import json
import re
from urllib.parse import urlsplit

import stage_gate as gate
from stage6_binding import CLAIM_CASES, CLAIM_EVENT, DEVICE_T3_CASES, DEVICE_T3_EVALUATION, device_lifecycle


DEVICE_PURE_RULE_CASES = frozenset({"e2e-n-deterministic-control", "s6-35-deterministic-rule-without-model"})


def verify_overall(result, review):
    status = result.get("status")
    gate.require(status in {"PASSED", "FAILED", "BLOCKED"}, "missing or invalid reviewer overall status")
    heading = r"^##[ \t]+(?:\d+\.[ \t]+)?(?:总体结论|Overall decision)[ \t]*$"
    headings = re.findall(heading, review, re.M | re.I)
    declared = re.findall(
        heading + r"\n[ \t\n]*(?:\*\*)?(PASSED|FAILED|BLOCKED)(?:\*\*)?(?=[ \t]*$|[，。,.])",
        review, re.M | re.I,
    )
    gate.require(len(headings) == len(declared) == 1 and declared[0] == status,
                 "Markdown and JSON overall decisions differ")
    gate.require(status == "PASSED", f"reviewer overall status is {status}", 2 if status == "BLOCKED" else 1)


def required_fields(value, names):
    return isinstance(value, dict) and set(names) <= value.keys()


def local_path(value):
    return isinstance(value, str) and value.startswith("/") and not value.startswith("//") and not urlsplit(value).netloc


def valid_ids(values, *, allow_empty=False):
    return (isinstance(values, list) and (allow_empty or bool(values))
            and all(isinstance(value, str) and value.strip() for value in values)
            and len(set(values)) == len(values))


def validate_browser(contract):
    gate.require(required_fields(contract, {"statePath", "httpPath", "ssePath", "event", "stateFields", "scenarios", "dom"})
                 and all(local_path(contract[key]) for key in ("statePath", "httpPath", "ssePath"))
                 and isinstance(contract["event"], str) and bool(contract["event"])
                 and valid_ids(contract["stateFields"]) and valid_ids(contract["scenarios"]),
                 "invalid approved browser evidence contract")
    dom = contract["dom"]
    gate.require(isinstance(dom, dict) and dom.keys() == set(contract["stateFields"])
                 and all(required_fields(entry, {"selector"}) and isinstance(entry["selector"], str)
                         and entry["selector"].strip() for entry in dom.values()),
                 "approved browser state fields require independent DOM selectors")


def validate_recovery(contract):
    gate.require(required_fields(contract, {"statePath", "faultPath", "faultPoint", "faultStatus", "receiptField",
                                           "before", "after", "preserveFields"})
                 and all(local_path(contract[key]) for key in ("statePath", "faultPath"))
                 and type(contract["faultStatus"]) is int and 400 <= contract["faultStatus"] < 600
                 and all(isinstance(contract[key], str) and contract[key] for key in ("faultPoint", "receiptField"))
                 and valid_ids(contract["before"], allow_empty=True)
                 and all(valid_ids(contract[key]) for key in ("after", "preserveFields"))
                 and set(contract["before"]) <= set(contract["after"])
                 and contract["receiptField"] in contract["preserveFields"], "invalid approved recovery evidence contract")


def validate_protocol(contract):
    gate.require(required_fields(contract, {"mode", "providerId", "endpoint", "protocol", "operations"}),
                 "missing approved live service contract", 2)
    endpoint = urlsplit(contract["endpoint"])
    gate.require(endpoint.scheme in {"http", "https"} and endpoint.hostname and endpoint.path
                 and not any((endpoint.username, endpoint.password, endpoint.fragment, endpoint.query))
                 and isinstance(contract["providerId"], str) and contract["providerId"].strip()
                 and valid_ids(contract["operations"]), "invalid approved live service endpoint or operations")
    if contract["mode"] == "REAL_LLM":
        contracts = {"OPENAI_CHAT": "chat/completions", "OPENAI_RESPONSES": "responses"}
        gate.require(contract["protocol"] in contracts and contract["operations"] == [contracts[contract["protocol"]]]
                     and isinstance(contract.get("model"), str) and contract["model"].strip(),
                     "invalid approved LLM protocol and model")
    else:
        gate.require(contract["mode"] == "REAL_MCP" and contract["protocol"] == "MCP_JSON_RPC"
                     and "initialize" in contract["operations"]
                     and any(op.startswith("tools/call:") and op.removeprefix("tools/call:") for op in contract["operations"])
                     and all(op in {"initialize", "tools/list"} or op.startswith("tools/call:") for op in contract["operations"]),
                     "invalid approved business MCP request scope")


def protocol_fingerprint(contract):
    return hashlib.sha256(json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def check_browser(contract, backend, state, network, scenarios, dom):
    validate_browser(contract)
    events = gate.index_by_id(network, "browser network observation")
    observed = gate.index_by_id(scenarios, "browser business scenario")
    gate.require(set(contract["scenarios"]) <= observed.keys(), "required browser scenarios did not execute", 2)
    fields = contract["stateFields"]
    gate.require(required_fields(state, fields), "missing independently sampled backend state", 2)
    expected = {field: state[field] for field in fields}
    for ident in contract["scenarios"]:
        case = observed[ident]
        http = events.get(case.get("httpRef"), {})
        sse = events.get(case.get("sseRef"), {})
        gate.require(http.get("kind") == "HTTP" and http.get("method") == "GET"
                     and http.get("address") == backend + contract["httpPath"] and http.get("status") == 200
                     and sse.get("kind") == "SSE" and sse.get("status") == 200
                     and sse.get("mimeType") == "text/event-stream"
                     and sse.get("address") == backend + contract["ssePath"] and sse.get("event") == contract["event"]
                     and isinstance(sse.get("eventId"), str) and sse["eventId"].strip()
                     and isinstance(sse.get("requestId"), str) and sse["requestId"].strip(),
                     f"browser case {ident} lacks required HTTP/SSE observations", 2)
        for observed_state in (http.get("body"), sse.get("data"), case.get("rendered"), dom):
            gate.require(required_fields(observed_state, fields), f"browser case {ident} lacks state reconciliation", 2)
            gate.require({field: observed_state[field] for field in fields} == expected,
                         f"browser case {ident} differs from managed backend state")
    return set(contract["scenarios"])


def check_recovery(contract, cycles):
    validate_recovery(contract)
    gate.require(len(cycles) == 2 and required_fields(cycles[0], {"before", "fault", "after"})
                 and required_fields(cycles[1], {"after"}), "missing actual fault or recovery snapshots", 2)
    before, fault, after = (cycles[0][key] for key in ("before", "fault", "after"))
    recovered = cycles[1]["after"]
    gate.require(required_fields(fault, {"status", "body"}) and required_fields(fault["body"], {"faultPoint", "rolledBack"}),
                 "fault injection response has no actual position and rollback outcome", 2)
    gate.require(fault["status"] == contract["faultStatus"] and fault["body"]["faultPoint"] == contract["faultPoint"]
                 and fault["body"]["rolledBack"] is True, "observed fault injection or rollback did not match")
    preserve = contract["preserveFields"]
    gate.require(all(required_fields(state, preserve) for state in (before, after, recovered)),
                 "missing application state or effect receipts", 2)
    gate.require(all(before[key] == after[key] for key in preserve), "fault modified durable application state")
    receipts = contract["receiptField"]
    for state, expected in [(before, contract["before"]), (after, contract["before"]), (recovered, contract["after"])]:
        observed = state[receipts]
        gate.require(valid_ids(observed, allow_empty=True) and sorted(observed) == sorted(expected),
                     "business effects were lost, duplicated or different from the approved recovery scenario")
    for field, expected in contract.get("recoveredFields", {}).items():
        gate.require(field in recovered and recovered[field] == expected, f"recovered state differs for {field}")


def protocol_operation(contract, request, response):
    if contract["mode"] == "REAL_LLM":
        if (request.get("model") != contract["model"] or response.get("model") != contract.get("responseModel", contract["model"])
                or not isinstance(response.get("id"), str) or not response["id"]):
            return None
        if contract["protocol"] == "OPENAI_CHAT":
            if not isinstance(request.get("messages"), list) or not request["messages"]:
                return None
            for choice in response.get("choices", []):
                message = choice.get("message", {})
                if message.get("role") == "assistant" and (message.get("content") or message.get("tool_calls")):
                    return "chat/completions"
        elif request.get("input") and any(
                (item.get("type") == "message" and item.get("role") == "assistant"
                 and any(part.get("text") for part in item.get("content", [])))
                or (item.get("type") == "function_call" and item.get("name"))
                for item in response.get("output", [])):
            return "responses"
        return None
    body = response.get("result", {})
    if (request.get("jsonrpc") != "2.0" or response.get("jsonrpc") != "2.0" or request.get("id") is None
            or request["id"] != response.get("id") or "error" in response or not isinstance(body, dict)):
        return None
    method = request.get("method")
    if method == "initialize" and body.get("protocolVersion") and isinstance(body.get("serverInfo"), dict) and body["serverInfo"].get("name"):
        return method
    if method == "tools/list" and isinstance(body.get("tools"), list) and any(tool.get("name") for tool in body["tools"]):
        return method
    if method == "tools/call" and body.get("isError", False) is False and isinstance(body.get("content"), list) \
            and any(item.get("type") and any(value for key, value in item.items() if key != "type")
                    for item in body["content"]):
        tool = request.get("params", {}).get("name")
        if tool:
            return f"{method}:{tool}"
    return None


def check_protocol(contract, transactions):
    validate_protocol(contract)
    operations = {}
    gate.require(isinstance(transactions, list) and transactions, "missing independently observed approved service transactions", 2)
    gate.require(all(required_fields(row, {"id"}) for row in transactions), "invalid independent protocol observation")
    for ident, transaction in gate.index_by_id(transactions, "protocol transaction").items():
        gate.require(transaction.get("endpoint") == contract["endpoint"] and transaction.get("method") == "POST"
                     and type(transaction.get("status")) is int and 200 <= transaction["status"] < 300
                     and isinstance(transaction.get("request"), dict) and isinstance(transaction.get("response"), dict),
                     "live service transaction was not executed through the approved protocol")
        operation = protocol_operation(contract, transaction["request"], transaction["response"])
        if operation:
            operations[ident] = operation
    gate.require(set(contract["operations"]) <= set(operations.values()),
                 "approved live protocol transactions or business operations are missing", 2)
    return set(operations)


def browser_slots(scenarios):
    gate.require(isinstance(scenarios, list) and scenarios, "missing approved browser scenes")
    slots = {}
    for ident, scene in gate.index_by_id(scenarios, "browser scene").items():
        if scene.get("strategy") == "distinct":
            gate.require(scene.keys() == {"id", "strategy", "navigationPath"} and local_path(scene["navigationPath"]),
                         "distinct browser scene requires fresh navigation")
            slots[ident] = ident
        else:
            source = scene.get("source")
            gate.require(scene.keys() == {"id", "strategy", "source"} and scene["strategy"] == "reuse"
                         and isinstance(source, str) and source in slots and slots[source] == source,
                         "browser scene reuse requires an earlier distinct scene")
            slots[ident] = source
    return slots


def verify_browser_window(window, address, previous_end, loaders):
    start, end, navigation = window["start"], window["end"], window["navigation"]
    gate.require(type(start) is type(end) is type(navigation["sequence"]) is int
                 and previous_end <= start < navigation["sequence"] <= end
                 and all(isinstance(navigation[key], str) and navigation[key] for key in ("frame", "loader"))
                 and navigation["loader"] not in loaders and navigation["url"] == address,
                 "browser execution boundary has no distinct observed navigation")
    for row in window["network"]:
        gate.require(row["frame"] == navigation["frame"] and row["loader"] == navigation["loader"]
                     and start < row["requestSequence"] <= row["responseSequence"] <= row["sequence"] <= end,
                     "browser observation crossed its execution boundary")
    return end


def projection(actual, expected):
    if isinstance(expected, dict):
        return required_fields(actual, expected) and all(projection(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            projection(value, wanted) for value, wanted in zip(actual, expected, strict=True))
    return type(actual) is type(expected) and actual == expected


def protocol_result_rule(contract, rule):
    expected = rule.get("expected")
    if not isinstance(expected, dict) or not expected:
        return False
    if contract["mode"] == "REAL_LLM":
        key = "choices" if contract["protocol"] == "OPENAI_CHAT" else "output"
        return isinstance(expected.get(key), list) and bool(expected[key])
    result = expected.get("result")
    if not isinstance(result, dict):
        return False
    operation = rule.get("operation", "")
    fields = ("content", "structuredContent") if operation.startswith("tools/call:") else (
        ("protocolVersion", "serverInfo") if operation == "initialize" else ("tools",))
    return any(result.get(key) for key in fields)


DEVICE_AUDIT_EVENTS = {
    "AGENT_STARTED", "AGENT_OBSERVATION", "AGENT_DECISION", "AGENT_TOOL_CALL", "ACTION_PROPOSED",
    "MODEL_REQUESTED", "MASTER_REVIEW", "RULE_MATCH_RECORDED", "RULE_ACTION_DECISION", "RULE_ACTION_PROCESSED",
}


def validate_device_event_match(contract, *, allow_claim=False, case_id=None):
    keys = {"mode", "required", "forbidden", "auxiliary"}
    if isinstance(contract, dict) and "lifecycle" in contract:
        gate.require(case_id in CLAIM_CASES and contract["lifecycle"] == device_lifecycle(case_id),
                     "device lifecycle is not authorized for this assertion")
        keys.add("lifecycle")
    if isinstance(contract, dict) and "evaluation" in contract:
        gate.require(case_id in DEVICE_T3_CASES and contract.get("lifecycle") == "through-activation"
                     and contract["evaluation"] == DEVICE_T3_EVALUATION, "device T3 evaluation is not authorized")
        keys.add("evaluation")
    gate.require(isinstance(contract, dict) and contract.keys() == keys
                 and contract["mode"] == "key-business-events", "unknown device event match mode")

    def valid_match(match, *, timed):
        return (required_fields(match, {"eventType"}) and match.keys() <= {"eventType", "simulationTime", "payload"}
                and isinstance(match["eventType"], str) and bool(match["eventType"].strip())
                and (not timed and "simulationTime" not in match
                     or type(match.get("simulationTime")) is int and match["simulationTime"] >= 0)
                and ("payload" not in match or isinstance(match["payload"], dict) and bool(match["payload"])))

    rules = contract["required"]
    gate.require(isinstance(rules, list) and rules and isinstance(contract["forbidden"], list)
                 and all(valid_match(match, timed=False) for match in contract["forbidden"])
                 and valid_ids(contract["auxiliary"], allow_empty=True)
                 and set(contract["auxiliary"]) <= (DEVICE_AUDIT_EVENTS | ({CLAIM_EVENT} if allow_claim else set())),
                 "invalid frozen device event rules")
    prior = {}
    for rule in rules:
        gate.require(required_fields(rule, {"id", "match", "count"}) and rule.keys() <= {"id", "match", "count", "causedBy"}
                     and isinstance(rule["id"], str) and bool(rule["id"].strip()) and rule["id"] not in prior
                     and type(rule["count"]) is int and rule["count"] > 0 and valid_match(rule["match"], timed=True)
                     and rule["match"]["eventType"] not in contract["auxiliary"],
                     "invalid required device event rule")
        if "causedBy" in rule:
            cause = rule["causedBy"]
            gate.require(isinstance(cause, str) and prior.get(cause) == 1,
                         "device event cause must name an earlier unique event")
        prior[rule["id"]] = rule["count"]


def interrupted_claim(events, previous, current, request, actor):
    """Verify that the preceding claim's own task was interrupted or its approval resolved."""
    between = events[previous["sequence"]:current["sequence"] - 1]
    masters = {event["payload"].get("taskId") for event in between
               if event["eventType"] == "MASTER_TASK_STARTED" and event["agentId"] == actor
               and event["payload"].get("inputVersion") == previous["payload"]["inputVersion"]}
    masters.discard(None)
    if len(masters) != 1:
        return False
    master, = masters
    if any(event["eventType"] == "MASTER_TASK_COMPLETED" and event["agentId"] == actor
           and event["payload"].get("taskId") == master
           and event["payload"].get("status") == "CANCELLED" for event in between):
        return True
    children = {event["payload"].get("taskId") for event in between
                if event["eventType"] == "SUBTASK_DISPATCHED" and event["payload"].get("parentTaskId") == master}
    waiting = [event["sequence"] for event in between
               if event["eventType"] == "REASONING_REQUEST_WAITING_INPUT" and event["agentId"] == actor
               and event["payload"].get("requestId") == request
               and event["payload"].get("round") == previous["payload"]["round"]]
    if len(waiting) != 1:
        return False
    approvals = {event["sequence"]: event["payload"]["candidateId"] for event in between
                 if event["eventType"] == "KNOWLEDGE_APPROVAL_REQUESTED" and event["sequence"] < waiting[0]
                 and event["payload"].get("taskId") in children and event["payload"].get("candidateId")}
    return any(event["eventType"] == "KNOWLEDGE_APPROVAL_RESOLVED" and event["sequence"] > waiting[0]
               and any(projection(event["payload"], {"candidateId": candidate, "causeEventRef": {
                   "runId": current["runId"], "sequence": sequence}}) for sequence, candidate in approvals.items())
               for event in between)


def verify_claims(events, witness):
    """Reconcile claimed leases with the protected SQLite observation of the same journal."""
    gate.require(required_fields(witness, {"initialVersion", "initialCoverageRevision", "requests"})
                 and type(witness["initialVersion"]) is int and witness["initialVersion"] >= 0
                 and witness["initialCoverageRevision"] in (0, None),
                 "missing durable claim evidence")
    rows = gate.index_by_id(witness["requests"], "SQLite reasoning request")
    version, coverage = witness["initialVersion"], witness["initialCoverageRevision"]
    positions, completed, stopped = {}, set(), False
    for event in events:
        kind, payload, sequence = event["eventType"], event["payload"], event["sequence"]
        if kind in {"WORLD_STATE_CHANGED", "WORLD_EXPANDED"}:
            version = payload.get("version")
        if coverage is not None and kind in {"WORLD_EXPANDED", "EXTERNAL_GRANT_REVOKED"}:
            coverage = sequence
        request = payload.get("requestId")
        if kind in {"REASONING_REQUEST_COMPLETED", "REASONING_REQUEST_CANCELLED"}:
            completed.add(request)
        stopped = stopped or kind in {"RUN_STOPPED", "RUN_COMPLETED", "RUN_FAILED", "RUN_BUDGET_EXHAUSTED"}
        if kind != CLAIM_EVENT:
            continue
        gate.require(isinstance(request, str) and request in rows and request not in completed and not stopped,
                     "claim does not belong to an active durable request")
        row = rows[request]
        fields = {"requestId", "round", "inputVersion"} | ({"coverageRevision"} if coverage is not None else set())
        gate.require(payload.keys() == fields and type(payload["round"]) is int and payload["round"] > 0
                     and type(payload["inputVersion"]) is int and payload["inputVersion"] == version
                     and payload.get("coverageRevision") == coverage
                     and (coverage is None or type(payload["coverageRevision"]) is int)
                     and event["agentId"] == row["agentId"] and bool(event["agentId"])
                     and event["simulationTime"] >= row["due"] and payload["round"] == row["round"]
                     and 0 <= row["created"] < sequence, "claim actor, lease, round or input version differs")
        if row["created"]:
            source = events[row["created"] - 1]
            gate.require(projection(source, {"eventType": "REASONING_REQUEST_ENQUEUED",
                                             "agentId": row["agentId"], "payload": {"requestId": request, "dueSimulationTime": row["due"]}}),
                         "claim does not match the enqueued request")
        else:
            gate.require(events[0]["eventType"] == "BRANCH_CREATED" and row["inherited"] is True,
                         "claim lacks a verified inherited request")
        observed = positions.setdefault(request, [])
        if observed:
            gate.require(interrupted_claim(events, observed[-1], event, request, row["agentId"]),
                         "claim was repeated without a durable interruption boundary for its task")
        observed.append(event)
    for request, observed in positions.items():
        row = rows[request]
        last = observed[-1]
        gate.require(len(observed) == row["attempts"]
                     and row["claimed"] in {observed[0]["sequence"], 0 if row["inherited"] else observed[0]["sequence"]}
                     and row["lease"] in (None, last["sequence"])
                     and row["version"] == last["payload"]["inputVersion"]
                     and row["coverage"] == last["payload"].get("coverageRevision"),
                     "claim entries differ from durable attempts or the current lease")
    gate.require(set(positions) == {request for request, row in rows.items() if row["attempts"] > 0},
                 "durable claim is missing from the journal")


def device_rule_identities(witness, names, *, exact=False):
    gate.require(isinstance(witness, dict) and isinstance(witness.get("rules"), list)
                 and all(required_fields(row, {"name", "id", "revision"})
                         and isinstance(row["name"], str) and isinstance(row["id"], str) for row in witness["rules"]),
                 "device rule identity is missing from the durable snapshot")
    rules = [rule for rule in witness["rules"] if rule["name"] in names]
    gate.require(len(rules) == len(names) and {rule["name"] for rule in rules} == names
                 and len({rule["id"] for rule in rules}) == len(names)
                 and all(type(rule["revision"]) is int and rule["revision"] == 1 for rule in rules)
                 and (not exact or len(witness["rules"]) == len(names) and all(
                     re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", rule["id"])
                     for rule in rules)), "device rule identity differs from frozen publication")
    return {rule["name"]: rule["id"] for rule in rules}


def verify_device_lifecycle(events, run, mode, witness):
    """Bind the seven device cases to the durable approval and reasoning identities."""
    gate.require(mode in {"through-import", "through-activation"}
                 and required_fields(witness, {"tasks", "candidates", "imports", "actions", "operators", "agents", "rules"})
                 and witness["operators"] == ["s6-operator"],
                 "managed device lifecycle snapshot is missing")
    tasks = gate.index_by_id(witness["tasks"], "device task")
    candidates = gate.index_by_id(witness["candidates"], "device candidate")
    imports = gate.index_by_id(witness["imports"], "device import")
    roles = gate.index_by_id(witness["agents"], "frozen device role")

    def one(kind, predicate=lambda event: True):
        rows = [event for event in events if event["eventType"] == kind and event["simulationTime"] == 1
                and predicate(event)]
        gate.require(len(rows) == 1, f"expected one matching device {kind} at T1")
        return rows[0]

    def payload(event):
        return event["payload"]

    def ordered(*rows):
        return all(left["sequence"] < right["sequence"] for left, right in zip(rows, rows[1:]))

    def task_event(task, field, kind):
        sequence = task[field]
        gate.require(type(sequence) is int and 0 < sequence <= len(events), "device task event is missing")
        event = events[sequence - 1]
        gate.require(projection(event, {"eventType": kind, "agentId": task["actor"], "simulationTime": 1,
                                        "payload": {"taskId": task["id"]}}),
                     "device task identity does not match the durable journal")
        if field == "completed":
            gate.require(one(kind, lambda row: payload(row).get("taskId") == task["id"]) == event
                         and payload(event).get("status") == task["status"],
                         "device task completion was duplicated or disagrees with its terminal state")
        return event

    def graph_query(task, scope, edges, coverage):
        event = one("GRAPH_QUERY_RESULT", lambda row: payload(row).get("taskId") == task["id"])
        expected = {"taskId": task["id"], "parentTaskId": task["parent"], "scopeIds": scope,
                    "tool": "graph_subgraph", "reused": False,
                    "effectiveArguments": {"entityId": "", "depth": 2, "limit": 50, "offset": 0},
                    "result": {"version": task["input"], "coverageRevision": coverage, "truncated": False,
                               "externalCoverage": "UNKNOWN"}}
        result = payload(event).get("result", {})
        gate.require(event["agentId"] == task["actor"] and projection(payload(event), expected)
                     and {row["id"] for row in result["entities"]} == set(scope)
                     and {(row["sourceId"], row["targetId"]) for row in result["relations"]} == edges
                     and ordered(task_event(task, "started", "SUBTASK_DISPATCHED"), event,
                                 task_event(task, "completed", "SUBTASK_COMPLETED")),
                     "device graph evidence has the wrong arguments, authority, version or relations")
        return event

    request = one("REASONING_REQUEST_ENQUEUED")
    request_id = payload(request)["requestId"]
    first = one(CLAIM_EVENT, lambda row: projection(payload(row), {"requestId": request_id, "inputVersion": 2,
                                                                    "coverageRevision": 0}))
    round_id = payload(first)["round"]
    approval = one("KNOWLEDGE_APPROVAL_REQUESTED")
    candidate_id = payload(approval)["candidateId"]
    provider = "s6-device-readonly-fixture"
    candidate = candidates.get(candidate_id)
    worker = tasks.get(payload(approval)["taskId"])
    gate.require(projection(candidate, {"provider": provider, "actor": "s6-provider-query", "version": 2,
                                        "task": payload(approval)["taskId"], "coverage": 0, "requested": 1})
                 and projection(worker, {"actor": candidate["actor"], "round": round_id, "input": 2})
                 and projection(roles.get("s6-provider-query"), {"visibleEntityIds": ["C"], "allowedActions": []})
                 and approval["agentId"] == worker["actor"] and payload(approval)["providerCode"] == provider,
                 "device approval candidate or task has the wrong authority")
    master = tasks.get(worker["parent"])
    gate.require(projection(master, {"parent": None, "actor": "s6-master", "round": round_id, "input": 2,
                                    "output": 2, "status": "SUCCEEDED"}) and first["agentId"] == master["actor"],
                 "pre-approval master does not belong to the request")
    started, ended = (task_event(master, "started", "MASTER_TASK_STARTED"),
                      task_event(master, "completed", "MASTER_TASK_COMPLETED"))
    lookup = one("EXTERNAL_GRAPH_QUERY")
    gate.require(projection(payload(lookup), {"actor": worker["actor"], "taskId": worker["id"],
                                             "candidateId": candidate_id, "providerCode": provider, "inputVersion": 2,
                                             "coverageRevision": 0, "existenceWitness": "backup-D",
                                             "parentAgentId": master["actor"], "sourceVersion": "s6-device-source-r1",
                                             "scopeIds": ["C"], "coverage": {"queryScope": "AUTHORIZED_EXTERNAL_TASK",
                                               "completeness": "PARTIAL", "truncated": False, "hasMore": False}}),
                 "device external witness differs from its approval candidate")
    local_task = [task for task in tasks.values() if projection(task, {
        "parent": master["id"], "actor": "s6-query", "input": 2, "round": round_id, "status": "SUCCEEDED"})]
    gate.require(len(local_task) == 1, "device dependency task is missing or duplicated")
    gate.require(projection(roles.get("s6-query"), {"visibleEntityIds": ["A", "B", "C"], "allowedActions": []}),
                 "device dependency task has the wrong frozen authority")
    local = graph_query(local_task[0], ["A", "B", "C"], {("A", "B"), ("B", "C")}, 0)
    waiting = one("REASONING_REQUEST_WAITING_INPUT")
    resolution = one("KNOWLEDGE_APPROVAL_RESOLVED")
    expanded = one("WORLD_EXPANDED")
    gate.require(ordered(request, first, started, local, task_event(worker, "started", "SUBTASK_DISPATCHED"), lookup,
                         approval, task_event(worker, "completed", "SUBTASK_COMPLETED"), ended, waiting, resolution, expanded)
                 and projection(payload(waiting), {"requestId": request_id, "round": round_id, "stateVersion": 2})
                 and waiting["agentId"] == master["actor"]
                 and projection(payload(resolution), {"decision": "APPROVED", "approvedBy": "s6-operator",
                                                      "candidateId": candidate_id,
                                                      "causeEventRef": {"runId": run, "sequence": approval["sequence"]}})
                 and projection(payload(expanded), {"receiptId": candidate_id, "providerCode": provider, "version": 3,
                                                    "changed": True, "approvedBy": "s6-operator",
                                                    "origin": "EXTERNAL_IMPORT"})
                 and set(imports) == {candidate_id}
                 and projection(imports[candidate_id], {"sequence": expanded["sequence"], "provider": provider,
                                                        "receipt": {"stateVersion": 3, "simulationTime": 1,
                                                                    "coverage": {"completeness": "PARTIAL"}}}),
                 "device approval must precede a unique durable import for the same candidate")
    bound = {"approval-request": approval["sequence"], "local-graph": local["sequence"]}
    consumed = {ended["sequence"], waiting["sequence"]}
    names = {"propagate-b", "settle-c", "restore-c", "request-backup"}
    identities = {"ruleId": device_rule_identities(witness, names), "commandId": {}}
    activations = [row for row in events if row["eventType"] == "ACTION_ACCEPTED"
                   and payload(row).get("actionType") == "ACTIVATE_BACKUP_D"]
    if mode == "through-import":
        gate.require(not activations and events[-1] == expanded, "device import cutoff contains later effects")
    else:
        gate.require(len(activations) == 1, "device must commit exactly one activation")
        accepted, = activations
        second = one(CLAIM_EVENT, lambda row: projection(payload(row), {"requestId": request_id, "round": round_id,
                           "inputVersion": 3, "coverageRevision": expanded["sequence"]}))
        receipt = one("ACTION_TASK_RECEIPT", lambda row: payload(row).get("actionType") == "ACTIVATE_BACKUP_D")
        action = tasks.get(payload(receipt)["taskId"])
        backup = imports[candidate_id]["identities"]["entities"]["backup-D"]
        gate.require(isinstance(backup, str) and backup not in {"A", "B", "C", "E"}
                     and projection(imports[candidate_id]["receipt"], {
                         "readers": {"s6-action": [backup]}, "actionRoles": {"s6-action": [backup]}})
                     and projection(roles.get("s6-action"), {
                         "visibleEntityIds": ["C"], "allowedActions": ["ACTIVATE_BACKUP_D"]})
                     and projection(action, {"actor": "s6-action", "round": round_id, "input": 3, "output": 4,
                                             "status": "SUCCEEDED"}),
                     "device activation lacks the frozen Worker permission")
        second_master = tasks.get(action["parent"])
        gate.require(projection(second_master, {"parent": None, "actor": master["actor"], "round": round_id, "input": 3,
                                                "output": 4, "status": "SUCCEEDED"})
                     and second["agentId"] == master["actor"] and second_master["id"] != master["id"],
                     "post-approval master is not a distinct task for the same round")
        begin = task_event(second_master, "started", "MASTER_TASK_STARTED")
        completed = task_event(second_master, "completed", "MASTER_TASK_COMPLETED")
        activation_read = graph_query(action, ["C", backup], {(backup, "C")}, expanded["sequence"])
        final = one("REASONING_REQUEST_COMPLETED")
        action_id = payload(receipt)["actionRunId"]
        durable = [row for row in witness["actions"] if row["actionRunId"] == action_id]
        worker_completed = task_event(action, "completed", "SUBTASK_COMPLETED")
        gate.require(ordered(expanded, second, begin, activation_read, accepted, receipt,
                             worker_completed, completed, final)
                     and projection(payload(final), {"requestId": request_id, "round": round_id, "stateVersion": 4})
                     and final["agentId"] == master["actor"]
                     and all(row["agentId"] == action["actor"] and projection(payload(row), {
                         "commandId": payload(receipt)["commandId"], "targetId": backup, "inputVersion": 3,
                         "outputVersion": 4, "actorId": action["actor"], "actionOrigin": "AGENT_ACTION",
                         "actionRunId": action_id, "taskId": action["id"]})
                             for row in (accepted, receipt))
                     and payload(receipt)["accepted"] is True
                     and len(durable) == 1 and projection(durable[0], {"command": payload(receipt)["commandId"],
                             "origin": "AGENT_ACTION", "time": 1, "version": 4, "request": {"actorId": action["actor"],
                             "decision": {"actionType": "ACTIVATE_BACKUP_D", "targetId": backup, "targetKind": "ENTITY"}}}),
                     "device activation and completion must match the authorized durable receipt")
        bound["master-complete"] = completed["sequence"]
        identities["commandId"]["s6-device-activate-d"] = payload(receipt)["commandId"]
        consumed.update((begin["sequence"], activation_read["sequence"], final["sequence"]))
    queued = one("REASONING_ROUND_QUEUED")
    start_round = one("REASONING_ROUND_STARTED")
    audits = [queued, start_round]
    gate.require(ordered(request, queued, start_round, first), "device audit round is out of order")
    if mode == "through-activation":
        finished = one("REASONING_ROUND_FINISHED")
        gate.require(ordered(final, finished), "device audit round finished before the durable request")
        audits.append(finished)
    for event in audits:
        gate.require(projection(payload(event), {"round": round_id, "inputVersion": 2}), "device audit round differs")
        consumed.add(event["sequence"])
    return bound, consumed, identities


def verify_device_t3(events, run, witness):
    """Identify the single read-only terminal evaluation of the frozen device run."""
    def one(kind, tick=3):
        found = [event for event in events if event["simulationTime"] == tick and event["eventType"] == kind]
        gate.require(len(found) == 1, f"device T3 must have one {kind}")
        return found[0]

    def matches(event, values, actor=None):
        return projection(event, {"runId": run, "agentId": actor, "payload": values})

    clock, tick, started = (one(kind) for kind in (
        "SIMULATION_CLOCK_ADVANCED", "SIMULATION_EVENT_CREATED", "REASONING_ROUND_STARTED"))
    parent, dispatch, query, worker_done, proof, master_done, round_done = (one(kind) for kind in (
        "MASTER_TASK_STARTED", "SUBTASK_DISPATCHED", "GRAPH_QUERY_RESULT", "SUBTASK_COMPLETED",
        "OBJECTIVE_COMPLETION_RECORDED", "MASTER_TASK_COMPLETED", "REASONING_ROUND_FINISHED"))
    evaluated, closed, review = (one(kind) for kind in ("SCENARIO_EVALUATED", "RUN_COMPLETED", "OBJECTIVE_REVIEWED"))
    ordered = (clock, tick, started, parent, dispatch, query, worker_done, proof, master_done,
               round_done, evaluated, closed, review)
    gate.require(all(a["sequence"] < b["sequence"] for a, b in zip(ordered, ordered[1:])),
                 "device T3 evaluation or terminal audit is out of order")

    objective = witness.get("objective")
    revision = witness.get("coverageRevision")
    version = 6
    gate.require(type(revision) is int and revision >= 0 and projection(objective, {
        "resolution": "RESOLVED", "scope": "RUN_GRAPH", "proof": "OBJECT_OBSERVATION",
        "binding": {"entityId": "C"}, "timing": {"observationTick": 3}}),
        "device evaluation is not bound to the frozen local objective or coverage")
    digest = hashlib.sha256(json.dumps(objective, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    tasks = gate.index_by_id(witness["tasks"], "device task")
    roles = gate.index_by_id(witness["agents"], "frozen device role")
    master = parent["payload"].get("taskId")
    worker = dispatch["payload"].get("taskId")
    round_id = started["payload"].get("round")
    activation_round = one("REASONING_ROUND_FINISHED", 1)["payload"].get("round")
    gate.require(type(round_id) is int and type(activation_round) is int and round_id == activation_round + 1
                 and master != worker
                 and matches(clock, {"previousTime": 2, "stateVersion": version})
                 and matches(tick, {"eventType": "FIXTURE_EVALUATION_TICK", "targetId": "C", "dueTime": 3})
                 and matches(started, {"inputVersion": version, "round": round_id})
                 and matches(parent, {"taskId": master, "parentTaskId": "", "inputVersion": version}, "s6-master")
                 and matches(dispatch, {"taskId": worker, "parentTaskId": master, "inputVersion": version}, "s6-query")
                 and matches(worker_done, {"taskId": worker, "parentTaskId": master, "status": "SUCCEEDED"}, "s6-query")
                 and matches(master_done, {"taskId": master, "parentTaskId": "", "status": "SUCCEEDED"}, "s6-master")
                 and projection(roles.get("s6-query"), {"visibleEntityIds": ["A", "B", "C"], "allowedActions": []})
                 and projection(roles.get("s6-master"), {"allowedActions": []})
                 and all(projection(tasks.get(ident), {"actor": role, "parent": ancestor, "round": round_id,
                     "input": version, "output": version, "status": "SUCCEEDED", "started": begin["sequence"],
                     "completed": end["sequence"]}) for ident, role, ancestor, begin, end in (
                         (master, "s6-master", None, parent, master_done),
                         (worker, "s6-query", master, dispatch, worker_done))),
                 "device T3 evaluation tasks do not belong to the frozen read-only round")
    gate.require(matches(query, {"taskId": worker, "parentTaskId": master, "scopeIds": ["A", "B", "C"],
                     "tool": "graph_get_entity", "reused": False,
                     "effectiveArguments": {"entityId": "C", "limit": 50, "offset": 0},
                     "result": {"version": version, "coverageRevision": revision, "truncated": False,
                         "scope": "AUTHORIZED_RUNTIME", "evidenceScope": "AUTHORIZED_RUN_GRAPH",
                         "externalCoverage": "UNKNOWN", "relations": [], "entities": [{"id": "C", "type": "PROCESS",
                             "properties": {"status": "RUNNING"}}]}}, "s6-query")
                 and matches(proof, {"version": version, "round": round_id, "goalScope": "RUN_GRAPH",
                     "objectiveContractSha256": digest, "coverageRevision": revision,
                     "evidenceSequences": [query["sequence"]]}, "s6-master")
                 and matches(round_done, {"stateVersion": version, "inputVersion": version, "round": round_id,
                     "coverageRevision": revision})
                 and matches(evaluated, {"objectiveStatus": "ANSWERED", "pendingWork": 0, "queueState": "HORIZON_REACHED",
                     "outcome": {"result": "NO_CONDITIONS", "version": version, "evaluatedRound": round_id}})
                 and matches(closed, {"objectiveStatus": "ANSWERED", "pendingWork": 0,
                     "queueState": "HORIZON_REACHED", "reasonCode": "OBJECTIVE_REVIEW_COMPLETED"})
                 and matches(review, {"status": "AVAILABLE", "round": round_id, "version": version,
                     "review": {"evidenceSequences": [proof["sequence"]]}}, "s6-master"),
                 "device T3 evaluation cites stale or unrelated evidence or terminates with pending work")
    gate.require(not any(row["time"] == 3 for row in witness["actions"]), "device T3 evaluation committed an Action")
    return {event["sequence"] for event in (started, parent, dispatch, query, worker_done, proof, master_done, round_done)}


def verify_activation_delivery(matched, events, run):
    """Keep both sides of the independent Worker and domain delivery ordering."""
    worker, changed, enqueue, scheduled, delivered, next_tick = (matched[ident][0] for ident in (
        "activation-complete", "activate-d", "activate-d-queued", "restore-c-scheduled", "activate-d-delivered", "clock-2"))
    action = changed["payload"].get("actionRunId")
    source = {"runId": run, "sequence": changed["sequence"]}
    request_done, = [event for event in events if event["eventType"] == "REASONING_REQUEST_COMPLETED"
                     and event["simulationTime"] == 1]
    gate.require(isinstance(action, str) and action.strip()
                 and worker["payload"].get("taskId") == changed["payload"].get("taskId")
                 and enqueue["sequence"] < worker["sequence"] < request_done["sequence"] < next_tick["sequence"]
                 and delivered["sequence"] < request_done["sequence"]
                 and projection(enqueue["payload"], {"dueTime": 1, "scheduledEventId": f"domain:{action}",
                     "input": {"actionRunId": action, "sourceEventRef": source}})
                 and projection(scheduled["payload"], {"input": {"cause": {"correlationId": action},
                     "decision": {"actionType": "RESTORE_C", "targetId": "C"}}})
                 and projection(delivered["payload"], {"actionRunId": action, "sourceEventRef": source, "dueTime": 1,
                     "scheduledEventId": f"domain:{action}"}),
                 "device recovery delivery lost its committed activation or request boundary")
    if "resumed" in matched:
        resumed, = matched["resumed"]
        gate.require(enqueue["sequence"] < resumed["sequence"] < next_tick["sequence"],
                     "device resume is outside the committed T1 boundary")


def check_device_events(contract, events, run, tail, final_time, *, case_id=None, claim_witness=None,
                        lifecycle_witness=None):
    validate_device_event_match(contract, allow_claim=case_id in CLAIM_CASES, case_id=case_id)
    gate.require(isinstance(events, list) and events and type(tail) is int and tail == len(events)
                 and type(final_time) is int and final_time >= 0,
                 "device event journal is incomplete at the observed database position")
    for sequence, event in enumerate(events, 1):
        gate.require(projection(event, {"runId": run, "sequence": sequence})
                     and isinstance(event.get("eventType"), str) and type(event.get("simulationTime")) is int
                     and isinstance(event.get("payload"), dict)
                     and 0 <= event["simulationTime"] <= final_time, "device event journal identity or order differs")
        gate.require(not any(projection(event, rule) for rule in contract["forbidden"]), "forbidden device event")
    bound, consumed, identities = {}, set(), {}
    if "lifecycle" in contract:
        verify_claims(events, claim_witness)
        bound, consumed, identities = verify_device_lifecycle(events, run, contract["lifecycle"], lifecycle_witness)
    elif case_id in DEVICE_PURE_RULE_CASES:
        identities = {"ruleId": device_rule_identities(lifecycle_witness, {"propagate-b", "settle-c"}, exact=True)}
    evaluation = "evaluation" in contract
    if evaluation:
        consumed.update(verify_device_t3(events, run, lifecycle_witness))
    rules = []
    for rule in contract["required"]:
        match = rule["match"]
        if "payload" in match and identities:
            values = {field: identities.get(field, {}).get(value, value) if isinstance(value, str) else value
                      for field, value in match["payload"].items()}
            match = {**match, "payload": values}
        rules.append({**rule, "match": match})
    resolved_order = {"approval-request", "master-complete"} & bound.keys()
    if evaluation:
        resolved_order.add("activation-complete")
        if case_id == "s6-38-observed":
            resolved_order.add("resumed")
    matches = [[] for _ in rules]
    previous = -1
    for sequence, event in enumerate(events, 1):
        indexes = [index for index, rule in enumerate(rules)
                   if bound.get(rule["id"], sequence) == sequence and projection(event, rule["match"])]
        if not indexes:
            gate.require(sequence in consumed or event["eventType"] in contract["auxiliary"],
                         f"unapproved device event {event['eventType']} at sequence {sequence}")
            continue
        if len(indexes) == 1 and rules[indexes[0]]["id"] in resolved_order:
            matches[indexes[0]].append(event)
            continue
        gate.require(len(indexes) == 1 and indexes[0] >= previous,
                     f"ambiguous or out-of-order device event {event['eventType']} at sequence {sequence}")
        previous = indexes[0]
        matches[previous].append(event)

    causes = {}
    for rule, entries in zip(rules, matches, strict=True):
        gate.require(len(entries) == rule["count"], f"device event count differs for {rule['id']}")
        if "causedBy" in rule:
            expected = {"payload": {"causeEventRef": {"runId": run, "sequence": causes[rule["causedBy"]]}}}
            gate.require(all(projection(event, expected) for event in entries), "device event causal reference differs")
        causes[rule["id"]] = entries[0]["sequence"]
    if CLAIM_EVENT in contract["auxiliary"] and "lifecycle" not in contract:
        verify_claims(events, claim_witness)
    if evaluation:
        verify_activation_delivery({rule["id"]: entries for rule, entries in zip(rules, matches, strict=True)}, events, run)


def validate_state(contract, minimum, *, sample):
    gate.require(required_fields(contract, {"kind", "cases"})
                 and contract["kind"] in minimum["stateKinds"]["sample" if sample else "acceptance"]
                 and isinstance(contract["cases"], dict) and contract["cases"], "invalid approved state profile")
    for ident, case in contract["cases"].items():
        gate.require(required_fields(case, {"expected"}) and isinstance(case["expected"], dict) and case["expected"],
                     "state profile requires frozen expected state")
        if contract["kind"] != "device-state":
            gate.require(all(isinstance(case.get(key), str) and case[key].strip() for key in ("suite", "case")),
                         "state profile requires an approved JUnit suite and case")
            gate.require("eventMatch" not in case, "device event rules require device state")
        expected = case["expected"]
        if contract["kind"] == "sample-receipt":
            gate.require(expected.keys() == {"receipts"} and valid_ids(expected["receipts"]),
                         "sample state profile requires measured receipts")
        elif contract["kind"] == "historical-regression":
            gate.require(isinstance(expected.get("state"), dict) and expected["state"]
                         and any(isinstance(expected.get(role), list) and expected[role]
                                 for role in ("events", "receipts", "query")),
                         "state measurement roles require a business state and a nonempty event, receipt or query")
        else:
            gate.require(all(isinstance(expected.get(phase), dict) and expected[phase]
                             for phase in ("before", "after")) and expected.keys() == {"before", "after"}
                         and valid_ids(case.get("preserve", []), allow_empty=True),
                         "device state measurement roles require before and after observations")
            roles = {"events", "receipts", "query"}
            if "eventMatch" in case:
                gate.require(not expected["after"].keys() & roles, "device event matching modes cannot be combined")
                validate_device_event_match(case["eventMatch"], allow_claim=ident in CLAIM_CASES, case_id=ident)
            else:
                gate.require(any(isinstance(expected["after"].get(role), list) and expected["after"][role]
                                 for role in roles), "device state measurement roles require before and after observations")


def check_regression_state(contract, actual, reported):
    gate.require(isinstance(actual, list) and actual and isinstance(reported, list) and reported,
                 "state trace or actual measured state is missing", 2)
    gate.require(projection(actual, reported) and projection(reported, actual),
                 "state trace differs from actual measured state")
    measurements = gate.index_by_id(actual, "state observation")
    facts = {}
    for ident, case in contract["cases"].items():
        rows = [row for row in measurements.values() if (row.get("suite"), row.get("case"), row.get("fixture"))
                == (case["suite"], case["case"], case.get("fixture"))]
        gate.require(len(rows) == 1, "state trace has no unique measurement for the frozen test case", 2)
        row = rows[0]
        gate.require(projection(row.get("values"), case["expected"]), f"frozen state differs for {ident}")
        facts[ident] = {row["id"]}
    return facts


def match_facts(assertion, facts, *, subset=False):
    refs = assertion.get("observationRefs")
    verified = facts.get(assertion["id"], set())
    gate.require(valid_ids(refs) and set(refs) <= verified and (subset or set(refs) == verified),
                 f"assertion {assertion['id']} does not cite its verified observations")
