"""Run the frozen REQUEST or AUTHORITY methods and their linked business controls."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


STAGE = Path("docs/development/acceptance/stage-06")
FIXTURES = Path("review-fixtures/stage-06")
BACKEND = Path("backend/bootstart/target")
BOUNDARY_SUITE = "com.trs.studio.Stage6BusinessBoundaryTest"
RULE_SUITE = "com.trs.studio.RulePropagationIntegrationTest"
CANCEL_CASE = "aLateActionReachingTheServerWithACancelledLeaseCannotCommit"
SCHEDULE_CASE = "equalPriorityFollowsObservedEnqueueOrderDespiteDifferentModelLatency"
ADMISSION_CASE = "repeatedAndMergedAdmissionsKeepTheirSourceKeysAndOnlyOneModelRound"
APPROVAL_CASE = "anAnsweredObjectiveStillWaitsForThePendingOwnerDecision"
RULE_CASE = "capsZeroDelayOscillationAndRetainsThePendingWork"
AUTHORITY_CASES = [CANCEL_CASE, "sameMergeKeyDoesNotCombineDifferentPermissions",
                   "distinctPersistedModelTimeAndRoundLimitsStopWithoutLosingRequests",
                   "requestLimitsRejectExtraDelegationsAndActionCommitsIndependently"]
REQUEST_CASES = [*AUTHORITY_CASES, SCHEDULE_CASE, ADMISSION_CASE, APPROVAL_CASE,
                 "objectiveReviewRemainsAvailableWhenTheLastRequestSettlesAtTheHorizon",
                 "aProvenAnswerDoesNotEndUnfinishedWorkOrSkipTheEvaluationTick"]


def junit(suite, methods, started):
    path = BACKEND / "surefire-reports" / f"TEST-{suite}.xml"
    if path.stat().st_mtime_ns < started:
        raise ValueError(f"JUnit report predates current command: {suite}")
    report = ET.parse(path).getroot()
    rows = report.findall("testcase")
    if report.get("name") != suite or sorted(row.attrib["name"] for row in rows) != sorted(methods):
        raise ValueError(f"Unexpected JUnit cases: {suite}")
    if any(child.tag in {"failure", "error", "skipped"} or child.tag.startswith(("flaky", "rerun"))
           for row in rows for child in row):
        raise ValueError(f"JUnit cases failed, were skipped or retried: {suite}")
    return report


def run_isolated(java, jar, output, fixture, name, jvms=2):
    folder = output / name
    subprocess.run([sys.executable, "-B", str(FIXTURES / f"{fixture}.py"),
                    "--java", java, "--jar", str(jar), "--output", str(folder)], check=True)
    paths = [folder / f"{name}.json", *(folder / f"jvm-{number}.log" for number in range(1, jvms + 1))]
    assert all(path.is_file() and path.stat().st_size > 0 for path in paths)
    proof = json.loads(paths[0].read_bytes())
    hashes = {path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    return proof, hashes


def observation(report, output, case, prefix, name):
    evidence = [line.removeprefix(prefix)
                for row in report.findall("testcase") if row.get("name") == case
                for line in row.findtext("system-out", "").splitlines() if line.startswith(prefix)]
    measurement, = evidence
    path = output / name
    path.write_bytes((measurement + "\n").encode())
    return json.loads(measurement), {path.name: hashlib.sha256(path.read_bytes()).hexdigest()}


def scheduling_artifact(report, output):
    (fast, slow), refs = observation(report, output, SCHEDULE_CASE, "STAGE6_SCHEDULING ", "scheduling.json")
    assert fast["runId"] != slow["runId"] and (fast["modelDelayMs"], slow["modelDelayMs"]) == (0, 40)
    for trace in (fast, slow):
        assert trace["modelRequests"] >= 2 and len(trace["enqueue"]) == len(trace["claim"]) == 2
        assert [row["payload"]["requestId"] for row in trace["enqueue"]] == [
            row["payload"]["requestId"] for row in trace["claim"]
        ]
        assert trace["rule"]["sequence"] < trace["claim"][0]["sequence"]
        assert [row["simulationTime"] for row in trace["claim"]] == [1, 1]
    return refs


def request_artifacts(java, jar, output, boundary):
    schedule = scheduling_artifact(boundary, output)
    admission, admission_refs = observation(boundary, output, ADMISSION_CASE, "STAGE6_ADMISSION ", "admission.json")
    assert admission["run"] != admission["branch"] and admission["modelCalls"] == admission["tasks"] == 1
    assert len({row["source_key"] for row in admission["sources"]}) == 2
    waiting, waiting_refs = observation(boundary, output, APPROVAL_CASE, "STAGE6_ANSWER_APPROVAL ", "answered-approval.json")
    assert waiting["proof"]["sequence"] < waiting["requested"]["sequence"] < waiting["resolved"]["sequence"] < waiting["completed"]["sequence"]
    recovered, recovery_hashes = run_isolated(java, jar, output, "reviewer-recovery", "request-recovery")
    approved, approval_hashes = run_isolated(java, jar, output, "approval-recovery", "approval-recovery")
    assert recovered["cases"].keys() == {"before-enqueue", "before-claim", "before-model", "after-action",
                                         "during-model", "pause-during-model"}
    assert recovered["independentWriterDuringModel"]["committed"] is True
    assert approved["sameDatabase"] is True and approved["firstPid"] != approved["secondPid"]
    assert approved["cases"].keys() == {"APPROVED", "REJECTED", "EXPIRED"}
    assert len({row["afterResolution"]["run"] for row in approved["cases"].values()}) == 3
    assert approved["approvalForks"].keys() == {"before-import", "after-import"}
    return {"s6-02-observed": {**admission_refs, **recovery_hashes}, "s6-14-observed": admission_refs,
            "s6-15-observed": schedule, "s6-18-observed": recovery_hashes, "s6-19-observed": recovery_hashes,
            "s6-20-observed": approval_hashes, "s6-21-observed": {**admission_refs, **approval_hashes},
            "s6-23-observed": waiting_refs}


def main():
    selection = sys.argv[1:]
    if selection not in ([], ["request"], ["authority"]):
        raise ValueError("Select REQUEST or AUTHORITY")
    profile = "STAGE6-AUTHORITY" if selection == ["authority"] else "STAGE6-REQUEST"
    boundary_cases = AUTHORITY_CASES if profile == "STAGE6-AUTHORITY" else REQUEST_CASES
    manifest = json.loads((STAGE / "business-contract.json").read_bytes())["manifest"]
    definition = next(row["capture"] for row in manifest["verification"] if row["id"] == profile)
    suite, methods = next(iter(definition["suites"].items()))
    output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"]).resolve(strict=True)
    identity = {key: os.environ[var] for key, var in (("runId", "STAGE6_RUN_ID"), ("sourceCommit", "STAGE6_SOURCE_SHA"))}
    maven = os.environ.get("GASS_STAGE6_MAVEN") or shutil.which("mvn")
    java = os.environ.get("GASS_STAGE6_JAVA") or shutil.which("java")
    if not maven or not java:
        raise RuntimeError(f"Maven and Java are required for {profile}")
    extra = json.loads(os.environ.get("GASS_STAGE6_MAVEN_ARGS", "[]"))
    started = time.time_ns()
    subprocess.run([maven, "-B", *extra, "-f", "backend/pom.xml", "-pl", "bootstart", "-am",
                    f"-Dtest={suite},{BOUNDARY_SUITE}#{'+'.join(boundary_cases)},{RULE_SUITE}#{RULE_CASE}",
                    "-Dsurefire.failIfNoSpecifiedTests=false", "-Dmaven.jar.forceCreation=true", "package"], check=True)
    reports = ET.Element("testsuites")
    boundary = junit(BOUNDARY_SUITE, boundary_cases, started)
    rule_cases = [f"{RULE_CASE}(int, String, long)[{index}]" for index in (1, 2)]
    reports.extend((junit(suite, methods, started), boundary, junit(RULE_SUITE, rule_cases, started)))
    jar, = BACKEND.glob("bootstart-*.jar")
    if jar.stat().st_mtime_ns < started:
        raise ValueError("The recovery JVM artifact predates current test packaging")
    grant, grant_refs = run_isolated(java, jar, output, "grant-revocation", "grant-revocation", jvms=1)
    assert grant["importedParent"]["run"] == grant["resumedParent"]["run"] != grant["child"]["run"]
    assert grant["parentGrantBeforeRevoke"] == grant["childGrant"] != grant["parentGrantAfterRevoke"] == ["A"]
    evidence = request_artifacts(java, jar, output, boundary) if profile == "STAGE6-REQUEST" else {}
    report_path = output / "junit.xml"
    ET.ElementTree(reports).write(report_path, encoding="utf-8", xml_declaration=True)
    junit_refs = {report_path.name: hashlib.sha256(report_path.read_bytes()).hexdigest()}
    evidence["s6-17-observed"] = {**grant_refs, **junit_refs}
    evidence["s6-22-observed"] = junit_refs
    assertions = []
    for method in sorted(methods):
        ident = method.removeprefix("checks_").replace("_", "-")
        assertions.append({"id": ident, "status": "PASSED",
                           "suite": suite, "case": method, "junit": "PASSED",
                           **({"executionSha256": evidence[ident]} if ident in evidence else {})})
    (output / "assertions.json").write_bytes((json.dumps({**identity, "assertions": assertions}, indent=2) + "\n").encode())
    print(f"{profile}: {len(methods)} frozen methods and {len(boundary_cases) + len(rule_cases)} controls ran. "
          f"{len(evidence)} assertions have fresh supplemental evidence.")
    return 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Reviewer assertions must be enabled")
    sys.exit(main())
