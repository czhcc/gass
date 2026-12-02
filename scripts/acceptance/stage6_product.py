"""Finite Stage 6 evidence checks for the real GASS workbench and recovery."""

import ast
from base64 import b64decode
from http.client import IncompleteRead
from http.cookiejar import CookieJar
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3
import sys
from time import monotonic, sleep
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
                if any(event["eventType"] == "KNOWLEDGE_APPROVAL_REQUESTED" for event in events):
                    point["deviceLifecycleWitness"] = device_lifecycle_witness(conn, run)
                elif any(event["eventType"] == "RULE_ACTION_SCHEDULED" for event in events):
                    frozen, = conn.execute("SELECT trigger_rules_json FROM simulation_run WHERE id=?", (run,)).fetchone()
                    point["deviceRuleWitness"] = {"rules": published_rule_identities(frozen)}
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


def published_rule_identities(rules):
    return [{key: rule[key] for key in ("id", "name", "revision")} for rule in json.loads(rules or "[]")]


def device_lifecycle_witness(connection, run):
    """Read durable task, approval and Action identities from the same snapshot as the journal."""
    def rows(query):
        cursor = connection.execute(query, (run,))
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, values, strict=True)) for values in cursor]

    tasks = rows("SELECT task_id AS id,parent_task_id AS parent,agent_id AS actor,round,status,"
                 " input_version AS input,output_version AS output,created_sequence AS started,"
                 " completed_sequence AS completed,request_json AS request FROM simulation_task"
                 " WHERE run_id=? ORDER BY task_id")
    imports = rows("SELECT candidate_id AS id,provider_code AS provider,event_sequence AS sequence,"
                   " identities_json AS identities,receipt_json AS receipt FROM simulation_knowledge_import"
                   " WHERE run_id=? ORDER BY import_order")
    actions = rows("SELECT command_id AS command,action_run_id AS actionRunId,origin,simulation_time AS time,"
                   " state_version AS version,request_json AS request FROM simulation_action_receipt"
                   " WHERE run_id=? ORDER BY origin,command_id")
    for group, keys in ((tasks, ("request",)), (imports, ("identities", "receipt")), (actions, ("request",))):
        for item in group:
            for key in keys:
                item[key] = json.loads(item[key])
    scenario, rules = connection.execute("SELECT scenario_json,trigger_rules_json FROM simulation_run WHERE id=?",
                                         (run,)).fetchone()
    scenario = json.loads(scenario)
    objective = (scenario.get("evaluationPolicy") or {}).get("objectiveContract")
    coverage, = connection.execute(
        "SELECT coalesce(max(sequence_no),0) FROM simulation_event WHERE run_id=?"
        " AND event_type IN ('WORLD_EXPANDED','EXTERNAL_GRANT_REVOKED')", (run,)).fetchone()
    return {"tasks": tasks, "imports": imports, "actions": actions,
            "objective": objective, "coverageRevision": coverage,
            "operators": scenario.get("expansionPolicy", {}).get("operators", []),
            "agents": [{key: agent[key] for key in ("id", "allowedActions", "visibleEntityIds")}
                       for agent in scenario["agents"]],
            "rules": published_rule_identities(rules),
            "candidates": rows("SELECT candidate_id AS id,provider_code AS provider,actor_id AS actor,"
                               " state_version AS version,task_id AS task,coverage_revision AS coverage,"
                               " import_requested AS requested FROM simulation_knowledge_candidate"
                               " WHERE run_id=? ORDER BY candidate_id")}


def read_snapshot_audit(event, version):
    kind = event["eventType"]
    if kind == "SUBTASK_COMPLETED":
        result = event.get("payload", {}).get("result", {})
        return (evidence.projection(result, {"inputVersion": version, "outputVersion": version, "receipts": []})
                and bool(result.get("queryResults")))
    if kind == "EXTERNAL_GRAPH_QUERY":
        return evidence.projection(event.get("payload"), {"inputVersion": version,
            "providerCode": "s6-device-readonly-fixture", "coverage": {"queryScope": "AUTHORIZED_EXTERNAL_TASK"}})
    return kind in {"MODEL_REQUESTED", "AGENT_STARTED", "SUBTASK_DISPATCHED"}


def verify_rest_point(body, before, after, end, events):
    identity = ("runId", "parentRunId", "forkSequence")
    gate.require(all(isinstance(point, dict) and type(point.get("sequence")) is int and point["sequence"] >= 0
                     and all(key in point for key in identity) for point in (before, after, end))
                 and {**before, "sequence": after["sequence"]} == after and body == before["state"]
                 and all(before[key] == end[key] for key in identity)
                 and body["runId"] == before["runId"] == end["state"]["runId"],
                 "product REST state differs from its independently observed logical point")
    initial, sampled, final = before["sequence"], after["sequence"], end["sequence"]
    gate.require(initial <= sampled <= final and body["version"] <= end["state"]["version"]
                 and body["simulationTime"] <= end["state"]["simulationTime"],
                 "product REST state differs from the window chronology")
    during_read = [event for event in events if initial < event["sequence"] <= sampled]
    gate.require(len(during_read) == sampled - initial and all(
        event["runId"] == body["runId"] and event["sequence"] == sequence
        and event["simulationTime"] == body["simulationTime"]
        and read_snapshot_audit(event, body["version"])
        for sequence, event in enumerate(during_read, initial + 1)),
        "product REST read crossed changes other than observed non-state audit")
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
                 "action-capabilities", "checkpoints", "workbench", "reasoning-requests"}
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


def login(origin, password, username="admin"):
    """Use credentials only in process memory for the isolated JVM account."""
    from time import monotonic, sleep

    jar = CookieJar()
    client = build_opener(ProxyHandler({}), NoRedirect(), HTTPCookieProcessor(jar))
    anonymous = exchange(client, origin, "/api/runs")["status"]
    invalid = exchange(client, origin, "/api/runs", headers={"Cookie": "JSESSIONID=invalid-stage6-session"})["status"]
    deadline = monotonic() + 20
    body = {"username": username, "password": password}
    while (status := exchange(client, origin, "/api/auth/login", body=body)["status"]) != 200:
        if monotonic() > deadline:
            raise ValueError("isolated product login failed")
        sleep(0.2)
    identity = exchange(client, origin, "/api/auth/me")
    if identity["body"] != {"username": username}:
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


REASONING_RECOVERY_DRIVER = "review-fixtures/stage-06/jvm-recovery.py"
RECOVERY_SEED = "docs/development/acceptance/stage-06/6a/fixtures/jvm-request-recovery.py"
RECOVERY_SEED_SHA256 = "553802446b4c4a2690c3a053cb4168358585b2fc8c12adb277ebdea127f494d1"
APPROVAL_RUNTIME_FIXTURE = "review-fixtures/stage-06/approval-recovery.py"
APPROVAL_RECOVERY_FIXTURES = {
    APPROVAL_RUNTIME_FIXTURE: "af65c7bae2eae2074a1a7c05eb457a69cd63889e14afe044d0d5dc60e28a62a6",
    "review-fixtures/stage-06/recovery-approval-branches.py": "2c7e321e21b38f58d1fcf98c3ac5904abec28dbc51385188d0e1889336c334cf",
}
DEVICE_CONTROL = "review-fixtures/stage-06/device-fixture-control.py"
DEVICE_FIXTURE = "review-fixtures/stage-06/device-closed-loop.py"
DEVICE_ORACLE = "docs/development/acceptance/stage-06/business-contract-precheck/device-scenario.json"
DEVICE_RUNTIME_FIXTURES = {
    DEVICE_FIXTURE: "da22bbfa4e2d90decf5c0776df6c4c2c26543b50f0eceafd86b7b01917c97224",
    DEVICE_ORACLE: "a018bc18a92433b3ee65627f6d053d584684fc24945660748ed65385a066da96",
    RECOVERY_SEED: RECOVERY_SEED_SHA256,
    APPROVAL_RUNTIME_FIXTURE: APPROVAL_RECOVERY_FIXTURES[APPROVAL_RUNTIME_FIXTURE],
}
DEVICE_BROWSER_FIXTURES = {
    **DEVICE_RUNTIME_FIXTURES,
    DEVICE_CONTROL: "7a2b92c6d761eab513d049694a01ac549b1550a457da9787eac3a65826dff2b2",
}
DEVICE_OPERATOR = "s6-operator"
DEVICE_UNRELATED = "s6-unrelated"
DEVICE_RECOVERY_GROUPS = ("e2e-o", "s6-38")
APPROVAL_DECISIONS = ("APPROVED", "REJECTED", "EXPIRED")
BRANCH_CUTS = ("before-request", "after-request", "before-import", "after-import")
REASONING_RECOVERY_GROUPS = ("s6-18", "s6-19", "s6-20", "s6-21")
LATE_GATEWAY_SUITE = "com.trs.studio.ReviewerStage6LateProposalTest"
LATE_GATEWAY_METHOD = "oldSdkGatewayReceivesAndRejectsTheLateProposal"
LATE_GATEWAY_SOURCE = "backend/bootstart/src/test/java/com/trs/studio/ReviewerStage6LateProposalTest.java"
LATE_GATEWAY_SHA256 = "ec1c3aa55641174b8c0d4b274fba3eb7c76d690fc71b3a3d4ee0380c8d8d4799"
REASONING_FAULTS = {
    "before-enqueue": ("simulation_agent_request", "INSERT", "1=1"),
    "before-claim": ("simulation_agent_request", "UPDATE", "OLD.status='PENDING' AND NEW.status='RUNNING'"),
    "before-model": ("simulation_task", "INSERT", "1=1"),
    "after-action": ("simulation_event", "INSERT", "NEW.event_type='MASTER_TASK_COMPLETED'"),
}


def uses_reasoning_recovery(definition):
    return (definition.get("argv") == ["python", REASONING_RECOVERY_DRIVER]
            and definition.get("proof", {}).get("recovery", {}).get("profile") == PROFILE)


def supported_recovery_rules(assertions):
    accepted = {}
    for group in REASONING_RECOVERY_GROUPS:
        pair = {f"{group}-{phase}": {"phase": phase} for phase in ("fault", "recovered")}
        if all(assertions.get(ident) == rule for ident, rule in pair.items()):
            accepted.update(pair)
    return accepted


def reasoning_assertions_supported(assertions):
    return bool(assertions) and assertions == supported_recovery_rules(assertions)


class ManagedReasoningApi:
    """Offers the archived seed only an authenticated adapter to this managed JVM."""

    def __init__(self, client, origin, database=None):
        self.client = client
        self.origin = origin
        self.database = database

    def exchange(self, method, path, body=None, *, key=None):
        gate.require(method in {"GET", "POST"} and path.startswith("/") and not path.startswith("//"),
                     "invalid recovery fixture request")
        return exchange(self.client, self.origin, "/api" + path, body={} if method == "POST" and body is None else body,
                        headers={"Idempotency-Key": key} if key else None)

    def call(self, method, path, body=None, *, key=None, status=200):
        response = self.exchange(method, path, body, key=key)
        if response["status"] != status:
            raise ValueError(f"managed fixture {method} {path} expected HTTP {status}, observed HTTP {response['status']}")
        return response["body"]

    def step(self, run, key):
        return self.call("POST", f"/runs/{run}/step", key=key)

    def rows(self, statement, parameters):
        with sqlite3.connect(self.database.resolve().as_uri() + "?mode=ro", uri=True) as direct:
            return direct.execute(statement, parameters).fetchall()

    def checkpoint(self, run):
        frame = reasoning_snapshot(self.client, self.origin, self.database, run)
        state = frame["state"]
        return {"run": run, "time": state["simulationTime"], "version": state["version"], "state": state["entities"],
                "requests": frame["requests"], "receipts": frame["receipts"],
                "events": [{key: row[key] for key in ("sequence", "eventType", "simulationTime", "payload")}
                           for row in frame["events"]]}


class ManagedDeviceApi(ManagedReasoningApi):
    def checkpoint(self, run):
        frame = super().checkpoint(run)
        frame["receipts"] = [
            {"sequence": row["sequence"], "action": row["payload"]["actionType"],
             "origin": row["payload"]["actionOrigin"], "outputVersion": row["payload"]["outputVersion"],
             "simulationTime": row["simulationTime"]}
            for row in frame["events"] if row["eventType"] == "ACTION_ACCEPTED"
        ]
        return frame


def read_pinned_fixture(repo, relative, digest):
    raw = (repo / relative).read_bytes()
    gate.require(hashlib.sha256(raw).hexdigest() == digest, "unrecognized managed fixture")
    return raw


def load_pinned_recovery_module(repo, relative, digest):
    from types import ModuleType

    path = repo / relative
    raw = read_pinned_fixture(repo, relative, digest)
    fixture = ModuleType("frozen_stage6_" + path.stem.replace("-", "_"))
    fixture.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), fixture.__dict__)
    return fixture


def load_recovery_seed(repo):
    return load_pinned_recovery_module(repo, RECOVERY_SEED, RECOVERY_SEED_SHA256)


def uses_managed_device_browser(definition):
    if DEVICE_CONTROL not in definition.get("fixtures", {}):
        return False
    driver = definition.get("argv")
    browser = definition.get("proof", {}).get("browser", {})
    gate.require(browser.get("profile") == PROFILE and driver in [
        ["node", "review-fixtures/stage-06/browser.mjs", "workbench"],
        ["node", "review-fixtures/stage-06/device-e2e.mjs"],
    ], "managed device fixtures require a bound real product browser command", 2)
    return True


def load_device_runtime(repo, definition):
    from types import ModuleType

    gate.require(all(definition["fixtures"].get(path) == digest for path, digest in DEVICE_RUNTIME_FIXTURES.items()),
                 "managed device runtime requires its exact fixture pins", 2)
    approval = load_pinned_recovery_module(repo, APPROVAL_RUNTIME_FIXTURE,
                                           DEVICE_RUNTIME_FIXTURES[APPROVAL_RUNTIME_FIXTURE])
    oracle = json.loads(read_pinned_fixture(repo, DEVICE_ORACLE, DEVICE_RUNTIME_FIXTURES[DEVICE_ORACLE]))
    gate.require(oracle["authority"]["operator"] == DEVICE_OPERATOR, "device operator differs from approved oracle")
    # Preserve the previously approved fixture verbatim while binding its three startup dependencies to checked bytes.
    raw = read_pinned_fixture(repo, DEVICE_FIXTURE, DEVICE_RUNTIME_FIXTURES[DEVICE_FIXTURE])
    source = str(repo / DEVICE_FIXTURE)
    tree = ast.parse(raw, filename=source)
    dependencies = {"APPROVAL": approval, "JVM": load_recovery_seed(repo), "ORACLE": oracle}
    replaced = []
    statements = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in dependencies:
                replaced.append(name)
                continue
        statements.append(node)
    gate.require(sorted(replaced) == sorted(dependencies), "managed device fixture startup composition changed", 2)
    tree.body = statements
    device = ModuleType("frozen_stage6_device_closed_loop")
    device.__file__ = source
    device.__dict__.update(dependencies)
    exec(compile(tree, source, "exec"), device.__dict__)
    return device


def device_browser_setup(repo, output, definition):
    if not uses_managed_device_browser(definition):
        return None
    device = load_device_runtime(repo, definition)
    digest = DEVICE_BROWSER_FIXTURES[DEVICE_CONTROL]
    gate.require(definition["fixtures"].get(DEVICE_CONTROL) == digest, "managed device browser requires exact control pin", 2)
    control = load_pinned_recovery_module(repo, DEVICE_CONTROL, digest)
    protocol = control.browser_protocol(device)
    configuration = output / "browser-knowledge-provider.json"
    try:
        configuration.write_text(json.dumps(protocol.config()), encoding="utf-8")
    except BaseException:
        protocol.close()
        raise
    return {"device": device, "control": control.DeviceFixtureControl,
            "protocol": protocol, "configuration": configuration}


def device_operator_login(origin, local_password, database, username=DEVICE_OPERATOR):
    # The product has only a bootstrap account API. Prepare the isolated fixture operator once.
    gate.require(username in (DEVICE_OPERATOR, DEVICE_UNRELATED), "unapproved managed device account")
    login(origin, local_password)
    with sqlite3.connect(database) as direct:
        direct.execute("INSERT INTO user_account (username,password_hash) SELECT ?, password_hash "
                       "FROM user_account WHERE username='admin' ON CONFLICT (username) DO NOTHING", (username,))
    return login(origin, local_password, username=username)


def device_recovery_setup(repo, output, definition, approval_setup):
    if not uses_reasoning_recovery(definition):
        return None
    cases = {group for group in DEVICE_RECOVERY_GROUPS if f"{group}-fault" in definition["proof"]["assertions"]}
    if not cases:
        return None
    device = load_device_runtime(repo, definition)
    protocol = device.Protocol()
    try:
        config = protocol.config()
        if approval_setup:
            config["sources"].extend(approval_setup["protocol"].config()["sources"])
        configuration = output / "device-recovery-provider.json"
        configuration.write_text(json.dumps(config), encoding="utf-8")
    except BaseException:
        protocol.close()
        raise
    return {"device": device, "protocol": protocol, "configuration": configuration, "cases": cases, "streams": {}}


def device_recovery_close(setup):
    try:
        for stream in setup["streams"].values():
            stream.close()
    finally:
        setup["protocol"].close()


def approval_recovery_setup(repo, output, definition):
    if not uses_reasoning_recovery(definition):
        return None
    cases = {ident.rsplit("-", 1)[0] for ident in definition["proof"]["assertions"]} & {"s6-20", "s6-21"}
    if not cases:
        return None
    gate.require(all(definition["fixtures"].get(path) == digest for path, digest in APPROVAL_RECOVERY_FIXTURES.items()),
                 "managed approvals and forks require exact pinned executable fixtures", 2)
    approval, scenarios = [load_pinned_recovery_module(repo, path, digest)
                           for path, digest in APPROVAL_RECOVERY_FIXTURES.items()]
    seed = load_recovery_seed(repo)
    protocol = approval.LocalProtocols()
    configuration = output / "approval-knowledge-provider.json"
    try:
        configuration.write_text(json.dumps(protocol.config()), encoding="utf-8")
    except BaseException:
        protocol.close()
        raise
    return {"approval": approval, "scenarios": scenarios, "seed": seed,
            "protocol": protocol, "configuration": configuration, "cases": cases}


def approval_recovery_cycle(client, origin, db, setup, previous):
    api = ManagedReasoningApi(client, origin, db)
    approval, scenarios, seed, protocol = [setup[key] for key in ("approval", "scenarios", "seed", "protocol")]
    observed = {}
    if "s6-20" in setup["cases"]:
        if previous is None:
            scenario = approval.seed_approval(api, protocol, seed)
            approvals = {}
            for decision in APPROVAL_DECISIONS:
                run = seed.start_failed_device(api, scenario)
                api.step(run, "enqueue")
                approvals[decision] = scenarios.pending(api, approval, protocol, run)
        else:
            approvals = {decision: scenarios.directive(api, approval, protocol, previous["approvals"][decision], decision)
                         for decision in APPROVAL_DECISIONS}
        observed["approvals"] = approvals
    if "s6-21" in setup["cases"]:
        if previous is None:
            scenario = approval.seed_approval(api, protocol, seed)
            observed["branches"] = scenarios.branch_cuts(api, approval, seed, protocol, scenario)
        else:
            observed["branches"] = scenarios.fork_historical_cuts(api, approval, protocol, dict(previous["branches"]))
    return observed


def reasoning_snapshot(client, origin, db, run):
    gate.require(re.fullmatch(RUN, run), "invalid observed request run")
    route = f"/api/runs/{run}"
    state = checked(client, origin, route + "/state")
    events = checked(client, origin, route + "/events")
    requests = checked(client, origin, route + "/reasoning-requests")
    work = checked(client, origin, route + "/scheduling")["work"]
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as direct:
        direct.row_factory = sqlite3.Row
        persisted, = direct.execute("SELECT state_json FROM simulation_run WHERE id=?", (run,)).fetchone()
        journal = direct.execute("SELECT sequence_no,event_type,simulation_time,agent_id,payload_json "
                                 "FROM simulation_event WHERE run_id=? ORDER BY sequence_no", (run,)).fetchall()
        pending = direct.execute("SELECT request_id, status, due_time, round, claimed_sequence, lease_sequence, "
                                 "completed_sequence, attempts FROM simulation_agent_request WHERE run_id=? ORDER BY enqueue_order",
                                 (run,)).fetchall()
        receipts = direct.execute("SELECT origin,command_id,action_run_id,state_version,simulation_time, "
                                  "json_extract(receipt_json,'$.actionType') AS action, "
                                  "json_extract(receipt_json,'$.targetId') AS target "
                                  "FROM simulation_action_receipt WHERE run_id=? ORDER BY state_version,command_id",
                                  (run,)).fetchall()
        scheduled = direct.execute("""
            SELECT event_id AS id, CASE WHEN auto_action=1 THEN 'AUTO_ACTION' ELSE work_kind END AS type,
                simulation_time AS dueTime, priority, enqueue_sequence AS enqueueSequence, work_status AS status, attempts
            FROM simulation_scheduled_event WHERE run_id=? ORDER BY simulation_time,priority DESC,enqueue_sequence,event_id
            """, (run,)).fetchall()
    gate.require(state == json.loads(persisted) and state["runId"] == run, "managed recovery REST state differs from SQLite")
    durable_events = [{"runId": run, "sequence": row[0], "eventType": row[1], "simulationTime": row[2],
                       "agentId": row[3], "payload": json.loads(row[4])} for row in journal]
    gate.require(events == durable_events, "managed recovery REST journal differs from SQLite")
    gate.require([row["requestId"] for row in requests] == [row["request_id"] for row in pending],
                 "managed recovery REST requests differ from SQLite")
    gate.require(work == [dict(row) for row in scheduled], "managed recovery REST queue differs from SQLite")
    gate.require([(row["action_run_id"], row["action"], row["target"], row["state_version"]) for row in receipts]
                 == [(row["payload"]["actionRunId"], row["payload"]["actionType"], row["payload"]["targetId"],
                      row["payload"]["outputVersion"]) for row in events if row["eventType"] == "ACTION_ACCEPTED"],
                 "managed recovery action journal differs from SQLite receipts")
    return {"address": origin + route, "state": state, "events": events, "requests": requests, "work": work,
            "sqliteRequests": [dict(row) for row in pending], "receipts": [dict(row) for row in receipts]}


def parse_device_stream(raw):
    events = []
    for message in raw.replace("\r\n", "\n").split("\n\n"):
        fields = [line.partition(":") for line in message.splitlines() if line and not line.startswith(":")]
        if not fields:
            continue
        values = {key: value.lstrip(" ") for key, separator, value in fields if separator}
        gate.require(len(fields) == len(values) and set(values) == {"event", "id", "data"}
                     and values["event"] == "simulation", "invalid managed device SSE frame")
        event = json.loads(values["data"], object_pairs_hook=gate.object_no_duplicates)
        gate.require(str(event.get("sequence")) == values["id"], "managed device SSE frame ID differs from journal sequence")
        events.append(event)
    return events


def open_device_stream(client, origin, run, cursor, events):
    gate.require(re.fullmatch(RUN, run) and type(cursor) is int and 0 <= cursor < len(events),
                 "invalid managed device stream position")
    address = origin + f"/api/runs/{run}/stream?after=0"
    response = client.open(Request(address, headers={"Last-Event-ID": str(cursor), "Accept": "text/event-stream"}), timeout=12)
    try:
        media_type = response.headers.get_content_type()
        gate.require(response.code == 200 and media_type == "text/event-stream", "managed device SSE did not return event stream")
        raw, next_frame, received = bytearray(), bytearray(), []
        while len(received) < len(events) - cursor:
            line = response.readline(LIMIT + 1)
            gate.require(line and len(raw) + len(line) <= LIMIT, "truncated or oversized managed device SSE")
            raw.extend(line)
            next_frame.extend(line)
            if line in (b"\n", b"\r\n"):
                received.extend(parse_device_stream(next_frame.decode("utf-8")))
                next_frame.clear()
        record = {"address": address, "lastEventId": cursor, "status": response.code,
                  "mediaType": media_type, "frames": received, "raw": raw.decode("utf-8")}
        verify_device_stream(record, origin, run, cursor, events)
        return record, response
    except BaseException:
        response.close()
        raise


def verify_device_stream(stream, origin, run, cursor, events):
    gate.require(type(cursor) is int and 0 <= cursor < len(events)
                 and all(row["runId"] == run and row["sequence"] == index for index, row in enumerate(events, 1))
                 and stream["address"] == origin + f"/api/runs/{run}/stream?after=0" and stream["lastEventId"] == cursor
                 and stream["status"] == 200 and stream["mediaType"] == "text/event-stream"
                 and stream["frames"] == events[cursor:] and parse_device_stream(stream["raw"]) == stream["frames"],
                 "managed device SSE cursor or frames differ from the same-run durable journal")


def device_stream_disconnect(response):
    try:
        for _ in range(16):
            if not response.readline(4096):
                return "EOF"
    except (IncompleteRead, ConnectionResetError):
        return "CONNECTION_CLOSED"
    finally:
        response.close()
    raise ValueError("managed device old SSE connection did not close when its JVM stopped")


def managed_device_action_fault(api, run):
    gate.require(re.fullmatch(RUN, run), "invalid managed device Action boundary run")
    marker = "stage6 managed device after-action " + run
    with sqlite3.connect(api.database) as direct:
        direct.execute("CREATE TRIGGER stage6_device_after_action BEFORE INSERT ON simulation_event "
                       f"WHEN NEW.run_id='{run}' AND NEW.event_type='MASTER_TASK_COMPLETED' "
                       f"BEGIN SELECT RAISE(ABORT,'{marker}'); END")
    try:
        request = run_reasoning_http_step(api.client, api.origin, run, "managed-device-after-action")
        return {**request, "marker": marker}
    finally:
        with sqlite3.connect(api.database) as direct:
            direct.execute("DROP TRIGGER stage6_device_after_action")


def managed_device_recovery_cycle(client, origin, db, setup, previous):
    device, protocol = setup["device"], setup["protocol"]
    api = ManagedDeviceApi(client, origin, db)
    if previous is None:
        scenario = device.seed(api, protocol)["active"]

        def approved_run():
            run = device.start(api, scenario)
            _, candidate = device.wait_for_approval(api, run, protocol)
            device.approve(api, run, candidate)
            return run

        control_run = approved_run()
        device.settle_request(api, control_run, protocol, True)
        device.evaluate(api, control_run, protocol, "protected")
        control = reasoning_snapshot(client, origin, db, control_run)
        cases = {}
        for case in sorted(setup["cases"]):
            run = approved_run()
            initial = reasoning_snapshot(client, origin, db, run)
            failure = None
            if case == "e2e-o":
                device.activation_script(protocol, api, run)
                failure = managed_device_action_fault(api, run)
                gate.require(failure["status"] == 500 and not protocol.commands, "device Action fault was not observed")
            else:
                device.settle_request(api, run, protocol, True)
            handoff = reasoning_snapshot(client, origin, db, run)
            stream, setup["streams"][case] = open_device_stream(client, origin, run, len(handoff["events"]) - 1,
                                                                   handoff["events"])
            cases[case] = {"run": run, "initial": initial, "handoff": handoff, "stream": stream, "failure": failure}
        return {"control": control, "cases": cases}

    cases = {}
    for case, recorded in previous["cases"].items():
        run = recorded["run"]
        disconnected = device_stream_disconnect(setup["streams"].pop(case))
        reopened = reasoning_snapshot(client, origin, db, run)
        if case == "e2e-o":
            protocol.browser_evaluation = True
            protocol.script(api, run, "activate", [("generate_response", {"response": device.APPROVAL.REPORT})])
        else:
            device.evaluate_script(protocol, api, run)
        address = f"/api/runs/{run}/resume"
        result = exchange(client, origin, address, body={})
        gate.require(result["status"] == 200, "managed device resume was not accepted")
        deadline = monotonic() + 25
        while monotonic() < deadline:
            journal = api.call("GET", f"/runs/{run}/events")
            if any(row["eventType"] == "OBJECTIVE_REVIEWED" for row in journal):
                final = reasoning_snapshot(client, origin, db, run)
                break
            sleep(0.1)
        else:
            raise ValueError("managed device recovery did not finish the frozen T3 evaluation")
        cursor = recorded["stream"]["frames"][-1]["sequence"]
        stream, response = open_device_stream(client, origin, run, cursor, final["events"])
        response.close()
        cases[case] = {"run": run, "reopened": reopened, "disconnected": disconnected, "final": final,
                       "resume": {"address": origin + address, **result}, "stream": stream}
    return {"cases": cases}


def device_recovery_effects(frame):
    return [(row["action"], row["target"], row["simulation_time"], row["state_version"], row["origin"])
            for row in frame["receipts"]]


def verify_device_restart_diagnostics(first_cycle, second_cycle, expected_cases):
    """Check the backend-only device restart trace. This does not establish a Chrome proof."""
    first_backend, second_backend = [cycle["services"]["backend"] for cycle in (first_cycle, second_cycle)]
    origin_first, origin_second = first_backend["address"], second_backend["address"]
    first, second = [cycle["observed"]["deviceRestartDiagnostic"] for cycle in (first_cycle, second_cycle)]
    gate.require(first_backend["pid"] != second_backend["pid"] and origin_first != origin_second
                 and first_cycle["databaseAfter"] == second_cycle["databaseBefore"] == second_cycle["databaseAfter"],
                 "managed device did not restart a new JVM on the same isolated database")
    gate.require(first["cases"].keys() == second["cases"].keys() == expected_cases,
                 "managed device proof needs distinct recovery cases")
    control = first["control"]
    control_run = control["state"]["runId"]
    check_reasoning_point(control, origin_first, control_run)
    used = {control_run}
    for case, fault in first["cases"].items():
        run, handoff, initial = fault["run"], fault["handoff"], fault["initial"]
        restored = second["cases"][case]
        reopened, final = restored["reopened"], restored["final"]
        gate.require(run not in used and restored["run"] == run, "managed device recovery selected an unrelated run")
        used.add(run)
        for actual, origin in ((initial, origin_first), (handoff, origin_first), (reopened, origin_second), (final, origin_second)):
            check_reasoning_point(actual, origin, run)
        gate.require((initial["state"]["simulationTime"], initial["state"]["version"]) == (1, 3)
                     and (handoff["state"]["simulationTime"], handoff["state"]["version"]) == (1, 4)
                     and (final["state"]["simulationTime"], final["state"]["version"]) == (3, 6)
                     and initial["events"] == handoff["events"][:len(initial["events"])]
                     and all(handoff[key] == reopened[key] for key in ("state", "receipts", "work"))
                     and reopened["events"] == final["events"][:len(reopened["events"])]
                     and recovery_journal_matches("after-action" if case == "e2e-o" else "settled-t1",
                                                  handoff["events"], reopened["events"], 1),
                     "managed device recovery did not preserve the T1/v4 handoff and journal order")
        activation_effect = ("ACTIVATE_BACKUP_D", handoff["receipts"][-1]["target"], 1, 4, "AGENT_ACTION")
        gate.require(device_recovery_effects(handoff) == device_recovery_effects(final)[:3]
                     == [("FAIL_A", "A", 0, 1, "USER_INTERVENTION"), ("FAIL_B", "B", 1, 2, "SYSTEM_RULE"), activation_effect]
                     and device_recovery_effects(final) == device_recovery_effects(control)
                     and [row[0] for row in device_recovery_effects(final)[3:]] == ["SETTLE_C", "RESTORE_C"]
                     and all(final["state"][key] == control["state"][key] for key in ("simulationTime", "version", "entities", "relations")),
                     "managed device recovery effects differ from the independent no-fault control")
        approval = one_recovery_event(initial, "KNOWLEDGE_APPROVAL_RESOLVED")
        expanded = one_recovery_event(initial, "WORLD_EXPANDED")
        proof = one_recovery_event(final, "OBJECTIVE_COMPLETION_RECORDED")
        review = one_recovery_event(final, "OBJECTIVE_REVIEWED")
        resumed = one_recovery_event(final, "RUN_RESUMED")
        final_requests = final["sqliteRequests"]
        gate.require(approval["payload"]["decision"] == "APPROVED" and expanded["payload"]["version"] == 3
                     and resumed["simulationTime"] == 1 and resumed["sequence"] == len(reopened["events"]) + 1
                     and proof["simulationTime"] == 3 and review["payload"]["status"] == "AVAILABLE"
                     and review["payload"]["review"]["evidenceSequences"] == [proof["sequence"]]
                     and len(final_requests) == 1 and final_requests[0]["status"] == "COMPLETED"
                     and final_requests[0]["request_id"] == initial["sqliteRequests"][0]["request_id"]
                     and not any(row["lease_sequence"] is not None for row in final_requests),
                     "managed device recovery did not complete the same request and T3 objective proof")
        gate.require(restored["resume"]["address"] == origin_second + f"/api/runs/{run}/resume"
                     and restored["resume"]["status"] == 200 and restored["resume"]["body"]["id"] == run
                     and restored["resume"]["body"]["status"] == "RUNNING" and restored["resume"]["body"]["version"] == 4
                     and restored["disconnected"] in {"EOF", "CONNECTION_CLOSED"},
                     "managed device recovery requires an observed disconnect and the actual same-run resume response")
        verify_device_stream(fault["stream"], origin_first, run, len(handoff["events"]) - 1, handoff["events"])
        verify_device_stream(restored["stream"], origin_second, run, len(handoff["events"]), final["events"])
        if case == "e2e-o":
            marker = "stage6 managed device after-action " + run
            old, opened = handoff["sqliteRequests"][0], reopened["sqliteRequests"][0]
            gate.require(fault["failure"] == {
                "address": origin_first + f"/api/runs/{run}/step", "status": 500,
                "command": "managed-device-after-action", "marker": marker,
            } and marker in gate.read_log(Path(first_backend["log"]))
                         and old["request_id"] == opened["request_id"] == final_requests[0]["request_id"]
                         and old["status"] == "RUNNING" and old["lease_sequence"] is not None
                         and opened["lease_sequence"] is None and final_requests[0]["attempts"] == old["attempts"] + 1,
                         "managed device fault did not preserve the interrupted Action request and renew its lease")
        else:
            gate.require(fault["failure"] is None and handoff["sqliteRequests"][0]["status"] == "COMPLETED"
                         and any(row["eventType"] == "SUBTASK_COMPLETED" and row["payload"].get("status") == "SUCCEEDED"
                                 and row["payload"].get("result", {}).get("agentId") == "s6-action" for row in handoff["events"])
                         and sum(row["type"] == "AUTO_ACTION" and row["dueTime"] == 2 and row["status"] == "PENDING"
                                 for row in handoff["work"]) == 2,
                         "managed S6-38 needs the successful original Worker and pending same-time T2 work")


def run_reasoning_http_step(client, origin, run, command):
    route = f"/api/runs/{run}/step"
    result = exchange(client, origin, route, body={}, headers={"Idempotency-Key": command})
    return {"address": origin + route, "status": result["status"], "command": command}


def reasoning_fault(client, origin, db, run, case):
    table, operation, predicate = REASONING_FAULTS[case]
    stderr_marker = "stage6 managed reasoning " + case
    trigger = "stage6_fault_" + case.replace("-", "_")
    # The target is a server-issued UUID and the trigger table/predicate are fixed by this supervisor.
    gate.require(re.fullmatch(RUN, run), "invalid fault run ID")
    sql = (f"CREATE TRIGGER {trigger} BEFORE {operation} ON {table} WHEN NEW.run_id='{run}' AND {predicate} "
           f"BEGIN SELECT RAISE(ABORT,'{stderr_marker}'); END")
    with sqlite3.connect(db) as direct:
        direct.execute(sql)
        direct.commit()
    try:
        return {**run_reasoning_http_step(client, origin, run, "managed-" + case),
                "injectedTable": table, "injectedOperation": operation, "faultPoint": case, "trigger": trigger,
                "logMarker": stderr_marker}
    finally:
        with sqlite3.connect(db) as direct:
            direct.execute(f"DROP TRIGGER {trigger}")
            direct.commit()


def managed_reasoning_pause(client, origin, db, fixture, api):
    from concurrent.futures import ThreadPoolExecutor

    model = fixture.DelayedModel()
    try:
        scenario = fixture.seed(api, model.configure(api))
        run = fixture.start_failed_device(api, scenario)
        api.call("POST", f"/runs/{run}/step", key="enqueue")
        with ThreadPoolExecutor(max_workers=1) as worker:
            model.arm()
            active = worker.submit(run_reasoning_http_step, client, origin, run, "managed-model-pause")
            try:
                gate.require(model.arrived.wait(8), "managed pause never reached the local model")
                before = reasoning_snapshot(client, origin, db, run)
                pause = exchange(client, origin, f"/api/runs/{run}/pause", body={})
            finally:
                model.release.set()
            interrupted = active.result(timeout=10)
        paused = reasoning_snapshot(client, origin, db, run)
        retry = run_reasoning_http_step(client, origin, run, "managed-model-pause")
        return {"run": run, "before": before, "paused": paused, "resumed": reasoning_snapshot(client, origin, db, run),
                "pauseStatus": pause["status"], "interrupted": interrupted, "retry": retry,
                "protocolMaxOutputTokens": model.max_tokens_observed}
    finally:
        model.close()


def reasoning_recovery_cycle(repo, client, origin, db, previous):
    api = ManagedReasoningApi(client, origin)
    cases = {}
    if previous is None:
        fixture = load_recovery_seed(repo)
        scenario = fixture.seed(api)
        for case in REASONING_FAULTS:
            run = fixture.start_failed_device(api, scenario)
            if case != "before-enqueue":
                api.call("POST", f"/runs/{run}/step", key="enqueue")
            before = reasoning_snapshot(client, origin, db, run)
            fault = reasoning_fault(client, origin, db, run, case)
            cases[case] = {"run": run, "before": before, "fault": fault,
                           "after": reasoning_snapshot(client, origin, db, run)}
        control = fixture.start_failed_device(api, scenario)
        for command in ("enqueue", "uninterrupted"):
            api.call("POST", f"/runs/{control}/step", key=command)
        return {"cases": cases, "noFaultControl": reasoning_snapshot(client, origin, db, control),
                "pauseWhileReasoning": managed_reasoning_pause(client, origin, db, fixture, api)}
    for case, measured in previous["cases"].items():
        run = measured["run"]
        before = reasoning_snapshot(client, origin, db, run)
        operations = [run_reasoning_http_step(client, origin, run, measured["fault"]["command"])]
        if case == "before-enqueue":
            operations.append(run_reasoning_http_step(client, origin, run, "finish"))
        cases[case] = {"run": run, "before": before, "steps": operations,
                       "after": reasoning_snapshot(client, origin, db, run)}
    return {"cases": cases}


def check_reasoning_point(point, origin, run):
    gate.require(re.fullmatch(RUN, run) and point["address"] == origin + f"/api/runs/{run}"
                 and point["state"]["runId"] == run
                 and all(row["runId"] == run and row["sequence"] == position
                         for position, row in enumerate(point["events"], 1)),
                 "managed reasoning checkpoint belongs to a different run or origin")
    clock = point["state"]["simulationTime"]
    actual = [(row["requestId"], row["status"], row["dueSimulationTime"], row["round"], row["attempts"])
              for row in point["requests"]]
    durable = [(row["request_id"], "READY" if row["status"] == "PENDING" and row["due_time"] <= clock else row["status"],
                row["due_time"], row["round"], row["attempts"]) for row in point["sqliteRequests"]]
    gate.require(actual == durable, "managed recovery REST requests differ from SQLite")


def pause_lease_cleared(checkpoints):
    active, paused, completed = [row["lease_sequence"] for row in checkpoints]
    return active is not None and paused is None and completed is None


def verify_reasoning_pause(pause, origin, used_runs):
    run = pause["run"]
    gate.require(run not in used_runs, "managed pause reused a recovery or no-fault run")
    before, paused, resumed = [pause[phase] for phase in ("before", "paused", "resumed")]
    for point in (before, paused, resumed):
        check_reasoning_point(point, origin, run)
    checkpoints = [point["sqliteRequests"][0] for point in (before, paused, resumed)]
    gate.require(len({row["request_id"] for row in checkpoints}) == 1
                 and [row["status"] for row in checkpoints] == ["RUNNING", "RUNNING", "COMPLETED"]
                 and pause_lease_cleared(checkpoints)
                 and pause["pauseStatus"] == pause["interrupted"]["status"] == pause["retry"]["status"] == 200
                 and pause["interrupted"] == pause["retry"]
                 and before["state"] == paused["state"] == resumed["state"]
                 and before["receipts"] == paused["receipts"] == resumed["receipts"]
                 and pause["protocolMaxOutputTokens"] and set(pause["protocolMaxOutputTokens"]) == {4096},
                 "managed model pause lost its request or changed business state")


def recovery_steps_match(case, steps, address):
    names = ["managed-" + case]
    if case == "before-enqueue":
        names.append("finish")
    return steps == [{"address": address, "status": 200, "command": command} for command in names]


def recovery_journal_matches(case, failed, opened, simulation_time):
    if opened[:len(failed)] != failed:
        return False
    appended = opened[len(failed):]
    if case != "after-action":
        return not appended
    active = [(event["agentId"], event["payload"]["taskId"]) for event in failed
              if event["eventType"] == "MASTER_TASK_STARTED"]
    return (len(appended) == 1 and appended[0]["eventType"] == "MASTER_TASK_COMPLETED"
            and appended[0]["simulationTime"] == simulation_time
            and (appended[0]["agentId"], appended[0]["payload"].get("taskId")) in active
            and appended[0]["payload"].get("status") == "CANCELLED"
            and appended[0]["payload"].get("result", {}).get("message") == "Task cancelled after application restart"
            and appended[0]["payload"].get("result", {}).get("receipts") == [])


def verify_reasoning_recovery(cycles):
    first, second = [cycles[index]["observed"]["productReasoningRecovery"] for index in (1, 2)]
    origins = [cycles[index]["services"]["backend"]["address"] for index in (1, 2)]
    for index, origin in enumerate(origins, 1):
        verify_auth(cycles[index]["observed"]["productAuthentication"], origin)
    gate.require(first["cases"].keys() == second["cases"].keys() == REASONING_FAULTS.keys(),
                 "managed reasoning fault and recovery cases differ")
    control = first["noFaultControl"]
    control_run = control["state"]["runId"]
    check_reasoning_point(control, origins[0], control_run)
    used_runs = {control_run, *(case["run"] for case in first["cases"].values())}
    gate.require(len(used_runs) == len(REASONING_FAULTS) + 1,
                 "managed reasoning reused a run across distinct cases")
    verify_reasoning_pause(first["pauseWhileReasoning"], origins[0], used_runs)
    log = gate.read_log(Path(cycles[1]["services"]["backend"]["log"]))
    for case, faulted in first["cases"].items():
        restarted = second["cases"][case]
        run = faulted["run"]
        gate.require(run == restarted["run"], "managed reasoning restarted a different run")
        for item, origin in ((faulted, origins[0]), (restarted, origins[1])):
            for point in (item["before"], item["after"]):
                check_reasoning_point(point, origin, run)
        failure = faulted["fault"]
        gate.require(failure == {"address": origins[0] + f"/api/runs/{run}/step", "status": 500,
                                 "command": "managed-" + case, "injectedTable": REASONING_FAULTS[case][0],
                                 "injectedOperation": REASONING_FAULTS[case][1],
                                 "faultPoint": case, "trigger": "stage6_fault_" + case.replace("-", "_"),
                                 "logMarker": "stage6 managed reasoning " + case}
                     and "[SQLITE_CONSTRAINT_TRIGGER]" in log and failure["logMarker"] in log,
                     "managed reasoning fault did not reach the approved SQLite write")
        failed, opened, after = faulted["after"], restarted["before"], restarted["after"]
        gate.require(failed["state"] == opened["state"] and failed["receipts"] == opened["receipts"]
                     and failed["work"] == opened["work"]
                     and recovery_journal_matches(case, failed["events"], opened["events"], failed["state"]["simulationTime"])
                     and opened["events"] == after["events"][:len(opened["events"])]
                     and all(row["lease_sequence"] is None for row in opened["sqliteRequests"] + after["sqliteRequests"])
                     and recovery_steps_match(case, restarted["steps"], origins[1] + f"/api/runs/{run}/step")
                     and len(after["sqliteRequests"]) == 1 and after["sqliteRequests"][0]["status"] == "COMPLETED",
                     "managed reasoning failed to preserve the durable restart boundary")
        gate.require({key: after["state"][key] for key in ("simulationTime", "version", "entities", "relations")}
                     == {key: control["state"][key] for key in ("simulationTime", "version", "entities", "relations")}
                     and [(row["origin"], row["state_version"], row["action"], row["target"]) for row in after["receipts"]]
                     == [(row["origin"], row["state_version"], row["action"], row["target"]) for row in control["receipts"]]
                     == [("USER_INTERVENTION", 1, "FAIL_DEVICE", "A"), ("AGENT_ACTION", 2, "RESET_DEVICE", "A")],
                     "managed reasoning recovery differs from its no-fault control")
        if case == "before-enqueue":
            gate.require(not failed["sqliteRequests"] and not any(row["eventType"] == "REASONING_REQUEST_ENQUEUED"
                                                               for row in failed["events"]), "enqueue fault was not atomic")
        if case == "before-claim":
            gate.require(len(failed["sqliteRequests"]) == 1 and failed["sqliteRequests"][0]["status"] == "PENDING"
                         and failed["sqliteRequests"][0]["claimed_sequence"] is None,
                         "fault did not interrupt before reasoning claim")
        if case == "before-model":
            old, = failed["sqliteRequests"]
            current, = after["sqliteRequests"]
            claims = [row for row in after["events"] if row["eventType"] == "REASONING_REQUEST_CLAIMED"]
            gate.require(old["request_id"] == current["request_id"] and old["round"] == current["round"]
                         and old["lease_sequence"] is not None and current["attempts"] == old["attempts"] + 1
                         and len(claims) == 2 and claims[0]["sequence"] == old["lease_sequence"] == current["claimed_sequence"]
                         and claims[1]["sequence"] > claims[0]["sequence"]
                         and all(row["payload"]["requestId"] == old["request_id"] for row in claims)
                         and not any(row["eventType"] == "MODEL_REQUESTED" for row in failed["events"]),
                         "fault did not interrupt a claimed request before the model")
        if case == "after-action":
            gate.require(len(failed["receipts"]) == 2 and failed["receipts"] == after["receipts"],
                         "committed reasoning action was lost or repeated")
        gate.require([(row["type"], row["dueTime"], row["status"]) for row in after["work"]]
                     == [(row["type"], row["dueTime"], row["status"]) for row in control["work"]],
                     "managed reasoning recovered a different scheduled workload")


def one_recovery_event(frame, event_type):
    found = [row for row in frame["events"] if row["eventType"] == event_type]
    gate.require(len(found) == 1, f"managed recovery does not contain a unique {event_type}")
    return found[0]


def late_gateway_line(log):
    prefix = "STAGE6_LATE_PROPOSAL "
    lines = [line.removeprefix(prefix) for line in log.splitlines() if line.startswith(prefix)]
    gate.require(len(lines) == 1, "managed recovery has no unique observed late Action proposal")
    return json.loads(lines[0], object_pairs_hook=gate.object_no_duplicates)


def late_gateway_report(raw):
    import xml.etree.ElementTree as ET

    report = ET.fromstring(raw)
    test, = report.findall("testcase")
    gate.require(report.get("name") == LATE_GATEWAY_SUITE and test.get("name") == LATE_GATEWAY_METHOD
                 and all(report.get(key) == "0" for key in ("failures", "errors", "skipped"))
                 and not any(child.tag in {"failure", "error", "skipped"} or child.tag.startswith(("flaky", "rerun"))
                             for child in test), "late proposal gateway JUnit did not pass exactly once")
    return late_gateway_line(test.findtext("system-out", ""))


def late_gateway_during_build(repo, definition, backend):
    gate.require(definition["fixtures"].get(LATE_GATEWAY_SOURCE) == LATE_GATEWAY_SHA256
                 and gate.sha256(repo / LATE_GATEWAY_SOURCE) == LATE_GATEWAY_SHA256,
                 "late Action gateway JUnit is not the reviewed source overlay", 2)
    path = repo / "backend/bootstart/target/surefire-reports" / f"TEST-{LATE_GATEWAY_SUITE}.xml"
    raw = path.read_bytes()
    observed = late_gateway_report(raw)
    build_log = Path(backend["command"]["log"])
    gate.require(observed == late_gateway_line(gate.read_log(build_log)),
                 "late proposal JUnit does not reconcile with the actual managed build log")
    with (build_log.parent / "late-gateway-junit.xml").open("xb") as report:
        report.write(raw)
    return {"evidenceOrigin": "IN_PROCESS_SPRING_JUNIT", "suite": LATE_GATEWAY_SUITE, "case": LATE_GATEWAY_METHOD,
            "sourceSha256": LATE_GATEWAY_SHA256, "junitSha256": hashlib.sha256(raw).hexdigest(),
            "buildLogSha256": backend["command"]["logSha256"], "observation": observed}


def verify_late_gateway_trace(actual, used):
    run = actual["run"]
    before, after = actual["beforeRequest"], actual["afterRequest"]
    receipt, = actual["beforeReceipts"]
    gate.require(re.fullmatch(RUN, run) and run not in used and type(actual["oldLease"]) is int and actual["oldLease"] > 0
                 and actual["actualRejection"] == "java.util.concurrent.CancellationException"
                 and actual["beforeState"] == actual["afterState"]
                 and actual["beforeState"]["runId"] == run and actual["beforeState"]["version"] == 1
                 and actual["beforeState"]["simulationTime"] == 1
                 and actual["proposal"]["actionType"] == "RESET" and actual["proposal"]["targetId"] == "A"
                 and before["requestId"] == after["requestId"] and before["status"] == "RUNNING" and after["status"] == "CANCELLED"
                 and actual["beforeReceipts"] == actual["afterReceipts"] and receipt["runId"] == run
                 and receipt["eventType"] == "ACTION_ACCEPTED" and receipt["payload"]["actionType"] == "FAIL",
                 "late proposal did not reach the expired gateway or changed the committed state")
    return run


def verify_late_gateway(late, backend, used):
    build_step = backend["command"]
    log = Path(build_step["log"])
    gate.require(late["evidenceOrigin"] == "IN_PROCESS_SPRING_JUNIT"
                 and late["suite"] == LATE_GATEWAY_SUITE and late["case"] == LATE_GATEWAY_METHOD
                 and late["sourceSha256"] == LATE_GATEWAY_SHA256 and gate.HEX_64.fullmatch(late["junitSha256"])
                 and late["buildLogSha256"] == build_step["logSha256"] == gate.sha256(log),
                 "late proposal was not observed by the scoped JUnit build")
    body = gate.read_log(log)
    raw_junit = (log.parent / "late-gateway-junit.xml").read_bytes()
    gate.require(late["junitSha256"] == hashlib.sha256(raw_junit).hexdigest()
                 and late_gateway_report(raw_junit) == late_gateway_line(body) == late["observation"]
                 and re.search(r"Tests run: 1, Failures: 0, Errors: 0, Skipped: 0, [^\r\n]+ -- in "
                               + re.escape(LATE_GATEWAY_SUITE), body),
                 "late proposal raw source does not match the actual JUnit log")
    return verify_late_gateway_trace(late["observation"], used)


def verify_approval_restarts(prepared, resumed, used_runs):
    gate.require(set(prepared) == set(resumed) == set(APPROVAL_DECISIONS), "three distinct approval cases are required")
    references = set()
    for decision, before in prepared.items():
        observed = resumed[decision]
        base, after = before["snapshot"], observed["resolved"]
        run, candidate = base["run"], before["candidate"]
        gate.require(run not in used_runs and re.fullmatch(RUN, run) and after["run"] == run
                     and observed["beforeRestart"] == observed["reopened"] == base,
                     "managed approval restarted the wrong run or reused a case")
        used_runs.add(run)
        request = one_recovery_event(base, "KNOWLEDGE_APPROVAL_REQUESTED")
        resolution = one_recovery_event(after, "KNOWLEDGE_APPROVAL_RESOLVED")
        approved = decision == "APPROVED"
        gate.require(observed["candidateView"]["id"] == request["payload"]["candidateId"]
                     == resolution["payload"]["candidateId"] == candidate
                     and resolution["payload"]["decision"] == decision
                     and resolution["payload"]["causeEventRef"] == {"runId": run, "sequence": request["sequence"]}
                     and base["events"] == after["events"][:len(base["events"])]
                     and base["time"] == after["time"] and base["receipts"] == after["receipts"]
                     and after["version"] == base["version"] + int(approved)
                     and not base["importRows"] and len(after["importRows"]) == int(approved)
                     and after["relations"] == base["relations"]
                     and [item for item in after["state"] if item["id"] == "A"] == base["state"]
                     and not any(row["eventType"].startswith("RULE_") for row in after["events"][len(base["events"]):]),
                     "managed approval decision did not preserve time and business facts")
        before_request, = base["requests"]
        after_request, = after["requests"]
        gate.require(before_request["status"] == "WAITING_INPUT" and after_request["status"] == "COMPLETED"
                     and after_request["requestId"] == before_request["requestId"], "managed pending approval was lost")
        operation = observed["operation"]
        if approved:
            expansion = one_recovery_event(after, "WORLD_EXPANDED")
            gate.require(operation["method"] == "POST" and operation["path"] == f"/runs/{run}/knowledge/imports"
                         and operation["status"] == 200 and operation["receipt"]["receiptId"] == expansion["payload"]["receiptId"]
                         and after["importRows"][0]["candidate_id"] == candidate,
                         "approved knowledge has no observed owner operation and durable receipt")
        elif decision == "REJECTED":
            gate.require(operation == {"method": "POST", "path": f"/runs/{run}/knowledge/candidates/{candidate}/reject",
                                       "status": 200}, "managed approval rejection has no observed owner operation")
        else:
            gate.require(operation["sqliteRowsChanged"] == 1 and operation["before"]["created_at"]
                         > operation["after"]["created_at"] == 0, "managed expiry did not exercise its isolated clock boundary")
        references.add(f"approval:{decision.lower()}:{run}")
    return references


def verify_branch_restarts(prepared, resumed, used_runs):
    run = prepared["before-import"]["run"]
    parent = resumed["parentAfter"]
    gate.require(re.fullmatch(RUN, run) and run not in used_runs and parent["run"] == run
                 and resumed["reopened"] == prepared["before-import"]
                 and len(resumed["protocolCountsBeforeAndAfterForks"]) == 2
                 and resumed["protocolCountsBeforeAndAfterForks"][0] == resumed["protocolCountsBeforeAndAfterForks"][1],
                 "managed branch shares a case or changed after restart or fork")
    used_runs.add(run)
    cuts = resumed["cuts"]
    gate.require(set(cuts) == {"fork-" + cut for cut in BRANCH_CUTS}, "managed branch cut inventory differs")
    refs = set()
    for cut in BRANCH_CUTS:
        label = "fork-" + cut
        row = cuts[label]
        source, child, sequence = row["source"], row["child"], row["cutSequence"]
        observed_parent = parent["events"][:sequence]
        gate.require(source["run"] == run and source["events"] == observed_parent
                     and source["events"][-1]["sequence"] == sequence and row["child"]["run"] not in used_runs
                     and (cut == "after-import" or source == prepared[cut]), "managed fork is not from the actual cut")
        used_runs.add(child["run"])
        branch_event = one_recovery_event(child, "BRANCH_CREATED")
        gate.require(branch_event["payload"] == {"parentRunId": run, "parentSequence": sequence, "label": label}
                     and all(child[key] == source[key] for key in ("time", "version", "state", "relations", "readerScope"))
                     and not child["receipts"] and all(item["lease_sequence"] is None for item in child["leases"])
                     and not any(event["eventType"] in {"MODEL_REQUESTED", "ACTION_ACCEPTED"} for event in child["events"]),
                     "managed fork changed state, authority or replayed effects")
        request_key = lambda item: tuple(item[key] for key in ("requestId", "sources", "dueSimulationTime"))
        queue_key = lambda item: tuple(item[key] for key in ("id", "type", "dueTime", "priority", "enqueueSequence"))
        gate.require([request_key(item) for item in child["requests"]] == [request_key(item) for item in source["requests"]]
                     and all(not item["taskIds"] and all(link["runId"] == run and link["sequence"] <= sequence
                                                        for link in item["sources"]) for item in child["requests"])
                     and [queue_key(item) for item in child["work"]] == [queue_key(item) for item in source["work"]
                                                                        if item["status"] != "COMPLETED"]
                     and [item["candidate_id"] for item in child["importRows"]] == [item["candidate_id"] for item in source["importRows"]],
                     "managed fork changed requests, queue or origin")
        refs.add(f"branch:{cut}:{child['run']}")
    return refs


def reasoning_recovery_facts(assertions, cycles, backend=None):
    gate.require(reasoning_assertions_supported(assertions),
                 "distinct recovery assertions require their own managed captures", 2)
    verify_reasoning_recovery(cycles)
    phases = {
        "s6-18": {f"reasoning:{case}" for case in ("before-enqueue", "before-claim", "before-model")},
    }
    first, second = [cycles[index]["observed"]["productReasoningRecovery"] for index in (1, 2)]
    used = {first["noFaultControl"]["state"]["runId"], first["pauseWhileReasoning"]["run"],
            *(case["run"] for case in first["cases"].values())}
    if "s6-19-fault" in assertions:
        gate.require(backend is not None and first.get("lateGateway") == second.get("lateGateway")
                     and isinstance(first.get("lateGateway"), dict), "late proposal is missing from a separately captured JUnit", 2)
        run = verify_late_gateway(first["lateGateway"], backend, used)
        used.add(run)
        phases["s6-19"] = {f"reasoning:after-action:{first['cases']['after-action']['run']}",
                           f"reasoning:pause:{first['pauseWhileReasoning']['run']}", f"spring-junit:late-proposal:{run}"}
    if "s6-20-fault" in assertions:
        phases["s6-20"] = verify_approval_restarts(first["extended"]["approvals"], second["extended"]["approvals"], used)
    if "s6-21-fault" in assertions:
        phases["s6-21"] = verify_branch_restarts(first["extended"]["branches"], second["extended"]["branches"], used)
    return {ident: {f"{source}:{rule['phase']}" for source in phases[ident.rsplit("-", 1)[0]]}
            for ident, rule in assertions.items()}


def verify_browser_operations(window, proxy, run, expected_authority, backend):
    """Reconcile each non-authentication write observed in Chromium with its original proxy exchange."""
    rows = window.get("writeRequests")
    gate.require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
                 "missing browser write request catalogue")
    observed = {ref: row for ref, row in proxy.items() if row.get("window") == window["id"]
                and row.get("method") in {"POST", "PUT"} and not row.get("path", "").startswith("/api/auth/")}
    refs = [row.get("ref") for row in rows]
    gate.require(all(isinstance(ref, str) for ref in refs) and len(refs) == len(set(refs))
                 and set(refs) == observed.keys(), "browser write catalogue is incomplete or repeated")
    for row in rows:
        origin = observed[row["ref"]]
        nav = window["navigation"]
        gate.require(row.get("frame") == nav["frame"] and row.get("loader") == nav["loader"]
                     and type(row.get("requestSequence")) is int and type(row.get("responseSequence")) is int
                     and window["start"] < row["requestSequence"] <= row["responseSequence"] <= window["end"]
                     and origin.get("authority") == expected_authority and origin.get("forwarded") is True
                     and isinstance(row.get("path"), str) and origin.get("upstream") == backend + row["path"]
                     and all(origin.get(field) == row.get(field) for field in ("method", "path", "status")),
                     "browser write crossed its live window, product route or authority")
        exchange = origin.get("businessExchange", {})
        decoded = {}
        for name in ("request", "response"):
            body = exchange.get(name, {})
            gate.require(isinstance(body.get("base64"), str) and isinstance(body.get("sha256"), str),
                         "browser write has no original HTTP body")
            try:
                raw = b64decode(body["base64"], validate=True)
            except ValueError as error:
                raise gate.GateError("browser write contains an invalid HTTP body") from error
            gate.require(len(raw) <= LIMIT and hashlib.sha256(raw).hexdigest() == body["sha256"],
                         "browser write HTTP body differs from its capture")
            decoded[name] = raw
        target = re.fullmatch(rf"/api/runs/({RUN})(?:/(.*))?", row["path"])
        if target and target[1] != run:
            gate.require(target[2] == "fork" and window.get("endPoint", {}).get("parentRunId") == target[1]
                         and row["status"] == 200 and evidence.projection(json.loads(decoded["response"]), {"id": run}),
                         "browser write belongs to a different run")


def verify_window(window, scene, frontend, backend, previous_end, previous_nav, loaders, proxy,
                  expected_authority, *, validate_history=True, require_run_before=False):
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
    if require_run_before or "beforeObservation" in window:
        verify_device_before(window, backend, run)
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
    elif require_run_before or "writeRequests" in window:
        verify_browser_operations(window, proxy, run, expected_authority, backend)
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
                                     after["simulationTime"], case_id=case_id, claim_witness=endpoint.get("claimWitness"),
                                     lifecycle_witness=endpoint.get("deviceLifecycleWitness", endpoint.get("deviceRuleWitness")))


def verify_browser(contract, cycle, reports, facts, *, validate_history=True, require_run_before=False):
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
                                                     proxy, expected_authority, validate_history=validate_history,
                                                     require_run_before=require_run_before)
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
        if uses_reasoning_recovery(definition):
            facts = reasoning_recovery_facts(contract["assertions"], cycles, runtime["builds"]["backend"])
            key = "productReasoningRecovery"
        else:
            facts = {ident: {reference} for ident, reference in receipt_recovery_facts(contract["assertions"]).items()}
            verify_recovery(contract["recovery"], cycles)
            key = "productRecovery"
        for number, phase in enumerate(("fault", "recovered"), 1):
            cycle = cycles[number]
            doc = trace(number, [cycle["observed"][key]])
            doc["database"] = cycle["databaseAfter"]
            write_json(output / definition["outputs"]["STATE_TRACE"][number - 1], doc)
            assertions = [{"id": ident, "status": "PASSED", "observationRefs": sorted(facts[ident])}
                          for ident, rule in contract["assertions"].items() if rule["phase"] == phase]
            write_json(output / definition["outputs"]["ASSERTIONS"][number - 1], {**common, "assertions": assertions})


if __name__ == "__main__":
    print(json.dumps(store_point(sys.argv[1], sys.argv[2], sys.argv[3:] == ["history"], journal=True)))
