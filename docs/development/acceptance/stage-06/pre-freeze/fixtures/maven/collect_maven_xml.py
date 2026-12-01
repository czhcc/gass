"""Archive each fresh Surefire XML and expose one stable Stage Gate report."""

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def raw_reports(reactor):
    reports = []
    for directory, children, _ in os.walk(reactor):
        parent = Path(directory)
        if "target" in children:
            reports.extend((parent / "target/surefire-reports").glob("TEST-*.xml"))
        children[:] = [name for name in children if name not in {"target", ".git", "node_modules"}]
    return sorted(reports)


def collect(reactor, output, reports):
    if not reports:
        raise ValueError("Maven produced no Surefire XML")
    counts = Counter()
    seen_suites = set()
    inventory = []
    aggregate = ET.Element("testsuites")
    for original in reports:
        raw = original.read_bytes()
        suite = ET.fromstring(raw)
        name = suite.get("name")
        cases = suite.findall("testcase")
        failures = sum(bool(case.findall("failure")) for case in cases)
        errors = sum(bool(case.findall("error")) for case in cases)
        skipped = sum(bool(case.findall("skipped")) for case in cases)
        actual = (len(cases), failures, errors, skipped)
        reported = tuple(int(suite.get(key, 0)) for key in ("tests", "failures", "errors", "skipped"))
        if suite.tag != "testsuite" or not name or name in seen_suites or actual != reported:
            raise ValueError(f"Inconsistent or repeated suite: {original}")
        seen_suites.add(name)
        counts.update(dict(zip(("total", "failed", "errors", "skipped"), actual, strict=True)))
        relative = original.relative_to(reactor)
        archived = output / "maven-original-xml" / relative
        archived.parent.mkdir(parents=True, exist_ok=True)
        with archived.open("xb") as target:
            target.write(raw)
        inventory.append({"reactorRelativePath": relative.as_posix(), "suite": name,
                          "archiveRelativePath": archived.relative_to(output).as_posix(),
                          "sha256": hashlib.sha256(raw).hexdigest(), "testCases": len(cases)})
        aggregate.append(suite)
    report = output / "maven-junit.xml"
    with report.open("xb") as stream:
        ET.ElementTree(aggregate).write(stream, encoding="utf-8", xml_declaration=True)
    ledger = {
        "sourceCommit": os.environ["STAGE6_SOURCE_SHA"],
        "runId": os.environ["STAGE6_RUN_ID"],
        "testCounts": {**counts, "suites": len(seen_suites)},
        "aggregateSha256": hashlib.sha256(report.read_bytes()).hexdigest(),
        "rawReports": inventory,
    }
    with (output / "maven-junit-inventory.json").open("x", encoding="utf-8") as stream:
        json.dump(ledger, stream, indent=2)
        stream.write("\n")


def main():
    reactor = Path.cwd()
    output = Path(os.environ["STAGE6_CAPTURE_OUTPUT"]).resolve()
    reports = raw_reports(reactor)
    if sys.argv[1:] == ["preflight"]:
        if reports or (output / "maven-junit.xml").exists() or (output / "maven-original-xml").exists():
            raise ValueError("Maven capture requires a clean checkout and a fresh evidence directory")
    elif sys.argv[1:] == ["collect"]:
        collect(reactor, output, reports)
    else:
        raise ValueError("expected preflight or collect")


if __name__ == "__main__":
    main()
