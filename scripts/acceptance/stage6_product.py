"""Finite Stage 6 evidence checks for the real GASS workbench and recovery."""

from http.cookiejar import CookieJar
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener, HTTPRedirectHandler

import stage_gate as gate
import stage6_evidence as evidence


PROFILE = "gass-workbench-v2"
RUN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
ORIGIN = re.compile(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}")
LIMIT = 4 * 1024 * 1024
DELIVERY_FAULT = "reverse-first-pair-repeat"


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
            reconnect = scene.get("reconnect", {})
            gate.require(scene.keys() - {"history", "deliveryFault", "reconnect"}
                         == {"id", "strategy", "navigationPath", "boundary"}
                         and ("history" not in scene or type(scene["history"]) is int and scene["history"] >= 0)
                         and ("deliveryFault" not in scene or scene["deliveryFault"] == DELIVERY_FAULT)
                         and ("reconnect" not in scene or reconnect == {"strategy": "checkpoint"}
                              or isinstance(reconnect, dict) and reconnect.keys() == {"strategy", "maxLookback"}
                              and reconnect["strategy"] == "replay"
                              and type(reconnect["maxLookback"]) is int and reconnect["maxLookback"] > 0)
                         and not ("history" in scene and ({"deliveryFault", "reconnect"} & scene.keys()))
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


def authority(key, cookie):
    return hmac.new(key.encode(), cookie.encode(), hashlib.sha256).hexdigest()


def journal_digest(events):
    return hashlib.sha256(json.dumps(events, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def store_point(db, run, history=False, *, journal=False):
    """Read the run and evidence in one read-only SQLite snapshot."""
    if not re.fullmatch(RUN, run):
        raise ValueError("invalid run for independent database read")
    with sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=5) as conn:
        conn.execute("BEGIN")
        row = conn.execute(
            "SELECT r.state_json, r.status, r.step, r.active_runtime_ms, r.termination_reason,"
            " b.parent_run_id, b.parent_sequence,"
            " (SELECT coalesce(max(sequence_no),0) FROM simulation_event WHERE run_id=r.id)"
            " FROM simulation_run r LEFT JOIN simulation_branch b ON b.run_id=r.id WHERE r.id=?", (run,),
        ).fetchone()
        if row is None:
            raise ValueError("run missing in managed database")
        body, status, step, active, termination, parent, fork, sequence = row
        point = {"runId": run, "parentRunId": parent, "forkSequence": fork, "sequence": sequence,
                 "state": json.loads(body)}
        if journal:
            events = [
                {"runId": run, "sequence": number, "eventType": kind, "simulationTime": time,
                 "agentId": agent, "payload": json.loads(payload)}
                for number, kind, time, agent, payload in conn.execute(
                    "SELECT sequence_no,event_type,simulation_time,agent_id,payload_json"
                    " FROM simulation_event WHERE run_id=? ORDER BY sequence_no LIMIT 2000", (run,))
            ]
            point["eventJournalSha256"] = journal_digest(events)
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='simulation_agent_request'").fetchone():
                point["claimWitness"] = request_claim_witness(conn, run)
        if history:
            point["runStatus"] = [status, step, active, termination]

            def rows(query):
                return [list(item) for item in conn.execute(query, (run,))]

            def digests(query):
                return [hashlib.sha256(json.dumps(item, separators=(",", ":")).encode()).hexdigest()
                        for item in rows(query)]

            point["queue"] = digests("SELECT * FROM simulation_scheduled_event WHERE run_id=? ORDER BY event_id")
            point["receipts"] = digests(
                "SELECT * FROM simulation_action_receipt WHERE run_id=? ORDER BY origin,command_id")
            point["usage"] = rows("SELECT requests,reserved_tokens FROM simulation_usage WHERE run_id=?")
            point["external"] = {
                "queries": rows("SELECT sequence_no FROM simulation_event WHERE run_id=?"
                                " AND event_type='EXTERNAL_GRAPH_QUERY' ORDER BY sequence_no"),
                "candidates": digests("SELECT * FROM simulation_knowledge_candidate WHERE run_id=? ORDER BY candidate_id"),
                "imports": digests("SELECT * FROM simulation_knowledge_import WHERE run_id=? ORDER BY import_order"),
            }
            point["serviceCalls"] = {
                "modelRequests": sum(item[0] for item in point["usage"]),
                "externalQueries": len(point["external"]["queries"]),
            }
        return point


def request_claim_witness(connection, run):
    initial, scenario = connection.execute(
        "SELECT (SELECT version FROM simulation_snapshot WHERE run_id=? ORDER BY version LIMIT 1),"
        " scenario_json FROM simulation_run WHERE id=?", (run, run)).fetchone()
    rows = connection.execute("""
        WITH RECURSIVE lineage(id, through_sequence, depth) AS (
            SELECT ?, NULL, 0
            UNION ALL
            SELECT b.parent_run_id,b.parent_sequence,l.depth+1
            FROM simulation_branch b JOIN lineage l ON b.run_id=l.id WHERE l.depth<32
        )
        SELECT r.request_id,r.round,r.due_time,r.created_sequence,r.claimed_sequence,r.lease_sequence,
               r.input_version,r.coverage_revision,r.attempts,r.request_json,
               EXISTS (
                   SELECT 1 FROM simulation_agent_request_source s
                   JOIN lineage l ON l.id=s.source_run_id
                   JOIN simulation_event e ON e.run_id=s.source_run_id AND e.sequence_no=s.source_sequence
                   WHERE s.run_id=r.run_id AND s.request_id=r.request_id AND l.depth>0
                     AND s.source_sequence<=l.through_sequence AND e.event_type='WORLD_STATE_CHANGED'
               )
        FROM simulation_agent_request r WHERE r.run_id=? ORDER BY r.request_id
        """, (run, run)).fetchall()
    return {"initialVersion": initial, "initialCoverageRevision": 0 if json.loads(scenario).get("expansionPolicy") else None,
            "requests": [
                {"id": ident, "round": round_id, "due": due, "created": created, "claimed": claimed,
                 "lease": lease, "version": version, "coverage": coverage, "attempts": attempts,
                 "agentId": json.loads(spec)["targetAgentId"], "inherited": bool(inherited)}
                for ident, round_id, due, created, claimed, lease, version, coverage, attempts, spec, inherited in rows]}


def verify_rest_point(body, before, after, end, events):
    identity = ("runId", "parentRunId", "forkSequence")
    gate.require(all(isinstance(point, dict) and type(point.get("sequence")) is int and point["sequence"] >= 0
                     and all(key in point for key in identity) for point in (before, after, end))
                 and before == after and body == before["state"]
                 and all(before[key] == end[key] for key in identity)
                 and body["runId"] == before["runId"] == end["state"]["runId"],
                 "product REST state differs from its independently observed logical point")
    initial, final = before["sequence"], end["sequence"]
    gate.require(initial <= final and body["version"] <= end["state"]["version"]
                 and body["simulationTime"] <= end["state"]["simulationTime"],
                 "product REST state differs from the window chronology")
    if initial == final:
        gate.require(body == end["state"], "product REST state differs at the same event position")
        return
    changes = [event for event in events if initial < event["sequence"] <= final]
    gate.require(len(changes) == final - initial and all(
        event["runId"] == body["runId"] and event["sequence"] == expected
        and body["simulationTime"] <= event["simulationTime"] <= end["state"]["simulationTime"]
        for expected, event in enumerate(changes, initial + 1))
        and changes[-1]["simulationTime"] == end["state"]["simulationTime"],
        "product REST state differs without observed logical progression")


def verify_delivery(rows, proxy, fault_mode, expected_authority, *, check_delivery_cursor=True):
    connections = {}
    previous_arrival = -1
    latest_request = -1
    for row in rows:
        item = row["value"]
        gate.require(type(row["sequence"]) is int and previous_arrival < row["sequence"]
                     and latest_request <= row["requestSequence"] and item.get("authority") == expected_authority,
                     "SSE event arrival or connection authority differs from observation")
        previous_arrival, latest_request = row["sequence"], row["requestSequence"]
        key = (item["requestId"], item["proxyRef"])
        connections.setdefault(key, []).append(item)
    injected = []
    observed_forwards = set()
    recovery_cursor = None
    for (request, ref), items in connections.items():
        gate.require(ref not in observed_forwards, "SSE event connection changed forwarding identity")
        observed_forwards.add(ref)
        fault = proxy.get(ref, {}).get("fault")
        if recovery_cursor is not None:
            gate.require(proxy.get(ref, {}).get("lastEventId") == recovery_cursor and fault is None,
                         "SSE event stream did not reconnect at the last delivered event")
            recovery_cursor = None
        sequence = [row["data"]["sequence"] for row in items]
        if fault is not None:
            received = fault["received"]
            gate.require(fault_mode == fault.get("source") == DELIVERY_FAULT and len(received) == 2
                         and received[0] < received[1]
                         and fault["delivered"] == [received[1], received[0], received[1]]
                         and sequence[:3] == fault["delivered"]
                         and [row["delivery"] for row in items[:3]] == ["injected"] * 3,
                         "SSE event injection differs from its approved and observed delivery")
            injected.extend(fault["delivered"])
            items, sequence = items[3:], sequence[2:]
            if proxy[ref].get("disconnectAfterFault") is True:
                gate.require(not items, "SSE event arrived on the intentionally closed connection")
                if check_delivery_cursor:
                    recovery_cursor = received[1]
        gate.require(all(row["delivery"] == "native" for row in items)
                     and all(a < b for a, b in zip(sequence, sequence[1:])),
                     "SSE event arrival order is invalid for the native connection")
    gate.require((len(injected) == 3) if fault_mode else not injected,
                 "SSE event injection execution is missing or repeated")
    gate.require(recovery_cursor is None, "SSE event delivery did not resume after the observed disconnect")
    return injected


def verify_reconnect(window, rows, proxy, persisted, policy, *, injected):
    """Bind connection closure and the native client checkpoint to the resumed request."""
    connections = window.get("sseConnections", [])
    signals = window.get("sseClient", [])
    nav = window["navigation"]
    start, end = window["start"], window["end"]
    gate.require(isinstance(connections, list) and len(connections) >= 2 and isinstance(signals, list),
                 "missing observed SSE disconnect and resumed connection")
    gate.require(all(type(signal.get("sequence")) is int and start < signal["sequence"] <= end
                     and signal.get("frame") == nav["frame"]
                     and type(signal.get("client")) is int and signal["client"] > 0
                     and signal.get("kind") in {"open", "error", "close"} for signal in signals)
                 and all(left["sequence"] < right["sequence"] for left, right in zip(signals, signals[1:])),
                 "SSE client lifecycle crossed its execution window")
    opens = [signal for signal in signals if signal["kind"] == "open"]
    gate.require(len(opens) == len(connections), "SSE reconnect has no matching client open observation")
    deliveries = {}
    for row in rows:
        deliveries.setdefault(row["value"]["proxyRef"], []).append(row)
    refs = [connection.get("proxyRef") for connection in connections]
    gate.require(refs == list(deliveries), "SSE connection lifecycle differs from actual network delivery")
    for index, (connection, opened) in enumerate(zip(connections, opens)):
        ref = connection["proxyRef"]
        request, response = connection.get("requestSequence"), connection.get("responseSequence")
        gate.require(connection.get("frame") == nav["frame"] and connection.get("loader") == nav["loader"]
                     and type(request) is int and type(response) is int
                     and start < request <= response < opened["sequence"] <= end
                     and opened["address"] == connection.get("address")
                     and all(row["requestSequence"] == request and row["responseSequence"] == response
                             and row["value"]["requestId"] == connection.get("requestId")
                             and row["value"]["address"] == connection["address"] for row in deliveries[ref]),
                     "SSE connection lifecycle has a different request or window")
        if index + 1 == len(connections):
            break
        resumed, reopened = connections[index + 1], opens[index + 1]
        terminal = connection.get("end") or {}
        next_request = resumed.get("requestSequence")
        finished = terminal.get("sequence")
        disconnects = [signal for signal in signals if signal["kind"] != "open"
                       and signal["client"] == opened["client"] and signal["address"] == opened["address"]
                       and opened["sequence"] < signal["sequence"] < reopened["sequence"]]
        fault_closed = not injected or index != 0 or proxy[ref].get("disconnectAfterFault") is True
        gate.require(fault_closed and len(disconnects) == 1
                     and terminal.get("kind") in {"finished", "failed"}
                     and terminal.get("requestId") == connection["requestId"] and terminal.get("proxyRef") == ref
                     and type(finished) is int and type(next_request) is int
                     and max(deliveries[ref][-1]["sequence"], opened["sequence"]) < finished < next_request
                     and disconnects[0]["sequence"] < next_request,
                     "required SSE disconnect is missing or belongs to a different connection")
        checkpoint = disconnects[0].get("checkpoint")
        next_ref = resumed["proxyRef"]
        wire_cursor = proxy[next_ref].get("lastEventId")
        gate.require(type(checkpoint) is int
                     and checkpoint in {row["value"]["data"]["sequence"] for row in deliveries[ref]},
                     "SSE disconnect lacks a checkpoint from actual client dispatch")
        if policy["strategy"] == "checkpoint":
            gate.require(disconnects[0]["kind"] == "error" and reopened["client"] == opened["client"]
                         and reopened["address"] == opened["address"] and wire_cursor == checkpoint,
                         "SSE event stream did not reconnect at the observed client checkpoint")
        else:
            origin = urlsplit(nav["url"])
            _, _, after = run_route(reopened["address"], f"{origin.scheme}://{origin.netloc}")
            gate.require(reopened["client"] != opened["client"] and wire_cursor is None
                         and checkpoint - policy["maxLookback"] <= after < checkpoint,
                         "SSE event stream did not reconnect within the approved historical replay cursor")
            wire_cursor = after
        # On intermediate connections the received prefix ends at the next
        # disconnect. The last connection must reach the independent snapshot.
        actual = [row["value"]["data"]["sequence"] for row in deliveries[next_ref]]
        tail = actual[-1] if index + 2 < len(connections) else persisted[-1]["sequence"]
        gate.require(actual == [event["sequence"] for event in persisted if wire_cursor < event["sequence"] <= tail],
                     "SSE reconnect is missing persisted events in the resumed delivery")
    timeline = window["dom"].get("timeline")
    measured = {row["value"]["data"]["sequence"] for row in rows}
    gate.require(isinstance(timeline, list) and all(type(value) is int for value in timeline)
                 and measured <= set(timeline) and all(a < b for a, b in zip(timeline, timeline[1:])),
                 "product DOM did not deduplicate and restore resumed SSE event order")


HISTORY_READS = {"state", "replay", "events", "agents", "stream", "evaluation", "outcome", "tasks",
                 "action-capabilities", "checkpoints"}
WORKBENCH_READS = {"/api/auth/me", "/api/runs", "/api/branches", "/api/worlds", "/api/models",
                   "/api/scenarios", "/api/scenario-profiles"}


def verify_history(window, proxy, run, expected_authority):
    rows = window.get("requestCatalogue", [])
    nav = window["navigation"]
    records = {ref: row for ref, row in proxy.items() if row.get("window") == window["id"]}
    refs = [row["ref"] for row in rows]
    gate.require(rows and len(refs) == len(set(refs)) and set(refs) == records.keys(),
                 "history request catalogue missing or incomplete")
    cursor = window["start"]
    replay = False
    for row in rows:
        ref = row["ref"]
        source = records[ref]
        gate.require(row["frame"] == nav["frame"] and row["loader"] == nav["loader"]
                     and cursor < row["sequence"] <= window["end"] and source["authority"] == expected_authority
                     and all(row[key] == source[key] for key in ("method", "path", "status")),
                     "history request catalogue crossed its window or authority")
        cursor = row["sequence"]
        route = row["path"]
        prefix = f"/api/runs/{run}"
        accepted = route in WORKBENCH_READS or route == prefix or (
            route.startswith(prefix + "/") and route.removeprefix(prefix + "/") in HISTORY_READS)
        gate.require(row["method"] == "GET" and accepted, "history window contains a business write or unapproved read")
        replay |= route == prefix + "/replay" and row["status"] == 200
    gate.require(replay, "history window contains no successful replay request")
    origin = urlsplit(nav["url"]).netloc
    other = window.get("otherRequests")
    gate.require(isinstance(other, list) and all(
        row["origin"] == "http://" + origin and row["method"] == "GET"
        and (row["path"] in {"/", "/favicon.ico", "/favicon.svg"} or row["path"].startswith("/assets/"))
        and window["start"] < row["sequence"] <= window["end"] for row in other),
        "history window contains external traffic or an unapproved non-API request")
    order = [row["sequence"] for row in other]
    gate.require(all(a < b for a, b in zip(order, order[1:])) and not set(order).intersection(row["sequence"] for row in rows),
                 "history request catalogue does not preserve observed traffic order")
    before, after = window.get("historyBefore"), window.get("historyAfter")
    gate.require(isinstance(before, dict) and before == after and before["runId"] == run
                 and isinstance(before.get("state"), dict) and type(before.get("sequence")) is int
                 and all(isinstance(before.get(key), list) for key in ("queue", "receipts", "usage"))
                 and isinstance(before.get("external"), dict) and set(before["external"]) == {"queries", "candidates", "imports"}
                 and all(isinstance(rows, list) for rows in before["external"].values())
                 and all(isinstance(item, list) and len(item) == 2 and all(type(x) is int and x >= 0 for x in item)
                         for item in before["usage"])
                 and before.get("serviceCalls") == {"modelRequests": sum(item[0] for item in before["usage"]),
                                                    "externalQueries": len(before["external"]["queries"])},
                 "history window changed actual run, queue, business receipts or service counters")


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


def receipt_recovery_facts(assertions):
    """A single managed receipt fault can establish one fault and recovery pair."""
    phases = {ident: rule.get("phase") for ident, rule in assertions.items()}
    gate.require(phases in ({"persisted-rows-1": "fault", "persisted-rows-2": "recovered"},
                            {"s6-19-fault": "fault", "s6-19-recovered": "recovered"}),
                 "distinct recovery assertions require separately managed fault evidence", 2)
    return {ident: "recovery:" + phase for ident, phase in phases.items()}


def verify_window(window, scene, frontend, backend, previous_end, previous_nav, loaders, proxy,
                  expected_authority, *, validate_history=True):
    end = verify_boundary(window, scene["boundary"], previous_end, previous_nav)
    nav = window["navigation"]
    gate.require(nav["url"] + nav["route"] == frontend + scene["navigationPath"]
                 and (nav["kind"] != "document" or nav["loader"] not in loaders),
                 "product browser navigation is outside its managed origin or reused")
    browser = gate.index_by_id([row["value"] for row in window["network"]], "product network observation")
    reading_history = "history" in scene
    kinds = {row["kind"] for row in browser.values()}
    gate.require(kinds == {"HTTP", "SSE"} or reading_history and kinds == {"HTTP"},
                 "missing actual product HTTP/SSE")
    for row in window["network"]:
        gate.require(row["frame"] == nav["frame"] and row["loader"] == nav["loader"]
                     and window["start"] < row["requestSequence"] <= row["responseSequence"] <= row["sequence"] <= end,
                     "product network observation crossed its window")
    state = window["state"]["body"]
    run, operation, _ = run_route(window["state"]["address"], backend)
    gate.require(operation == "state" and window["state"]["status"] == 200
                 and window["state"]["method"] == "GET" and state["runId"] == run
                 and window["dom"]["runId"] == run and (reading_history or window["dom"]["version"] == str(state["version"]))
                 and window["events"]["address"] == f"{backend}/api/runs/{run}/events"
                 and window["events"]["status"] == 200 and window["events"]["method"] == "GET",
                 "independent DOM, state or event observation differs from the actual run")
    endpoint = window.get("endPoint", {})
    persisted = window["events"]["body"]
    gate.require(endpoint == window.get("endPointAfter") and endpoint.get("state") == state
                 and (persisted[-1]["sequence"] if persisted else 0) == endpoint["sequence"],
                 "product window has no stable independent state and event position")
    for item in browser.values():
        product_run, op, cursor = run_route(item["address"], frontend)
        gate.require(run == product_run and item["status"] == 200 and item["method"] == "GET",
                     "product request belongs to another run")
        ref = item.get("proxyRef")
        forwarding = proxy.get(ref, {})
        gate.require(isinstance(ref, str) and all(forwarding.get(key) == value for key, value in {
            "id": ref, "upstream": backend + item["address"][len(frontend):], "method": "GET", "status": 200,
            "window": window["id"], "authority": expected_authority}.items()),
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
            point = forwarding.get("restPoint", {})
            verify_rest_point(item["body"], point.get("before"), point.get("after"), endpoint, persisted)
        else:
            gate.require(op == "stream" and item["event"] == "simulation"
                         and item["mimeType"] == "text/event-stream" and item["requestId"],
                         "required product event stream is missing")
            last_event_id = forwarding.get("lastEventId")
            if last_event_id is not None:
                gate.require(type(last_event_id) is int and last_event_id >= 0, "invalid managed SSE reconnect cursor")
                cursor = last_event_id
            verify_event(item["data"], item["eventId"], cursor, persisted, state)
    gate.require(window["restStates"].keys() == {key for key, row in browser.items() if row["kind"] == "HTTP"},
                 "product REST snapshots do not match observed requests")
    sse = [row for row in window["network"] if row["value"]["kind"] == "SSE"]
    policy = scene.get("reconnect") or ({"strategy": "checkpoint"} if scene.get("deliveryFault") else None)
    delivered = verify_delivery(sse, proxy, scene.get("deliveryFault"), expected_authority,
                                check_delivery_cursor=policy is None)
    if policy:
        verify_reconnect(window, sse, proxy, persisted, policy, injected=bool(delivered))
    if delivered:
        timeline = window["dom"].get("timeline")
        measured_ids = {row["value"]["data"]["sequence"] for row in window["network"] if row["value"]["kind"] == "SSE"}
        gate.require(isinstance(timeline, list) and all(type(seq) is int for seq in timeline)
                     and min(measured_ids) == min(delivered) and max(measured_ids) == endpoint["sequence"]
                     and len(measured_ids) == max(measured_ids) - min(measured_ids) + 1
                     and measured_ids <= set(timeline) and all(a < b for a, b in zip(timeline, timeline[1:])),
                     "product DOM did not deduplicate and restore injected SSE event order")
    if reading_history:
        replay = window.get("historyReplay", {})
        witness = replay.get("witness", {})
        ref = proxy.get(replay.get("ref"), {})
        wanted = backend + f"/api/runs/{run}/replay?sequence={scene['history']}"
        gate.require(replay.get("position") == scene["history"] and ref.get("window") == window["id"]
                     and ref.get("path") == f"/api/runs/{run}/replay"
                     and ref.get("historySequence") == scene["history"] and ref.get("status") == 200
                     and ref.get("authority") == expected_authority
                     and witness.get("address") == wanted and witness.get("status") == 200
                     and witness.get("method") == "GET" and witness.get("body") == replay.get("actual")
                     and replay["actual"]["runId"] == run and scene["history"] <= endpoint["sequence"]
                     and window["dom"].get("cursor") == str(scene["history"])
                     and window["dom"]["version"] == str(replay["actual"]["version"]),
                     "history read does not match the actual run and selected replay position")
        if validate_history:
            verify_history(window, proxy, run, expected_authority)
            gate.require(all(window["historyAfter"].get(key) == endpoint[key] for key in endpoint),
                         "history measurements do not identify the validated run position")
    return end, browser


def verify_device_before(window, backend, run):
    before, measured = window.get("before"), window.get("beforeObservation")
    gate.require(evidence.required_fields(before, {"method", "address", "status", "body"})
                 and evidence.required_fields(measured, {"runId", "sequence", "point", "pointAfter"})
                 and before["method"] == "GET" and before["status"] == 200
                 and before["address"] == f"{backend}/api/runs/{run}/state"
                 and evidence.projection(before["body"], {"runId": run}) and measured["runId"] == run
                 and type(measured["sequence"]) is int
                 and window["start"] <= measured["sequence"] < window["navigation"]["sequence"],
                 "device window before state is missing or belongs to another run or window")
    point, endpoint = measured["point"], window["endPoint"]
    events = window["events"]["body"]
    gate.require(evidence.required_fields(point, {"runId", "sequence", "state", "eventJournalSha256"})
                 and point == measured["pointAfter"] and point["runId"] == endpoint["runId"] == run
                 and point["state"] == before["body"] and type(point["sequence"]) is int
                 and isinstance(events, list) and 0 <= point["sequence"] <= len(events) == endpoint["sequence"]
                 and point["eventJournalSha256"] == journal_digest(events[:point["sequence"]]),
                 "device before state differs from the independent SQLite observation")
    start, finish = point["state"], endpoint["state"]
    gate.require(all(type(start.get(field)) is int and type(finish.get(field)) is int
                     and 0 <= start[field] <= finish[field] for field in ("version", "simulationTime")),
                 "device before state is newer than its after state")


def verify_device_state(spec, before, after, endpoint, case_id=None):
    gate.require(evidence.projection(before, spec["expected"]["before"])
                 and evidence.projection(after, spec["expected"]["after"])
                 and bool(after["events"]) and all(before.get(field) == after.get(field) and field in before
                                                    for field in spec.get("preserve", [])),
                 "product device state differs from frozen expectations")
    if "eventMatch" in spec:
        gate.require(endpoint.get("eventJournalSha256") == journal_digest(after["events"]),
                     "device event journal differs from the independent SQLite observation")
        evidence.check_device_events(spec["eventMatch"], after["events"], after["runId"], endpoint["sequence"],
                                     after["simulationTime"], case_id=case_id, claim_witness=endpoint.get("claimWitness"))


def verify_browser(contract, cycle, reports, facts, *, validate_history=True):
    definition = contract["browser"]
    scenes = slots(definition)
    windows = gate.index_by_id(cycle["observed"]["browserWindows"], "product browser execution")
    required = [scene for scene in definition["scenarios"] if scene["strategy"] == "distinct"]
    gate.require(list(windows) == [scene["id"] for scene in required], "missing distinct product browser execution")
    front, back = (cycle["services"][role]["address"] for role in ("frontend", "backend"))
    verify_auth(cycle["observed"]["productAuthentication"], back)
    expected_authority = cycle["observed"].get("browserAuthority", "")
    gate.require(gate.HEX_64.fullmatch(expected_authority), "missing independently bound browser authority")
    proxy = gate.index_by_id(cycle["observed"]["proxyRoutes"], "product proxy route")
    previous_end, navigation, loaders = 0, None, set()
    network = {}
    for scene in required:
        ident = scene["id"]
        previous_end, network[ident] = verify_window(windows[ident], scene, front, back, previous_end, navigation, loaders,
                                                     proxy, expected_authority, validate_history=validate_history)
        navigation = windows[ident]["navigation"]
        if navigation["kind"] == "document":
            loaders.add(navigation["loader"])
    scenarios = gate.index_by_id(reports["BROWSER_TRACE"][1], "reported product browser scene")
    gate.require(scenarios.keys() == scenes.keys(), "reported product scenes differ")
    all_network = {key: value for rows in network.values() for key, value in rows.items()}
    ordered = [row["value"] for window in windows.values() for row in window["network"]]
    gate.require(reports["HTTP_SSE_TRACE"][1] == ordered and len(all_network) == len(ordered),
                 "product network trace differs from independent DevTools observations")
    device = gate.index_by_id(reports["STATE_TRACE"][1], "device state observation") if "state" in contract else {}
    if "state" in contract:
        gate.require(device.keys() == windows.keys(), "device trace lacks its browser executions")
    for ident, rule in contract["assertions"].items():
        scene = rule["scene"]
        slot = scenes[scene]
        window, measured, reported_scene = windows[slot], network[slot], scenarios[scene]
        http, sse = (measured.get(reported_scene[key], {}) for key in ("httpRef", "sseRef"))
        history = window.get("historyReplay")
        gate.require(http.get("kind") == "HTTP" and (sse.get("kind") == "SSE" or history and reported_scene["sseRef"] is None),
                     "product assertion crossed scene boundaries")
        witnesses = {"state": window["state"]["body"], "dom": window["dom"]}
        if sse:
            witnesses["event"] = sse["data"]
            facts[ident].add(sse["id"])
        if history:
            witnesses["history"] = history["actual"]
            facts[ident].add(f"history:{slot}")
        gate.require(evidence.projection(witnesses, rule["expected"]), f"product assertion differs for {ident}")
        facts[ident].update({f"browser:{slot}", http["id"]})
        if "state" in contract:
            row = device[slot]
            verify_device_before(window, back, witnesses["state"]["runId"])
            witness = {"id": slot, "before": window["before"]["body"],
                       "after": {**witnesses["state"], "events": window["events"]["body"]}}
            gate.require(row == witness, "device trace lacks actual before/after evidence")
            verify_device_state(contract["state"]["cases"][ident], row["before"], row["after"], window["endPoint"], ident)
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
            sse = next((row["id"] for row in reversed(rows) if row["kind"] == "SSE"), None)
            cases.append({"id": scene, "httpRef": http, "sseRef": sse})
        reports = {"BROWSER_TRACE": {1: cases}, "HTTP_SSE_TRACE": {1: network}}
        if "state" in contract:
            reports["STATE_TRACE"] = {1: device}
        facts = {ident: set() for ident in contract["assertions"]}
        # Serialize the measured references. The independent Gate checks the full history verdict.
        verify_browser(contract, cycle, reports, facts, validate_history=False)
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
        facts = receipt_recovery_facts(contract["assertions"])
        verify_recovery(contract["recovery"], cycles)
        for number, phase in enumerate(("fault", "recovered"), 1):
            cycle = cycles[number]
            doc = trace(number, [cycle["observed"]["productRecovery"]])
            doc["database"] = cycle["databaseAfter"]
            write_json(output / definition["outputs"]["STATE_TRACE"][number - 1], doc)
            assertions = [{"id": ident, "status": "PASSED", "observationRefs": [facts[ident]]}
                          for ident, rule in contract["assertions"].items() if rule["phase"] == phase]
            write_json(output / definition["outputs"]["ASSERTIONS"][number - 1], {**common, "assertions": assertions})


if __name__ == "__main__":
    print(json.dumps(store_point(sys.argv[1], sys.argv[2], sys.argv[3:] == ["history"], journal=True)))
