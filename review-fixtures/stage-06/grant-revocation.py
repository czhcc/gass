"""Check that resumption and historical branches respect live read authorization."""

import argparse
import importlib.util
import json
import os
from pathlib import Path


def load_helper():
    spec = importlib.util.spec_from_file_location("approval_recovery", Path(__file__).with_name("approval-recovery.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def grant_ids(product, run, role):
    agents = product.call("GET", f"/runs/{run}/agents")
    return next(agent["visibleEntityIds"] for agent in agents if agent["id"] == role)


def exercise(java, jar, output):
    approval = load_helper()
    fixtures = approval.helpers()

    class Protocol(approval.LocalProtocols):
        def model_reply(self, query):
            if self.phase < 5:
                return super().model_reply(query)
            phase = self.phase
            self.phase += 1
            self.number += 1
            if phase == 5:
                tool, arguments = "reader", {"goal": "Read the currently authorized run graph"}
            elif phase == 6:
                tool, arguments = "graph_query", {"tool": "graph_subgraph", "arguments": {}}
            elif phase == 7:
                tool, arguments = "submit_reset_device", {
                    "targetId": self.hidden, "expectedVersion": 2, "parameters": {}, "reason": "revoked fixture",
                }
            elif phase == 8:
                tool, arguments = None, None
                self.rejected_feedback = [
                    message["content"] for message in query["messages"]
                    if message.get("role") == "tool" and message.get("content") is not None
                ]
            else:
                tool, arguments = "generate_response", {"response": approval.REPORT}
            message = {"role": "assistant"}
            if tool:
                message["tool_calls"] = [{"id": f"revoked-{self.number}", "type": "function",
                                          "function": {"name": tool, "arguments": json.dumps(arguments)}}]
            else:
                message["content"] = "Read performed within the current grant"
            return {"id": f"revoked-{self.number}", "object": "chat.completion", "created": 1, "model": "local",
                    "choices": [{"index": 0, "finish_reason": "tool_calls" if tool else "stop", "message": message}]}

    protocol = Protocol()
    product = None
    try:
        config = output / "provider.json"
        config.write_text(json.dumps(protocol.config()), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config)
        product = fixtures.Product(java, jar, output, 1)
        scenario = approval.seed_approval(product, protocol, fixtures)
        run = fixtures.start_failed_device(product, scenario)
        protocol.phase, protocol.run, protocol.product = 0, run, product
        product.step(run, "enqueue")
        product.step(run, "await approval")
        pending = product.checkpoint(run)
        candidate = approval.single_event(pending, "KNOWLEDGE_APPROVAL_REQUESTED")["payload"]["candidateId"]
        product.call("POST", f"/runs/{run}/knowledge/imports", {"candidateId": candidate})
        imported = product.checkpoint(run)
        event = approval.single_event(imported, "WORLD_EXPANDED")
        outside = next(entity["id"] for entity in imported["state"] if entity["id"] != "A")
        protocol.hidden = outside
        child = product.call("POST", f"/runs/{run}/fork", {"sequence": event["sequence"],
                             "label": "before revocation"}, key="grant-fork")["id"]
        parent_grant = grant_ids(product, run, "reader")
        child_grant = grant_ids(product, child, "reader")
        assert outside in parent_grant and child_grant == parent_grant
        revoke = product.call("POST", f"/runs/{run}/knowledge/grants/revoke", {"roleId": "reader", "objectId": outside})
        parent_after_grant = grant_ids(product, run, "reader")
        assert parent_after_grant == ["A"]
        assert grant_ids(product, child, "reader") == child_grant
        protocol.phase = 5
        product.step(run, "await approval")
        after = product.checkpoint(run)
        query = approval.single_event(after, "GRAPH_QUERY_RESULT")
        assert query["payload"]["scopeIds"] == ["A"], query
        assert outside not in json.dumps(query["payload"]["result"])
        feedback = json.dumps(protocol.rejected_feedback).lower()
        assert "not found" in feedback or "not available" in feedback or "unknown tool" in feedback, feedback
        assert after["receipts"] == imported["receipts"]
        assert (after["time"], after["version"]) == (imported["time"], imported["version"])
        assert after["requests"][0]["status"] == "COMPLETED"
        assert (after["requests"][0]["coverageRevision"] == revoke["eventSequence"])
        child_state = product.checkpoint(child)
        assert child_state["version"] == 2 and child_state["time"] == 1
        assert outside in [entity["id"] for entity in child_state["state"]]
        assert all(event["eventType"] not in {"MODEL_REQUESTED", "ACTION_ACCEPTED"} for event in child_state["events"])
        return {"importedParent": imported, "resumedParent": after, "child": child_state,
                "parentGrantBeforeRevoke": parent_grant, "parentGrantAfterRevoke": parent_after_grant,
                "childGrant": child_grant, "rejectedToolResponse": protocol.rejected_feedback}
    finally:
        if product is not None:
            product.close()
        protocol.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    result = exercise(args.java, args.jar.resolve(strict=True), output)
    with (output / "grant-revocation.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print("Live grant revocation and historical fork authority verified")
