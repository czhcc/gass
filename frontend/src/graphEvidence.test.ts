import { expect, it } from "vitest";
import { graphOverlay, type GraphEvidenceView } from "./graphEvidence";

const evidence: GraphEvidenceView = {
  type: "PATH_RANKING", runId: "r", originRunId: "r", eventSequence: 8, simulationTime: 3,
  stateVersion: 2, historical: true, scopeIds: ["F", "A", "C", "D"], scope: "AUTHORIZED_RUN_GRAPH",
  entityIds: ["F", "A", "C", "D"], relationIds: ["ac", "cd"], limits: ["AMBIGUOUS_RELATION"],
  paths: [
    { nodeIds: ["F", "A", "C"], countedNodeIds: ["A", "C"], steps: [
      { from: "F", to: "A", relationIds: ["fa1", "fa2"], resolution: "AMBIGUOUS" },
      { from: "A", to: "C", relationIds: ["ac"], resolution: "EXACT" },
    ] },
    { nodeIds: ["F", "A", "C", "D"], countedNodeIds: ["A", "C"], steps: [
      { from: "F", to: "A", relationIds: ["fa1", "fa2"], resolution: "AMBIGUOUS" },
      { from: "A", to: "C", relationIds: ["ac"], resolution: "EXACT" },
      { from: "C", to: "D", relationIds: ["cd"], resolution: "EXACT" },
    ] },
  ],
  metrics: [], causalLinks: [], arguments: {}, result: {},
  snapshot: { runId: "r", version: 2, simulationTime: 3, entities: [], relations: [] },
};

it("keeps ambiguous edges separate from confirmed steps and follows the selected parallel optimum", () => {
  const one = graphOverlay(evidence, 0, false);
  expect([...one.nodes]).toEqual(["F", "A", "C"]);
  expect([...one.counted]).toEqual(["A", "C"]);
  expect([...one.edges]).toEqual(["ac"]);
  expect([...one.candidates]).toEqual(["fa1", "fa2"]);
  expect(one.orders.get("C")).toEqual([3]);
  const all = graphOverlay(evidence, null, true);
  expect([...all.nodes]).toEqual(["F", "A", "C", "D"]);
  expect([...all.edges]).toEqual(["ac", "cd"]);
  expect(all.subgraph).toBe(true);
});

it("scales metric nodes by observed scores without highlighting inferred incident edges", () => {
  const rank = graphOverlay({ ...evidence, type: "NODE_RANKING", paths: [], relationIds: [],
    entityIds: ["C", "A"], metrics: [
      { nodeId: "C", degree: 1, betweenness: 0, bridge: false },
      { nodeId: "A", degree: 2, betweenness: 1, bridge: true },
    ] }, null, false, "betweenness");
  expect(rank.metrics.get("A")).toBe(1);
  expect(rank.metrics.get("C")).toBe(0);
  expect(rank.edges.size).toBe(0);
});
