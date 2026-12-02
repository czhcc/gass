"""Run the frozen REQUEST suite and its independent JVM recovery evidence in one capture."""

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
CANCEL_CASE = "aLateActionReachingTheServerWithACancelledLeaseCannotCommit"
SCHEDULE_CASE = "equalPriorityFollowsObservedEnqueueOrderDespiteDifferentModelLatency"
OPEN = {"s6-02-observed", "s6-14-observed", "s6-17-observed",
        "s6-21-observed", "s6-22-observed", "s6-23-observed"}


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


def run_isolated(java, jar, output, fixture, name):
    folder = output / name
    subprocess.run([sys.executable, "-B", str(FIXTURES / f"{fixture}.py"),
                    "--java", java, "--jar", str(jar), "--output", str(folder)], check=True)
    paths = [folder / f"{name}.json", folder / "jvm-1.log", folder / "jvm-2.log"]
    assert all(path.is_file() and path.stat().st_size > 0 for path in paths)
    proof = json.loads(paths[0].read_bytes())
    hashes = {path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    return proof, hashes


def scheduling_artifact(report, output):
    evidence = [line.removeprefix("STAGE6_SCHEDULING ")
                for row in report.findall("testcase") if row.get("name") == SCHEDULE_CASE
                for line in row.findtext("system-out", "").splitlines() if line.startswith("STAGE6_SCHEDULING ")]
    measurement, = evidence
    fast, slow = json.loads(measurement)
    assert fast["runId"] != slow["runId"] and (fast["modelDelayMs"], slow["modelDelayMs"]) == (0, 40)
    for trace in (fast, slow):
        assert trace["modelRequests"] >= 2 and len(trace["enqueue"]) == len(trace["claim"]) == 2
        assert [row["payload"]["requestId"] for row in trace["enqueue"]] == [
            row["payload"]["requestId"] for row in trace["claim"]
        ]
        assert trace["rule"]["sequence"] < trace["claim"][0]["sequence"]
        assert [row["simulationTime"] for row in trace["claim"]] == [1, 1]
    path = output / "scheduling.json"
    path.write_bytes((measurement + "\n").encode())
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    manifest = json.loads((STAGE / "business-contract.json").read_bytes())["manifest"]
    definition = next(row["capture"] for row in manifest["verification"] if row["id"] == "STAGE6-REQUEST")
    suite, methods = next(iter(definition["suites"].items()))
    output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"]).resolve(strict=True)
    identity = {key: os.environ[var] for key, var in (("runId", "STAGE6_RUN_ID"), ("sourceCommit", "STAGE6_SOURCE_SHA"))}
    maven = os.environ.get("GASS_STAGE6_MAVEN") or shutil.which("mvn")
    java = os.environ.get("GASS_STAGE6_JAVA") or shutil.which("java")
    if not maven or not java:
        raise RuntimeError("Maven and Java are required for the REQUEST verification")
    extra = json.loads(os.environ.get("GASS_STAGE6_MAVEN_ARGS", "[]"))
    started = time.time_ns()
    subprocess.run([maven, "-B", *extra, "-f", "backend/pom.xml", "-pl", "bootstart", "-am",
                    f"-Dtest={suite},{BOUNDARY_SUITE}#{CANCEL_CASE}+{SCHEDULE_CASE}",
                    "-Dsurefire.failIfNoSpecifiedTests=false", "-Dmaven.jar.forceCreation=true", "package"], check=True)
    reports = ET.Element("testsuites")
    boundary = junit(BOUNDARY_SUITE, [CANCEL_CASE, SCHEDULE_CASE], started)
    reports.extend((junit(suite, methods, started), boundary))
    schedule = scheduling_artifact(boundary, output)
    jar, = BACKEND.glob("bootstart-*.jar")
    if jar.stat().st_mtime_ns < started:
        raise ValueError("The recovery JVM artifact predates current test packaging")
    recovered, recovery_hashes = run_isolated(java, jar, output, "reviewer-recovery", "request-recovery")
    approved, approval_hashes = run_isolated(java, jar, output, "approval-recovery", "approval-recovery")
    assert recovered["cases"].keys() == {"before-enqueue", "before-claim", "before-model", "after-action",
                                         "during-model", "pause-during-model"}
    assert approved["sameDatabase"] is True and approved["firstPid"] != approved["secondPid"]
    assert approved["cases"].keys() == {"APPROVED", "REJECTED", "EXPIRED"}
    assert len({row["afterResolution"]["run"] for row in approved["cases"].values()}) == 3
    evidence = {"s6-15-observed": schedule, "s6-18-observed": recovery_hashes, "s6-19-observed": recovery_hashes,
                "s6-20-observed": approval_hashes}
    ET.ElementTree(reports).write(output / "junit.xml", encoding="utf-8", xml_declaration=True)
    assertions = []
    for method in sorted(methods):
        ident = method.removeprefix("checks_").replace("_", "-")
        assertions.append({"id": ident, "status": "BLOCKED" if ident in OPEN else "PASSED",
                           "suite": suite, "case": method, "junit": "PASSED",
                           **({"executionSha256": evidence[ident]} if ident in evidence else {})})
    (output / "assertions.json").write_bytes((json.dumps({**identity, "assertions": assertions}, indent=2) + "\n").encode())
    print(f"STAGE6-REQUEST: {len(methods)} frozen methods and two controls ran. "
          f"{len(evidence)} assertions have fresh supplemental evidence, {len(OPEN)} remain BLOCKED.")
    return 2 if OPEN else 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Reviewer assertions must be enabled")
    sys.exit(main())
