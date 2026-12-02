import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.request import Request

from capture_stage6 import HTTP
from stage6_observe import protocol_proxy
import stage_gate as gate
import stage6_evidence as evidence


class ScopedClaimEvidenceTest(unittest.TestCase):
    def test_pure_device_rule_names_require_the_exact_durable_identity_and_keep_event_contract(self):
        run = "33097b27-5b61-4eae-b66c-31c98e403cf9"
        rules = [{"name": "propagate-b", "id": "334d4870-59f5-4b6f-970b-91aa9d933ee5", "revision": 1},
                 {"name": "settle-c", "id": "65127834-8879-495f-b698-bf0974c27b23", "revision": 1}]
        start = {"eventType": "RUN_STARTED", "runId": run, "sequence": 1, "simulationTime": 0, "payload": {}}
        events = [start, *[{"eventType": "RULE_ACTION_SCHEDULED", "runId": run, "sequence": i,
                            "simulationTime": i - 2, "payload": {"ruleId": rule["id"], "ruleRevision": 1,
                                                               "causeEventRef": {"runId": run, "sequence": 1}}}
                           for i, rule in enumerate(rules, 2)]]
        required = [{"id": "started", "match": {"eventType": "RUN_STARTED", "simulationTime": 0}, "count": 1}]
        required.extend({"id": rule["name"], "count": 1, "causedBy": "started", "match": {
            "eventType": "RULE_ACTION_SCHEDULED", "simulationTime": i,
            "payload": {"ruleId": rule["name"], "ruleRevision": 1}}} for i, rule in enumerate(rules))
        contract = {"mode": "key-business-events", "forbidden": [{"eventType": "MODEL_REQUESTED"}],
                    "required": required, "auxiliary": []}

        def check(witness, journal=events, ident="e2e-n-deterministic-control"):
            evidence.check_device_events(contract, journal, run, len(journal), 2, case_id=ident,
                                         lifecycle_witness=witness)

        check({"rules": rules})
        check({"rules": rules}, ident="s6-35-deterministic-rule-without-model")
        for wrong in (None, {}, {"rules": rules[:1]}, {"rules": [{**rules[0], "name": "other"}, rules[1]]},
                      {"rules": [{**rules[0], "revision": 2}, rules[1]]},
                      {"rules": [{**rules[0], "id": rules[1]["id"]}, rules[1]]}):
            with self.subTest(witness=wrong), self.assertRaises(gate.GateError):
                check(wrong)
        for rejected in ([*events, {**start, "sequence": 4, "eventType": "MODEL_REQUESTED"}],
                         [start, {**events[1], "payload": {**events[1]["payload"], "ruleId": "propagate-b"}}, events[2]],
                         [start, {**events[1], "payload": {**events[1]["payload"], "ruleRevision": 2}}, events[2]]):
            with self.assertRaises(gate.GateError):
                check({"rules": rules}, rejected)
        with self.assertRaises(gate.GateError):
            check({"rules": rules}, ident="unapproved")

    def test_seven_cases_require_durable_actor_version_and_lease(self):
        run = "a" * 36
        request = "request:one"
        events = [
            {"eventType": "RUN_STARTED", "payload": {}, "agentId": None},
            {"eventType": "REASONING_REQUEST_ENQUEUED", "agentId": "master",
             "payload": {"requestId": request, "dueSimulationTime": 1}},
            {"eventType": "REASONING_REQUEST_CLAIMED", "agentId": "master",
             "payload": {"requestId": request, "round": 1, "inputVersion": 0, "coverageRevision": 0}},
            {"eventType": "REASONING_REQUEST_COMPLETED", "agentId": "master", "payload": {"requestId": request}},
        ]
        for number, event in enumerate(events, 1):
            event.update(runId=run, sequence=number, simulationTime=1)
        witness = {"initialVersion": 0, "initialCoverageRevision": 0, "requests": [
            {"id": request, "agentId": "master", "round": 1, "due": 1, "created": 2, "claimed": 3,
             "lease": None, "attempts": 1, "version": 0, "coverage": 0, "inherited": False}]}
        contract = {"mode": "key-business-events", "forbidden": [], "auxiliary": ["REASONING_REQUEST_CLAIMED"],
                    "required": [{"id": kind, "count": 1, "match": {"eventType": kind, "simulationTime": 1}}
                                 for kind in ("RUN_STARTED", "REASONING_REQUEST_ENQUEUED", "REASONING_REQUEST_COMPLETED")]}
        def check(journal, actual=witness, ident="e2e-n-observed"):
            evidence.check_device_events(contract, journal, run, len(journal), 1,
                                         case_id=ident, claim_witness=actual)
        check(events)
        with self.assertRaises(gate.GateError):
            check(events, ident="unapproved")
        with self.assertRaises(gate.GateError):
            check(events, None)
        for field, value in (("requestId", "unknown"), ("round", 2), ("inputVersion", 1), ("coverageRevision", 2)):
            modified = copy.deepcopy(events)
            modified[2]["payload"][field] = value
            with self.subTest(field=field), self.assertRaises(gate.GateError):
                check(modified)
        modified = copy.deepcopy(events)
        modified[2]["agentId"] = "outsider"
        with self.assertRaises(gate.GateError):
            check(modified)
        duplicate = [*events[:3], {**events[2], "sequence": 4}, {**events[3], "sequence": 5}]
        with self.assertRaises(gate.GateError):
            check(duplicate)
        resumed = copy.deepcopy(witness)
        resumed["requests"][0]["attempts"] = 2
        with self.assertRaises(gate.GateError):
            check(duplicate, resumed)
        def journal(interruption):
            retry = [*events[:3], *interruption, events[2], events[3]]
            return [{**event, "runId": run, "sequence": sequence, "simulationTime": 1}
                    for sequence, event in enumerate(retry, 1)]

        start = {"eventType": "MASTER_TASK_STARTED", "agentId": "master",
                 "payload": {"taskId": "master-task", "inputVersion": 0}}
        cancel = {"eventType": "MASTER_TASK_COMPLETED", "agentId": "master",
                  "payload": {"taskId": "master-task", "status": "CANCELLED"}}
        evidence.verify_claims(journal([start, cancel]), resumed)
        unrelated_cancel = {**cancel, "payload": {**cancel["payload"], "taskId": "other-task"}}
        with self.assertRaisesRegex(gate.GateError, "interruption boundary"):
            evidence.verify_claims(journal([start, unrelated_cancel]), resumed)
        dispatch = {"eventType": "SUBTASK_DISPATCHED", "agentId": "worker",
                    "payload": {"taskId": "subtask", "parentTaskId": "master-task"}}
        approval = {"eventType": "KNOWLEDGE_APPROVAL_REQUESTED", "agentId": "worker",
                    "payload": {"taskId": "subtask", "candidateId": "candidate"}}
        wait = {"eventType": "REASONING_REQUEST_WAITING_INPUT", "agentId": "master",
                "payload": {"requestId": request, "round": 1}}
        resolve = {"eventType": "KNOWLEDGE_APPROVAL_RESOLVED", "agentId": None,
                   "payload": {"candidateId": "candidate", "causeEventRef": {"runId": run, "sequence": 6}}}
        evidence.verify_claims(journal([start, dispatch, approval, wait, resolve]), resumed)
        for payload in ({"candidateId": "other"}, {"causeEventRef": {"runId": "another", "sequence": 6}}):
            unrelated_resolution = {**resolve, "payload": {**resolve["payload"], **payload}}
            with self.assertRaisesRegex(gate.GateError, "interruption boundary"):
                evidence.verify_claims(journal([start, dispatch, approval, wait, unrelated_resolution]), resumed)
        with self.assertRaises(gate.GateError):
            check([*events, {**events[2], "sequence": 5}], resumed)


class OverallReviewTest(unittest.TestCase):
    def test_only_consistent_explicit_pass_can_proceed(self):
        evidence.verify_overall({"status": "PASSED"}, "## 总体结论\n\nPASSED\n")
        evidence.verify_overall({"status": "PASSED"}, "## 1. 总体结论\n**PASSED**，证据见下文。\n")
        for result, review in [
            ({"status": "FAILED"}, "FAILED"), ({"status": "BLOCKED"}, "BLOCKED"),
            ({"status": "PASSED"}, "FAILED"), ({}, "PASSED"),
            ({"status": "UNKNOWN"}, "PASSED"),
        ]:
            with self.subTest(result=result, review=review), self.assertRaises(gate.GateError):
                evidence.verify_overall(result, "## 总体结论\n\n" + review)


class BrowserTest(unittest.TestCase):
    def setUp(self):
        self.contract = {"statePath": "/state", "httpPath": "/state", "ssePath": "/events",
                         "event": "update", "stateFields": ["visible"], "scenarios": ["inspect"],
                         "dom": {"visible": {"selector": "#value", "json": True}}}
        self.state = {"visible": 7}
        self.dom = {"visible": 7}
        self.network = [
            {"id": "req-1", "kind": "HTTP", "method": "GET", "address": "http://127.0.0.1:80/state",
             "status": 200, "body": self.state},
            {"id": "message-1", "kind": "SSE", "address": "http://127.0.0.1:80/events",
             "status": 200, "mimeType": "text/event-stream", "event": "update", "eventId": "1",
             "requestId": "req-2", "data": self.state},
        ]
        self.scenarios = [{"id": "inspect", "httpRef": "req-1", "sseRef": "message-1", "rendered": self.state}]

    def verify(self):
        return evidence.check_browser(self.contract, "http://127.0.0.1:80", self.state, self.network, self.scenarios, self.dom)

    def test_typed_network_and_rendered_state_match_managed_backend(self):
        self.assertEqual({"inspect"}, self.verify())

    def test_missing_sse_missing_scenario_and_wrong_state_are_rejected(self):
        for field, value in [("network", self.network[:1]), ("scenarios", []), ("state", {"visible": 8}), ("dom", {})]:
            with self.subTest(field=field):
                old = getattr(self, field)
                setattr(self, field, value)
                with self.assertRaises(gate.GateError):
                    self.verify()
                setattr(self, field, old)


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.contract = {"statePath": "/state", "faultPath": "/fail", "faultPoint": "before-commit",
                         "faultStatus": 503, "receiptField": "receipts", "before": ["effect-1"],
                         "after": ["effect-1", "effect-2"], "preserveFields": ["receipts", "balance"]}
        self.first = {"before": {"receipts": ["effect-1"], "balance": 50},
                      "fault": {"status": 503, "body": {"faultPoint": "before-commit", "rolledBack": True}},
                      "after": {"receipts": ["effect-1"], "balance": 50}}
        self.second = {"after": {"receipts": ["effect-1", "effect-2"], "balance": 48}}

    def test_actual_fault_and_exactly_once_receipts(self):
        evidence.check_recovery(self.contract, [self.first, self.second])

    def test_no_fault_or_snapshots_and_duplicate_receipt_rejected(self):
        for key in ("fault", "before", "after"):
            with self.subTest(key=key), self.assertRaises(gate.GateError):
                evidence.check_recovery(self.contract, [{k:v for k,v in self.first.items() if k != key}, self.second])
        self.second["after"]["receipts"].append("effect-2")
        with self.assertRaises(gate.GateError):
            evidence.check_recovery(self.contract, [self.first, self.second])


class ProtocolTest(unittest.TestCase):
    def setUp(self):
        self.contract = {"mode": "REAL_LLM", "providerId": "private-deployment",
                         "endpoint": "http://127.0.0.1:9000/v1/chat/completions", "model": "approved-model",
                         "protocol": "OPENAI_CHAT", "operations": ["chat/completions"]}
        self.trace = {"id": "tx1", "endpoint": self.contract["endpoint"], "status": 200, "method": "POST",
                      "request": {"model": "approved-model", "messages": [{}]},
                      "response": {"id": "resp", "model": "approved-model", "choices": [{"message": {"role": "assistant",
                                   "content": "evidence result"}}]}}

    def test_approved_private_endpoint_with_real_protocol_shape(self):
        self.assertEqual({"tx1"}, evidence.check_protocol(self.contract, [self.trace]))

    def test_local_http_and_mock_shape_cannot_satisfy_both_conditions(self):
        for mode, proto, operations in [("REAL_LLM", "OPENAI_CHAT", ["chat/completions"]),
                                       ("REAL_MCP", "MCP_JSON_RPC", ["initialize", "tools/call:reader"])]:
            contract = {**self.contract, "mode": mode, "protocol": proto, "operations": operations}
            for trace in [{"transport": "LOCAL_HTTP_ONLY", "externalRequestExecuted": False},
                          {**self.trace, "response": {"ok": True}}, {**self.trace, "endpoint": "http://127.0.0.1:8000"}]:
                with self.subTest(mode=mode, trace=trace), self.assertRaises(gate.GateError):
                    evidence.check_protocol(contract, [trace])

    def test_protocol_approval_cannot_be_replaced_by_capture_claim(self):
        changed = copy.deepcopy(self.contract)
        changed["mode"] = "MOCK"
        with self.assertRaises(gate.GateError):
            evidence.check_protocol(changed, [self.trace])

    def test_private_approved_mcp_transactions_recorded_by_collector(self):
        class PrivateFixture(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/ordinary":
                    data = b'{"ok":true}'
                else:
                    result = {"protocolVersion": "2025-03-26", "serverInfo": {"name": "fixture"}}
                    if request["method"] == "tools/call":
                        result = {"content": [{"type": "text", "text": "fixture-only result"}]}
                    data = json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)

        with tempfile.TemporaryDirectory() as directory, ThreadingHTTPServer(("127.0.0.1", 0), PrivateFixture) as upstream:
            server = Thread(target=upstream.serve_forever, daemon=True)
            server.start()
            try:
                contract = {"mode": "REAL_MCP", "providerId": "approved-private-fixture",
                            "endpoint": f"http://127.0.0.1:{upstream.server_port}/mcp",
                            "protocol": "MCP_JSON_RPC", "operations": ["initialize", "tools/call:reader"]}
                with protocol_proxy(HTTP, contract, Path(directory) / "transactions") as (proxy, observed):
                    for idx, method in enumerate(("initialize", "tools/call"), 1):
                        request = {"jsonrpc": "2.0", "id": idx, "method": method, "params": {"name": "reader"}}
                        with HTTP.open(Request(proxy, json.dumps(request).encode(),
                                               headers={"Content-Type": "application/json"})) as response:
                            self.assertEqual(idx, json.load(response)["id"])
                    self.assertEqual(2, len(evidence.check_protocol(contract, observed)))
                    self.assertNotIn("fixture-only result", json.dumps(observed))
                ordinary = {**contract, "endpoint": f"http://127.0.0.1:{upstream.server_port}/ordinary"}
                llm = {**self.contract, "endpoint": ordinary["endpoint"]}
                for profile, request in (
                    (ordinary, {"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
                    (llm, {"model": llm["model"], "messages": [{}]}),
                ):
                    with protocol_proxy(HTTP, profile, Path(directory) / profile["mode"]) as (proxy, observed):
                        with HTTP.open(Request(proxy, json.dumps(request).encode(),
                                               headers={"Content-Type": "application/json"})) as response:
                            self.assertEqual({"ok": True}, json.load(response))
                        with self.assertRaisesRegex(gate.GateError, "approved live protocol transactions"):
                            evidence.check_protocol(profile, observed)
            finally:
                upstream.shutdown()
                server.join()
