"""Resolve frozen historical sources by digest before placing independent overlays."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[5]
DOCS = ROOT / "docs/development"
MANIFEST = DOCS / "acceptance/stage-06/check-manifest.draft.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def definitions():
    draft = json.loads(MANIFEST.read_bytes())
    return [row for row in draft["verification"] if row["id"] == "OBJECTIVE-ALERT"
            or row["id"].startswith(("STAGE2-", "STAGE3-", "STAGE4-", "STAGE5-"))]


def find_sources(names):
    wanted = {Path(name).name for name in names}
    paths = {name: [] for name in wanted}
    for path in DOCS.rglob("*.java"):
        if "stage-06" in path.parts or "stage-06-gate" in path.parts:
            continue
        suffix = path.name.partition("-")[2] if path.name.startswith("EV-") else ""
        basename = suffix.partition("-")[2] if suffix else path.name
        if basename in wanted:
            paths[basename].append(path)
    return {key: sorted(rows, key=lambda file: ("closeout" not in file.parts, file.as_posix()))
            for key, rows in paths.items()}


def junit_reports(suites):
    reports = {name: [] for name in suites}
    for path in DOCS.rglob("*.xml"):
        if "stage-06" in path.parts or "stage-06-gate" in path.parts:
            continue
        try:
            suite = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for node in suite.iter("testsuite"):
            name = node.get("name")
            if name in reports:
                cases = {case.get("name") for case in node.findall("testcase")
                         if all(case.find(tag) is None for tag in ("skipped", "failure", "error"))}
                reports[name].append((cases, path))
    return reports


def bind(checkout, selected):
    lookup = find_sources(key for row in selected for key in row["capture"]["fixtures"])
    reports = junit_reports(key for row in selected for key in row["capture"]["suites"])
    verified = []
    for row in selected:
        bound = {}
        for target, checksum in row["capture"]["fixtures"].items():
            path = next((path for path in lookup[Path(target).name] if digest(path) == checksum), None)
            if path is None:
                raise ValueError(f"missing original fixture for {row['id']}: {target}")
            bound[target] = {"source": path.relative_to(ROOT).as_posix(), "sha256": checksum}
            if checkout is not None:
                dest = (checkout / target).resolve()
                if not dest.is_relative_to(checkout) or not dest.is_relative_to(checkout / "backend"):
                    raise ValueError("fixture target is outside the isolated backend")
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    raise ValueError(f"fixture overlay would overwrite {target}")
                with path.open("rb") as original, dest.open("xb") as stream:
                    shutil.copyfileobj(original, stream)
        suites = {}
        for suite, methods in row["capture"]["suites"].items():
            path = next((path for cases, path in reports[suite] if set(methods) <= cases), None)
            suites[suite] = {"methods": methods, "historicalReport": path.relative_to(ROOT).as_posix() if path else None,
                             "reportSha256": digest(path) if path else None}
        verified.append({"id": row["id"], "argv": row["capture"]["argv"], "cwd": row["capture"]["cwd"],
                         "target": row["target"], "outputs": row["capture"]["outputs"],
                         "fixtures": bound, "suites": suites})
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verification", help="optional historical verification ID")
    parser.add_argument("--isolated-checkout", type=Path)
    args = parser.parse_args()
    if args.isolated_checkout and not args.verification:
        parser.error("select one verification per isolated overlay")
    checkout = args.isolated_checkout.resolve(strict=True) if args.isolated_checkout else None
    if checkout and (checkout == ROOT or not (checkout / ".git").is_dir()):
        parser.error("the overlay requires a separate Git checkout")
    selected = [row for row in definitions() if not args.verification or row["id"] == args.verification]
    if not selected:
        parser.error("unknown historical verification")
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"draftSha256": digest(MANIFEST), "verifications": bind(checkout, selected)},
                  stream, indent=2, ensure_ascii=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
