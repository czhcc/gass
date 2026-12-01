import unittest

import stage_gate as gate
import stage6_product as product


class ProductEvidenceTest(unittest.TestCase):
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
