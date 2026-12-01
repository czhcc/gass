"""Run supplemental controls against a completed isolated real-product sample."""

import copy
import os
import sys
from pathlib import Path


def run(root, output):
    sys.path.insert(0, str(root / "approved-tools"))
    import stage6_infra_smoke as sample
    import stage_gate as gate
    from stage6_gate import digest

    output.mkdir(parents=True, exist_ok=False)
    source = root / "sample-source"
    area = source / "docs/development/acceptance/stage-06"
    baseline = gate.load_json(area / "candidate.json")["baselineCommit"]
    index_path = area / "attempt-01/evidence-index.json"
    index = gate.load_json(index_path)
    asset = next(row for row in index["evidence"] if row["kind"] == "COMMAND_METADATA"
                 and Path(row["path"]).parent.name == "stage6-browser")
    path = Path(asset["path"])
    raw = gate.load_json(path)
    os.environ["GASS_STAGE6_BUSINESS_APPROVAL"] = str(root / "synthetic-owner-approval.json")

    def control(name, edit, expected):
        changed_index = copy.deepcopy(index)
        changed = copy.deepcopy(raw)
        observed = changed["runtime"]["cycles"][0]["observed"]
        delivery = next(row for row in observed["browserWindows"] if row["id"] == "workbench-delivery")
        difference = edit(observed, delivery)
        changed_digest = digest(sample.json_bytes(changed))
        next(row for row in changed_index["evidence"] if row["id"] == asset["id"])["sha256"] = changed_digest
        sample.replace_control(path, changed, lambda: sample.replace_control(
            index_path, changed_index, lambda: sample.execute_cli(root, source, baseline, str(output / name), expected)))
        (output / f"{name}-delta.json").write_bytes(sample.json_bytes({"change": difference,
            "originalCaptureSha256": asset["sha256"], "changedCaptureSha256": changed_digest,
            "changedIndexSha256": digest(sample.json_bytes(changed_index))}))

    def remove_terminal(_observed, window):
        closed = window["sseConnections"][0]
        return {"removed": closed.pop("end"), "retainedProxyRef": closed["proxyRef"]}

    def wrong_terminal(_observed, window):
        closed, resumed = window["sseConnections"]
        old = closed["end"]["proxyRef"]
        closed["end"]["proxyRef"] = resumed["proxyRef"]
        return {"originalProxyRef": old, "changedProxyRef": resumed["proxyRef"]}

    def skip_event(_observed, window):
        resumed = window["sseConnections"][1]
        index = next(i for i, row in enumerate(window["network"])
                     if row["value"].get("proxyRef") == resumed["proxyRef"])
        removed = window["network"].pop(index)["value"]["data"]["sequence"]
        assert removed in window["dom"]["timeline"]
        return {"removedFromActualDelivery": removed, "retainedInDOMAndDatabase": True}

    def reverse_native(observed, _window):
        normal = observed["browserWindows"][0]
        events = [row for row in normal["network"] if row["value"]["kind"] == "SSE"]
        first, second = next((a, b) for a, b in zip(events, events[1:])
                             if a["value"]["proxyRef"] == b["value"]["proxyRef"])
        first["sequence"], second["sequence"] = second["sequence"], first["sequence"]
        return {"reversedArrivalOrdinals": [first["sequence"], second["sequence"]]}

    control("t02-native-arrival-inversion", reverse_native, "SSE event arrival or connection authority")
    control("t04-missing-browser-terminal", remove_terminal, "required SSE disconnect is missing")
    control("t08-missing-resumed-event", skip_event, "SSE reconnect is missing persisted events")
    control("t09-other-connection-terminal", wrong_terminal, "belongs to a different connection")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
