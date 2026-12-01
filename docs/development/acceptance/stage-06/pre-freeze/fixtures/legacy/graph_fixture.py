from http_fixture import ROOT, JAVA, now, save
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

for version, pkg in (("baseline", "com.trs.simulation.graph"), ("candidate", "com.trs.simulation.graph")):
    cwd = ROOT / version
    reports = cwd / "backend" / "bootstart" / "target" / "surefire-reports"
    root = ET.parse(sorted(reports.glob("TEST-*.xml"))[0])
    cp = root.find("./properties/property[@name='java.class.path']").get("value").replace("\\", "/")
    args = ["-cp", cp, (ROOT / "GraphFixture.java").as_posix(), pkg]
    argfile = cwd / "graph-fixture-arguments.txt"
    argfile.write_text("\n".join('"' + a + '"' for a in args), encoding="utf-8")
    started = now()
    with (ROOT / f"{version}-graph.log").open("wb") as log:
        result = subprocess.run([JAVA, "@" + str(argfile)], cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
    save(ROOT / f"{version}-graph-meta.json", {"started": started, "ended": now(), "cwd": str(cwd),
            "command": [JAVA, "@" + str(argfile)], "exitCode": result.returncode})
    print((ROOT / f"{version}-graph.log").read_text())
    result.check_returncode()

