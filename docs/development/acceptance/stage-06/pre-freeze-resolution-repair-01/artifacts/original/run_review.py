from pathlib import Path
import os, shutil, subprocess, json, sys
from datetime import datetime

ROOT = Path(__file__).parent
REPO = Path(r"D:\myprog\idea_21\gass")
PYTHON = sys.executable
JAVA = r"D:\j2ee\jdk-21\bin\java.exe"
MVN = r"D:\opentools\apache\maven\apache-maven-3.9.16\bin\mvn.cmd"
SETTINGS = r"C:\Users\czhcc\.m2\settings.xml"
PNPM = r"C:\Users\czhcc\AppData\Local\node\corepack\v1\pnpm\11.25.0\bin\pnpm.mjs"
STORE = ROOT/"pnpm-review-store"
NODE = shutil.which("node")
GIT = ["git","-c",f"safe.directory={REPO.as_posix()}","-c","core.quotepath=false"]

def now():
    return datetime.now().astimezone().isoformat()

def write(path, data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

def capture(name, cwd, commands, env=None):
    steps = []
    started = now()
    log = ROOT / f"{name}.log"
    with log.open("wb") as out:
        for args in commands:
            args = [str(arg) for arg in args]
            out.write(("$ "+subprocess.list2cmdline(args)+"\n").encode("utf-8"))
            out.flush()
            proc = subprocess.run(args,cwd=cwd,env=env,stdout=out,stderr=subprocess.STDOUT)
            steps.append({"argv":args,"exitCode":proc.returncode})
    code = next((s["exitCode"] for s in steps if s["exitCode"]),0)
    write(ROOT/f"{name}-meta.json",{"started":started,"ended":now(),"exitCode":code,"cwd":str(cwd),"steps":steps})
    print(name, code, flush=True)
    return code

def maven(version, name, *args):
    wd = ROOT / version / "backend"
    options = dict(os.environ, JAVA_HOME=str(Path(JAVA).parents[1]), STUDIO_MODEL_KEY_FILE=str(ROOT/version/"isolated-test.key"))
    return capture(f"{version}-{name}",wd,[[MVN,"-B","-o","-s",SETTINGS,*args]],options)

def backend():
    for label in ("baseline","candidate"):
        maven(label,"maven","test")
    maven("candidate","format","-pl","app,bootstart","spotless:check")
    capture("candidate-gate-tests",ROOT/"candidate",[[PYTHON,"-m","unittest","discover","-s","scripts/acceptance","-p","test_stage_gate.py"]])

def frontend():
    for label in ("baseline","candidate"):
        cwd = ROOT / label / "frontend"
        env = dict(os.environ, CI="true")
        for name, args in (
            ("install",["install","--frozen-lockfile","--offline",f"--store-dir={STORE}"]),
            ("test",["test","--reporter=default","--reporter=junit",f"--outputFile.junit={ROOT/ (label+'-vitest.xml')}"]),
            ("build",["build"]),
        ):
            capture(f"{label}-pnpm-retry-{name}",cwd,[[NODE,PNPM,*args]],env)

def inputs():
    base = "2aa1f0b2344393304ca966b64f42669658ea12dd"
    candidate = "bc16eafe3e8a058310689cff88786e1fb55ab979"
    capture("input",REPO,[GIT+args for args in (["status","--short"],["branch","--show-current"],["rev-parse","HEAD",base,candidate],["merge-base","--is-ancestor",base,candidate])])
    capture("static",REPO,[GIT+["diff",*flags,base,candidate,*paths] for flags,paths in (
        (["--stat"],[]),(["--name-status"],[]),([],["--","backend","frontend","docs","scripts"]),(["--check"],[]),
    )])
    for label in ("baseline","candidate"):
        capture(f"{label}-env",ROOT/label,[[JAVA,"-version"],[MVN,"-version"],[NODE,"--version"],[NODE,PNPM,"--version"],[PYTHON,"--version"]],dict(os.environ,JAVA_HOME=str(Path(JAVA).parents[1])))

if __name__ == "__main__":
    {"backend":backend,"frontend":frontend,"inputs":inputs}[sys.argv[1]]()




