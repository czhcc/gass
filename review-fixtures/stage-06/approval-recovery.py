"""Three separate approval histories across real JVMs and the same isolated DB."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import threading

STAGE = Path("docs/development/acceptance/stage-06")
PROVIDER = "stage6-recovery-readonly"
QUERY = {"operation": "GET_ENTITY", "selector": "D", "depth": 0, "limit": 1}
REPORT = {"summary": "Review completed", "findings": [], "nextTasks": []}


def helpers():
    path = STAGE / "6a/fixtures/jvm-request-recovery.py"
    spec = importlib.util.spec_from_file_location("stage6_product", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalProtocols:
    def __init__(self):
        self.phase = 0
        self.number = 0
        self.run = None
        self.product = None
        self.mcp = []
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                query = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/mcp":
                    body = fixture.mcp_reply(query)
                else:
                    assert self.path == "/v1/chat/completions"
                    body = fixture.model_reply(query)
                raw = b"" if body is None else json.dumps(body).encode("utf-8")
                self.send_response(202 if body is None else 200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if raw:
                    self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(5)

    def mcp_reply(self, query):
        method = query["method"]
        self.mcp.append({"method": method, "arguments": query.get("params", {}).get("arguments")})
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}}
        elif method == "tools/list":
            result = {"tools": [{"name": "readonly_device", "annotations": {"readOnlyHint": True}}]}
        elif method == "tools/call":
            assert query["params"] == {"name": "readonly_device",
                                       "arguments": {"selector": "D", "depth": 0, "limit": 1}}
            result = {"structuredContent": {
                "sourceVersion": "recovery-v1", "fetchedAt": "2026-01-01T00:00:00Z",
                "coverage": {"queryScope": "point:D", "completeness": "UNKNOWN", "truncated": False, "hasMore": False},
                "entities": [{"externalId": "D", "type": "device", "name": "Fixture D",
                              "properties": {"status": "NORMAL"}}],
                "relations": [],
            }}
        else:
            raise ValueError(f"Unexpected local MCP operation {method}")
        return {"jsonrpc": "2.0", "id": query["id"], "result": result}

    def model_reply(self, query):
        phase = self.phase
        self.phase += 1
        self.number += 1
        if phase == 0:
            tool, args = "reader", {"goal": "Inspect the frozen external point D"}
        elif phase == 1:
            tool, args = "external_graph_query", {"provider": PROVIDER, **QUERY}
        elif phase == 2:
            candidate, = self.product.rows(
                "SELECT candidate_id FROM simulation_knowledge_candidate WHERE run_id=?", (self.run,))[0]
            assert candidate in json.dumps(query["messages"])
            tool, args = "world_request_import", {"candidateId": candidate}
        elif phase == 3:
            tool, args = None, None
        else:
            tool, args = "generate_response", {"response": REPORT}
        message = {"role": "assistant"}
        if tool:
            message["tool_calls"] = [{"id": f"approval-{self.number}", "type": "function",
                                       "function": {"name": tool, "arguments": json.dumps(args)}}]
        else:
            message["content"] = "Candidate approval requested"
        return {"id": f"approval-{self.number}", "object": "chat.completion", "created": 1, "model": "local",
                "choices": [{"index": 0, "finish_reason": "tool_calls" if tool else "stop", "message": message}]}

    def config(self):
        return {"sources": [{"providerCode": PROVIDER, "endpoint": self.origin + "/mcp",
                             "readOnlyTools": {"GET_ENTITY": "readonly_device"},
                             "timeoutMilliseconds": 2500, "maximumBytes": 262144}]}


def seed_approval(product, protocol, module):
    model = product.call("POST", "/models", {
        "name": "Local recovery model", "baseUrl": protocol.origin + "/v1", "modelName": "local",
        "temperature": 0, "maxTokens": 1024, "timeoutSeconds": 10, "concurrency": 1,
    })["id"]
    original = module.seed(product, model)
    scene = next(row for row in product.call("GET", "/scenarios") if row["id"] == original)
    scene["id"] = None
    scene["name"] = "Independent pending-approval restart fixture"
    scene["agents"][0]["runtime"]["tools"].append("reader")
    scene["agents"].append({"id": "reader", "name": "Reader", "goal": "Read approved source", "modelId": model,
                             "maxDecisions": 8, "allowedActions": [], "visibleEntityIds": ["A"],
                             "runtime": {"role": "QUERY", "toolName": "reader", "description": "Read",
                                         "tools": ["graph_subgraph"]}})
    scene["expansionPolicy"] = {
        "operators": ["admin"], "maxCalls": 5, "maxDepth": 2, "maxEntitiesPerCall": 5,
        "maxRelationsPerCall": 10, "maxTotalImported": 10,
        "sources": {PROVIDER: {"initialIdentities": {"entities": {}, "relations": {}},
                               "readersByExternalId": {"D": ["master", "reader"]},
                               "workerQueries": {"reader": [QUERY]},
                               "mapping": {"providerCode": PROVIDER, "revision": 1, "relations": {},
                                           "entities": {"device": {"internalType": "DEVICE",
                                                                   "fields": {"status": {"internalName": "status",
                                                                                         "unit": "VALUE"}}}}}}},
    }
    rule = product.call("POST", "/rules", {
        "worldId": scene["worldId"], "name": "Review external option", "scope": "WORLD",
        "priority": 3, "trigger": {"eventType": "PROPERTY_CHANGED", "objectType": "DEVICE", "property": "status"},
        "conditionExpression": "event.newValue == 'FAILED'", "actions": [], "responseType": "REQUEST_AGENT",
        "grant": {"visibleEntityIds": ["A"], "allowedActions": [], "targetTypes": []},
        "agentRequest": {"targetAgentId": "master", "objective": "Assess D", "scopeIds": ["A"], "allowedActions": [],
                         "delayTicks": 1, "externalIds": {PROVIDER: ["D"]}},
    })["id"]
    product.call("POST", f"/rules/{rule}/publish", {})
    scene["ruleIds"] = [rule]
    return product.call("POST", "/scenarios", scene)["id"]


def single_event(snapshot, name):
    matching = [event for event in snapshot["events"] if event["eventType"] == name]
    assert len(matching) == 1, (name, matching)
    return matching[0]


def exercise(java, jar, output, module, protocol):
    first = module.Product(java, jar, output, 1)
    pending = {}
    try:
        control_run = module.start_failed_device(first, module.seed(first))
        first.step(control_run, "enqueue")
        first.step(control_run, "uninterrupted")
        control = first.checkpoint(control_run)
        assert (control["time"], control["version"]) == (1, 2)
        assert [row["action"] for row in control["receipts"]] == ["FAIL_DEVICE", "RESET_DEVICE"]
        assert control["requests"][0]["status"] == "COMPLETED"
        scenario = seed_approval(first, protocol, module)
        for decision in ("APPROVED", "REJECTED", "EXPIRED"):
            run = module.start_failed_device(first, scenario)
            protocol.phase, protocol.run, protocol.product = 0, run, first
            first.step(run, "enqueue")
            first.step(run, "await approval")
            snapshot = first.checkpoint(run)
            candidate = single_event(snapshot, "KNOWLEDGE_APPROVAL_REQUESTED")["payload"]["candidateId"]
            assert (snapshot["time"], snapshot["version"]) == (1, 1), snapshot
            assert snapshot["requests"][0]["status"] == "WAITING_INPUT", snapshot
            first.call("GET", f"/runs/{run}/knowledge/candidates/{candidate}")
            pending[decision] = (run, candidate, snapshot)
        assert len({item[0] for item in pending.values()}) == 3
        database = first.database.stat()
    finally:
        first.close()
    second = module.Product(java, jar, output, 2)
    try:
        assert first.process.pid != second.process.pid
        assert (database.st_dev, database.st_ino) == (second.database.stat().st_dev, second.database.stat().st_ino)
        cases = {}
        for decision, (run, candidate, original) in pending.items():
            resumed = second.checkpoint(run)
            assert resumed == original, (decision, "resume changed waiting-input checkpoint")
            second.call("GET", f"/runs/{run}/knowledge/candidates/{candidate}")
            if decision == "APPROVED":
                second.call("POST", f"/runs/{run}/knowledge/imports", {"candidateId": candidate})
                protocol_counts = len(protocol.mcp), protocol.number
                forks = check_forks(second, run)
                after_forks = len(protocol.mcp), protocol.number
                assert after_forks == protocol_counts
                for fork in forks.values():
                    fork["protocolCountsBeforeAndAfter"] = [protocol_counts, after_forks]
            elif decision == "REJECTED":
                second.call("POST", f"/runs/{run}/knowledge/candidates/{candidate}/reject", {})
            else:
                second.rows("UPDATE simulation_knowledge_candidate SET created_at=0 WHERE run_id=? AND candidate_id=?",
                            (run, candidate))
            protocol.phase, protocol.run, protocol.product = 5, run, second
            second.step(run, "await approval")
            resolved = second.checkpoint(run)
            event = single_event(resolved, "KNOWLEDGE_APPROVAL_RESOLVED")
            assert event["payload"]["decision"] == decision
            assert event["payload"]["candidateId"] == candidate
            assert resolved["requests"][0]["requestId"] == original["requests"][0]["requestId"]
            assert resolved["requests"][0]["status"] == "COMPLETED"
            assert resolved["time"] == original["time"]
            assert resolved["version"] == (2 if decision == "APPROVED" else 1)
            assert resolved["receipts"] == original["receipts"]
            if decision == "APPROVED":
                single_event(resolved, "WORLD_EXPANDED")
            else:
                assert all(event["eventType"] != "WORLD_EXPANDED" for event in resolved["events"])
            cases[decision] = {"beforeRestart": original, "afterRestart": resumed, "afterResolution": resolved}
        assert sum(row["method"] == "tools/call" for row in protocol.mcp) == 3
        return {"firstPid": first.process.pid, "secondPid": second.process.pid,
                "sameDatabase": True, "mcp": protocol.mcp, "cases": cases,
                "noFaultControl": control, "approvalForks": forks}
    finally:
        second.close()


def check_forks(product, run):
    parent = product.checkpoint(run)
    cuts = (("before-import", single_event(parent, "KNOWLEDGE_APPROVAL_REQUESTED"), 1),
            ("after-import", single_event(parent, "WORLD_EXPANDED"), 2))
    results = {}
    for label, event, version in cuts:
        child = product.call("POST", f"/runs/{run}/fork",
                             {"sequence": event["sequence"], "label": label}, key=label)["id"]
        frame = product.checkpoint(child)
        assert (frame["time"], frame["version"]) == (1, version)
        assert len(frame["state"]) == version
        assert all(value["eventType"] not in {"MODEL_REQUESTED", "ACTION_ACCEPTED"} for value in frame["events"])
        active, = product.rows("SELECT COUNT(*) FROM simulation_agent_request "
                               "WHERE run_id=? AND lease_sequence IS NOT NULL", (child,))[0]
        assert active == 0
        parent_request, = parent["requests"]
        child_request, = frame["requests"]
        assert child_request["requestId"] == parent_request["requestId"]
        assert child_request["sources"] == parent_request["sources"]
        assert all(source["sequence"] <= event["sequence"] for source in child_request["sources"])
        assert not child_request["taskIds"] and not frame["receipts"]
        authorized = next(row["visibleEntityIds"] for row in product.call("GET", f"/runs/{child}/agents")
                          if row["id"] == "reader")
        expected_authorized = {"A"} if version == 1 else {entity["id"] for entity in frame["state"]}
        assert set(authorized) == expected_authorized
        assert product.checkpoint(run) == parent
        results[label] = {"cutSequence": event["sequence"], "child": frame,
                          "authorizedReaderIds": authorized, "activeLeases": active}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    endpoint = LocalProtocols()
    config_path = out / "provider-config.json"
    config_path.write_text(json.dumps(endpoint.config()), encoding="utf-8")
    os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config_path)
    try:
        result = exercise(args.java, args.jar.resolve(strict=True), out, helpers(), endpoint)
        with (out / "approval-recovery.json").open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
        print("Distinct real JVM approval histories verified:", ", ".join(result["cases"]))
    finally:
        endpoint.close()
