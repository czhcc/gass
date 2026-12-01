"""Send a delayed real SDK Action reply after cancelling the owning request."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import threading


def approval_helpers():
    spec = importlib.util.spec_from_file_location("approval_recovery", Path(__file__).with_name("approval-recovery.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def exercise(java, jar, out):
    approval = approval_helpers()
    fixtures = approval.helpers()

    class DelayedAction(approval.LocalProtocols):
        def __init__(self):
            self.arrived = threading.Event()
            self.release = threading.Event()
            self.reply_attempted = threading.Event()
            self.proposal = {
                "targetId": "A", "expectedVersion": 1, "parameters": {}, "reason": "delayed cancel fixture",
            }
            super().__init__()

        def model_reply(self, query):
            names = {tool.get("function", {}).get("name") for tool in query.get("tools", [])}
            self.number += 1
            if "operate" in names:
                tool, arguments = "operate", {"goal": "Restore device A", "allowedActions": ["RESET_DEVICE"]}
            else:
                tool, arguments = "submit_reset_device", self.proposal
                assert tool in names, names
                self.arrived.set()
                assert self.release.wait(15), "late-action response was never released"
                self.reply_attempted.set()
            return {
                "id": f"cancel-{self.number}", "object": "chat.completion", "created": 1, "model": "fixture",
                "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                    "role": "assistant", "tool_calls": [{"id": f"late-{self.number}", "type": "function",
                                                       "function": {"name": tool, "arguments": json.dumps(arguments)}}],
                }}],
            }

    model = DelayedAction()
    product = None
    try:
        product = fixtures.Product(java, jar, out, 1)
        model_id = product.call("POST", "/models", {
            "name": "Local cancellation fixture", "baseUrl": model.origin + "/v1", "modelName": "fixture",
            "temperature": 0, "maxTokens": 1024, "timeoutSeconds": 20, "concurrency": 1,
        })["id"]
        run = fixtures.start_failed_device(product, fixtures.seed(product, model_id))
        product.step(run, "enqueue")
        with ThreadPoolExecutor(max_workers=1) as worker:
            advancing = worker.submit(product.step, run, "claim")
            try:
                assert model.arrived.wait(10), "The Action worker did not receive the SDK call"
                waiting = product.checkpoint(run)
                assert waiting["requests"][0]["status"] == "RUNNING"
                before, = product.rows("SELECT lease_sequence FROM simulation_agent_request WHERE run_id=?", (run,))[0]
                assert before > 0
                product.call("POST", f"/runs/{run}/stop", {})
            finally:
                model.release.set()
            assert model.reply_attempted.wait(5), "The fixture did not attempt the delayed Action response"
            advancing.result(20)
        ended = product.checkpoint(run)
        after, = product.rows("SELECT lease_sequence FROM simulation_agent_request WHERE run_id=?", (run,))[0]
        assert after is None and ended["requests"][0]["status"] == "CANCELLED"
        assert ended["requests"][0]["requestId"] == waiting["requests"][0]["requestId"]
        assert (ended["time"], ended["version"], ended["receipts"]) == (1, 1, waiting["receipts"])
        assert [row["action"] for row in ended["receipts"]] == ["FAIL_DEVICE"]
        assert ended["state"] == waiting["state"]
        return {"pid": product.process.pid, "offeredAction": "submit_reset_device", "proposal": model.proposal,
                "leaseBeforeStop": before, "leaseAfterStop": after, "beforeStop": waiting, "afterReply": ended}
    finally:
        if product is not None:
            product.close()
        model.release.set()
        model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    result = exercise(args.java, args.jar.resolve(strict=True), output)
    with (output / "cancel-lease.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print("Cancelled lease verified with a delayed SDK Action reply")
