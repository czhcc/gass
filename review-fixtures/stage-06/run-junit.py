"""Execute only the Stage 6A reviewer suites and bind their real JUnit rows."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

STAGE = Path("docs/development/acceptance/stage-06")
PROFILES = {"request": "STAGE6-REQUEST", "authority": "STAGE6-AUTHORITY"}

# These rows have concrete JUnit observations, but this batch lacks some of the
# frozen cross-run, fault or threshold observations needed for the whole row.
UNRESOLVED = {
    "request": {
        "s6-02-observed", "s6-14-observed", "s6-15-observed", "s6-17-observed",
        "s6-18-observed", "s6-19-observed", "s6-20-observed", "s6-21-observed",
        "s6-22-observed", "s6-23-observed",
    },
    "authority": {"s6-17-observed", "s6-22-observed"},
}


def main():
    selection = sys.argv[1]
    profile_id = PROFILES[selection]
    manifest = json.loads((STAGE / "business-contract.json").read_bytes())["manifest"]
    definition = next(row["capture"] for row in manifest["verification"] if row["id"] == profile_id)
    suite, methods = next(iter(definition["suites"].items()))
    report = Path("backend/bootstart/target/surefire-reports") / f"TEST-{suite}.xml"
    output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"]).resolve(strict=True)
    maven = os.environ.get("GASS_STAGE6_MAVEN") or shutil.which("mvn")
    if not maven:
        raise RuntimeError("Maven is not available")
    extra = json.loads(os.environ.get("GASS_STAGE6_MAVEN_ARGS", "[]"))
    started = time.time_ns()
    result = subprocess.run(
        [maven, "-B", *extra, "-f", "backend/pom.xml", "-pl", "bootstart", "-am",
         f"-Dtest={suite}", "-Dsurefire.failIfNoSpecifiedTests=false", "test"],
        check=False,
    )
    if result.returncode:
        return result.returncode
    if report.stat().st_mtime_ns < started:
        raise ValueError("JUnit report predates the current command")
    xml = ET.parse(report).getroot()
    rows = xml.findall("testcase")
    assert xml.get("name") == suite
    assert sorted(row.attrib["name"] for row in rows) == sorted(methods)
    assert all(not any(child.tag in {"failure", "error", "skipped"} or child.tag.startswith(("flaky", "rerun"))
                       for child in row) for row in rows)
    shutil.copyfile(report, output / "junit.xml")

    assertions = []
    for method in sorted(methods):
        ident = method.removeprefix("checks_").replace("_", "-")
        assertions.append({
            "id": ident,
            "status": "BLOCKED" if ident in UNRESOLVED[selection] else "PASSED",
            "suite": suite,
            "case": method,
            "junit": "PASSED",
        })
    with (output / "assertions.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump({"runId": os.environ["STAGE6_RUN_ID"], "sourceCommit": os.environ["STAGE6_SOURCE_SHA"],
                   "assertions": assertions}, stream, indent=2)
        stream.write("\n")
    print(f"{profile_id}: {len(rows)} JUnit cases passed; {len(UNRESOLVED[selection])} frozen assertions remain incomplete")
    return 2 if UNRESOLVED[selection] else 0


if __name__ == "__main__":
    sys.exit(main())
