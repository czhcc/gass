"""Check an unchanged one-cent bank workflow and re-import through the real HTTP application."""

import argparse
import json
import os
from pathlib import Path

from importlib.util import module_from_spec, spec_from_file_location


def helpers():
    spec = spec_from_file_location("settled_approval", Path(__file__).with_name("approval-recovery.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(java, jar, output):
    approval = helpers()
    provider = "stage6-bank-compatibility-readonly"

    class Bank(approval.LocalProtocols):
        def mcp_reply(self, query):
            method = query["method"]
            self.mcp.append({"method": method, "arguments": query.get("params", {}).get("arguments")})
            if method == "notifications/initialized":
                return None
            if method == "initialize":
                result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}}
            elif method == "tools/list":
                result = {"tools": [{"name": "lookup_balance", "annotations": {"readOnlyHint": True}}]}
            else:
                assert method == "tools/call" and query["params"] == {
                    "name": "lookup_balance", "arguments": {"selector": "legacy-C", "depth": 0, "limit": 1}}
                result = {"structuredContent": {"sourceVersion": "stage6-bank-r1", "fetchedAt": "2026-01-01T00:00:00Z",
                          "coverage": {"queryScope": "single account", "completeness": "PARTIAL",
                                       "truncated": False, "hasMore": False},
                          "entities": [{"externalId": "legacy-C", "type": "account", "name": "Bank compatibility C",
                                        "properties": {"amount": 5000, "currency": "CNY"}}], "relations": []}}
            return {"jsonrpc": "2.0", "id": query["id"], "result": result}

    config = output / "provider.json"
    protocol = Bank()
    product = None
    try:
        config.write_text(json.dumps({"sources": [{"providerCode": provider, "endpoint": protocol.origin + "/mcp",
                                                   "readOnlyTools": {"GET_ENTITY": "lookup_balance"},
                                                   "timeoutMilliseconds": 3000, "maximumBytes": 262144}]}), encoding="utf-8")
        os.environ["STUDIO_KNOWLEDGE_PROVIDER_CONFIG"] = str(config)
        product = approval.helpers().Product(java, jar, output, 1)
        model = product.call("POST", "/models/mock", {})["id"]
        world = product.call("POST", "/examples/bank-transfer", {})["id"]
        scene = product.call("POST", "/scenarios", {
            "name": "One cent and external provenance", "worldId": world, "maxSteps": 5, "maxEvents": 150,
            "agents": [{"id": "bank", "name": "Bank role", "goal": "Check balances", "modelId": model,
                        "visibleEntityIds": ["account_a", "account_b"], "allowedActions": ["TRANSFER"], "maxDecisions": 5}],
            "expansionPolicy": {"operators": ["admin"], "maxCalls": 5, "maxDepth": 1, "maxEntitiesPerCall": 5,
                                "maxRelationsPerCall": 10, "maxTotalImported": 10, "sources": {provider: {
                "initialIdentities": {"entities": {}, "relations": {}},
                "readersByExternalId": {"legacy-C": ["bank"]}, "actionRolesByExternalId": {"legacy-C": ["bank"]},
                "mapping": {"providerCode": provider, "revision": 1, "relations": {}, "entities": {
                    "account": {"internalType": "BANK_ACCOUNT", "fields": {
                        "amount": {"internalName": "balanceMinor", "unit": "INTEGER"},
                        "currency": {"internalName": "currency", "unit": "VALUE"}}}}}}}}})["id"]
        run = product.call("POST", f"/scenarios/{scene}/runs", {})["id"]
        route = f"/runs/{run}"
        def ingest():
            candidate = product.call("POST", route + "/knowledge/query", {
                "providerCode": provider, "query": {"operation": "GET_ENTITY", "selector": "legacy-C", "depth": 0, "limit": 1}})
            return product.call("POST", route + "/knowledge/imports", {"candidateId": candidate["id"]})
        import_receipt = ingest()
        initial = product.checkpoint(run)
        c = next(item["id"] for item in initial["state"] if item["name"] == "Bank compatibility C")
        def amounts(frame):
            return {item["id"]: item["properties"]["balanceMinor"] for item in frame["state"]
                    if item["type"] == "BANK_ACCOUNT" and item["properties"]["currency"] == "CNY"}
        debit = {"agentId": "bank", "expectedVersion": initial["version"], "decision": {
            "actionType": "TRANSFER", "targetKind": "ENTITY", "targetId": "account_a", "reason": "One cent",
            "parameters": {"sourceId": c, "amount": "0.01", "currency": "CNY"}}}
        result = product.call("POST", route + "/actions", debit, key="one-cent")
        assert product.call("POST", route + "/actions", debit, key="one-cent") == result
        changed = product.checkpoint(run)
        expected = amounts(initial)
        assert expected[c] == 5000
        expected[c] -= 1
        expected["account_a"] += 1
        assert amounts(changed) == expected and sum(expected.values()) == sum(amounts(initial).values())
        assert len(changed["receipts"]) == 1 and changed["version"] == initial["version"] + 1
        source = product.call("GET", route + f"/knowledge/provenance?objectId={c}")
        assert {row["origin"] for row in source} == {"SIMULATED", "EXTERNAL"}
        repeated = ingest()
        assert not repeated["changed"] and c in repeated["conflicts"]
        after = product.checkpoint(run)
        assert amounts(after) == expected and after["version"] == changed["version"]
        assert after["receipts"] == changed["receipts"] and after["time"] == initial["time"]
        assert product.call("GET", route + f"/knowledge/provenance?objectId={c}") == source
        assert len([row for row in protocol.mcp if row["method"] == "tools/call"]) == 2 and protocol.phase == 0
        return {"before": initial, "transfer": changed, "afterReimport": after, "firstImport": import_receipt,
                "reimport": repeated, "sources": source, "readOnlyMcp": protocol.mcp}
    finally:
        if product:
            product.close()
        protocol.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", required=True)
    parser.add_argument("--jar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    observations = check(args.java, args.jar.resolve(strict=True), output)
    (output / "bank-observations.json").write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
