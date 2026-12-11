"""Verify the comparison read path with a real import and isolated one-factor controls."""
import os
from pathlib import Path

root = Path.cwd()
launcher = root / "docs/development/acceptance/stage-06-1/6.1c/fixtures/preview.py"
bootstrap = launcher.read_text(encoding="utf-8").split('    example=product.call("POST","/examples/information-leak",{})')[0]
for original, replacement in [("5180", "30188"), ("18463", "30388"), ("stage61-6c", "stage7b-comparability"),
                              ("GASS_61C_PREVIEW_RUN", "GASS_7B_COMPARABILITY_RUN")]:
    bootstrap = bootstrap.replace(original, replacement)

body = r'''
    operator = device.AUTHORITY["operator"]
    with device.sqlite3.connect(product.database) as db:
        db.execute("INSERT INTO user_account(username,password_hash) SELECT ?,password_hash FROM user_account WHERE username='admin'",
                   (operator,))
    product.call("POST", "/auth/login", {"username":operator,"password":password})
    scenarios = device.seed(product, protocol)
    scene = scenarios["active"]
    criterion = {"metricId":"restored","operator":"GE","threshold":1}
    contract = {"revision":0,"objective":"Compare business recovery within the run.","mode":"COMPARE",
                "scope":"SELECTED_OBJECTS","subjectIds":["C"],"schemes":["Before import","After import"],"tick":3,
                "definitions":[{"id":"restored","revision":0,"name":"Recovered business processes","entityType":"PROCESS",
                                "aggregate":"COUNT","observation":"FINAL","unit":"objects","filterField":"status",
                                "filterValue":"RUNNING","missingPolicy":"UNKNOWN","scale":0,"direction":"MAX"}],
                "criteria":[criterion]}
    saved = product.call("PUT", f"/scenarios/{scene}/business-evaluation", contract)
    assert not saved["issues"]
    parent = device.start(product, scene)
    waiting, candidate = device.wait_for_approval(product, parent, protocol)
    before_cut = waiting["events"][-1]["sequence"]
    before = device.fork(product, parent, before_cut, "Pre-import comparison")
    _, imported_cut = device.approve(product, parent, candidate)
    after = device.fork(product, parent, imported_cut, "Post-import comparison")
    def compare(left, right):
        return product.call("GET", f"/runs/business-comparison?control={left}&scheme={right}&metric=restored")["schemes"][1]
    actual = compare(before, after)
    assert actual["comparability"] == "NOT_COMPARABLE" and "DIFFERENT_KNOWLEDGE" in actual["reasons"], actual
    assert "DIFFERENT_AUTHORITY" in actual["reasons"], actual
    assert actual["rank"] is None and all(m["change"]["relative"] is None for m in actual["measures"])
    assert product.call("GET", f"/runs/{after}/knowledge/provenance?objectId={device.D}")[0]["origin"] == "EXTERNAL"

    # Isolate one frozen-input difference at a time in the disposable copy. Public fork keeps these inputs identical.
    def alter(run, column, transform):
        assert column in ("trigger_rules_json", "business_evaluation_json", "scenario_json")
        with device.sqlite3.connect(product.database) as db:
            row = db.execute(f"SELECT {column} FROM simulation_run WHERE id=?", (run,)).fetchone()
            contents = json.loads(row[0])
            transform(contents)
            db.execute(f"UPDATE simulation_run SET {column}=? WHERE id=?", (json.dumps(contents), run))

    def remove_root_visibility(scenario):
        root = next(a for a in scenario["agents"] if a["id"] == scenario["team"]["rootAgentId"])
        root["visibleEntityIds"].remove("E")

    controls = [
        ("rules","trigger_rules_json",lambda rules:rules.pop(),"DIFFERENT_FROZEN_CONFIGURATION"),
        ("contract","business_evaluation_json",lambda value:value["criteria"][0].update(threshold=2),"DIFFERENT_EVALUATION_CONTRACT"),
        ("authorization","scenario_json",remove_root_visibility,"DIFFERENT_AUTHORITY"),
    ]
    results = {}
    for label, column, transform, reason in controls:
        varied = device.fork(product, parent, imported_cut, "One factor: "+label)
        alter(varied, column, transform)
        record = compare(after, varied)
        assert record["comparability"] == "NOT_COMPARABLE" and reason in record["reasons"], record
        assert record["rank"] is None and all(m["change"]["difference"] is None for m in record["measures"])
        results[label] = record
    write_json("comparison-controls.json", {
        "import": actual, "parent":parent, "preImportRun":before,"postImportRun":after,
        "preImportCut":before_cut, "importedCut":imported_cut, "faultInjectedControls":results,
    })
finally:
    product.close()
    protocol.close()
'''
exec(compile(bootstrap + body, str(Path(__file__)), "exec"))
