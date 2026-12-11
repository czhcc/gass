"""Observe report permission changes in the independently approved local MCP scenario."""
from pathlib import Path

root = Path.cwd()
launcher = root / "docs/development/acceptance/stage-07/7b/fixtures/scheme-comparability.py"
driver = launcher.read_text(encoding="utf-8").replace("30388","30398")
driver = driver.replace("stage7b-comparability","stage7d-authorization")
driver = driver.replace("GASS_7B_COMPARABILITY_RUN","GASS_7D_AUTH_RUN")
test = r'''
    route=f"/runs/{parent}/business-report?sequence={imported_cut}"
    initial_report=product.call("GET",route)
    has_backup=lambda data: device.D in json.dumps(data)
    assert has_backup(initial_report), initial_report
    calls_before=(len(protocol.operations),len(protocol.mcp))
    sibling=f"/runs/{after}/business-report"
    assert has_backup(product.call("GET", sibling))
    original = product.call("GET", f"/runs/{parent}/events")
    product.call("POST",f"/runs/{parent}/knowledge/grants/revoke",{"roleId":device.MASTER,"objectId":device.D})
    revoked=product.call("GET",route)
    assert not has_backup(revoked), revoked
    # A second read exercises the same URL and historic graph version after the current grant changed.
    assert revoked==product.call("GET",route)
    assert revoked["point"]==initial_report["point"]
    assert has_backup(product.call("GET", sibling))
    events=product.call("GET",f"/runs/{parent}/events")
    revoke=next(e for e in reversed(events) if e["eventType"]=="EXTERNAL_GRANT_REVOKED")
    assert len(events)==len(original)+1
    assert calls_before==(len(protocol.operations),len(protocol.mcp))
    product.call("GET",route+"&version=999",status=404)
    product.call("GET",f"/runs/{parent}/business-report?sequence=999999",status=404)
    product.call("POST",route,{"facts":[{"name":"Invented", "value":999, "success":True}]},status=405)
    assert product.call("GET",f"/runs/{parent}/events")==events
    position=revoke["sequence"]
    with product.client.open(product.address+f"/api/runs/{parent}/stream?after={position-1}",timeout=10) as stream:
        assert stream.headers.get_content_type()=="text/event-stream"
        sse=[]
        for line in iter(stream.readline,b""):
            sse.append(line.decode("utf-8"))
            if not line.strip():
                break
    assert any(line.strip()==f"id:{position}" for line in sse)
    assert next(json.loads(line.removeprefix("data:")) for line in sse if line.startswith("data:"))==revoke
    with product.client.open(product.address+"/api"+route,timeout=10) as read_response:
        assert read_response.headers["Cache-Control"]=="no-store"
    persisted=product.rows("SELECT role_id,object_id,event_sequence FROM simulation_knowledge_revocation WHERE run_id=?", (parent,))
    assert (device.MASTER,device.D,position) in persisted
    write_json("report-authorization.json",{"before":initial_report,"afterCurrentRevocation":revoked,"revoke":revoke,
        "rawSse":sse,"sqlite":persisted,"cacheControl":"no-store",
        "branchReport":product.call("GET",sibling), "modelAndProviderCallsBefore":calls_before,
        "modelAndProviderCallsAfter":[len(protocol.operations),len(protocol.mcp)]})
'''
driver = driver.replace("\nfinally:\n    product.close()", "\n"+test+"\nfinally:\n    product.close()", 1)
exec(compile(driver, str(launcher), "exec"))
