"""Exercise the reactor direction and the historical knowledge cycle check."""

import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET


ROOT = Path.cwd()
NAMESPACE = {"m": "http://maven.apache.org/POM/4.0.0"}
MODULES = ("common", "app", "bootstart")
EXPECTED = {"common": set(), "app": {"common"}, "bootstart": {"app"}}


def check(source):
    actual = {}
    for name in MODULES:
        pom = ET.parse(source / "backend" / name / "pom.xml")
        actual[name] = {artifact for dep in pom.findall("m:dependencies/m:dependency", NAMESPACE)
                        if dep.findtext("m:groupId", namespaces=NAMESPACE) == "com.trs"
                        and (artifact := dep.findtext("m:artifactId", namespaces=NAMESPACE)) in MODULES}
    if actual != EXPECTED:
        raise ValueError("reactor module direction changed")
    classes = {name: (source / "backend" / name / "target/classes").resolve(strict=True) for name in MODULES}
    classpath = os.pathsep.join(str(path) for path in classes.values())
    compiled = {}
    jdeps = os.environ.get("GASS_REVIEW_JDEPS", "jdeps")
    for module, path in classes.items():
        result = subprocess.run([jdeps, "-summary", "--ignore-missing-deps", "--class-path", classpath, str(path)],
                                check=True, capture_output=True)
        lines = result.stdout.decode(errors="replace").splitlines()
        referenced = {line.partition(" -> ")[2].replace("\\", "/") for line in lines}
        compiled[module] = {name for name, target in classes.items() if target.as_posix() in referenced}
    if compiled != EXPECTED:
        raise ValueError("compiled Java module direction differs from the reactor contract")
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "scripts/acceptance",
                    "-p", "test_stage5_architecture.py"], cwd=source, check=True)
    return {module: sorted(dependencies) for module, dependencies in compiled.items()}


actual = check(ROOT)
print(json.dumps(actual))
if "STAGE6_CAPTURE_OUTPUT" in os.environ:
    directory = Path(os.environ["STAGE6_CAPTURE_OUTPUT"])
    report = {"runId": os.environ["STAGE6_RUN_ID"], "sourceCommit": os.environ["STAGE6_SOURCE_SHA"],
              "dependencyGraph": actual, "assertions": [
                  {"id": "g-03-observed", "status": "PASSED"},
                  {"id": "stage05-001-observed", "status": "PASSED"},
              ]}
    with (directory / "assertions.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
