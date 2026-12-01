"""Compare current-stage traces while preserving the Stage 2 audit assertions."""

import json
import os
from pathlib import Path

from http_fixture import ROOT, compare, normalize, save


ACTION_EVENTS = {"ACTION_PROPOSED", "ACTION_ACCEPTED", "ACTION_REJECTED", "WORLD_STATE_CHANGED", "ACTION_TASK_RECEIPT"}
DEFAULT_QUERY = {"entityId": "", "depth": 2, "offset": 0, "limit": 50}


def validate_trace(traces):
    verified = []
    for phase, trace in traces.items():
        actions = {}
        for row in trace["/events"]:
            payload = row["payload"]
            kind = row["eventType"]
            if "effectiveArguments" in payload or kind == "GRAPH_QUERY_RESULT":
                if (kind != "GRAPH_QUERY_RESULT" or payload["tool"] != "graph_subgraph"
                        or payload["arguments"] != {} or payload["effectiveArguments"] != DEFAULT_QUERY
                        or payload["result"]["offset"] != 0 or payload["result"]["limit"] != 50):
                    raise ValueError(f"actual graph query arguments differ for {phase}")
                verified.append({"phase": phase, "sequence": row["sequence"],
                                 "arguments": payload["arguments"], "effectiveArguments": payload["effectiveArguments"]})
            if kind in ACTION_EVENTS:
                if (payload["runId"] != row["runId"] or payload["actorId"] != row["agentId"]
                        or payload["actionOrigin"] not in {"AGENT_ACTION", "USER_INTERVENTION"}
                        or not payload["commandId"] or not isinstance(payload["relatedIds"], list)):
                    raise ValueError(f"actual action audit identity differs for {phase}")
                identity = tuple(payload[field] for field in
                                 ("runId", "commandId", "actionOrigin", "actorId", "inputVersion", "outputVersion"))
                if actions.setdefault(payload["actionRunId"], identity) != identity:
                    raise ValueError(f"action identity changed within {phase}")
                if (kind == "WORLD_STATE_CHANGED" and
                        (payload["evidence"] != "SIMULATED" or not payload["stateDiff"]
                         or payload["outputVersion"] != payload["inputVersion"] + 1)):
                    raise ValueError(f"actual state transition differs for {phase}")
    if not verified:
        raise ValueError("no real default graph query was observed")
    return verified


def order_scopes(value):
    if isinstance(value, list):
        return [order_scopes(item) for item in value]
    if isinstance(value, dict):
        result = {key: order_scopes(item) for key, item in value.items()}
        if isinstance(result.get("scopeIds"), list):
            scope = result["scopeIds"]
            if len(scope) != len(set(scope)):
                raise ValueError("duplicate actual scope IDs")
            result["scopeIds"] = sorted(scope)
        return result
    return value


def main():
    baseline, candidate = (json.loads((ROOT / f"{target}-http-trace.json").read_bytes())
                           for target in ("baseline", "candidate"))
    measured = {role: validate_trace(trace) for role, trace in (("baseline", baseline), ("candidate", candidate))}
    differences = compare(normalize(order_scopes(baseline)), normalize(order_scopes(candidate)))
    output = Path(os.environ.get("STAGE6_CAPTURE_OUTPUT", ROOT))
    save(output / "comparison.json", {"differences": differences, "verifiedEffectiveArguments": measured})
    print(f"Current-stage comparison: {len(differences)} differences after historical normalization")
    return bool(differences)


if __name__ == "__main__":
    raise SystemExit(main())
