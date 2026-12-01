from http_fixture import ROOT, JAVA, now, save
import subprocess
import xml.etree.ElementTree as ET

for version, pkg in (("baseline", "com.trs.simulation.evidence"), ("candidate", "com.trs.simulation.evidence")):
    cwd = ROOT / version
    reports = cwd / "backend" / "bootstart" / "target" / "surefire-reports"
    report = ET.parse(sorted(reports.glob("TEST-*.xml"))[0])
    cp = report.find("./properties/property[@name='java.class.path']").get("value").replace("\\", "/")
    argfile = cwd / "evidence-fixture-arguments.txt"
    args = ["-cp", cp, (ROOT / "EvidenceFixture.java").as_posix(), pkg, "candidate"]
    argfile.write_text("\n".join('"' + a + '"' for a in args), encoding="utf-8")
    start = now()
    command = [JAVA, "@" + str(argfile)]
    with (ROOT / f"{version}-evidence-retry.log").open("wb") as log:
        result = subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
    save(ROOT / f"{version}-evidence-retry-meta.json", {"started": start, "ended": now(), "cwd": str(cwd),
                                                 "command": command, "exitCode": result.returncode})
    print((ROOT / f"{version}-evidence-retry.log").read_text())
    result.check_returncode()

