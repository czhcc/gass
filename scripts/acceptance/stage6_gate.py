"""Stage 6 validation rules. Earlier stages retain their existing evaluator."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote
import xml.etree.ElementTree as ET

import stage_gate as gate
import stage6_binding as binding
import stage6_evidence as evidence
import stage6_product as product
from capture_stage6 import IDENTITY_FIELDS, artifact_digest, database_identity, scoped


PROTECTED_FILES = (
    "stage_gate.py", "stage6_gate.py", "capture_stage6.py", "stage6_verifications.json",
    "test_stage_gate.py", "test_stage6_gate.py", "test_stage6_capture.py", "stage6_infra_smoke.py",
    "stage6_evidence.py", "stage6_observe.py", "stage6_browser_observe.mjs", "test_stage6_evidence.py",
    "test_stage6_redesign.py",
    "stage6_binding.py", "test_stage6_binding.py", "stage6_product.py", "test_stage6_product.py",
    "stage6_product_proxy.py",
)
RUN_ID = re.compile(r"[0-9a-f]{32}")
LEGACY_COMPARISONS = {"HTTP-COMPARE", "DB-REOPEN"}
LEGACY_BOTH = {"ENV", "MAVEN", "FRONT-INSTALL", "FRONT-TEST", "FRONT-BUILD", "HTTP-SMOKE",
               "GRAPH", "EVIDENCE", "OBJECTIVE-ALERT", "CONCURRENCY", "BROWSER"}
LEGACY_REPO = {"INPUT", "STATIC", "EVIDENCE-REVIEW"}


def load_spec():
    return gate.load_json(Path(__file__).with_name("stage6_verifications.json"))


def git_blob(repo, commit, path):
    command = ["git", "-c", f"safe.directory={repo.as_posix()}", "show", f"{commit}:{path}"]
    result = subprocess.run(command, cwd=repo, capture_output=True, check=False)
    gate.require(result.returncode == 0, f"missing pinned Git blob: {commit}:{path}", 2)
    return result.stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_infrastructure(repo, baseline, candidate, pin, trusted_sha, tools, finalization=None):
    gate.require(isinstance(trusted_sha, str) and gate.HEX_40.fullmatch(trusted_sha)
                 and pin["commit"] == trusted_sha, "an independently trusted infrastructure SHA is required")
    gate.require(type(pin["schemaVersion"]) is int and pin["schemaVersion"] == 1,
                 "unsupported infrastructure version")
    expected = {f"scripts/acceptance/{name}" for name in PROTECTED_FILES}
    gate.require(pin["files"].keys() == expected, "infrastructure protected file set differs")
    previous = trusted_sha
    if finalization is not None:
        gate.require(isinstance(finalization, dict), "invalid independent finalization approval")
        previous = finalization.get("previousTrustedCommit", "")
        first_freeze = finalization.get("contractCommit", "")
        gate.require(finalization.get("infrastructure") == pin and finalization.get("baselineCommit") == baseline
                     and isinstance(previous, str) and gate.HEX_40.fullmatch(previous)
                     and isinstance(first_freeze, str) and gate.HEX_40.fullmatch(first_freeze)
                     and len({previous, baseline, first_freeze, trusted_sha}) == 4
                     and gate.git_ancestor(repo, baseline, first_freeze)
                     and gate.git_ancestor(repo, first_freeze, trusted_sha)
                     and gate.git_ancestor(repo, trusted_sha, candidate),
                     "independently approved infrastructure migration is outside candidate history")
        migration_time = gate.timestamp(gate.git(repo, "show", "-s", "--format=%cI", trusted_sha).stdout.strip())
        gate.require(isinstance(finalization.get("approvedAt"), str)
                     and migration_time <= gate.timestamp(finalization["approvedAt"]),
                     "migration approval predates the reviewed protected-tools commit")
        parents = gate.git(repo, "show", "-s", "--format=%P", trusted_sha).stdout.split()
        changed = gate.git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", trusted_sha).stdout.splitlines()
        gate.require(len(parents) == 1 and changed and set(changed) <= expected,
                     "migration anchor must be a dedicated protected-tools commit")
    gate.require(gate.git_ancestor(repo, previous, baseline) and gate.git_ancestor(repo, baseline, candidate),
                 "infrastructure commit is not in candidate history")
    for path, checksum in pin["files"].items():
        gate.require(digest(git_blob(repo, trusted_sha, path)) == checksum, f"approved infrastructure hash mismatch: {path}")
        gate.require(gate.sha256(tools / Path(path).name) == checksum, f"executing infrastructure differs: {path}")
        baseline_checksum = digest(git_blob(repo, previous, path)) if finalization is not None else checksum
        gate.require(digest(git_blob(repo, baseline, path)) == baseline_checksum,
                     f"baseline infrastructure differs: {path}")
        gate.require(digest(git_blob(repo, candidate, path)) == checksum,
                     f"candidate infrastructure differs: {path}")


def historical_coverage(repo, trusted_sha, spec):
    coverage = {}
    for entry in spec["prerequisites"]:
        path = entry["gateReport"]
        report_bytes = git_blob(repo, trusted_sha, path)
        report = json.loads(report_bytes)
        gate.require(digest(report_bytes) == entry["gateReportSha256"]
                     and report["stage"] == entry["stage"] and report["candidateCommit"] == entry["candidateCommit"]
                     and report["status"] == "PASSED" and report["exitCode"] == 0 and report["nextStageAllowed"] is True,
                     f"approved prerequisite report differs for stage {entry['stage']}")
        attempt_dir = Path(path).parent
        manifest_bytes = git_blob(repo, trusted_sha, (attempt_dir.parent / "check-manifest.json").as_posix())
        result = json.loads(git_blob(repo, trusted_sha, (attempt_dir / "result.json").as_posix()))
        gate.require(digest(manifest_bytes) == report["checkManifestSha256"]
                     and gate.reviewer_payload_sha256(result) == report["reviewerPayloadSha256"],
                     f"historical coverage inputs differ for stage {entry['stage']}")
        checks = gate.index_by_id(json.loads(manifest_bytes)["checks"], "historical check")
        for ident, check in checks.items():
            if check["required"] and check["applicability"] == "ALWAYS":
                coverage.setdefault(ident, set()).update(check["verificationIds"])
        for issue in result["issues"]:
            if issue["status"] == "CLOSED":
                coverage.setdefault(issue["id"], set()).update(checks[issue["checkId"]]["verificationIds"])
    return coverage


def required_coverage(spec, historical):
    required = {ident: set(profiles) for ident, profiles in historical.items()}
    for ident, profiles in spec["checks"].items():
        required.setdefault(ident, set()).update(profiles)
    return required


def check_condition(ident):
    return load_spec()["conditions"].get(ident, "ALWAYS")


def check_enabled(manifest, check):
    applicability = check["applicability"]
    if applicability == "ALWAYS":
        return True
    conditions = gate.index_by_id(manifest["conditions"], "condition")
    return conditions[applicability]["enabled"] is True


def verify_coverage(checks, catalog):
    gate.require(catalog.keys() <= checks.keys(), f"missing cumulative or Stage 6 checks: {sorted(catalog.keys() - checks.keys())}", 2)
    for ident, check in checks.items():
        applicability = check_condition(ident)
        gate.require(check["required"] is True and check["applicability"] == applicability,
                     f"invalid approved applicability or required flag for {ident}")
        gate.require(catalog.get(ident, set()) <= set(check["verificationIds"]),
                     f"required verification profiles missing for {ident}")


def legacy_profile(ident):
    drivers = {
        "INPUT": ["git", "python"], "STATIC": ["git", "python"], "ENV": ["python"],
        "EVIDENCE-REVIEW": ["python"], "MAVEN": ["mvn"], "FORMAT": ["mvn"],
        "FRONT-INSTALL": ["pnpm"], "FRONT-TEST": ["pnpm"], "FRONT-BUILD": ["pnpm"],
        "GRAPH": ["java"], "EVIDENCE": ["java"], "BROWSER": ["node"], "GATE-TEST": ["python"],
    }
    if ident in gate.REQUIRED_SUITES and ident not in drivers:
        return {"drivers": ["mvn", "python"], "evidence": ["TEST_REPORT"], "fixtures": True}
    evidence = {
        "MAVEN": ["TEST_REPORT"], "FRONT-TEST": ["TEST_REPORT"], "BROWSER": ["SCREENSHOT"],
        "HTTP-COMPARE": ["COMPARISON"], "DB-REOPEN": ["COMPARISON"],
    }
    return {"drivers": drivers.get(ident, ["python"]), "evidence": evidence.get(ident, []), "fixtures": False}


def profile_for(ident, spec):
    if ident in spec["profiles"]:
        return spec["profiles"][ident]
    gate.require(ident in gate.COMMAND_PATTERNS and ident != "STAGE5-LIVE-MCP",
                 f"unsupported Stage 6 verification {ident}")
    return legacy_profile(ident)


def verify_definition(entry, profile, *, sample=False):
    ident = entry["id"]
    definition = entry["capture"]
    argv = definition["argv"]
    gate.require(isinstance(argv, list) and len(argv) > 1 and all(isinstance(arg, str) and arg for arg in argv)
                 and argv[0] in profile["drivers"], f"invalid registered command for {ident}")
    gate.require(not any(re.search(r"(?:skipTests|maven\.test\.skip|passWithNoTests|--test\.skip)", arg, re.I)
                         for arg in argv), f"test skipping is forbidden for {ident}")
    gate.require(isinstance(definition["fixtures"], dict)
                 and all(gate.HEX_64.fullmatch(value) for value in definition["fixtures"].values())
                 and (definition["fixtures"] or not profile["fixtures"]), f"missing approved fixtures for {ident}")
    if profile.get("fixtures") and argv[0] in {"python", "node"}:
        script = (Path(definition["cwd"]) / argv[1]).as_posix()
        gate.require(script in definition["fixtures"], f"independent entry point is not hash-pinned for {ident}")
    outputs = definition["outputs"]
    gate.require(set(profile["evidence"]) <= outputs.keys() and all(isinstance(paths, list) and paths for paths in outputs.values()),
                 f"missing approved report kinds for {ident}")
    typed = {"STATE_TRACE", "BROWSER_TRACE", "HTTP_SSE_TRACE", "PROTOCOL_TRACE"}
    gate.require(outputs.keys() & typed <= set(profile["evidence"]), f"unregistered typed report for {ident}")
    paths = [path for entries in outputs.values() for path in entries]
    gate.require(len(paths) == len(set(paths)), f"duplicate output bindings for {ident}")
    for relative in [definition["cwd"], *definition["fixtures"], *paths, *definition.get("checkoutOutputs", {})]:
        path = Path(relative)
        gate.require(not path.is_absolute() and ".." not in path.parts and not path.drive,
                     f"outside isolated checkout or evidence root for {ident}")
    gate.require(set(definition.get("checkoutOutputs", {}).values()) <= set(paths),
                 f"unregistered checkout output for {ident}")
    suites = definition.get("suites", {})
    if "TEST_REPORT" in profile["evidence"]:
        gate.require(isinstance(suites, dict) and suites and gate.REQUIRED_SUITES.get(ident, set()) <= suites.keys()
                     and all(isinstance(cases, list) and cases and len(set(cases)) == len(cases) for cases in suites.values()),
                     f"required suite or test cases missing from {ident}")
    gate.require(("runtime" in definition) == bool(profile.get("services")), f"incorrect runtime binding for {ident}")
    if "runtime" in definition and not sample:
        verify_service_definition(definition["runtime"], profile)
    verify_content_definition(ident, definition, profile.get("content", {}), sample=sample)



def verify_content_definition(ident, definition, minimum, *, sample):
    required = minimum.keys() & {"browser", "recovery", "protocol"}
    if "stateKinds" in minimum:
        required.add("state")
    proof = definition.get("proof", {})
    if required:
        required.add("assertions")
    gate.require(proof.keys() == required, f"missing approved evidence content contract for {ident}")
    if not proof:
        return
    assertions = proof["assertions"]
    gate.require(isinstance(assertions, dict) and assertions and
                 all(isinstance(rule, dict) for rule in assertions.values()), "missing approved assertion match rules")
    fields = set()
    if "browser" in proof:
        browser = proof["browser"]
        product_mode = browser.get("profile") == product.PROFILE
        slots = product.slots(browser) if product_mode else evidence.browser_slots(browser["scenarios"])
        if not product_mode:
            evidence.validate_browser({**browser, "scenarios": list(slots)})
        allowed = {"state", "event", "dom", "history"} if product_mode else set(browser["stateFields"])
        gate.require({rule.get("scene") for rule in assertions.values()} == slots.keys()
                     and all(isinstance(rule.get("expected"), dict) and rule["expected"]
                             and rule["expected"].keys() <= allowed for rule in assertions.values()),
                     "browser scenes do not cover frozen assertion rules")
        if product_mode and "s6-34-history-no-write" in assertions:
            slot = slots[assertions["s6-34-history-no-write"]["scene"]]
            gate.require(any(scene["id"] == slot and "history" in scene for scene in browser["scenarios"]),
                         "S6-34 requires an independently observed read-only history window")
        fields.update(("scene", "expected"))
    if "recovery" in proof:
        recovery = proof["recovery"]
        if recovery.get("profile") == product.PROFILE:
            product.validate_recovery(recovery)
        else:
            evidence.validate_recovery(recovery)
        gate.require({rule.get("phase") for rule in assertions.values()} == {"fault", "recovered"},
                     "recovery assertion rules must cover fault and recovered phases")
        fields.add("phase")
    if "protocol" in proof:
        protocol = proof["protocol"]
        evidence.validate_protocol(protocol)
        operations = {rule.get("operation") for rule in assertions.values()}
        business_operations = {op for op in protocol["operations"] if op not in {"initialize", "tools/list"}}
        gate.require(business_operations <= operations <= set(protocol["operations"])
                     and all(evidence.protocol_result_rule(protocol, rule) for rule in assertions.values()),
                     "protocol assertions lack approved operation results")
        fields.update(("operation", "expected"))
    if "state" in proof:
        evidence.validate_state(proof["state"], minimum, sample=sample)
        cases = proof["state"]["cases"]
        gate.require(not any("eventMatch" in case for case in cases.values())
                     or ident == "STAGE6-DEVICE-E2E" and proof.get("browser", {}).get("profile") == product.PROFILE,
                     "key business events require real product device evidence")
        gate.require(cases.keys() == assertions.keys(), "state cases do not cover frozen assertions")
        if "browser" not in proof:
            gate.require(all(case.get("fixture") in definition["fixtures"]
                             and case["case"] in definition.get("suites", {}).get(case["suite"], [])
                             for case in cases.values()), "state measurement is not bound to a frozen JUnit case")
    gate.require(all(rule.keys() == fields for rule in assertions.values()), "unexpected frozen assertion match rule")


def verify_service_definition(runtime, profile):
    roles = set(profile["services"])
    gate.require(runtime["services"].keys() == roles and runtime["builds"].keys() == roles - {"browser"}
                 and type(runtime["cycles"]) is int and runtime["cycles"] == profile["cycles"],
                 "required managed services or cycles differ")
    templates = {role: config["argv"] for role, config in runtime["services"].items()}
    backend = templates["backend"]
    gate.require(backend[0] == "java" and "-jar" in backend and
                 backend[backend.index("-jar") + 1:backend.index("-jar") + 2] == ["{backendArtifact}"]
                 and {"--server.address=127.0.0.1", "--server.port={backendPort}",
                      "--spring.datasource.url=jdbc:sqlite:{database}"} <= set(backend),
                 "backend must launch the built artifact on its managed port and isolated database")
    if "frontend" in roles:
        front = templates["frontend"]
        gate.require(front[0] in {"python", "node"} and "{frontendArtifact}" in front and
                     any("{frontendPort}" in arg for arg in front) and runtime["services"]["frontend"]["readyPath"] == "/",
                     "frontend must serve the captured build")
    if "browser" in roles:
        browser = templates["browser"]
        gate.require(browser[0] == "chrome" and "--remote-debugging-port={browserPort}" in browser and
                     "--user-data-dir={browserProfile}" in browser and runtime["services"]["browser"]["readyPath"] == "/json/version",
                     "browser must be launched with the managed profile and DevTools port")
    for build in runtime["builds"].values():
        gate.require(not any(re.search(r"(?:skipTests|maven\.test\.skip|passWithNoTests)", arg, re.I)
                             for arg in build["argv"]), "runtime build cannot skip tests")
    backend_build = runtime["builds"]["backend"]
    goals = [arg for arg in backend_build["argv"] if arg in {"clean", "package", "verify"}]
    backend_output = Path(backend_build["artifact"])
    gate.require(backend_build["argv"][0] == "mvn" and goals[:2] in (["clean", "package"], ["clean", "verify"])
                 and backend_build["cwd"] == "backend" and backend_output.is_relative_to("backend/bootstart/target")
                 and backend_output.suffix == ".jar",
                 "backend acceptance build must package the candidate reactor artifact")
    if "frontend" in roles:
        frontend_build = runtime["builds"]["frontend"]
        gate.require(frontend_build["argv"][:2] == ["pnpm", "build"] and frontend_build["cwd"] == "frontend"
                     and Path(frontend_build["artifact"]).is_relative_to("frontend"),
                     "frontend acceptance build must execute the production build")


SAMPLE_MARKER = "STAGE6_INFRASTRUCTURE_FIXTURE_V1"
PRODUCT_SAMPLE_MARKER = "STAGE6_REAL_GASS_FIXTURE_V1"
DEVICE_SAMPLE_MARKER = "STAGE6_REAL_GASS_DEVICE_EVENTS_FIXTURE_V1"
PRODUCT_BASELINE = "e5f717dd6725715609748ae30c9f5a715531c103"
SAMPLE_COVERAGE = {"G-01": {"INPUT"}, "G-13": {"STAGE-GATE"},
                   "S6-04": {"STAGE6-BROWSER"}, "S6-18": {"STAGE6-JVM-RECOVERY"},
                   "S6-37": {"STAGE6-DEVICE-E2E"}, "S6-38": {"STAGE6-REGRESSION-PROOF"},
                   "S6-05": {"STAGE6-BROWSER"}}
PRODUCT_SAMPLE_COVERAGE = {key: value for key, value in SAMPLE_COVERAGE.items() if key not in {"S6-37", "S6-38"}}
DEVICE_SAMPLE_COVERAGE = {key: SAMPLE_COVERAGE[key] for key in ("G-01", "G-13", "S6-37")}


def require_evidence_version(execution):
    version = execution.get("evidenceContractVersion")
    gate.require(type(version) is int and version == 2, "Stage 6 requires evidence contract version 2")


def validate_frozen(repo, manifest, checks, verification, trusted_sha, tools, *, sample=False):
    spec = load_spec()
    require_evidence_version(manifest["execution"])
    approval = manifest["approval"]
    frozen_at = gate.timestamp(manifest["frozenAt"])
    infrastructure = manifest["execution"]["infrastructure"]
    finalization = binding.load_finalization_approval(repo)
    verify_infrastructure(repo, manifest["baselineCommit"], manifest["candidateCommit"], infrastructure, trusted_sha,
                          tools, finalization)
    gate.require(spec["schemaVersion"] == infrastructure["schemaVersion"] and manifest["retrospective"] is False,
                 "Stage 6 requires a prospective freeze and current reviewed specification")
    is_sample = manifest["execution"].get("mode") == "infrastructure"
    gate.require(sample == is_sample, "infrastructure fixture and formal Stage 6 inputs may not be mixed")
    if sample:
        markers = []
        for revision in (manifest["baselineCommit"], manifest["candidateCommit"]):
            stamp = git_blob(repo, revision, ".stage6-infrastructure-fixture").decode().strip()
            markers.append(stamp)
        catalogs = {SAMPLE_MARKER: SAMPLE_COVERAGE, PRODUCT_SAMPLE_MARKER: PRODUCT_SAMPLE_COVERAGE,
                    DEVICE_SAMPLE_MARKER: DEVICE_SAMPLE_COVERAGE}
        gate.require(markers[0] == markers[1] and markers[0] in catalogs,
                     "isolated infrastructure fixture marker missing")
        product_sample = markers[0] != SAMPLE_MARKER
        catalog = catalogs[markers[0]]
        if product_sample:
            gate.require(gate.git_ancestor(repo, PRODUCT_BASELINE, manifest["baselineCommit"])
                         and not gate.git(repo, "diff", "--name-only", PRODUCT_BASELINE,
                                          manifest["candidateCommit"], "--", "backend", "frontend").stdout.strip(),
                         "real product fixture differs from the fixed GASS baseline")
            binding.verify_frozen(repo, manifest, git_blob, finalization)
        gate.require(checks.keys() == catalog.keys() and verification.keys() == set.union(*catalog.values()),
                     "incomplete infrastructure sample freeze")
    else:
        product_sample = False
        binding.verify_frozen(repo, manifest, git_blob, finalization)
        gate.require(len(checks) == 154 and sum(len(check["verificationIds"]) for check in checks.values()) == 358
                     and sum(len(check.get("scenarioVariants", [])) for check in checks.values()) == 65,
                     "committed Stage 6 business scope differs")
    gate.require(manifest["previousStages"] == [1, 2, 3, 4, 5]
                 and manifest["prerequisiteRecords"] == spec["prerequisites"],
                 "Stage 6 requires all five approved historical records")
    for reference in spec["prerequisites"]:
        gate.require(gate.git_ancestor(repo, reference["candidateCommit"], manifest["baselineCommit"]),
                     f"historical candidate is not in baseline history for stage {reference['stage']}")
    historical = historical_coverage(repo, trusted_sha, spec)
    verify_coverage(checks, catalog if sample else required_coverage(spec, historical))
    conditions = gate.index_by_id(manifest["conditions"], "Stage 6 condition")
    for ident in {"EXTERNAL-MODEL", "EXTERNAL-MCP"}:
        condition = conditions[ident]
        decision = condition["approval"]
        gate.require(type(condition["enabled"]) is bool and condition["approvalStatus"] == "APPROVED"
                     and decision["approverRole"] == approval["approverRole"] and decision["source"].strip()
                     and decision["enabled"] is condition["enabled"]
                     and gate.timestamp(decision["approvedAt"]) <= frozen_at,
                     f"independent owner applicability approval required for {ident}")
        if sample:
            gate.require(condition["enabled"] is False, "infrastructure fixture does not use live provider approvals")
    for ident, entry in verification.items():
        if ident == "STAGE-GATE":
            continue
        profile = profile_for(ident, spec)
        condition = profile.get("condition")
        gate.require((entry["target"] == "conditional" and entry["required"] is False) if condition else
                     (entry["target"] in {"candidate", "both", "baseline", "repo", "comparison"} and entry["required"] is True),
                     f"incorrect required/target binding for {ident}")
        if ident in spec["profiles"] and not condition:
            gate.require(entry["target"] in {"candidate", "both"}, f"{ident} must execute against the candidate")
        if ident not in spec["profiles"]:
            target = ("both" if ident in LEGACY_BOTH else "comparison" if ident in LEGACY_COMPARISONS
                      else "repo" if ident in LEGACY_REPO else "candidate")
            gate.require(entry["target"] == target, f"legacy verification target differs for {ident}")
        if condition and not conditions[condition]["enabled"]:
            continue
        verify_definition(entry, profile, sample=sample and not product_sample)
        for kind in ("browser", "recovery"):
            definition = entry["capture"].get("proof", {}).get(kind)
            if definition is not None:
                registered = profile["productProfile"]
                gate.require(registered == product.PROFILE
                             and (definition.get("profile") == registered if product_sample or not sample
                                  else "profile" not in definition),
                             "registered product evidence profile is required")
        if entry["capture"].get("proof", {}).get("browser", {}).get("profile") == product.PROFILE:
            frontend = entry["capture"]["runtime"]["services"]["frontend"]["argv"]
            gate.require(frontend == ["python", "scripts/acceptance/stage6_product_proxy.py", "{frontendPort}",
                                      "{frontendArtifact}", "{backendPort}"],
                         "real product profile requires approved same-origin forwarding")
        if condition and conditions[condition]["enabled"]:
            approved = conditions[condition]["approval"].get("service")
            observed = entry["capture"]["proof"]["protocol"]
            kind = "REAL_LLM" if condition == "EXTERNAL-MODEL" else "REAL_MCP"
            gate.require(approved == observed and observed["mode"] == kind,
                         f"frozen live service does not match separate owner approval for {ident}")
        if ident in gate.COMMAND_PATTERNS and ident not in {"ENV", "EVIDENCE-REVIEW"}:
            gate.require(re.search(gate.COMMAND_PATTERNS[ident], " ".join(entry["capture"]["argv"]), re.I),
                         f"registered Stage 6 execution differs from historical command contract for {ident}")
    for ident, check in checks.items():
        expected = {ref for ref in check["verificationIds"] if ref in spec["profiles"]
                    and "ASSERTIONS" in spec["profiles"][ref]["evidence"]}
        assertions = check.get("assertions", {})
        gate.require(assertions.keys() == expected and all(
            isinstance(ids, list) and ids and len(set(ids)) == len(ids)
            and all(isinstance(item, str) and item.strip() for item in ids) for ids in assertions.values()),
            f"case IDs must bind the frozen profile for {ident}")
    for entry in verification.values():
        rules = entry.get("capture", {}).get("proof", {}).get("assertions")
        if rules:
            case_ids = {case for check in checks.values() for case in check.get("assertions", {}).get(entry["id"], [])}
            gate.require(case_ids == rules.keys(),
                         f"frozen evidence rules do not cover the required assertions for {entry['id']}")


def verify_capture_binding(capture, definition, identity):
    gate.require(capture["schemaVersion"] == 1 and all(capture[key] == identity[key] for key in IDENTITY_FIELDS),
                 "capture differs from candidate, command or independent review execution")
    gate.require(capture["argv"] == definition["argv"] and capture["relativeCwd"] == definition["cwd"]
                 and capture["fixtures"] == definition["fixtures"], "capture differs from the approved argv, cwd or fixtures")
    gate.require(type(capture["exitCode"]) is int and capture["exitCode"] == 0, "captured command failed")
    gate.require(gate.timestamp(capture["started"]) <= gate.timestamp(capture["ended"]), "invalid capture chronology")


def require_profile_evidence(ident, spec, kinds):
    missing = set(profile_for(ident, spec)["evidence"]) - kinds
    gate.require(not missing, f"missing evidence {sorted(missing)} for {ident}", 2)


def verify_assertions(context, paths):
    outcomes = {}
    for path in paths:
        proof = gate.load_json(path)
        gate.require(proof["runId"] == context["runId"] and proof["sourceCommit"] == context["sourceCommit"],
                     "assertion proof from a different run or source")
        for ident, case in gate.index_by_id(proof["assertions"], "assertion").items():
            gate.require(case["status"] == "PASSED", f"assertion {ident} did not pass")
            outcomes.setdefault(ident, set()).add(path)
    gate.require(outcomes, "no asserted cases executed", 2)
    return outcomes


def verify_suite(paths, suite_contract, result):
    totals, names = gate.junit_totals(paths)
    gate.require(totals == result["testCounts"], "JUnit report counts differ from the review")
    gate.require(suite_contract.keys() <= names, "required JUnit suite never ran", 2)
    for path in paths:
        root = ET.parse(path).getroot()
        suites = [root] if root.tag == "testsuite" else root.findall("./testsuite")
        for suite in suites:
            tests = suite_contract.get(suite.attrib["name"], [])
            cases = suite.findall("testcase")
            successful = [case.attrib["name"] for case in cases
                          if not any(child.tag in {"failure", "error", "skipped"} for child in case)]
            gate.require(all(sum(case.attrib["name"] == name for case in cases) == successful.count(name) == 1
                             for name in tests),
                         f"required JUnit case missing in {suite.attrib['name']}", 2)
            gate.require(not any(child.tag.startswith(("flaky", "rerun")) for case in suite.findall("testcase") for child in case),
                         f"retried JUnit case in {suite.attrib['name']}")
    return totals


def verify_step(step, template, cwd, capture_dir, values):
    expected = [re.sub(r"\{([A-Za-z][A-Za-z0-9]*)\}", lambda match: str(values[match[1]]), arg) for arg in template]
    stem = Path(step["argv"][0]).stem.lower()
    driver_matches = (stem == expected[0] or expected[0] == "python" and re.fullmatch(r"python3(?:\.\d+)?", stem)
                      or expected[0] == "chrome" and stem in {"chromium", "chromium-browser", "google-chrome", "msedge"})
    gate.require(driver_matches and step["argv"][1:] == expected[1:] and Path(step["cwd"]).resolve() == cwd,
                 "observed executable arguments or cwd differ from the approved command")
    path = Path(step["log"]).resolve()
    gate.require(path.is_relative_to(capture_dir) and gate.sha256(path) == step["logSha256"],
                 "captured process log missing or changed")
    return path


def verify_runtime(runtime, definition, context, checkout, capture_dir):
    if "runtime" not in definition:
        gate.require(runtime is None, "unexpected managed runtime")
        return [], {}
    expected = definition["runtime"]
    gate.require(runtime["schemaVersion"] == 1 and runtime["builds"].keys() == expected["builds"].keys()
                 and len(runtime["cycles"]) == expected["cycles"], "managed runtime cycles are missing", 2)
    artifacts = {}
    values = {"checkout": checkout, "output": capture_dir, "database": capture_dir / "isolated.sqlite",
              "browserProfile": capture_dir / "browser-profile"}
    for role, build in runtime["builds"].items():
        config = expected["builds"][role]
        path = scoped(checkout, config["artifact"])
        gate.require(build["sourceCommit"] == context["sourceCommit"] and Path(build["path"]).resolve() == path
                     and build["sha256"] == artifact_digest(path) and build["command"]["exitCode"] == 0,
                     f"{role} artifact does not match actual source build")
        verify_step(build["command"], config["argv"], scoped(checkout, config["cwd"]), capture_dir,
                    {"checkout": checkout, "output": capture_dir})
        values[f"{role}Artifact"] = path
        artifacts[role] = build["sha256"]
    previous = None
    contexts = []
    for index, cycle in enumerate(runtime["cycles"], 1):
        gate.require(cycle["number"] == index and cycle["services"].keys() == expected["services"].keys(),
                     "missing managed service proof", 2)
        current = {**values, "cycle": index, "cycleOutput": capture_dir / f"cycle-{index}"}
        for role, service in cycle["services"].items():
            address = service["address"]
            match = re.fullmatch(r"http://127\.0\.0\.1:(\d+)", address)
            gate.require(match and 0 < int(match[1]) < 65536 and type(service["pid"]) is int
                         and service["pid"] > 0 and service["pid"] == service["listenerPid"],
                         "service listener does not match launched process")
            current[f"{role}Port"] = int(match[1])
        gate.require(len({service["address"] for service in cycle["services"].values()}) == len(cycle["services"]),
                     "managed services share a listener")
        for role, service in cycle["services"].items():
            config = expected["services"][role]
            verify_step(service, config["argv"], scoped(checkout, config.get("cwd", ".")), capture_dir, current)
            gate.require(service["role"] == role and service["readyPath"] == config["readyPath"]
                         and gate.timestamp(service["started"]) <= gate.timestamp(service["readyAt"])
                         <= gate.timestamp(cycle["command"]["started"]) <= gate.timestamp(cycle["command"]["ended"])
                         <= gate.timestamp(service["ended"]), "command did not run inside the managed service lifetime")
            if role in artifacts:
                gate.require(service["artifactSha256"] == artifacts[role], f"{role} used a stale artifact")
            if role == "browser":
                gate.require(service["browserVersion"].startswith(("Chrome/", "HeadlessChrome/", "Edg/")),
                             "managed browser version missing")
            if role == "frontend":
                gate.require(service["readyBodySha256"] == gate.sha256(values["frontendArtifact"] / "index.html"),
                             "served frontend does not match the candidate index")
        db = cycle["databaseAfter"]
        gate.require(isinstance(db, dict) and Path(db["path"]).resolve() == values["database"]
                     and type(db["inode"]) is int and db["inode"] > 0, "isolated database identity missing")
        if previous:
            gate.require(cycle["databaseBefore"] == previous["databaseAfter"] == db
                         and previous["services"]["backend"]["pid"] != cycle["services"]["backend"]["pid"]
                         and gate.timestamp(previous["services"]["backend"]["ended"]) <=
                         gate.timestamp(cycle["services"]["backend"]["started"]), "JVM restart did not retain the same database")
        else:
            gate.require(cycle["databaseBefore"] is None, "first cycle reused a previous database")
        contexts.append(current)
        previous = cycle
    gate.require(previous is not None and previous["databaseAfter"] == database_identity(values["database"]),
                 "captured database no longer has the recorded identity")
    return contexts, artifacts


def read_runtime_reports(capture, reports, cycles):
    validated = {}
    screenshot_hashes = set()
    for path in reports.get("SCREENSHOT", []):
        with path.open("rb") as stream:
            gate.require(stream.read(8) == b"\x89PNG\r\n\x1a\n", "browser screenshot is not a PNG")
        screenshot_hashes.add(gate.sha256(path))
    for kind in ("STATE_TRACE", "BROWSER_TRACE", "HTTP_SSE_TRACE", "PROTOCOL_TRACE"):
        if not cycles or kind not in reports:
            continue
        seen = set()
        for path in reports[kind]:
            proof = gate.load_json(path)
            gate.require(proof["runId"] == capture["runId"] and proof["sourceCommit"] == capture["sourceCommit"]
                         and proof["cycle"] in cycles and isinstance(proof["observations"], list) and proof["observations"],
                         f"{kind} is missing observations from this capture")
            cycle = cycles[proof["cycle"]]
            expected = {role: {"address": service["address"], "pid": service["pid"]}
                        for role, service in cycle["services"].items()}
            gate.require(proof["services"] == expected, f"{kind} does not identify the captured services")
            if kind == "STATE_TRACE":
                gate.require(proof["database"] == cycle["databaseAfter"], "state trace belongs to a different database")
            if kind == "BROWSER_TRACE":
                gate.require(proof["browserVersion"] == cycle["services"]["browser"]["browserVersion"] and
                             proof["screenshotSha256"] in screenshot_hashes, "browser trace does not bind the browser and screenshot")
            seen.add(proof["cycle"])
            validated.setdefault(kind, {}).setdefault(proof["cycle"], []).extend(proof["observations"])
        gate.require(seen == cycles.keys(), f"{kind} is missing a required runtime phase", 2)
    return validated


def verify_content(capture, reports, definition, logs):
    contract = definition.get("proof", {})
    cycles = {row["number"]: row for row in (capture["runtime"] or {}).get("cycles", [])}
    validated = read_runtime_reports(capture, reports, cycles)
    facts = {ident: set() for ident in contract.get("assertions", {})}
    sources = set()
    if "browser" in contract:
        if contract["browser"].get("profile") == product.PROFILE:
            product.verify_browser(contract, cycles[1], validated, facts,
                                   require_run_before=capture.get("mode") == "acceptance")
        else:
            verify_browser_facts(contract, cycles[1], validated, facts)
        sources.update(reports["BROWSER_TRACE"] | reports["HTTP_SSE_TRACE"])
    if product.uses_reasoning_recovery(definition):
        recovery_facts = product.reasoning_recovery_facts(contract["assertions"], cycles,
                                                         capture["runtime"]["builds"]["backend"])
        for number, cycle in cycles.items():
            gate.require(validated["STATE_TRACE"][number] == [cycle["observed"]["productReasoningRecovery"]],
                         "managed reasoning trace differs from independently observed execution")
        for ident, observations in recovery_facts.items():
            facts[ident].update(observations)
        sources.update(reports["STATE_TRACE"])
    elif contract.get("recovery", {}).get("profile") == product.PROFILE:
        recovery_facts = product.receipt_recovery_facts(contract["assertions"])
        product.verify_recovery(contract["recovery"], cycles)
        for number, cycle in cycles.items():
            gate.require(validated["STATE_TRACE"][number] == [cycle["observed"]["productRecovery"]],
                         "product recovery trace differs from independently observed execution")
        for ident, observed in recovery_facts.items():
            facts[ident].add(observed)
        sources.update(reports["STATE_TRACE"])
    elif "recovery" in contract:
        proof_cycles = []
        for number, cycle in cycles.items():
            measured = cycle.get("observed", {})
            gate.require({"before", "after"} <= measured.keys(), "missing observed snapshots for JVM recovery", 2)
            states = {"before": measured["before"]["body"], "after": measured["after"]["body"]}
            for phase in states:
                validate_snapshot(cycle, measured[phase], contract["recovery"]["statePath"])
            if "fault" in measured:
                fault = measured["fault"]
                gate.require(fault.get("method") == "POST" and fault.get("address") ==
                             cycle["services"]["backend"]["address"] + contract["recovery"]["faultPath"],
                             "fault was not injected on the captured JVM")
                states["fault"] = {"status": fault["status"], "body": fault["body"]}
            gate.require(states in validated.get("STATE_TRACE", {}).get(number, []),
                         "recovery trace does not reconcile independently observed fault and snapshots")
            proof_cycles.append(states)
        evidence.check_recovery(contract["recovery"], proof_cycles)
        for ident, rule in contract["assertions"].items():
            facts[ident].add("recovery:" + rule["phase"])
        sources.update(reports["STATE_TRACE"])
    if "protocol" in contract:
        for number, cycle in cycles.items():
            measured = cycle.get("observed", {}).get("transactions", [])
            fingerprint = evidence.protocol_fingerprint(contract["protocol"])
            gate.require(all(row.get("providerId") == contract["protocol"]["providerId"]
                             and row.get("configurationSha256") == fingerprint
                             and gate.HEX_64.fullmatch(row.get("requestSha256", ""))
                             and gate.HEX_64.fullmatch(row.get("responseSha256", "")) for row in measured),
                         "independently observed service identity differs from owner approval")
            actual = evidence.check_protocol(contract["protocol"], measured)
            reported = validated.get("PROTOCOL_TRACE", {}).get(number, [])
            gate.require({row.get("transactionId") for row in reported} == actual,
                         "protocol report does not bind the independently observed transactions")
            for row in measured:
                if row["id"] not in actual:
                    continue
                operation = evidence.protocol_operation(contract["protocol"], row["request"], row["response"])
                for ident, rule in contract["assertions"].items():
                    if operation == rule["operation"] and evidence.projection(row["response"], rule["expected"]):
                        facts[ident].add(row["id"])
        sources.update(reports["PROTOCOL_TRACE"])
    if "state" in contract and "browser" not in contract:
        actual = [json.loads(line.removeprefix("STAGE6_MEASUREMENT "), object_pairs_hook=gate.object_no_duplicates)
                  for log in logs for line in log.splitlines()
                  if line.startswith("STAGE6_MEASUREMENT ")]
        reported = []
        for path in sorted(reports["STATE_TRACE"]):
            try:
                trace = gate.load_json(path)
            except ValueError as error:
                raise gate.GateError("state trace is not valid JSON") from error
            gate.require(evidence.required_fields(trace, {"runId", "sourceCommit", "observations"})
                         and trace["runId"] == capture["runId"] and trace["sourceCommit"] == capture["sourceCommit"]
                         and isinstance(trace["observations"], list), "state trace differs from the current execution")
            reported.extend(trace["observations"])
        facts = evidence.check_regression_state(contract["state"], actual, reported)
        sources.update(reports["STATE_TRACE"] | reports["TEST_REPORT"])
    elif "state" in contract:
        sources.update(reports["STATE_TRACE"])
    return facts, sources


def verify_browser_facts(contract, cycle, reports, facts):
    browser = contract["browser"]
    observed = cycle.get("observed", {})
    windows = gate.index_by_id(observed.get("browserWindows", []), "browser execution window")
    slots = evidence.browser_slots(browser["scenarios"])
    scenes = gate.index_by_id(reports.get("BROWSER_TRACE", {}).get(1, []), "browser scene report")
    frontend = cycle["services"]["frontend"]["address"]
    backend = cycle["services"]["backend"]["address"]
    previous_end, loaders = 0, set()
    for scene in browser["scenarios"]:
        if scene["strategy"] != "distinct":
            continue
        ident = scene["id"]
        gate.require(ident in windows, f"browser execution boundary missing for {ident}", 2)
        window = windows[ident]
        route = scene["navigationPath"].replace("{backendAddress}", quote(backend, safe=""))
        previous_end = evidence.verify_browser_window(window, frontend + route, previous_end, loaders)
        loaders.add(window["navigation"]["loader"])
        validate_snapshot(cycle, window["state"], browser["statePath"])
        if "state" in contract:
            validate_snapshot(cycle, window["before"], browser["statePath"])
    gate.require(windows.keys() == {key for key, slot in slots.items() if key == slot},
                 "unexpected independently observed browser execution window")
    actual_network = gate.index_by_id(
        [row["value"] for window in windows.values() for row in window["network"]], "independent browser network observation")
    gate.require(scenes.keys() == slots.keys(), "browser scene reports differ from the frozen scene list")
    rows = reports.get("HTTP_SSE_TRACE", {}).get(1, [])
    gate.require(rows and all(evidence.required_fields(row, {"id"}) and isinstance(row["id"], str)
                              and actual_network.get(row["id"]) == row for row in rows),
                 "HTTP/SSE report does not match the independent DevTools observation", 2)
    network = gate.index_by_id(rows, "browser network report")
    for ident, slot in slots.items():
        gate.require(ident in scenes, f"required browser scene {ident} did not execute", 2)
        case = scenes[ident]
        window = windows[slot]
        current = [row["value"] for row in window["network"] if row["value"]["id"] in network]
        evidence.check_browser({**browser, "scenarios": [ident]}, backend, window["state"]["body"],
                               current, [case], window["dom"])
    device = {}
    if "state" in contract:
        device = gate.index_by_id(reports.get("STATE_TRACE", {}).get(1, []), "device state observation")
        gate.require(device.keys() == windows.keys(), "device state trace does not cover executed browser windows", 2)
        for slot, window in windows.items():
            gate.require(device[slot] == {"id": slot, "before": window["before"]["body"], "after": window["state"]["body"]},
                         "device state trace differs from independent before and after snapshots")
    for ident, rule in contract["assertions"].items():
        scene = rule["scene"]
        case = scenes[scene]
        slot = slots[scene]
        gate.require(evidence.projection(windows[slot]["state"]["body"], rule["expected"]),
                     f"frozen browser state differs for {ident}")
        facts[ident].update({f"browser:{slot}", case["httpRef"], case["sseRef"]})
        if device:
            spec = contract["state"]["cases"][ident]
            row = device[slot]
            gate.require(all(evidence.projection(row[phase], expected) for phase, expected in spec["expected"].items())
                         and all(field in row["before"] and field in row["after"]
                                 and row["before"][field] == row["after"][field] for field in spec.get("preserve", [])),
                         f"frozen device state differs for {ident}")
            facts[ident].add(f"state:{slot}")


def validate_snapshot(cycle, observation, path):
    gate.require(observation.get("method") == "GET" and observation.get("status") == 200
                 and observation.get("address") == cycle["services"]["backend"]["address"] + path
                 and isinstance(observation.get("body"), dict), "missing independently captured application state", 2)


def verify_legacy_reports(ident, logs, reports, totals):
    if ident == "MAVEN":
        gate.require(any(all(re.search(rf"^\[INFO\] {module} \.+ SUCCESS", log, re.M)
                             for module in ("studio", "common", "app", "bootstart")) and
                         f"Tests run: {totals['total']}, Failures: 0, Errors: 0, Skipped: 0" in log for log in logs),
                     "full Maven reactor or XML counts not confirmed")
    if ident == "FRONT-TEST":
        gate.require(any(re.search(rf"Tests\s+{totals['total']} passed", log) for log in logs), "Vitest XML and log counts differ")
    if ident == "FRONT-BUILD":
        gate.require(any("vite build" in log and "built in " in log for log in logs), "production build evidence missing")
    if ident == "FORMAT":
        gate.require(any(all(value in log for value in ("BUILD SUCCESS", ":check (default-cli) @ app",
                                                       ":check (default-cli) @ bootstart")) for log in logs),
                     "Spotless did not cover app and bootstart")
    if ident in LEGACY_COMPARISONS:
        gate.require(any(gate.load_json(path)["differences"] == [] for path in reports.get("COMPARISON", [])),
                     "HTTP or historical corpus comparison failed")
    if ident == "GATE-TEST":
        gate.require(any(re.search(r"^Ran [1-9]\d* tests? in ", log, re.M) and re.search(r"^OK$", log, re.M)
                         for log in logs), "historical gate regression tests were not confirmed")
    if ident == "ENV":
        gate.require(any(all(re.search(pattern, log, re.M) for pattern in (
            r'^(?:openjdk|java) version "21\.', r"^Apache Maven 3\.", r"^v24\.",
            r"^11\.25\.0$", r"^Python 3\.",
        )) for log in logs), "tool versions were not independently confirmed")
    if ident == "HTTP-SMOKE":
        gate.require(any(json.loads(log)["result"] == "PASS" for log in logs), "HTTP smoke did not pass")
    if ident in {"BROWSER", "GRAPH"}:
        expected = 9 if ident == "BROWSER" else 10
        gate.require(any(sum(line.startswith("PASS ") for line in log.splitlines()) == expected for log in logs),
                     f"legacy scenario assertions differ for {ident}")
    if ident == "EVIDENCE":
        gate.require(any(len(log.splitlines()) == 9 and all(value in log for value in (
            "out-of-scope query: false", "historical accepted Action: true",
        )) for log in logs), "legacy citation assertions missing")
    if ident == "CONCURRENCY":
        active = json.loads(logs[0])
        gate.require(active["actual"] == active["expected"] and active["actual"]["codes"] == [200, 409]
                     and active["syncEnabled"] is False, "legacy concurrency assertions differ")


def verify_command_record(manifest, result, entry, command, target, assets, used, mode):
    ident = entry["id"]
    refs = command["evidenceRefs"]
    gate.require(refs and len(refs) == len(set(refs)) and set(refs) <= assets.keys(),
                 f"unbound evidence for {ident}/{target}", 2)
    assets_used = [assets[ref] for ref in refs]
    captures = [item for item in assets_used if item["kind"] == "COMMAND_METADATA"]
    gate.require(len(captures) == 1 and captures[0]["id"] not in used, "independent command capture missing or reused", 2)
    metadata = captures[0]
    used.add(metadata["id"])
    metadata_path = Path(metadata["path"]).resolve()
    output = metadata_path.parent
    capture = gate.load_json(metadata_path)
    candidate, baseline = manifest["candidateCommit"], manifest["baselineCommit"]
    source = baseline if target == "baseline" else candidate
    identity = {"mode": mode, "candidateCommit": candidate, "sourceCommit": source, "target": target,
                "attempt": result["attempt"], "verificationId": ident, "sessionId": result["reviewer"]["sessionId"],
                "runId": result["execution"]["runId"]}
    definition = entry["capture"]
    verify_capture_binding(capture, definition, identity)
    gate.verify_capture(command, capture)
    gate.require(command["sourceCommit"] == (None if target == "comparison" else source)
                 and command["command"] == " ".join(definition["argv"])
                 and gate.timestamp(result["execution"]["startedAt"]) <= gate.timestamp(capture["started"])
                 <= gate.timestamp(capture["ended"]) <= gate.timestamp(result["reviewer"]["attestedAt"]),
                 f"command is not bound to the current attested execution: {ident}")
    sources = {source} if target != "comparison" else {baseline, candidate}
    gate.require(all(sources <= set(item["sourceCommits"]) for item in assets_used), f"wrong evidence revision for {ident}")
    if target == "comparison":
        baseline_checkout = Path(capture["baselineCheckout"]).resolve()
        gate.require(capture["baselineCommit"] == baseline and
                     gate.git(baseline_checkout, "rev-parse", "HEAD").stdout.strip() == baseline, "wrong comparison baseline")
    checkout = Path(capture["checkout"]).resolve()
    gate.require(gate.git(checkout, "rev-parse", "HEAD").stdout.strip() == source, "actual captured checkout SHA differs")
    for relative, checksum in definition["fixtures"].items():
        gate.require(gate.sha256(scoped(checkout, relative)) == checksum, f"executed fixture differs: {relative}")
    contexts, _ = verify_runtime(capture["runtime"], definition, identity, checkout, output)
    steps = capture["steps"]
    if contexts:
        gate.require(steps == [cycle["command"] for cycle in capture["runtime"]["cycles"]], "runtime steps differ from capture")
    else:
        contexts = [{"checkout": checkout, "output": output}]
    gate.require(len(contexts) == len(steps) and all(step["exitCode"] == 0 for step in steps),
                 f"required process step did not pass for {ident}")
    entries = {(item["kind"], Path(item["path"]).resolve(), item["sha256"]): item["id"] for item in assets_used}
    logs = []
    for step, values in zip(steps, contexts, strict=True):
        log = verify_step(step, definition["argv"], scoped(checkout, definition["cwd"]), output, values)
        gate.require(gate.timestamp(capture["started"]) <= gate.timestamp(step["started"])
                     <= gate.timestamp(step["ended"]) <= gate.timestamp(capture["ended"])
                     and ("COMMAND_LOG", log, step["logSha256"]) in entries, "command log not indexed in this review", 2)
        logs.append(gate.read_log(log))
    if contexts and capture["runtime"]:
        runtime = capture["runtime"]
        process_logs = [
            *[build["command"] for build in runtime["builds"].values()],
            *[service for cycle in runtime["cycles"] for service in cycle["services"].values()],
        ]
        gate.require(all(("PROCESS_LOG", Path(step["log"]).resolve(), step["logSha256"]) in entries
                         for step in process_logs), "managed process logs not indexed in this review", 2)
    reports = {}
    for item in capture["reports"]:
        path = Path(item["path"]).resolve()
        key = item["kind"], path, item["sha256"]
        gate.require(path.is_relative_to(output) and key in entries, "report not bound to the captured execution", 2)
        reports.setdefault(item["kind"], set()).add(path)
    approved = {kind: {scoped(output, path) for path in paths} for kind, paths in definition["outputs"].items()}
    gate.require(reports == approved, "capture omitted or replaced approved reports", 2)
    assertions = verify_assertions(identity, reports["ASSERTIONS"]) if "ASSERTIONS" in reports else {}
    totals = verify_suite(reports["TEST_REPORT"], definition["suites"], command) if "TEST_REPORT" in reports else None
    facts, fact_sources = verify_content(capture, reports, definition, logs)
    if facts:
        fact_sources.update({metadata_path, *(Path(step["log"]).resolve() for step in steps)})
        gate.require(assertions.keys() == facts.keys()
                     and all(len(paths) == 1 for paths in assertions.values()),
                     "assertion was not backed by an observed browser scenario or frozen evidence rule")
        for path in reports["ASSERTIONS"]:
            for assertion in gate.load_json(path)["assertions"]:
                evidence.match_facts(assertion, facts, subset="protocol" in definition.get("proof", {}))
    verify_legacy_reports(ident, logs, reports, totals)
    return assertions, totals, {item["id"] for item in assets_used}, entries, fact_sources


def verify_commands(manifest, result, assets, *, mode="acceptance"):
    spec = load_spec()
    gate.require(RUN_ID.fullmatch(result["execution"]["runId"]) and
                 gate.timestamp(manifest["frozenAt"]) <= gate.timestamp(result["execution"]["startedAt"]),
                 "independent execution identity or chronology missing")
    conditions = gate.index_by_id(manifest["conditions"], "condition")
    definitions = []
    for entry in manifest["verification"]:
        profile = spec["profiles"].get(entry["id"], {})
        condition = profile.get("condition")
        if condition and conditions[condition]["enabled"]:
            entry = {**entry, "required": True, "target": "candidate"}
        definitions.append(entry)
    matches = gate.match_commands(definitions, result["commands"])
    summaries, verified, captures = {}, {}, set()
    by_id = gate.index_by_id(definitions, "verification")
    for (ident, target), command in matches.items():
        assertions, totals, refs, entries, sources = verify_command_record(
            manifest, result, by_id[ident], command, target, assets, captures, mode)
        require_profile_evidence(ident, spec, {entry[0] for entry in entries})
        verified[(ident, target)] = (assertions, refs, entries, sources)
        if totals:
            summaries[command["id"]] = totals
    checks = gate.index_by_id(result["checks"], "review check")
    for check in manifest["checks"]:
        refs = set(checks[check["id"]]["evidenceRefs"])
        if not check_enabled(manifest, check):
            gate.require(any(assets[ref]["kind"] == "APPROVAL" for ref in refs), f"missing applicability approval evidence for {check['id']}", 2)
            continue
        for ident in check["verificationIds"]:
            if ident == "STAGE-GATE":
                continue
            target = by_id[ident]["target"]
            target = "candidate" if target in {"both", "conditional"} else target
            assertions, evidence, entries, sources = verified[ident, target]
            gate.require(refs & evidence, f"{check['id']} lacks evidence from its required {ident} command", 2)
            for case in check.get("assertions", {}).get(ident, []):
                gate.require(any(kind == "ASSERTIONS" and path in assertions.get(case, set()) and ref in refs
                                 for (kind, path, _), ref in entries.items()),
                             f"{check['id']} lacks asserted case {case} from {ident}", 2)
                gate.require(sources <= {path for (_, path, _), ref in entries.items() if ref in refs},
                             f"{check['id']} lacks verified source evidence for {case} from {ident}", 2)
    return len(matches), summaries
