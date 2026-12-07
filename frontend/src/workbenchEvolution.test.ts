import { describe, expect, it } from "vitest";
import { branchOverlay, candidateLayer, timelineTrack } from "./workbenchEvolution";

describe("workbench evolution", () => {
  it("keeps five distinct event tracks and separates scheduling from delivery", () => {
    expect(["DOMAIN_EVENT_PROCESSED", "SUBTASK_COMPLETED", "RULE_MATCH_RECORDED",
      "ACTION_REJECTED", "KNOWLEDGE_APPROVAL_RESOLVED"].map(timelineTrack))
      .toEqual(["domain", "agent", "eca", "action", "knowledge"]);
    expect(timelineTrack("DOMAIN_EVENT_SCHEDULED")).toBe("domain");
    expect(timelineTrack("WORLD_EXPANDED")).toBe("knowledge");
    expect(timelineTrack("WORLD_STATE_CHANGED")).toBe("action");
    expect(timelineTrack("RUN_PAUSED")).toBe("system");
  });

  it("marks additions and removals on the side that actually contains the element", () => {
    const changes = [{ id: "added", before: null, after: {} },
      { id: "removed", before: {}, after: null }, { id: "modified", before: {}, after: {} }];
    const left = branchOverlay(changes, changes, "left");
    const right = branchOverlay(changes, changes, "right");
    expect([...left.nodes]).toEqual([["removed", "removed"], ["modified", "changed"]]);
    expect([...right.edges]).toEqual([["added", "added"], ["modified", "changed"]]);
  });

  it("does not guess missing endpoints or attach candidates using coincident local IDs", () => {
    const layer = candidateLayer({
      committedEndpoints: { "bound": "local", "missing": "not-in-snapshot" },
      entities: [{ externalId: "known", name: "Known externally" }, { externalId: "new", name: "External only" }],
      relations: [{ externalId: "ok", sourceId: "known", targetId: "new", type: "depends" },
        { externalId: "bound-relation", sourceId: "new", targetId: "bound", type: "mapped" },
        { externalId: "bad", sourceId: "local", targetId: "new", type: "unknown" },
        { externalId: "bad-bound", sourceId: "missing", targetId: "new", type: "unknown" }],
    }, new Set(["local", "preview:node:new"]));
    expect(layer.nodes.map(node => node.id)).not.toContain("preview:node:new");
    expect(layer.nodes).toHaveLength(2);
    expect(layer.edges).toHaveLength(2);
    expect(layer.edges[1].target).toBe("local");
    expect(layer.edges[0].target).toBe(layer.nodes[1].id);
    expect(layer.omittedRelations).toBe(2);
  });
});
