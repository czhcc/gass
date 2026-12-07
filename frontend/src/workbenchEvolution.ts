import type { Difference } from "./types";

export const tracks = ["domain", "agent", "eca", "action", "knowledge", "system"] as const;
export type TimelineTrack = typeof tracks[number];

export function timelineTrack(type: string): TimelineTrack {
  if (/^(KNOWLEDGE_|EXTERNAL_|WORLD_EXPANDED)/.test(type)) return "knowledge";
  if (/^(RULE_|ECA_)/.test(type)) return "eca";
  if (/^(ACTION_|WORLD_STATE_CHANGED)/.test(type)) return "action";
  if (/^(DOMAIN_|INPUT_|EVENT_INJECTED|SIMULATION_EVENT_)/.test(type)) return "domain";
  if (/^(REASONING_|MASTER_|SUBTASK_|AGENT_|MODEL_|OBJECTIVE_|GRAPH_QUERY_)/.test(type)) return "agent";
  return "system";
}

export interface ScheduledWork {
  id: string;
  type: string;
  dueTime: number;
  enqueueSequence: number;
  status: string;
}

export type DifferenceMark = "added" | "removed" | "changed";
export function branchOverlay(entities: Difference[], relations: Difference[], side: "left" | "right") {
  function marks(changes: Difference[]) {
    const result = new Map<string, DifferenceMark>();
    for (const { id, before, after } of changes) {
      if (before == null && after != null && side === "right") result.set(id, "added");
      else if (after == null && before != null && side === "left") result.set(id, "removed");
      else if (before != null && after != null) result.set(id, "changed");
    }
    return result;
  }
  return { kind: "BRANCH_DIFF" as const, nodes: marks(entities), edges: marks(relations) };
}
export type BranchOverlay = ReturnType<typeof branchOverlay>;

export interface CandidateBatch {
  providerCode?: string;
  committedEndpoints?: Record<string, string>;
  sourceVersion?: string;
  entities: { externalId: string; name?: string; type?: string }[];
  relations: { externalId: string; sourceId: string; targetId: string; type: string }[];
}

export function candidateLayer(batch: CandidateBatch, occupied: Set<string>) {
  const used = new Set(occupied);
  function allocate(base: string) {
    let id = base;
    while (used.has(id)) id += ":";
    used.add(id);
    return id;
  }
  const nodes = batch.entities.map(entity => ({
    id: allocate("preview:node:" + entity.externalId), label: entity.name || entity.externalId, externalId: entity.externalId,
  }));
  const ids = new Map(Object.entries(batch.committedEndpoints ?? {}).filter(([, id]) => occupied.has(id)));
  for (const node of nodes) ids.set(node.externalId, node.id);
  const edges = batch.relations.flatMap(edge => {
    const source = ids.get(edge.sourceId), target = ids.get(edge.targetId);
    return source && target ? [{ id: allocate("preview:edge:" + edge.externalId), source, target, label: edge.type }] : [];
  });
  return { nodes, edges, omittedRelations: batch.relations.length - edges.length };
}
export type CandidateLayer = ReturnType<typeof candidateLayer>;
export interface GraphViewport { x: number; y: number; zoom: number }
