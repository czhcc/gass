import concurrent.futures as futures
import json
import threading
import urllib.error
import urllib.request
from http_fixture import App, ROOT, now, save

for version in ("baseline", "candidate"):
    started = now()
    result = {"expected": {"codes": [200,409], "version": 1,
                           "audit": ["USER_INTERVENTION","ACTION_PROPOSED","ACTION_ACCEPTED","WORLD_STATE_CHANGED"]}}
    with App(version, version + "-concurrency", ROOT / (version + "-concurrency.db")) as app:
        app.request("/models/mock", "POST", {})
        world = app.request("/examples/information-leak", "POST", {})
        parent = app.request("/examples/information/demo", "POST", {"worldId": world["id"], "maxSteps": 8})
        fork_req = urllib.request.Request(app.url + "/api/runs/" + parent["id"] + "/fork",
            data=json.dumps({"sequence": 0, "label": "simultaneous reviewer writes"}).encode(),
            method="POST", headers={"Content-Type": "application/json", "Idempotency-Key": "race-fork"})
        with app.session.open(fork_req, timeout=15) as fork_response:
            branch = json.load(fork_response)
        path = "/runs/" + branch["id"]
        decision = {"agentId": "response", "expectedVersion": 0, "decision": {
            "actionType": "DISABLE_SYNC", "targetKind": "ENTITY", "targetId": "system_s",
            "parameters": {"destinationId": "system_t"}, "reason": "reviewer race fixture"}}
        previous = app.request(path + "/events")
        session = "; ".join(f"{c.name}={c.value}" for c in next(
            handler.cookiejar for handler in app.session.handlers
            if hasattr(handler, "cookiejar")))
        barrier = threading.Barrier(2)
        def submit(key):
            headers = {"Content-Type": "application/json", "Cookie": session, "Idempotency-Key": key}
            request = urllib.request.Request(app.url + "/api" + path + "/actions",
                method="POST", headers=headers, data=json.dumps(decision).encode())
            barrier.wait(timeout=5)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                with opener.open(request, timeout=15) as response:
                    return response.status, json.load(response)
            except urllib.error.HTTPError as error:
                return error.code, json.load(error)
        with futures.ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(submit, ["version-zero-a", "version-zero-b"]), key=lambda item: item[0])
        state = app.request(path + "/state")
        events = app.request(path + "/events")
        actual = {"codes": [status for status, _ in codes], "version": state["version"],
                  "audit": [event["eventType"] for event in events[len(previous):]]}
        result["actual"] = actual
        result["conflict"] = codes[-1][1]
        result["syncEnabled"] = next(edge["enabled"] for edge in state["relations"] if edge["id"] == "sync_st")
        ok = actual == result["expected"] and not result["syncEnabled"]
        result.update(started=started, ended=now(), exitCode=0 if ok else 1)
        save(ROOT / (version + "-concurrency.json"), result)
        print(version, json.dumps(result))
        assert ok

