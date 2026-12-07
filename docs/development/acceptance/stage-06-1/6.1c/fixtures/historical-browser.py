import json
import os
from pathlib import Path
import sys

root = Path.cwd()
sys.path.insert(0, str(root / "review-fixtures/stage-06"))
from historical_projections import browser_history, run_product
from importlib.util import spec_from_file_location, module_from_spec
spec = spec_from_file_location("proof", root/"review-fixtures/stage-06/run-historical-proof.py")
proof = module_from_spec(spec)
spec.loader.exec_module(proof)
prior = root / "backend/target/stage61-6c/historical-verified"
out = root / "backend/target/stage61-6c/historical-with-browser"
out.mkdir()
backend = prior / "backend"
jar = backend / "bootstart/target/bootstart-0.0.1-SNAPSHOT.jar"
browser = os.environ.get("GASS_STAGE6_BROWSER")
built = root/"frontend/dist"
values = json.loads((prior/"measurements.json").read_text(encoding="utf-8"))
observed = {}
browser_history(observed, run_product(jar, out / "browser", "workbench-browser.py",
                                      "observations.json", "--closeout", "--browser", browser, "--dist", str(built)))
assert set(observed) == {"e2e-o-browser-task-and-approval", "e2e-o-sse-disconnect", "s6-38-sse-reconnect"}
values.update(observed)
proof.emit(out/"measurements.json", values)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.exit(proof.run_typed(backend, out))
