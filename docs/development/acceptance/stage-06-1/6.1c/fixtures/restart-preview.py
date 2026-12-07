"""Drive one genuine device fault window while a Chromium page remains mounted."""
from concurrent.futures import ThreadPoolExecutor
import http.cookiejar
import importlib.util
import json
import os
from pathlib import Path
import secrets
import subprocess
from threading import Event
import time
from urllib.error import URLError
import urllib.request

root = Path.cwd()
work = root / "backend/target/stage61-6c" / os.environ.get("GASS_61C_RESTART_RUN", "browser-restart")
work.mkdir(parents=True)
spec = importlib.util.spec_from_file_location("device", root / "review-fixtures/stage-06/device-closed-loop.py")
device = importlib.util.module_from_spec(spec)
spec.loader.exec_module(device)
protocol = device.Protocol()
provider = work / "provider.json"
provider.write_text(json.dumps(protocol.config()), encoding="utf-8")
port, frontend = 18465, "http://127.0.0.1:5182"
service = f"http://127.0.0.1:{port}"
password = secrets.token_urlsafe(18)
operator = device.AUTHORITY["operator"]
(work / "access.local.txt").write_text(f"URL {frontend}\nUsername {operator}\nPassword {password}\n", encoding="utf-8")
database = work / "recovery.db"
jar = root / "backend/bootstart/target/bootstart-0.0.1-SNAPSHOT.jar"
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

def spawn(args, log, cwd=work, env=None):
    with (work / log).open("wb") as trace:
        return subprocess.Popen(args, cwd=cwd, env=env, stdout=trace, stderr=subprocess.STDOUT, creationflags=flags)

def make_product(index):
    product = device.JVM.Product.__new__(device.JVM.Product)
    product.database, product.work, product.address = database, work, service
    product.client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    product.process = spawn([str(Path(os.environ["JAVA_HOME"]) / "bin/java.exe"), "-jar", str(jar),
        "--server.address=127.0.0.1", f"--server.port={port}", "--spring.datasource.url=jdbc:sqlite:"+database.as_posix()],
        f"jvm-{index}.log", env={**os.environ, "STUDIO_ADMIN_PASSWORD": password,
                                    "STUDIO_KNOWLEDGE_PROVIDER_CONFIG": str(provider)})
    for _ in range(160):
        try:
            product.call("POST", "/auth/login", {"username": "admin", "password": password})
            with device.sqlite3.connect(database) as db:
                db.execute("INSERT OR IGNORE INTO user_account(username,password_hash) SELECT ?,password_hash "
                           "FROM user_account WHERE username='admin'", (operator,))
            product.call("POST", "/auth/login", {"username": operator, "password": password})
            return product
        except (OSError, AssertionError):
            if product.process.poll() is not None:
                raise
            time.sleep(.25)
    product.close()
    raise RuntimeError("The preview JVM did not start")

def save(name, value):
    dest = work / name
    temp = dest.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    temp.replace(dest)

def await_file(name):
    expiry = time.monotonic()+180
    while not (work / name).exists() and time.monotonic() < expiry:
        time.sleep(.15)
    assert (work / name).exists(), name

first = second = preview = None
try:
    first = make_product(1)
    options = {"configFile": False, "build": {"outDir": str(root/"frontend/dist")},
               "preview": {"host": "127.0.0.1", "port": 5182, "strictPort": True, "proxy": {"/api": service}}}
    preview = spawn(["node", "--input-type=module", "-e", "import {preview} from 'vite'; await preview("+json.dumps(options)+");"],
                    "frontend.log", root/"frontend")
    scenes = device.seed(first, protocol)
    parent = device.start(first, scenes["active"])
    _, candidate = device.wait_for_approval(first, parent, protocol)
    before_branch, cut = device.approve(first, parent, candidate)
    run = device.fork(first, parent, cut, "Chromium same-run JVM recovery")
    save("runs.json", {"frontend": frontend, "device": {"parent": run, "operator": operator}})
    await_file("browser-connected")
    protocol.reached, protocol.wait_after_action = Event(), Event()
    device.activation_script(protocol, first, run)
    with ThreadPoolExecutor(max_workers=1) as pool:
        command = pool.submit(first.step, run, "chromium-crash-after-activation")
        try:
            assert protocol.reached.wait(20)
            crash = device.checkpoint(first, run, "activated")
            assert crash["requests"][0]["status"] == "RUNNING"
            before_queue = first.call("GET", f"/runs/{run}/scheduling")["work"]
            identity = database.stat()
            save("action-committed.json", {"sequence": crash["events"][-1]["sequence"]})
            await_file("browser-pinned")
            first.close()
            save("jvm-exited.json", {"pid": first.process.pid, "exitCode": first.process.returncode})
        finally:
            protocol.wait_after_action.set()
        try:
            command.result(timeout=12)
            raise AssertionError("The interrupted request returned normally")
        except (OSError, URLError):
            pass
    protocol.commands.clear()
    protocol.wait_after_action = None
    await_file("browser-observed-disconnect")
    second = make_product(2)
    assert second.process.pid != first.process.pid
    reopened = device.checkpoint(second, run, "activated")
    assert reopened["receipts"] == crash["receipts"]
    assert reopened["state"] == crash["state"]
    assert second.call("GET", f"/runs/{run}/scheduling")["work"] == before_queue
    reopened_id = database.stat()
    assert (reopened_id.st_dev,reopened_id.st_ino) == (identity.st_dev,identity.st_ino)
    save("jvm-reopened.json", {"pid": second.process.pid, "run": run})
    await_file("browser-reauthenticated")
    protocol.script(second, run, "resume after committed activation",
                    [("generate_response", {"response": device.APPROVAL.REPORT})])
    device.settling(second, run, "6.1c-same-chromium-recovery", lambda:
                    second.call("GET", f"/runs/{run}/reasoning-requests")[0]["status"] == "COMPLETED")
    final = device.evaluate(second, run, protocol, "protected")
    assert [r["action"] for r in final["receipts"]] == [device.ACTIVATION,"SETTLE_C","RESTORE_C"]
    save("restart-http-sqlite.json", {"run": run, "firstJvm": first.process.pid, "secondJvm": second.process.pid,
        "sqlite": {"device": identity.st_dev,"inode": identity.st_ino}, "queueAtBothPoints": before_queue,
        "crash": crash, "reopened": reopened, "final": final, "parentUnchanged": second.checkpoint(parent)==before_branch})
    await_file("browser-recovered")
finally:
    if preview and preview.poll() is None:
        preview.terminate()
    for product in (first, second):
        if product:
            product.close()
    protocol.close()
