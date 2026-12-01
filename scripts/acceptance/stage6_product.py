"""Finite Stage 6 evidence checks for the real GASS workbench and recovery."""

from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
import sqlite3
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener, HTTPRedirectHandler

import stage_gate as gate
import stage6_evidence as evidence


PROFILE = "gass-workbench-v2"
RUN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
ORIGIN = re.compile(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}")
LIMIT = 4 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


def run_route(address, origin):
    gate.require(ORIGIN.fullmatch(origin) and address.startswith(origin + "/"), "wrong managed browser origin")
    url = urlsplit(address)
    match = re.fullmatch(rf"/api/runs/({RUN})/(state|stream)", url.path)
    gate.require(match and not url.fragment, "unexpected product run route")
    run, operation = match.groups()
    if operation == "stream":
        cursor = re.fullmatch(r"after=(0|[1-9][0-9]{0,18})", url.query)
        gate.require(cursor, "missing or invalid product stream cursor")
        return run, operation, int(cursor[1])
    gate.require(not url.query, "unexpected product state query")
    return run, operation, None


def slots(contract):
    gate.require(contract["profile"] == PROFILE and contract["event"] == "simulation",
                 "unknown GASS product browser profile")
    dom = contract["dom"]
    gate.require({"runId", "version"} <= dom.keys()
                 and all(isinstance(value["selector"], str) and value["selector"] for value in dom.values()),
                 "missing approved product DOM bindings")
    result = {}
    for ident, scene in gate.index_by_id(contract["scenarios"], "product browser scene").items():
        if scene["strategy"] == "distinct":
            gate.require(scene.keys() == {"id", "strategy", "navigationPath", "boundary"}
                         and re.fullmatch(r"/(?:\?refresh=[a-zA-Z0-9-]{1,24})?#/studio", scene["navigationPath"])
                         and scene["boundary"] in {"document", "same-document"}
                         and (result or scene["boundary"] == "document"), "invalid frozen product scene boundary")
            result[ident] = ident
        else:
            origin = scene.get("source")
            gate.require(scene.keys() == {"id", "strategy", "source"} and scene["strategy"] == "reuse"
                         and origin in result and result[origin] == origin, "invalid frozen product scene reuse")
            result[ident] = origin
    gate.require(result, "missing frozen product browser scenarios")
    return result


def verify_boundary(window, kind, previous_end, previous_navigation):
    start, end, nav = window["start"], window["end"], window["navigation"]
    gate.require(type(start) is type(end) is type(nav["sequence"]) is int
                 and previous_end <= start < nav["sequence"] <= end
                 and nav["sequence"] <= nav.get("routeSequence", nav["sequence"]) <= end
                 and nav["kind"] == kind and nav["route"] == "#/studio"
                 and all(isinstance(nav[key], str) and nav[key] for key in ("loader", "frame")),
                 "product browser execution boundary missing")
    if kind == "same-document":
        gate.require(previous_navigation and nav["frame"] == previous_navigation["frame"]
                     and nav["loader"] == previous_navigation["loader"], "wrong same-document execution")
    elif previous_navigation:
        gate.require(nav["loader"] != previous_navigation["loader"], "distinct navigation reused the previous loader")
    return end


def verify_event(event, event_id, cursor, persisted, state):
    sequence = event.get("sequence")
    gate.require(type(sequence) is int and str(sequence) == event_id and sequence > cursor
                 and event.get("runId") == state.get("runId") and event.get("eventType")
                 and type(event.get("simulationTime")) is int and event["simulationTime"] <= state["simulationTime"]
                 and sum(1 for row in persisted if row == event) == 1,
                 "SSE event differs from the observed run, cursor or persisted event")


def exchange(opener, origin, path, *, body=None, headers=None):
    if not ORIGIN.fullmatch(origin) or not path.startswith("/api/") or path.startswith("//"):
        raise ValueError("outside the managed product API")
    request = Request(origin + path, data=json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json", **(headers or {})})
    try:
        response = opener.open(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("product observation exceeds the response bound")
        data = json.loads(raw) if raw and response.headers.get_content_type() == "application/json" else None
        return {"status": response.code, "body": data}


def verify_auth(auth, origin):
    gate.require(auth == {"origin": origin, "anonymousRead": 401, "invalidSessionRead": 401,
                          "login": 200, "identity": 200}, "managed product authentication and access isolation not observed")


def login(origin, password):
    """Use credentials only in process memory for the isolated JVM account."""
    from time import monotonic, sleep

    jar = CookieJar()
    client = build_opener(ProxyHandler({}), NoRedirect(), HTTPCookieProcessor(jar))
    anonymous = exchange(client, origin, "/api/runs")["status"]
    invalid = exchange(client, origin, "/api/runs", headers={"Cookie": "JSESSIONID=invalid-stage6-session"})["status"]
    deadline = monotonic() + 20
    body = {"username": "admin", "password": password}
    while (status := exchange(client, origin, "/api/auth/login", body=body)["status"]) != 200:
        if monotonic() > deadline:
            raise ValueError("isolated product login failed")
        sleep(0.2)
    identity = exchange(client, origin, "/api/auth/me")
    if identity["body"] != {"username": "admin"}:
        raise ValueError("isolated product login returned an unexpected identity")
    observed = {"origin": origin, "anonymousRead": anonymous, "invalidSessionRead": invalid,
                "login": status, "identity": identity["status"]}
    verify_auth(observed, origin)
    cookie, = jar
    return client, (cookie.name, cookie.value), observed


def checked(client, origin, path, **kwargs):
    response = exchange(client, origin, path, **kwargs)
    if response["status"] != 200:
        raise ValueError(f"managed product request failed with HTTP {response['status']}")
    return response["body"]


def seed_information(client, origin):
    checked(client, origin, "/api/models/mock", body={})
    world = checked(client, origin, "/api/examples/information-leak", body={})
    return checked(client, origin, "/api/examples/information/demo",
                   body={"worldId": world["id"], "maxSteps": 8})["id"]


def validate_recovery(contract):
    gate.require(contract["profile"] == PROFILE and contract["faultPoint"] == "action-receipt-insert"
                 and re.fullmatch(r"[a-z0-9-]{1,64}", contract["commandId"])
                 and contract["action"] == "DISABLE_SYNC" and contract["target"] == "sync_st",
                 "invalid GASS recovery fault contract")


def recovery_snapshot(client, origin, db, run_id):
    path = f"/api/runs/{run_id}"
    state = checked(client, origin, path + "/state")
    events = checked(client, origin, path + "/events")
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as database:
        rows = database.execute(
            "SELECT command_id, state_version, receipt_json FROM simulation_action_receipt "
            "WHERE run_id=? AND origin='USER_INTERVENTION' ORDER BY command_id", (run_id,),
        ).fetchall()
    return {
        "state": state, "events": events, "receipts": [
            {"commandId": command, "version": version, "accepted": payload.get("accepted"),
             "affectedRelationIds": payload.get("affectedRelationIds")}
            for command, version, receipt in rows for payload in (json.loads(receipt),)],
        "stateAddress": origin + path + "/state", "eventAddress": origin + path + "/events",
    }


def recovery_step(client, origin, db, contract, run_id=None, intervention=None):
    """Reject a real Action receipt write in an isolated copy, then retry after a JVM restart."""
    validate_recovery(contract)
    first = run_id is None
    if first:
        run_id = seed_information(client, origin)
    before = recovery_snapshot(client, origin, db, run_id)
    if first:
        agents = checked(client, origin, f"/api/runs/{run_id}/agents")
        agent = next(row for row in agents if contract["action"] in row.get("allowedActions", []))
        intervention = {"agentId": agent["id"], "expectedVersion": before["state"]["version"],
                        "decision": {"actionType": contract["action"], "targetId": contract["target"],
                                     "parameters": {}, "reason": "isolated recovery"}}
    route = f"/api/runs/{run_id}/actions"
    headers = {"Idempotency-Key": contract["commandId"]}
    if first:
        with sqlite3.connect(db, timeout=5) as database:
            database.execute("CREATE TRIGGER stage6_reject_receipt BEFORE INSERT ON simulation_action_receipt "
                             "BEGIN SELECT RAISE(ABORT, 'stage6 isolated receipt failure'); END")
            database.commit()
        try:
            result = exchange(client, origin, route, body=intervention, headers=headers)
        finally:
            with sqlite3.connect(db, timeout=5) as database:
                database.execute("DROP TRIGGER stage6_reject_receipt")
                database.commit()
        again = None
    else:
        result = exchange(client, origin, route, body=intervention, headers=headers)
        again = exchange(client, origin, route, body=intervention, headers=headers)
    measured = {
        "before": before, "after": recovery_snapshot(client, origin, db, run_id),
        "action": {"address": origin + route, "status": result["status"], "replayStatus": again["status"] if again else None,
                   "replayMatches": (again["body"] == result["body"]) if again else None,
                   "faultPoint": contract["faultPoint"] if first else None},
    }
    return measured, run_id, intervention


def verify_recovery(contract, cycles):
    validate_recovery(contract)
    first, second = [cycle["observed"]["productRecovery"] for cycle in cycles.values()]
    for cycle, data in zip(cycles.values(), (first, second), strict=True):
        origin = cycle["services"]["backend"]["address"]
        verify_auth(cycle["observed"]["productAuthentication"], origin)
        run_id = data["before"]["state"]["runId"]
        gate.require(re.fullmatch(RUN, run_id) and data["action"]["address"] == origin + f"/api/runs/{run_id}/actions",
                     "product recovery ran against a different JVM or run")
        for point in (data["before"], data["after"]):
            gate.require(point["state"]["runId"] == run_id
                         and point["stateAddress"] == origin + f"/api/runs/{run_id}/state"
                         and point["eventAddress"] == origin + f"/api/runs/{run_id}/events",
                         "product recovery snapshot belongs to a different execution")
    failed, recovered = first["action"], second["action"]
    gate.require(failed["faultPoint"] == contract["faultPoint"] and 500 <= failed["status"] <= 599
                 and first["before"] == first["after"] and not first["after"]["receipts"],
                 "product fault or transaction rollback was not observed")
    fault_log = gate.read_log(Path(cycles[1]["services"]["backend"]["log"]))
    gate.require("[SQLITE_CONSTRAINT_TRIGGER]" in fault_log and "stage6 isolated receipt failure" in fault_log,
                 "managed JVM did not log the actual SQLite receipt failure")
    before, after = second["before"], second["after"]
    gate.require(all(first["after"][key] == before[key] for key in ("state", "receipts", "events"))
                 and recovered["faultPoint"] is None and recovered["status"] == recovered["replayStatus"] == 200
                 and recovered["replayMatches"] is True and after["state"]["version"] == before["state"]["version"] + 1
                 and after["receipts"] == [{"commandId": contract["commandId"], "version": after["state"]["version"],
                                            "accepted": True, "affectedRelationIds": [contract["target"]]}]
                 and after["events"][:len(before["events"])] == before["events"]
                 and sum(row["eventType"] == "ACTION_ACCEPTED" for row in after["events"][len(before["events"]):]) == 1,
                 "product recovery did not restore exactly one durable effect")


def verify_window(window, scene, frontend, backend, previous_end, previous_nav, loaders, proxy):
    end = verify_boundary(window, scene["boundary"], previous_end, previous_nav)
    nav = window["navigation"]
    gate.require(nav["url"] + nav["route"] == frontend + scene["navigationPath"]
                 and (nav["kind"] != "document" or nav["loader"] not in loaders),
                 "product browser navigation is outside its managed origin or reused")
    browser = gate.index_by_id([row["value"] for row in window["network"]], "product network observation")
    gate.require({row["kind"] for row in browser.values()} == {"HTTP", "SSE"}, "missing actual product HTTP/SSE")
    for row in window["network"]:
        gate.require(row["frame"] == nav["frame"] and row["loader"] == nav["loader"]
                     and window["start"] < row["requestSequence"] <= row["responseSequence"] <= row["sequence"] <= end,
                     "product network observation crossed its window")
    state = window["state"]["body"]
    run, operation, _ = run_route(window["state"]["address"], backend)
    gate.require(operation == "state" and window["state"]["status"] == 200
                 and window["state"]["method"] == "GET" and state["runId"] == run
                 and window["dom"]["runId"] == run and window["dom"]["version"] == str(state["version"])
                 and window["events"]["address"] == f"{backend}/api/runs/{run}/events"
                 and window["events"]["status"] == 200 and window["events"]["method"] == "GET",
                 "independent DOM, state or event observation differs from the actual run")
    for item in browser.values():
        product_run, op, cursor = run_route(item["address"], frontend)
        gate.require(run == product_run and item["status"] == 200 and item["method"] == "GET",
                     "product request belongs to another run")
        ref = item.get("proxyRef")
        forwarding = proxy.get(ref, {})
        gate.require(isinstance(ref, str) and {key: value for key, value in forwarding.items() if key != "lastEventId"} == {
            "id": ref, "upstream": backend + item["address"][len(frontend):], "method": "GET", "status": 200},
                     "no verified forwarding to this managed JVM")
        if item["kind"] == "HTTP":
            initial = window["restStates"][item["id"]]
            gate.require(op == "state" and item["body"]["runId"] == run
                         and type(item["body"]["version"]) is int and item["body"]["version"] <= state["version"]
                         and item["body"]["simulationTime"] <= state["simulationTime"]
                         and initial["address"] == f"{backend}/api/runs/{run}/state?version={item['body']['version']}"
                         and initial["method"] == "GET" and initial["status"] == 200
                         and all(initial["body"][field] == item["body"][field]
                                 for field in ("runId", "version", "entities", "relations")),
                         "product REST state differs from the current observation")
        else:
            gate.require(op == "stream" and item["event"] == "simulation"
                         and item["mimeType"] == "text/event-stream" and item["requestId"],
                         "required product event stream is missing")
            last_event_id = forwarding.get("lastEventId")
            if last_event_id is not None:
                gate.require(type(last_event_id) is int and last_event_id >= 0, "invalid managed SSE reconnect cursor")
                cursor = last_event_id
            verify_event(item["data"], item["eventId"], cursor, window["events"]["body"], state)
    gate.require(window["restStates"].keys() == {key for key, row in browser.items() if row["kind"] == "HTTP"},
                 "product REST snapshots do not match observed requests")
    return end, browser


def verify_browser(contract, cycle, reports, facts):
    definition = contract["browser"]
    scenes = slots(definition)
    windows = gate.index_by_id(cycle["observed"]["browserWindows"], "product browser execution")
    required = [scene for scene in definition["scenarios"] if scene["strategy"] == "distinct"]
    gate.require(list(windows) == [scene["id"] for scene in required], "missing distinct product browser execution")
    front, back = (cycle["services"][role]["address"] for role in ("frontend", "backend"))
    verify_auth(cycle["observed"]["productAuthentication"], back)
    proxy = gate.index_by_id(cycle["observed"]["proxyRoutes"], "product proxy route")
    previous_end, navigation, loaders = 0, None, set()
    network = {}
    for scene in required:
        ident = scene["id"]
        previous_end, network[ident] = verify_window(windows[ident], scene, front, back, previous_end, navigation, loaders, proxy)
        navigation = windows[ident]["navigation"]
        if navigation["kind"] == "document":
            loaders.add(navigation["loader"])
    scenarios = gate.index_by_id(reports["BROWSER_TRACE"][1], "reported product browser scene")
    gate.require(scenarios.keys() == scenes.keys(), "reported product scenes differ")
    all_network = {key: value for rows in network.values() for key, value in rows.items()}
    reported = gate.index_by_id(reports["HTTP_SSE_TRACE"][1], "reported product HTTP/SSE")
    gate.require(reported == all_network and len(all_network) == sum(map(len, network.values())),
                 "product network trace differs from independent DevTools observations")
    device = gate.index_by_id(reports["STATE_TRACE"][1], "device state observation") if "state" in contract else {}
    if "state" in contract:
        gate.require(device.keys() == windows.keys(), "device trace lacks its browser executions")
    for ident, rule in contract["assertions"].items():
        scene = rule["scene"]
        slot = scenes[scene]
        window, measured, reported_scene = windows[slot], network[slot], scenarios[scene]
        http, sse = (measured.get(reported_scene[key], {}) for key in ("httpRef", "sseRef"))
        gate.require(http.get("kind") == "HTTP" and sse.get("kind") == "SSE", "product assertion crossed scene boundaries")
        witnesses = {"state": window["state"]["body"], "event": sse["data"], "dom": window["dom"]}
        gate.require(evidence.projection(witnesses, rule["expected"]), f"product assertion differs for {ident}")
        facts[ident].update({f"browser:{slot}", http["id"], sse["id"]})
        if "state" in contract:
            row = device[slot]
            witness = {"id": slot, "before": window["before"]["body"],
                       "after": {**witnesses["state"], "events": window["events"]["body"]}}
            gate.require(row == witness and window["before"]["status"] == 200
                         and window["before"]["address"] == window["state"]["address"]
                         and row["before"]["runId"] == row["after"]["runId"], "device trace lacks actual before/after evidence")
            spec = contract["state"]["cases"][ident]
            gate.require(all(evidence.projection(row[phase], expected) for phase, expected in spec["expected"].items())
                         and bool(row["after"]["events"]) and all(row["before"].get(field) == row["after"].get(field)
                                                        and field in row["before"] for field in spec.get("preserve", [])),
                         "product device state differs from frozen expectations")
            facts[ident].add(f"state:{slot}")


def write_reports(identity, definition, runtime, output, write_json, file_digest):
    contract = definition.get("proof", {})
    cycles = {cycle["number"]: cycle for cycle in runtime["cycles"]}
    common = {key: identity[key] for key in ("runId", "sourceCommit")}

    def trace(number, observations):
        cycle = cycles[number]
        services = {role: {key: row[key] for key in ("address", "pid")} for role, row in cycle["services"].items()}
        return {**common, "cycle": number, "services": services, "observations": observations}

    if contract.get("browser", {}).get("profile") == PROFILE:
        cycle = cycles[1]
        scenes = slots(contract["browser"])
        windows = gate.index_by_id(cycle["observed"]["browserWindows"], "actual product window")
        cases, network, device = [], [], []
        for slot, window in windows.items():
            network.extend(row["value"] for row in window["network"])
            if "state" in contract:
                device.append({"id": slot, "before": window["before"]["body"],
                               "after": {**window["state"]["body"], "events": window["events"]["body"]}})
        for scene, slot in scenes.items():
            active = windows.get(slot)
            gate.require(active, "missing distinct product browser execution")
            rows = [row["value"] for row in active["network"]]
            http = next(row["id"] for row in rows if row["kind"] == "HTTP")
            sse = next(row["id"] for row in reversed(rows) if row["kind"] == "SSE")
            cases.append({"id": scene, "httpRef": http, "sseRef": sse})
        reports = {"BROWSER_TRACE": {1: cases}, "HTTP_SSE_TRACE": {1: network}}
        if "state" in contract:
            reports["STATE_TRACE"] = {1: device}
        facts = {ident: set() for ident in contract["assertions"]}
        verify_browser(contract, cycle, reports, facts)
        for kind, values in reports.items():
            document = trace(1, values[1])
            if kind == "BROWSER_TRACE":
                document.update(browserVersion=cycle["services"]["browser"]["browserVersion"],
                                screenshotSha256=file_digest(output / definition["outputs"]["SCREENSHOT"][0]))
            if kind == "STATE_TRACE":
                document["database"] = cycle["databaseAfter"]
            write_json(output / definition["outputs"][kind][0], document)
        assertions = [{"id": ident, "status": "PASSED", "observationRefs": sorted(refs)} for ident, refs in facts.items()]
        write_json(output / definition["outputs"]["ASSERTIONS"][0], {**common, "assertions": assertions})
    elif contract.get("recovery", {}).get("profile") == PROFILE:
        verify_recovery(contract["recovery"], cycles)
        for number, phase in enumerate(("fault", "recovered"), 1):
            cycle = cycles[number]
            doc = trace(number, [cycle["observed"]["productRecovery"]])
            doc["database"] = cycle["databaseAfter"]
            write_json(output / definition["outputs"]["STATE_TRACE"][number - 1], doc)
            assertions = [{"id": ident, "status": "PASSED", "observationRefs": ["recovery:" + phase]}
                          for ident, rule in contract["assertions"].items() if rule["phase"] == phase]
            write_json(output / definition["outputs"]["ASSERTIONS"][number - 1], {**common, "assertions": assertions})
