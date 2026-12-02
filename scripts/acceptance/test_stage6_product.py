import copy
import json
import tempfile
import unittest
from pathlib import Path

import stage_gate as gate
import stage6_evidence as evidence
import stage6_product as product


class ReceiptRecoveryIdentityTest(unittest.TestCase):
    def test_one_managed_receipt_fault_cannot_be_shared_by_different_recovery_cases(self):
        one = {"s6-19-fault": {"phase": "fault"}, "s6-19-recovered": {"phase": "recovered"}}
        self.assertEqual(product.receipt_recovery_facts(one), {
            "s6-19-fault": "recovery:fault", "s6-19-recovered": "recovery:recovered"})
        with self.assertRaisesRegex(gate.GateError, "separately managed"):
            product.receipt_recovery_facts({**one, "another-fault": {"phase": "fault"},
                                            "another-recovered": {"phase": "recovered"}})
        with self.assertRaisesRegex(gate.GateError, "separately managed"):
            product.receipt_recovery_facts({"s6-19-fault": {"phase": "fault"},
                                            "s6-38-recovered": {"phase": "recovered"}})


class ReasoningRecoveryIdentityTest(unittest.TestCase):
    def test_new_driver_does_not_reinterpret_the_receipt_sample(self):
        driver = ["python", "review-fixtures/stage-06/jvm-recovery.py"]
        proof = {"recovery": {"profile": product.PROFILE}}
        self.assertTrue(product.uses_reasoning_recovery({"argv": driver, "proof": proof}))
        self.assertFalse(product.uses_reasoning_recovery({"argv": ["python", "scripts/acceptance/stage6_product_recovery_fixture.py"],
                                                          "proof": proof}))

    def test_supported_assertions_reject_unrelated_or_incomplete_phase_pairs(self):
        pair = {"s6-18-fault": {"phase": "fault"}, "s6-18-recovered": {"phase": "recovered"}}
        self.assertTrue(product.reasoning_assertions_supported(pair))
        self.assertFalse(product.reasoning_assertions_supported({"s6-18-fault": {"phase": "recovered"},
                                                                 "s6-18-recovered": {"phase": "fault"}}))
        self.assertFalse(product.reasoning_assertions_supported({"s6-18-fault": {"phase": "fault"}}))
        for prefix in ("s6-19", "s6-20", "s6-21"):
            with self.subTest(prefix=prefix):
                self.assertTrue(product.reasoning_assertions_supported({**pair, f"{prefix}-fault": {"phase": "fault"},
                                                                        f"{prefix}-recovered": {"phase": "recovered"}}))
        for prefix in ("s6-38", "e2e-o", "unbound"):
            with self.subTest(prefix=prefix):
                self.assertFalse(product.reasoning_assertions_supported({**pair, f"{prefix}-fault": {"phase": "fault"},
                                                                         f"{prefix}-recovered": {"phase": "recovered"}}))

    def test_device_provider_only_enables_for_pinned_browser_driver_and_exact_fixture_bytes(self):
        command = ["node", "review-fixtures/stage-06/device-e2e.mjs"]
        definition = {"argv": command, "proof": {"browser": {"profile": product.PROFILE}},
                      "fixtures": dict(product.DEVICE_BROWSER_FIXTURES)}
        self.assertTrue(product.uses_managed_device_browser(definition))
        self.assertFalse(product.uses_managed_device_browser({**definition, "fixtures": {}}))
        with self.assertRaisesRegex(gate.GateError, "bound real product browser"):
            product.uses_managed_device_browser({**definition, "argv": ["node", "other.mjs"]})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            substitution = {**definition, "fixtures": {**definition["fixtures"], product.DEVICE_FIXTURE: "0" * 64}}
            with self.assertRaisesRegex(gate.GateError, "exact fixture pins"):
                product.load_device_runtime(root, substitution)
            candidate = root / "other.py"
            candidate.write_text("raise AssertionError('unapproved code executed')", encoding="utf-8")
            with self.assertRaisesRegex(gate.GateError, "unrecognized managed fixture"):
                product.load_pinned_recovery_module(root, candidate.name, "0" * 64)

    def test_device_reconnect_uses_exact_same_run_journal_tail_and_cursor(self):
        run = "f52b908e-a339-40e1-b3c2-07d910553ee6"
        origin = "http://127.0.0.1:4000"
        events = [{"runId": run, "sequence": n} for n in (1, 2, 3)]
        capture = {"address": origin + f"/api/runs/{run}/stream?after=0", "lastEventId": 2,
                   "status": 200, "mediaType": "text/event-stream", "frames": events[2:],
                   "raw": "event:simulation\nid:3\ndata:" + json.dumps(events[-1]) + "\n\n"}
        product.verify_device_stream(capture, origin, run, 2, events)
        for changed in ({**capture, "lastEventId": 1}, {**capture, "frames": [events[1], events[2]]},
                        {**capture, "frames": [{**events[2], "runId": "foreign"}]},
                        {**capture, "raw": capture["raw"].replace("id:3", "id:2")}):
            with self.assertRaisesRegex(gate.GateError, "SSE"):
                product.verify_device_stream(changed, origin, run, 2, events)

    def test_restart_allows_only_the_interrupted_task_cancellation_audit(self):
        start = {"eventType": "MASTER_TASK_STARTED", "agentId": "master", "payload": {"taskId": "started-task"}}
        cancel = {"eventType": "MASTER_TASK_COMPLETED", "agentId": "master", "simulationTime": 1,
                  "payload": {"taskId": "started-task", "status": "CANCELLED", "result": {
                      "message": "Task cancelled after application restart", "receipts": []}}}
        self.assertTrue(product.recovery_journal_matches("after-action", [start], [start, cancel], 1))
        self.assertFalse(product.recovery_journal_matches("before-model", [start], [start, cancel], 1))
        self.assertFalse(product.recovery_journal_matches("after-action", [start], [start, cancel, cancel], 1))
        wrong_task = {**cancel, "payload": {**cancel["payload"], "taskId": "not-started"}}
        self.assertFalse(product.recovery_journal_matches("after-action", [start], [start, wrong_task], 1))

    def test_rejects_unrelated_retry_and_paused_lease(self):
        endpoint = "http://127.0.0.1:9044/api/runs/island/step"
        expected = {"address": endpoint, "status": 200, "command": "managed-after-action"}
        self.assertTrue(product.recovery_steps_match("after-action", [expected], endpoint))
        self.assertFalse(product.recovery_steps_match("after-action", [{**expected, "command": "other"}], endpoint))
        self.assertFalse(product.recovery_steps_match("after-action", [expected, expected], endpoint))
        active = {"lease_sequence": 13}
        cleared = {"lease_sequence": None}
        self.assertTrue(product.pause_lease_cleared([active, cleared, cleared]))
        self.assertFalse(product.pause_lease_cleared([active, active, cleared]))

    def test_sqlite_request_cannot_replace_exact_rest_request(self):
        run = "01234567-89ab-4def-8123-456789abcdef"
        origin = "http://127.0.0.1:9044"
        point = {"address": origin + "/api/runs/" + run, "events": [],
                 "state": {"runId": run, "simulationTime": 1},
                 "requests": [{"requestId": "r1", "status": "READY", "dueSimulationTime": 1,
                               "round": None, "attempts": 0}],
                 "sqliteRequests": [{"request_id": "r1", "status": "PENDING", "due_time": 1,
                                     "round": None, "attempts": 0}]}
        product.check_reasoning_point(point, origin, run)
        point["sqliteRequests"][0]["request_id"] = "foreign"
        with self.assertRaisesRegex(gate.GateError, "REST requests differ"):
            product.check_reasoning_point(point, origin, run)

    def test_late_gateway_trace_requires_actual_rejection_and_keeps_receipt(self):
        run = "01234567-89ab-4def-8123-456789abcdef"
        frame = {"runId": run, "version": 1, "simulationTime": 1}
        receipt = {"runId": run, "eventType": "ACTION_ACCEPTED", "payload": {"actionType": "FAIL"}}
        sample = {"run": run, "oldLease": 13, "actualRejection": "java.util.concurrent.CancellationException",
                  "beforeState": frame, "afterState": frame, "proposal": {"actionType": "RESET", "targetId": "A"},
                  "beforeRequest": {"status": "RUNNING", "requestId": "request-1"},
                  "afterRequest": {"status": "CANCELLED", "requestId": "request-1"},
                  "beforeReceipts": [receipt], "afterReceipts": [receipt]}
        product.verify_late_gateway_trace(sample, set())
        for mutation in ({"actualRejection": None}, {"afterReceipts": []}, {"oldLease": None}):
            with self.assertRaises(gate.GateError):
                product.verify_late_gateway_trace({**sample, **mutation}, set())


class DeviceEventMatchTest(unittest.TestCase):
    def setUp(self):
        self.before = {"runId": "run", "version": 0, "simulationTime": 0}
        self.after = {"runId": "run", "version": 2, "simulationTime": 2}
        self.case = {
            "expected": {"before": {"version": 0}, "after": {"version": 2}},
            "preserve": ["runId"],
            "eventMatch": {"mode": "key-business-events", "required": [
                {"id": "start", "match": {"eventType": "RUN_STARTED", "simulationTime": 0}, "count": 1},
                {"id": "fault", "match": {"eventType": "WORLD_STATE_CHANGED", "simulationTime": 0,
                                          "payload": {"targetId": "A"}}, "count": 1},
                {"id": "restore", "match": {"eventType": "WORLD_STATE_CHANGED", "simulationTime": 2,
                                            "payload": {"targetId": "C"}}, "count": 1, "causedBy": "fault"},
            ], "forbidden": [{"eventType": "ACTION_REJECTED", "payload": {"targetId": "E"}}],
               "auxiliary": ["RULE_MATCH_RECORDED"]},
        }
        self.events = [
            self.event("RUN_STARTED", 0),
            self.event("WORLD_STATE_CHANGED", 0, targetId="A"),
            self.event("RULE_MATCH_RECORDED", 1),
            self.event("WORLD_STATE_CHANGED", 2, targetId="C", causeEventRef={"runId": "run", "sequence": 2}),
        ]

    @staticmethod
    def event(kind, time, **payload):
        return {"runId": "run", "eventType": kind, "simulationTime": time, "payload": payload}

    def observe(self, events, case=None, tail=None, digest=None):
        journal = [{"sequence": number, **event} for number, event in enumerate(events, 1)]
        product.verify_device_state(
            case if case is not None else self.case, self.before, {**self.after, "events": journal},
            {"sequence": len(events) if tail is None else tail,
             "eventJournalSha256": product.journal_digest(journal) if digest is None else digest},
        )

    def test_matches_key_events_with_variable_auxiliary_audit(self):
        evidence.validate_state({"kind": "device-state", "cases": {"device": self.case}},
                                {"stateKinds": {"acceptance": ["device-state"]}}, sample=False)
        self.observe(self.events)
        self.observe(self.events + [self.event("RULE_MATCH_RECORDED", 2)])

    def test_rejects_missing_duplicate_reordered_or_wrong_time_and_cause(self):
        start, fault, audit, restore = self.events
        cases = {
            "missing key": [start, audit, restore],
            "duplicate effect": [start, fault, audit, restore, restore],
            "wrong order": [start, restore, fault],
            "wrong time": [start, fault, audit, {**restore, "simulationTime": 1}],
            "wrong cause": [start, fault, audit,
                            {**restore, "payload": {**restore["payload"], "causeEventRef": {"runId": "run", "sequence": 1}}}],
            "foreign cause": [start, fault, audit,
                              {**restore, "payload": {**restore["payload"], "causeEventRef": {"runId": "other", "sequence": 2}}}],
            "forbidden": [*self.events, self.event("ACTION_REJECTED", 2, targetId="E")],
            "unknown effect": [*self.events, self.event("WORLD_STATE_CHANGED", 2, targetId="D")],
            "foreign run": [start, fault, {**audit, "runId": "other"}, restore],
            "sequence gap": [start, fault, {**audit, "sequence": 9}, restore],
        }
        for label, events in cases.items():
            with self.subTest(label=label), self.assertRaises(gate.GateError):
                self.observe(events)
        with self.assertRaises(gate.GateError):
            self.observe(self.events, tail=5)
        with self.assertRaisesRegex(gate.GateError, "independent SQLite"):
            self.observe(self.events, digest="0" * 64)

    def test_rejects_unknown_mode_non_audit_allowlist_and_mixed_modes(self):
        for edit in ("mode", "auxiliary", "exact", "self-cause"):
            case = copy.deepcopy(self.case)
            if edit == "mode":
                case["eventMatch"]["mode"] = "anything"
            elif edit == "auxiliary":
                case["eventMatch"]["auxiliary"].append("WORLD_STATE_CHANGED")
            elif edit == "exact":
                case["expected"]["after"]["events"] = [{"eventType": "RUN_STARTED"}]
            else:
                case["eventMatch"]["required"][1]["causedBy"] = "fault"
            with self.subTest(edit=edit), self.assertRaises(gate.GateError):
                evidence.validate_state({"kind": "device-state", "cases": {"device": case}},
                                        {"stateKinds": {"acceptance": ["device-state"]}}, sample=False)

    def test_exact_matching_keeps_existing_list_semantics(self):
        case = {"expected": {"before": {"version": 0}, "after": {"version": 2, "events": [
            {"eventType": item["eventType"]} for item in self.events]}}, "preserve": ["runId"]}
        self.observe(self.events, case)
        with self.assertRaises(gate.GateError):
            self.observe(self.events + [self.event("RULE_MATCH_RECORDED", 2)], case)

    def test_ambiguous_business_and_forbidden_audit_events_fail(self):
        case = copy.deepcopy(self.case)
        case["eventMatch"]["required"].append({
            "id": "another-effect", "match": {"eventType": "WORLD_STATE_CHANGED", "simulationTime": 2}, "count": 1,
        })
        with self.assertRaisesRegex(gate.GateError, "ambiguous"):
            self.observe(self.events, case)
        case = copy.deepcopy(self.case)
        case["eventMatch"]["forbidden"].append({"eventType": "RULE_MATCH_RECORDED"})
        with self.assertRaisesRegex(gate.GateError, "forbidden"):
            self.observe(self.events, case)


class ProductEvidenceTest(unittest.TestCase):
    def test_device_window_requires_current_run_before_observation(self):
        backend = "http://127.0.0.1:18081"
        first = "9dfe8d00-d7da-49cf-b2da-7fced0f812da"
        second = "ecd2455c-d693-4db6-9c18-e7726331261f"

        def scene(run, start):
            events = [{"runId": run, "sequence": 1}, {"runId": run, "sequence": 2}]
            body = {"runId": run, "version": 0, "simulationTime": 0}
            point = {"runId": run, "sequence": 1, "state": body,
                     "eventJournalSha256": product.journal_digest(events[:1])}
            return {
                "start": start, "navigation": {"sequence": start + 2},
                "before": {"method": "GET", "status": 200, "address": f"{backend}/api/runs/{run}/state", "body": body},
                "beforeObservation": {"runId": run, "sequence": start + 1, "point": point, "pointAfter": point},
                "events": {"body": events}, "endPoint": {"runId": run, "sequence": 2,
                                                        "state": {**body, "version": 1}},
            }

        first_window, switched = scene(first, 2), scene(second, 8)
        product.verify_device_before(first_window, backend, first)
        product.verify_device_before(switched, backend, second)
        for edit in (
            {"before": None},
            {"before": first_window["before"], "beforeObservation": first_window["beforeObservation"]},
            {"before": first_window["before"]},
            {"beforeObservation": {**switched["beforeObservation"], "sequence": 10}},
            {"beforeObservation": {**switched["beforeObservation"], "pointAfter": {}}},
            {"beforeObservation": {**switched["beforeObservation"], "point": {
                **switched["beforeObservation"]["point"], "eventJournalSha256": "0" * 64}}},
            {"endPoint": {**switched["endPoint"], "state": {**switched["endPoint"]["state"], "simulationTime": -1}}},
        ):
            with self.subTest(edit=edit), self.assertRaises(gate.GateError):
                product.verify_device_before({**switched, **edit}, backend, second)

    def test_rest_same_point_and_clock_only_progression(self):
        state = {"runId": "run", "version": 2, "simulationTime": 5, "entities": [], "relations": []}
        observed = {"runId": "run", "parentRunId": "parent", "forkSequence": 1, "sequence": 11, "state": state}
        product.verify_rest_point(state, observed, observed, observed, [])
        later = {**observed, "sequence": 13, "state": {**state, "simulationTime": 6}}
        events = [{"runId": "run", "sequence": 12, "simulationTime": 6, "eventType": "ROUND_STARTED"},
                  {"runId": "run", "sequence": 13, "simulationTime": 6, "eventType": "ROUND_COMPLETED"}]
        product.verify_rest_point(state, observed, observed, later, events)
        bad = [
            ({**state, "simulationTime": 6}, observed, observed, later, events),
            (state, observed, observed, later, []),
            (state, observed, observed, {**later, "parentRunId": "different"}, events),
            (state, observed, {**observed, "sequence": 10}, later, events),
            (state, observed, observed, later, [{**events[0], "runId": "other"}, events[1]]),
            (state, {**observed, "sequence": None}, observed, later, events),
        ]
        for inputs in bad:
            with self.subTest(inputs=inputs), self.assertRaises(gate.GateError):
                product.verify_rest_point(*inputs)

    def test_native_delivery_order_and_reconnect_are_distinct(self):
        def message(arrival, event, connection="a", started=4, auth="authority"):
            return {"sequence": arrival, "requestSequence": started,
                    "value": {"kind": "SSE", "requestId": connection, "proxyRef": connection,
                              "data": {"sequence": event}, "delivery": "native", "authority": auth}}

        first, second = message(8, 3), message(9, 4)
        product.verify_delivery([first, second], {}, None, "authority")
        product.verify_delivery([first, second, message(12, 4, "b", 10)], {}, None, "authority")
        for rows in (
            [first, {**second, "sequence": 7}], [message(8, 4), message(9, 3)],
            [first, message(12, 4, "b", 10), message(13, 5)],
            [first, message(12, 4, "b", 10, "prior-authority")],
        ):
            with self.subTest(rows=rows), self.assertRaises(gate.GateError):
                product.verify_delivery(rows, {}, None, "authority")

    def test_intentional_fault_has_prior_authorization_and_observed_delivery(self):
        rows = [{"sequence": i + 10, "requestSequence": 3, "value": {
            "kind": "SSE", "requestId": "a", "proxyRef": "a", "delivery": "injected" if i < 3 else "native",
            "authority": "authority", "data": {"sequence": n}}}
                for i, n in enumerate((4, 3, 4, 5))]
        record = {"a": {"fault": {"source": "reverse-first-pair-repeat", "received": [3, 4],
                                   "delivered": [4, 3, 4]}}}
        product.verify_delivery(rows, record, "reverse-first-pair-repeat", "authority")
        for ledger, mode in (({}, "reverse-first-pair-repeat"), (record, None),
                             ({"a": {"fault": {**record["a"]["fault"], "received": [4, 3]}}},
                              "reverse-first-pair-repeat")):
            with self.subTest(mode=mode), self.assertRaises(gate.GateError):
                product.verify_delivery(rows, ledger, mode, "authority")
        reconnect = {**rows[-1], "requestSequence": 12, "value": {
            **rows[-1]["value"], "requestId": "b", "proxyRef": "b"}}
        reset = {"a": {**record["a"], "disconnectAfterFault": True}, "b": {"lastEventId": 4}}
        product.verify_delivery([*rows[:3], reconnect], reset, "reverse-first-pair-repeat", "authority")
        with self.assertRaisesRegex(gate.GateError, "did not reconnect"):
            product.verify_delivery([*rows[:3], reconnect], {**reset, "b": {"lastEventId": 3}},
                                    "reverse-first-pair-repeat", "authority")

    def test_read_only_window_needs_complete_attributed_requests_and_effects(self):
        before = {"runId": "run", "sequence": 4, "state": {}, "queue": [], "receipts": [], "usage": [],
                  "external": {"queries": [], "candidates": [], "imports": []},
                  "serviceCalls": {"modelRequests": 0, "externalQueries": 0}}
        request = {"ref": "a", "method": "GET", "path": "/api/runs/run/replay", "status": 200,
                   "frame": "top", "loader": "loader", "sequence": 7}
        observed = {"a": {"window": "history", "authority": "authority", "method": "GET",
                           "path": request["path"], "status": 200}}
        window = {"id": "history", "start": 5, "end": 10, "navigation": {"frame": "top", "loader": "loader",
                  "url": "http://127.0.0.1:17000/"}, "otherRequests": [],
                  "requestCatalogue": [request], "historyBefore": before, "historyAfter": before}
        product.verify_history(window, observed, "run", "authority")
        for altered, ledger in (
            ({**window, "requestCatalogue": []}, observed),
            ({**window, "requestCatalogue": [{**request, "method": "POST", "status": 405}]},
             {"a": {**observed["a"], "method": "POST", "status": 405}}),
            (window, {"a": {**observed["a"], "window": "other"}}),
            ({**window, "historyAfter": {**before, "usage": [{"requests": 1}]}}, observed),
            ({**window, "otherRequests": [{"origin": "http://127.0.0.1:17001", "path": "/write",
                                          "frame": "top", "loader": "loader", "method": "POST", "sequence": 8}]}, observed),
        ):
            with self.subTest(altered=altered), self.assertRaises(gate.GateError):
                product.verify_history(altered, ledger, "run", "authority")

        for endpoint in ("workbench", "reasoning-requests"):
            path = f"/api/runs/run/{endpoint}"
            read = {**request, "ref": "b", "path": path, "sequence": 8}
            forwarded = {**observed["a"], "path": path}
            with self.subTest(endpoint=endpoint):
                product.verify_history({**window, "requestCatalogue": [request, read]},
                                       {**observed, "b": forwarded}, "run", "authority")
                for change in ({"method": "POST"}, {"path": f"/api/runs/other/{endpoint}"},
                               {"path": path + "/unknown"}):
                    with self.subTest(change=change), self.assertRaisesRegex(gate.GateError, "unapproved read"):
                        product.verify_history({**window, "requestCatalogue": [request, {**read, **change}]},
                                               {**observed, "b": {**forwarded, **change}}, "run", "authority")

    def test_real_authentication_requires_unauthorized_and_authorized_observations(self):
        origin = "http://127.0.0.1:18081"
        auth = {"origin": origin, "anonymousRead": 401, "invalidSessionRead": 401,
                "login": 200, "identity": 200}
        product.verify_auth(auth, origin)
        for edit in ({"identity": 401}, {"invalidSessionRead": 200}, {"origin": "http://127.0.0.1:18082"}):
            with self.subTest(edit=edit), self.assertRaises(gate.GateError):
                product.verify_auth({**auth, **edit}, origin)

    def test_actual_state_stream_and_cursor_routes(self):
        origin = "http://127.0.0.1:18081"
        run = "9dfe8d00-d7da-49cf-b2da-7fced0f812da"
        self.assertEqual(product.run_route(origin + "/api/runs/" + run + "/state", origin), (run, "state", None))
        self.assertEqual(product.run_route(origin + "/api/runs/" + run + "/stream?after=4", origin), (run, "stream", 4))
        for url in (origin + "/api/runs/" + run + "/stream?after=4&after=1",
                    origin + "/api/runs/" + run + "/stream?after=-1",
                    origin + "/api/runs/" + run + "/state#other",
                    "http://127.0.0.1:18082/api/runs/" + run + "/state"):
            with self.subTest(url=url), self.assertRaises(gate.GateError):
                product.run_route(url, origin)

    def test_real_same_document_boundary_needs_operation_and_same_frame(self):
        navigation = {"frame": "top", "loader": "page", "route": "#/studio", "sequence": 7, "kind": "document"}
        window = {"start": 10, "end": 18, "navigation": {**navigation, "sequence": 11, "kind": "same-document"}}
        self.assertEqual(product.verify_boundary(window, "same-document", 10, navigation), 18)
        for edit in ({"sequence": 9}, {"frame": "child"}, {"loader": "other"}, {"kind": "document"}):
            with self.subTest(edit=edit), self.assertRaises(gate.GateError):
                product.verify_boundary({**window, "navigation": {**window["navigation"], **edit}},
                                        "same-document", 10, navigation)

    def test_stream_event_binds_persisted_event_and_state_identity(self):
        actual = {"runId": "r", "sequence": 4, "simulationTime": 1, "eventType": "RUN_STARTED"}
        state = {"runId": "r", "version": 1, "simulationTime": 1}
        product.verify_event(actual, "4", 3, [actual], state)
        for item, ident, cursor, events in (
            ({**actual, "runId": "wrong"}, "4", 3, [actual]),
            (actual, "5", 3, [actual]), (actual, "4", 4, [actual]), (actual, "4", 3, []),
        ):
            with self.subTest(ident=ident, cursor=cursor), self.assertRaises(gate.GateError):
                product.verify_event(item, ident, cursor, events, state)


class ProductReconnectTest(unittest.TestCase):
    def setUp(self):
        self.address = "http://127.0.0.1:18081/api/runs/9dfe8d00-d7da-49cf-b2da-7fced0f812da/stream?after=111"
        self.persisted = [{"sequence": value} for value in range(112, 117)]
        self.proxy = {"first": {"disconnectAfterFault": True}, "resumed": {"lastEventId": 113}}
        self.window = {
            "start": 2, "end": 31, "navigation": {"frame": "frame", "loader": "loader",
                                                 "url": "http://127.0.0.1:18081/"},
            "dom": {"timeline": [111, 112, 113, 114, 115, 116]},
            "sseConnections": [self.connection("first", 5, 6, 14), self.connection("resumed", 18, 19)],
            "sseClient": [self.signal("open", 7), self.signal("error", 15, 113), self.signal("open", 20)],
        }
        self.rows = [self.event("first", 10, 113, "injected"), self.event("first", 11, 112, "injected"),
                     self.event("first", 12, 113, "injected"), self.event("resumed", 21, 114),
                     self.event("resumed", 23, 115), self.event("resumed", 24, 116)]

    def connection(self, ref, request, response, end=None):
        return {"requestId": ref, "proxyRef": ref, "address": self.address, "frame": "frame", "loader": "loader",
                "requestSequence": request, "responseSequence": response,
                "end": {"requestId": ref, "proxyRef": ref, "kind": "finished", "sequence": end} if end else None}

    def signal(self, kind, sequence, checkpoint=None, client=1, address=None):
        return {"kind": kind, "sequence": sequence, "address": address or self.address, "frame": "frame",
                "checkpoint": checkpoint, "client": client}

    def event(self, ref, arrival, sequence, delivery="native", address=None):
        connection = next(row for row in self.window["sseConnections"] if row["proxyRef"] == ref)
        return {"sequence": arrival, "requestSequence": connection["requestSequence"],
                "responseSequence": connection["responseSequence"],
                "value": {"requestId": ref, "proxyRef": ref, "address": address or self.address, "delivery": delivery,
                          "authority": "session", "data": {"sequence": sequence}}}

    def verify(self, policy=None, *, fault=True):
        product.verify_reconnect(self.window, self.rows, self.proxy, self.persisted,
                                 policy or {"strategy": "checkpoint"}, injected=fault)

    def test_t01_normal_single_connection_order(self):
        rows = [self.event("first", 10, 112), self.event("first", 11, 113)]
        self.assertEqual(product.verify_delivery(rows, {}, None, "session"), [])

    def test_t02_native_reversed_arrival_rejected(self):
        rows = [self.event("first", 10, 113), self.event("first", 11, 112)]
        with self.assertRaisesRegex(gate.GateError, "arrival order"):
            product.verify_delivery(rows, {}, None, "session")

    def test_t03_reconnect_uses_actual_client_checkpoint(self):
        self.verify()
        # The transport dispatched 112 before disconnect although CDP has seen
        # 113. The resumed connection must deliver 113 as well as the tail.
        self.window["sseClient"][1]["checkpoint"] = 112
        self.proxy["resumed"]["lastEventId"] = 112
        self.rows.insert(3, self.event("resumed", 20, 113))
        self.verify()

    def test_t04_missing_disconnect_rejected(self):
        self.proxy["first"].pop("disconnectAfterFault")
        with self.assertRaisesRegex(gate.GateError, "disconnect"):
            self.verify()
        self.proxy["first"]["disconnectAfterFault"] = True
        self.window["sseConnections"][0]["end"] = None
        with self.assertRaisesRegex(gate.GateError, "disconnect"):
            self.verify()
        self.window["sseConnections"][0] = self.connection("first", 5, 6, 14)
        self.window["sseClient"].pop(1)
        with self.assertRaisesRegex(gate.GateError, "disconnect"):
            self.verify()

    def test_t05_wrong_cursor_rejected_even_with_contiguous_received_tail(self):
        self.proxy["resumed"]["lastEventId"] = 112
        with self.assertRaisesRegex(gate.GateError, "did not reconnect"):
            self.verify()

    def test_t06_wrong_cursor_and_missing_disconnect_rejected(self):
        self.proxy["first"].clear()
        self.proxy["resumed"]["lastEventId"] = 112
        with self.assertRaisesRegex(gate.GateError, "disconnect"):
            self.verify()

    def test_t07_explicit_earlier_replay_deduplicates(self):
        replay_url = self.address.replace("after=111", "after=112")
        self.window["sseConnections"][1]["address"] = replay_url
        self.window["sseClient"][2] = self.signal("open", 20, client=2, address=replay_url)
        self.proxy["resumed"].clear()
        for row in self.rows[3:]:
            row["value"]["address"] = replay_url
        self.rows.insert(3, self.event("resumed", 20, 113, address=replay_url))
        self.verify({"strategy": "replay", "maxLookback": 1})
        with self.assertRaisesRegex(gate.GateError, "did not reconnect"):
            self.verify()

    def test_t08_missing_replayed_tail_event_rejected_even_if_dom_contains_it(self):
        self.rows.pop(4)
        with self.assertRaisesRegex(gate.GateError, "missing persisted events"):
            self.verify()

    def test_t09_reject_other_connection_end_and_other_client(self):
        self.window["sseConnections"][0]["end"]["proxyRef"] = "unrelated"
        with self.assertRaisesRegex(gate.GateError, "disconnect"):
            self.verify()
        self.window["sseConnections"][0]["end"]["proxyRef"] = "first"
        self.window["sseClient"][1]["client"] = 9
        with self.assertRaisesRegex(gate.GateError, "disconnect"):
            self.verify()

    def test_t10_approved_injection_still_requires_correct_dom_timeline(self):
        self.proxy["first"]["fault"] = {"source": product.DELIVERY_FAULT, "received": [112, 113],
                                       "delivered": [113, 112, 113]}
        self.assertEqual(product.verify_delivery(self.rows, self.proxy, product.DELIVERY_FAULT, "session"),
                         [113, 112, 113])
        self.verify()
        self.window["dom"]["timeline"] = [112, 113, 112, 114, 115, 116]
        with self.assertRaisesRegex(gate.GateError, "deduplicate"):
            self.verify()
