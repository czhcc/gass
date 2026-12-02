"""Private fixture input for the local deterministic device protocol."""

from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from secrets import token_hex
import sqlite3
from threading import Event, Thread
from time import sleep
from uuid import UUID


def browser_protocol(device):
    class BrowserDeviceProtocol(device.Protocol):
        timeout_next_read = False

        def mcp_reply(self, query):
            reply = super().mcp_reply(query)
            if query["method"] == "tools/call" and self.timeout_next_read:
                self.timeout_next_read = False
                sleep(3.5)
            return reply

    return BrowserDeviceProtocol()


class DeviceFixtureControl:
    def __init__(self, device, product, protocol, unauthorized):
        self.device = device
        self.product = product
        self.protocol = protocol
        self.unauthorized = unauthorized
        self.held_run = None
        self.scenes = device.seed(product, protocol)
        self.runs = set()
        self.fork_comparisons = {}
        self.token = token_hex(24)
        control = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_POST(self):
                if self.path != "/fixture/invoke" or not compare_digest(
                        self.headers.get("X-Stage6-Fixture", ""), control.token):
                    self.send_error(403)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 4096:
                        raise ValueError("invalid fixture request length")
                    body = json.loads(self.rfile.read(length))
                    payload = control.invoke(body)
                except (ValueError, TypeError, KeyError, AssertionError) as error:
                    self.send_error(422, str(error))
                    return
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def invoke(self, body):
        operation = body["operation"]
        if operation == "create" and body.keys() <= {"operation", "pure"}:
            scenario = self.scenes["pure" if body.get("pure") is True else "active"]
            run = self.product.call("POST", f"/scenarios/{scenario}/runs", {})["id"]
            self.runs.add(run)
            return {"run": run, "scenario": scenario, "rules": self.scenes["rules"],
                    "provider": self.device.PROVIDER, "externalId": self.device.SOURCE["externalIdentity"],
                    "deviceId": self.device.D, "observation": self.device.OBSERVATION,
                    "operator": self.device.AUTHORITY["operator"]}
        if operation == "bank" and body.keys() == {"operation"}:
            model = self.product.call("POST", "/models/mock", {})["id"]
            world = self.product.call("POST", "/examples/bank-transfer", {})["id"]
            scenario = self.product.call("POST", "/scenarios", {
                "name": "Reviewer cent transfer", "worldId": world, "maxSteps": 5, "maxEvents": 150,
                "agents": [{"id": "bank", "name": "Bank role", "goal": "Check balances", "modelId": model,
                            "visibleEntityIds": ["account_a", "account_b"], "allowedActions": ["TRANSFER"],
                            "maxDecisions": 5}],
            })["id"]
            run = self.product.call("POST", f"/scenarios/{scenario}/runs", {})["id"]
            return {"run": run}
        if operation == "ranking" and body.keys() == {"operation"}:
            model = self.product.call("POST", "/models/mock", {})["id"]
            world = self.product.call("POST", "/examples/information-leak", {})
            objective = "At tick 0, rank paths from document_f to person_a within the current authorized run graph."
            agent = {"goal": "Read the authorized run graph", "modelId": model,
                     "visibleEntityIds": [row["id"] for row in world["entities"]],
                     "allowedActions": [], "maxDecisions": 5}
            scenario = self.product.call("POST", "/scenarios", {
                "name": "Reviewer authorized fixed-endpoint ranking", "worldId": world["id"],
                "maxSteps": 8, "maxEvents": 150, "objective": objective,
                "scheduling": {"contractVersion": 1, "mode": "EVENT_DRIVEN", "timeUnit": "TICK", "maxWorkPerTime": 50},
                "evaluationPolicy": {"mode": "TEXT_ONLY", "objectiveScope": "RUN_GRAPH", "completionMode": "OBJECTIVE"},
                "agents": [{**agent, "id": "master", "name": "Master", "runtime": {
                    "role": "MASTER", "toolName": "coordinate", "description": "Coordinate", "tools": ["reader"]}},
                    {**agent, "id": "reader", "name": "Reader", "runtime": {
                        "role": "QUERY", "toolName": "reader", "description": "Read the graph", "tools": ["graph_path"]}}],
                "team": {"rootAgentId": "master", "maxDelegationsPerRound": 5, "maxActionsPerRound": 4,
                         "inputActions": {}, "conditions": [], "mockRules": []},
            })["id"]
            run = self.product.call("POST", f"/scenarios/{scenario}/runs", {})["id"]
            return {"run": run}
        if operation == "prepare" and body.keys() == {"operation", "phase"}:
            phase = body["phase"]
            if phase not in {"wait", "approved", "activated"}:
                raise ValueError("unknown fixture boundary")
            run = self.device.start(self.product, self.scenes["active"])
            self.runs.add(run)
            waiting, candidate = self.device.wait_for_approval(self.product, run, self.protocol)
            sequence = waiting["events"][-1]["sequence"]
            if phase != "wait":
                point, _ = self.device.approve(self.product, run, candidate)
                sequence = point["events"][-1]["sequence"]
            if phase == "activated":
                point = self.device.settle_request(self.product, run, self.protocol, True)
                sequence = point["events"][-1]["sequence"]
            return {"run": run, "sequence": sequence, "candidate": candidate}
        if operation == "fork" and body.keys() == {"operation", "run", "sequence", "label"}:
            parent = body["run"]
            if parent not in self.runs or type(body["sequence"]) is not int or not isinstance(body["label"], str):
                raise ValueError("fixture branch requires registered parent, numeric sequence and a label")
            child = self.device.fork(self.product, parent, body["sequence"], body["label"])
            self.runs.add(child)
            return {"run": child}
        if operation == "plan" and body.keys() == {"operation", "run", "phase"}:
            run, phase = body["run"], body["phase"]
            if run not in self.runs:
                raise ValueError("unknown fixture run")
            if phase == "wait":
                self.plan_wait(run)
            elif phase == "activation":
                self.device.activation_script(self.protocol, self.product, run)
                self.protocol.browser_evaluation = True
            elif phase == "evaluation":
                self.device.evaluate_script(self.protocol, self.product, run)
            elif phase in {"skip", "resolve"}:
                self.protocol.script(self.product, run, "skip-intervention",
                                     [("generate_response", {"response": self.device.APPROVAL.REPORT})])
            else:
                raise ValueError("unknown fixture protocol phase")
            return {"run": run, "phase": phase}
        if operation == "status" and body.keys() == {"operation", "run"} and body["run"] in self.runs:
            return {"model": len(self.protocol.operations), "mcp": len(self.protocol.mcp),
                    "outstanding": len(self.protocol.commands), "violations": len(self.protocol.violations)}
        if operation in {"pause-activation", "held", "release"} and body.keys() == {"operation", "run"}:
            run = body["run"]
            if run not in self.runs or (operation != "pause-activation" and run != self.held_run):
                raise ValueError("fixture has no such suspended operation")
            if operation == "pause-activation":
                if self.held_run is not None:
                    raise ValueError("fixture already holds an activation operation")
                self.held_run = run
                self.protocol.reached, self.protocol.wait_before_action = Event(), Event()
                self.device.activation_script(self.protocol, self.product, run)
            elif operation == "release":
                self.protocol.wait_before_action.set()
                self.protocol.wait_before_action = None
                self.protocol.commands.clear()
                self.held_run = None
            return {"run": run, "held": self.protocol.reached.is_set()}
        if operation == "expire" and body.keys() == {"operation", "run", "candidate"} and body["run"] in self.runs:
            with sqlite3.connect(self.product.database) as direct:
                rows = direct.execute("UPDATE simulation_knowledge_candidate SET created_at=0 "
                                      "WHERE run_id=? AND candidate_id=?", (body["run"], body["candidate"])).rowcount
                if rows != 1:
                    raise ValueError("fixture expected exactly one candidate to expire")
            return {"candidate": body["candidate"]}
        if operation == "timeout" and body.keys() == {"operation", "run"} and body["run"] in self.runs:
            if self.protocol.commands or self.protocol.timeout_next_read:
                raise ValueError("fixture cannot arm a timeout during another exchange")
            self.protocol.timeout_next_read = True
            return {"run": body["run"]}
        if operation == "denied" and body.keys() == {"operation", "run", "candidate", "action"}:
            run, candidate, action = body["run"], body["candidate"], body["action"]
            if (run not in self.runs or action not in {"import", "inspect", "query", "revoke"}
                    or str(UUID(candidate)) != candidate):
                raise ValueError("unknown fixture denial case")
            ownership = self.product.rows("SELECT candidate_id FROM simulation_knowledge_candidate "
                                          "WHERE run_id=? AND candidate_id=?", (run, candidate))
            assert ownership == [(candidate,)]
            operation_paths = {"import": ("imports", {"candidateId": candidate}),
                               "inspect": (f"candidates/{candidate}/preview", None),
                               "query": ("query", {"providerCode": self.device.PROVIDER, "query": self.device.QUERY}),
                               "revoke": ("grants/revoke", {"roleId": self.device.READER, "objectId": self.device.D})}
            path, body = operation_paths[action]
            route = f"/runs/{run}/knowledge/" + path
            before = self.product.checkpoint(run)
            response = self.unauthorized.exchange("GET" if body is None else "POST", route, body)
            after = self.product.checkpoint(run)
            assert before["time"] == after["time"] and before["version"] == after["version"]
            assert before["state"] == after["state"] and before["receipts"] == after["receipts"]
            assert response["status"] in (400, 403, 404)
            return {"run": run, "actor": self.device.AUTHORITY["unauthorizedControl"], "address": "/api" + route,
                    "status": response["status"], "reply": response["body"], "before": before["version"], "after": after["version"]}
        if operation == "compare-forks" and body.keys() == {"operation", "run", "controlRun", "importRun", "candidate"}:
            parent, baseline, imported = body["run"], body["controlRun"], body["importRun"]
            if (parent not in self.runs or len({parent, baseline, imported}) != 3
                    or not all(str(UUID(value)) == value for value in (baseline, imported, body["candidate"]))):
                raise ValueError("fixture comparison requires a registered parent and two different children")
            if parent in self.fork_comparisons:
                raise ValueError("fixture comparison was already captured for this parent")
            comparison = self.compare_forks(parent, baseline, imported, body["candidate"])
            self.fork_comparisons[parent] = comparison
            return comparison
        raise ValueError("unsupported fixture operation")

    def plan_wait(self, run):
        device = self.device

        def candidate():
            frame = self.product.checkpoint(run)
            qualified = [event["payload"]["candidateId"] for event in frame["events"]
                         if event["eventType"] == "EXTERNAL_GRAPH_QUERY" and event["payload"].get("taskId")
                         and event["payload"].get("actor") == device.READER
                         and event["payload"].get("inputVersion") == frame["version"]]
            assert len(qualified) == 1, "expected one current-version candidate from the frozen Worker"
            return {"candidateId": qualified[0]}

        self.protocol.script(self.product, run, "waiting-approval", [
            ("local_query", {"goal": device.ORACLE["mock"]["taskGoals"][device.LOCAL]}),
            ("graph_query", {"tool": "graph_subgraph", "arguments": {}}), (None, None),
            ("provider_query", {"goal": device.ORACLE["mock"]["taskGoals"][device.READER]}),
            ("external_graph_query", {"provider": device.PROVIDER, **device.QUERY}),
            ("world_request_import", candidate),
            (None, None), ("generate_response", {"response": device.APPROVAL.REPORT}),
        ])

    def compare_forks(self, parent, baseline, imported, candidate):
        arms = []
        prefix = f"/runs/{parent}"
        parent_before = self.product.checkpoint(parent)
        evidence = self.device.APPROVAL.single_event(parent_before, "EXTERNAL_GRAPH_QUERY")
        source = evidence["payload"]
        assert source["candidateId"] == candidate and source["providerCode"] == self.device.PROVIDER
        assert source["inputVersion"] == 2 and source["coverage"]["completeness"] == "PARTIAL"
        for run, version in ((baseline, 2), (imported, 3)):
            route = f"/runs/{run}"
            frame = self.product.checkpoint(run)
            edge = self.device.APPROVAL.single_event(frame, "BRANCH_CREATED")
            cut = edge["payload"]["parentSequence"]
            assert edge["payload"]["parentRunId"] == parent and (frame["time"], frame["version"]) == (1, version)
            source = self.product.call("GET", prefix + f"/replay?sequence={cut}")
            state = self.product.call("GET", route + "/state")
            assert all(source[key] == state[key] for key in ("entities", "relations", "simulationTime", "version"))
            workbench = self.product.call("GET", route + "/workbench")
            provenance = self.product.call("GET", route + f"/knowledge/provenance?objectId={self.device.D}")
            imports = self.product.rows("SELECT candidate_id,provider_code,event_sequence FROM simulation_knowledge_import "
                                        "WHERE run_id=? ORDER BY import_order", (run,))
            visible = any(entity["id"] == self.device.D for entity in state["entities"])
            assert visible == bool(provenance) == bool(imports) == (version == 3)
            if version == 3:
                assert imports[0][:2] == (candidate, self.device.PROVIDER)
                assert any(row["origin"] == "EXTERNAL" and row["sourceVersion"] == self.device.SOURCE["dataRevision"]
                           for row in provenance)
            else:
                refusal = self.product.exchange("GET", route + f"/knowledge/candidates/{candidate}/preview")
                assert refusal["status"] == 400
            assert self.product.checkpoint(run) == frame
            arms.append({"run": run, "branch": edge, "snapshot": state, "parentAtCut": source, "provenance": provenance,
                         "sqliteImports": imports, "coverageRevision": workbench["coverage"],
                         "frozenRules": workbench["frozenRules"], "beforeAndAfterEqual": True})
        assert arms[0]["branch"]["payload"]["parentSequence"] < arms[1]["branch"]["payload"]["parentSequence"]
        assert arms[0]["frozenRules"] == arms[1]["frozenRules"]
        assert self.product.checkpoint(parent) == parent_before
        return {"parent": parent, "arms": arms, "candidate": evidence}
