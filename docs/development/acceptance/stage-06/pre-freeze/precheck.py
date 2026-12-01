"""Read-only Stage 6 draft check against the approved gate; no formal gate or candidate."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


AREA = Path(__file__).resolve().parent.parent
ROOT = AREA.parents[3]


def read(path):
    return json.loads(path.read_bytes())


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def missing(value, path="capture"):
    if value is None:
        return [path]
    if isinstance(value, dict):
        return [name for key, item in value.items() for name in missing(item, f"{path}.{key}")]
    if isinstance(value, list):
        return [name for index, item in enumerate(value) for name in missing(item, f"{path}[{index}]")]
    return []


def blocked_reason(action, gate):
    try:
        action()
    except (gate.GateError, KeyError, ValueError, TypeError, AttributeError) as error:
        return str(error)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True, help="separately exported approved Git blob bytes")
    parser.add_argument("--evidence", type=Path, required=True, help="local isolated pre-flight outputs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    tools, evidence_root = args.tools.resolve(), args.evidence.resolve()
    baseline = read(AREA / "baseline.json")
    manifest = AREA / "check-manifest.draft.json"
    draft = read(manifest)
    assert hash_file(AREA / "baseline.json") == draft["baselineRecord"]["sha256"]
    assert draft["status"] == "DRAFT" and draft["candidateCommit"] is None
    assert all(not (AREA / path).exists() for path in ("check-manifest.json", "check-manifest.sha256", "candidate.json"))
    old = AREA / "pre-freeze/original-draft.json"
    assert hash_file(old) == draft["preFreeze"]["originalDraft"]["sha256"]
    historic = read(old)
    pin = draft["execution"]["infrastructure"]
    for path, expected in pin["files"].items():
        assert hash_file(tools / Path(path).name) == expected, path
    sys.path.insert(0, str(tools))
    import stage6_gate as stage6
    import stage_gate as gate

    stage6.require_evidence_version(draft["execution"])
    stage6.verify_infrastructure(ROOT, draft["baselineCommit"], draft["baselineCommit"], pin, pin["commit"], tools)
    spec = stage6.load_spec()
    minimum = stage6.required_coverage(spec, stage6.historical_coverage(ROOT, pin["commit"], spec))
    checks = gate.index_by_id(draft["checks"], "draft check")
    verification = gate.index_by_id(draft["verification"], "draft definitions")
    assert len(checks) == 154 and len(minimum) == 151
    stage6.verify_coverage(checks, minimum)
    assert {key: row["verificationIds"] for key, row in checks.items()} == {
        row["id"]: row["verificationIds"] for row in historic["checks"]
    }
    assert sum(len(row["verificationIds"]) for row in checks.values()) == 358
    assert set(verification) == {ident for row in checks.values() for ident in row["verificationIds"]}
    conditions = gate.index_by_id(draft["conditions"], "draft condition")
    assert all(conditions[key]["proposedEnabled"] is None for key in ("EXTERNAL-MODEL", "EXTERNAL-MCP"))
    assert all("approval" not in conditions[key] for key in ("EXTERNAL-MODEL", "EXTERNAL-MCP"))

    archive = read(AREA / "pre-freeze/fixture-index.json")
    for row in archive["restoredLegacyFixtures"]:
        assert hash_file(ROOT / row["path"]) == row["sha256"], row["path"]
    for row in verification.values():
        for fixture in row.get("fixtureProvenance", []):
            assert row["capture"]["fixtures"][fixture["path"]] == fixture["sha256"], fixture
            if fixture["sha256"] is not None:
                source = fixture.get("archivedSource", fixture)
                if fixture["status"] == "EXISTING_GIT_BLOB":
                    actual = sha256(stage6.git_blob(ROOT, baseline["baselineCommit"], source["path"])).hexdigest()
                else:
                    actual = hash_file(ROOT / source["path"])
                assert actual == fixture["sha256"] == source["sha256"], fixture

    definitions = []
    variant_count = 0
    for check in checks.values():
        variants = check.get("variantAssertions", [])
        assert [row["case"] for row in variants] == check.get("scenarioVariants", []), check["id"]
        for variant in variants:
            assert variant["verificationId"] in check["verificationIds"], variant
            assert variant["assertionId"] in check["assertions"][variant["verificationId"]], variant
            assert variant["independentInput"] and variant["expected"] and check["minimumEvidence"], variant
        variant_count += len(variants)
    for name, row in verification.items():
        if name == "STAGE-GATE":
            assert row["target"] == "gate" and row["required"] is True
            continue
        profile = stage6.profile_for(name, spec)
        capture = row["capture"]
        assert set(profile["evidence"]) <= capture["outputs"].keys(), name
        if name in gate.COMMAND_PATTERNS and name not in {"ENV", "EVIDENCE-REVIEW"}:
            assert re.search(gate.COMMAND_PATTERNS[name], " ".join(capture["argv"]), re.I), name
        reason = blocked_reason(lambda: stage6.verify_definition(row, profile), gate)
        content = profile.get("content", {})
        content_reason = None
        if content:
            content_reason = blocked_reason(
                lambda: stage6.verify_content_definition(name, capture, content, sample=False), gate
            )
            expected = {case for check in checks.values() for case in check["assertions"].get(name, [])}
            assert capture["proof"]["assertions"].keys() == expected, name
        incomplete = missing(capture)
        definitions.append({"id": name, "definitionValid": reason is None, "error": reason,
                            "contentError": content_reason, "unboundFieldCount": len(incomplete),
                            "representativeUnboundFields": incomplete[:8], "draftBindingStatus": row["bindingStatus"]})

    raw = evidence_root / "maven-capture"
    inv = read(raw / "maven-junit-inventory.json")
    step = read(raw / "capture.json")
    assert step["sourceCommit"] == baseline["baselineCommit"]
    assert step["fixtures"] == verification["MAVEN"]["capture"]["fixtures"]
    assert hash_file(raw / "maven-junit.xml") == inv["aggregateSha256"]
    for report in inv["rawReports"]:
        assert hash_file(raw / report["archiveRelativePath"]) == report["sha256"]
    maven_totals = stage6.verify_suite(
        {raw / "maven-junit.xml"}, verification["MAVEN"]["capture"]["suites"], {"testCounts": inv["testCounts"]}
    )
    stage6.verify_legacy_reports("MAVEN", [gate.read_log(raw / "command.log")], {}, maven_totals)
    addon = evidence_root / "maven-capture-inventory-retry"
    addon_step = read(addon / "capture.json")
    addon_inventory = read(addon / "maven-junit-inventory.json")
    addon_index = read(AREA / "pre-freeze/observations/maven-addon-precheck.json")
    assert addon_step["sourceCommit"] == baseline["baselineCommit"] and addon_step["exitCode"] == 0
    assert hash_file(addon / "capture.json") == addon_index["captureSha256"]
    assert addon_step["fixtures"] == addon_index["wrapperFixtures"]
    assert all(addon_step["fixtures"][name] == checksum for name, checksum in step["fixtures"].items())
    expected = {name: files[0] for name, files in verification["MAVEN"]["capture"]["outputs"].items()}
    assert set(expected) == {report["kind"] for report in addon_step["reports"]}
    for report in addon_step["reports"]:
        assert Path(report["path"]).name == expected[report["kind"]]
        assert hash_file(addon / expected[report["kind"]]) == report["sha256"]
    assert hash_file(addon / "maven-junit-inventory.json") == addon_index["xmlInventorySha256"]
    assert hash_file(addon / "maven-junit.xml") == addon_inventory["aggregateSha256"] == addon_index["reportSha256"]
    for report in addon_inventory["rawReports"]:
        assert hash_file(addon / report["archiveRelativePath"]) == report["sha256"]
    extra_suite = archive["terminationSuite"]
    assert len(addon_inventory["rawReports"]) == len(inv["rawReports"]) + 1 == addon_index["rawXmlCount"]
    addon_suites = {**verification["MAVEN"]["capture"]["suites"], extra_suite["suite"]: extra_suite["cases"]}
    addon_totals = stage6.verify_suite({addon / "maven-junit.xml"}, addon_suites, {"testCounts": addon_inventory["testCounts"]})
    stage6.verify_legacy_reports("MAVEN", [gate.read_log(addon / "command.log")], {}, addon_totals)
    assert addon_totals["total"] == maven_totals["total"] + 2 == 177
    vitest = evidence_root.parent / "stage06-formal-baseline/frontend-junit.xml"
    front_totals, _ = gate.junit_totals({vitest})
    stage6.verify_suite({vitest}, verification["FRONT-TEST"]["capture"]["suites"], {"testCounts": front_totals})
    assert maven_totals["total"] == 175 and front_totals["total"] == 86

    root = AREA / "pre-freeze/observations"
    product = read(root / "product-observation.json")
    state_link = next(row["url"] for row in product["links"] if row["url"].endswith("/state"))
    origin, suffix = state_link.split("/api/", 1)
    api_path = "/api/" + suffix
    snapshot_error = blocked_reason(lambda: stage6.validate_snapshot(
        {"services": {"backend": {"address": origin}}},
        {"method": "GET", "status": product["unauthenticatedStateStatus"], "address": state_link},
        api_path,
    ), gate)
    assert snapshot_error is not None

    result = {
        "scope": "pre-freeze-only", "draftSha256": hash_file(manifest), "approvedGate": pin["commit"],
        "protectedBlobCount": len(pin["files"]), "checks": len(checks), "retainedVerificationLinks": 358,
        "verificationIds": len(verification), "productionMinimum": len(minimum), "variantAssertionBindings": variant_count,
        "definitionValidation": definitions, "mavenBaseline": maven_totals, "mavenWithHistoricalSuite": addon_totals,
        "vitestBaseline": front_totals,
        "browserUnauthenticatedSnapshotValidation": snapshot_error,
        "conditions": {key: conditions[key]["proposedEnabled"] for key in ("EXTERNAL-MODEL", "EXTERNAL-MCP")},
        "manualReviewStatus": "SEPARATE_REVIEW_REQUIRED", "conclusion": "BLOCKED_NOT_READY_TO_FREEZE",
    }
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    print(f"{len(checks)} checks, {len(verification)} definitions, {variant_count} variant bindings. Freeze remains blocked.")


if __name__ == "__main__":
    main()
