"""Check the frozen empty legacy input at the actual isolated GASS entry points."""

import argparse
import importlib.util
import json
from pathlib import Path


def load_jvm_fixture():
    file = (Path(__file__).resolve().parents[2] / "docs/development/acceptance/stage-06/6a/fixtures/jvm-request-recovery.py")
    spec = importlib.util.spec_from_file_location("stage6_empty_jvm_fixture", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def probe(java, jar, work):
    product = load_jvm_fixture().Product(java, jar, work, 1)
    try:
        world = product.call("POST", "/worlds", {"name": "Frozen empty workbench input", "domainCode": "information",
                             "entityTypes": ["PERSON"], "relationTypes": [], "entities": [], "relations": [], "version": 0})
        model = product.call("POST", "/models/mock", {})
        prior = {path: product.call("GET", path) for path in ("/scenarios", "/runs")}
        scenario = {"name": "Empty legacy", "worldId": world["id"], "maxSteps": 3, "maxEvents": 30, "agents": [{
            "id": "reviewer", "name": "Reviewer", "goal": "View the frozen empty workbench", "modelId": model["id"],
            "allowedActions": [], "visibleEntityIds": [], "maxDecisions": 1}]}
        rejection = product.call("POST", "/scenarios", scenario, status=400)
        current = {path: product.call("GET", path) for path in prior}
        assert current == prior, "Rejected empty input created a scenario or run"
        assert world["entities"] == [] and world["relations"] == []
        assert "visibility" in rejection["message"].lower(), rejection
        return {"mode": "ACTUAL_EMPTY_INPUT_REPRODUCTION", "assertions": ["s6-11-observed", "s6-34-i18n-keyboard-and-errors"],
                "world": world, "scenarioRequest": scenario, "scenarioStatus": 400, "scenarioResponse": rejection,
                "scenarioCountBefore": len(prior["/scenarios"]), "scenarioCountAfter": len(current["/scenarios"]),
                "runCountBefore": len(prior["/runs"]), "runCountAfter": len(current["/runs"]),
                "productionRunCreated": False, "browserAssertionCompleted": False}
    finally:
        product.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    result = probe(args.java, args.jar.resolve(strict=True), folder)
    (folder / "empty-input.json").write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
