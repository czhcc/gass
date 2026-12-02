"""Re-execute archived Stage 5 review fixtures and type fresh historical observations."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "docs/development/acceptance/stage-06"
ARCHIVE = ROOT / "docs/development/review/stage-05/closeout/attempt-05/fixtures"
SUITE = "com.trs.studio.ReviewerStage6HistoricalProofTest"
JAVA = "backend/bootstart/src/test/java/com/trs/studio/ReviewerStage6HistoricalProofTest.java"
CANONICAL = ROOT / "review-fixtures/stage-06/ReviewerStage6HistoricalProofTest.java"
SUPPORT = "ReviewerStage6HistoricalObservationsTest"
PREFIX = "STAGE6_MEASUREMENT "
ORIGINAL_SUITES = "ReviewerStage2*,ReviewerStage3*,ReviewerStage4*,ReviewerStage5*,ReviewerQueryObjectiveTest"


def load(path):
    return json.loads(path.read_bytes())


def emit(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore(output):
    backend = output / "backend"
    shutil.copytree(ROOT / "backend", backend, ignore=shutil.ignore_patterns("target"))
    tests = backend / "bootstart/src/test/java"
    for fixture in sorted(ARCHIVE.glob("EV-*.java")):
        name = fixture.name.split("-", 2)[2]
        package = re.search(rb"(?m)^package ([\w.]+);", fixture.read_bytes()).group(1).decode()
        target = tests / Path(*package.split(".")) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as file:
            file.write(fixture.read_bytes())
    return backend


def maven(backend, suites, goal, env, log):
    command = os.environ.get("GASS_STAGE6_MAVEN") or shutil.which("mvn")
    if not command:
        raise RuntimeError("Maven is required for the historical proof")
    extra = json.loads(os.environ.get("GASS_STAGE6_MAVEN_ARGS", "[]"))
    with log.open("x", encoding="utf-8", newline="\n") as report:
        result = subprocess.run(
            [command, "-B", *extra, "-f", str(backend / "pom.xml"), "-pl", "bootstart", "-am",
             f"-Dtest={suites}", "-Dsurefire.failIfNoSpecifiedTests=false", goal],
            cwd=ROOT, env=env, stdout=report, stderr=subprocess.STDOUT, check=False,
        )
    content = log.read_text(encoding="utf-8", errors="replace")
    sys.stdout.write(content)
    return result.returncode, content


def run_original(output):
    backend = restore(output)
    raw = output / "original"
    raw.mkdir()
    local_password = secrets.token_urlsafe(20)
    env = {**os.environ, "REVIEWER_FIXTURE_PASSWORD": local_password,
           "STUDIO_ADMIN_PASSWORD": local_password, "REVIEWER_REPAIR_OUTPUT": str(raw),
           "REVIEWER_STAGE5_OUTPUT": str(raw)}
    code, _ = maven(backend, ORIGINAL_SUITES, "package", env, output / "original-junit.log")
    if code:
        raise RuntimeError("The unchanged historical fixtures failed")
    selected = list((backend / "bootstart/target/surefire-reports").glob("TEST-*.xml"))
    reports = [ET.parse(path).getroot() for path in selected]
    if sum(int(row.attrib["tests"]) for row in reports) != 110:
        raise RuntimeError("The restored cumulative run did not execute exactly 110 preserved cases")
    if any(int(row.attrib[key]) for row in reports for key in ("errors", "failures", "skipped")):
        raise RuntimeError("The restored cumulative run did not pass every original case")
    return backend, raw


def run_support(backend, raw, output):
    source = CANONICAL.with_name(SUPPORT + ".java")
    target = backend / Path(JAVA).relative_to("backend").with_name(source.name)
    target.write_bytes(source.read_bytes())
    suite = f"{SUPPORT},Stage6BusinessBoundaryTest#aLateActionReachingTheServerWithACancelledLeaseCannotCommit"
    env = {**os.environ, "REVIEWER_REPAIR_OUTPUT": str(raw)}
    code, _ = maven(backend, suite, "test", env, output / "support-junit.log")
    if code:
        raise RuntimeError("The historical provenance and cancellation controls failed")
    from historical_projections import read
    assert read(raw / "pending-import.json")["expansions"]
    assert read(raw / "historical-read.json")["sources"]


def run_typed(backend, output):
    expected_source = ROOT / JAVA
    source = expected_source if expected_source.exists() else CANONICAL
    if source.read_bytes() != CANONICAL.read_bytes():
        raise RuntimeError("Restored historical Java source differs from the pinned canonical input")
    target = backend / Path(JAVA).relative_to("backend")
    if target.exists():
        if target.read_bytes() != source.read_bytes():
            raise RuntimeError("Historical Java fixture differs in the scratch checkout")
    else:
        target.write_bytes(source.read_bytes())
    contract = STAGE / "business-contract.json"
    env = {**os.environ, "STAGE6_HISTORICAL_MEASUREMENTS": str(output / "measurements.json"),
           "STAGE6_HISTORICAL_CONTRACT": str(contract)}
    code, stdout = maven(backend, SUITE, "test", env, output / "typed-junit.log")
    actual = [json.loads(line.removeprefix(PREFIX)) for line in stdout.splitlines() if line.startswith(PREFIX)]
    facts = {row["case"]: row for row in actual}
    if len(facts) != len(actual):
        raise RuntimeError("A historical method emitted more than one observation")
    report = backend / f"bootstart/target/surefire-reports/TEST-{SUITE}.xml"
    methods = {row.attrib["name"]: row for row in ET.parse(report).getroot().findall("testcase")}
    cases = next(row["capture"]["proof"]["state"]["cases"] for row in load(contract)["manifest"]["verification"]
                 if row["id"] == "STAGE6-REGRESSION-PROOF")
    assert methods.keys() == {row["case"] for row in cases.values()}
    assertions = []
    for ident, expected in cases.items():
        name = expected["case"]
        observed = facts.get(name)
        clean = not any(row.tag in {"failure", "error", "skipped"} or row.tag.startswith(("flaky", "rerun"))
                        for row in methods[name])
        assert clean == bool(observed), name
        if observed:
            assert observed["id"] == f"observed-{ident}" and observed["case"] == name
            assert observed["suite"] == SUITE and observed["fixture"] == JAVA
        assertions.append({"id": ident, "status": "PASSED" if observed else "BLOCKED",
                           "observationRefs": [observed["id"]] if observed else []})
    destination = Path(os.environ.get("STAGE6_CAPTURE_OUTPUT", output)).resolve()
    identity = {"runId": os.environ.get("STAGE6_RUN_ID", uuid.uuid4().hex),
                "sourceCommit": os.environ.get("STAGE6_SOURCE_SHA")}
    emit(destination / "state.json", {**identity, "observations": actual})
    emit(destination / "assertions.json", {**identity, "assertions": assertions})
    shutil.copyfile(report, destination / "junit.xml")
    print(f"{len(actual)}/{len(cases)} historical cases measured and matched; {len(cases)-len(actual)} still blocked")
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--original-only", action="store_true")
    args = parser.parse_args()
    output = args.output or Path(os.environ["STAGE6_CAPTURE_OUTPUT"]) / "history"
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    backend, raw = run_original(output)
    if args.original_only:
        return 0
    from historical_projections import measure
    run_support(backend, raw, output)
    values = measure(backend, raw, output)
    emit(output / "measurements.json", values)
    return run_typed(backend, output)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Historical assertions must be enabled")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
