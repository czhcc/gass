import unittest

import stage_gate as gate
import stage6_product as product


class ProductEvidenceTest(unittest.TestCase):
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
