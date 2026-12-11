import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref } from "vue";
import { api } from "./api";
import type { EventCoordinate, RunEvent, RunState } from "./types";

export type EvidenceType = "NODE_RANKING" | "PATH" | "PATH_RANKING" | "SUBGRAPH" | "STATE_CHANGE" | "CAUSAL_CHAIN"
  | "BRANCH_DIFF" | "PATTERN_MATCH" | "INTERVENTION_RANKING";

interface Step {
  from: string;
  to: string;
  relationIds: string[];
  resolution: "EXACT" | "AMBIGUOUS" | "UNAVAILABLE";
}

export interface EvidenceMetric {
  nodeId: string;
  degree: number;
  betweenness: number;
  bridge: boolean;
}

export interface GraphEvidenceView {
  type: EvidenceType;
  runId: string;
  originRunId: string;
  eventSequence: number;
  simulationTime: number;
  stateVersion: number;
  historical: boolean;
  scope: string;
  scopeIds: string[];
  snapshot: RunState;
  entityIds: string[];
  relationIds: string[];
  paths: { nodeIds: string[]; countedNodeIds: string[]; steps: Step[] }[];
  metrics: EvidenceMetric[];
  causalLinks: {
    runId: string; sequence: number; viaRunId: string | null; viaSequence: number | null;
    edge: string; eventType: string; simulationTime: number;
  }[];
  limits: string[];
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
}

export type MetricName = "degree" | "betweenness";
export interface GraphOverlay {
  nodes: Set<string>;
  edges: Set<string>;
  candidates: Set<string>;
  counted: Set<string>;
  orders: Map<string, number[]>;
  metrics: Map<string, number>;
  subgraph: boolean;
  changed: boolean;
}

export function graphOverlay(
  view: GraphEvidenceView, path: number | null, subgraph: boolean, metric: MetricName = "degree",
): GraphOverlay {
  const paths = path === null ? view.paths : view.paths.slice(path, path + 1);
  const usePaths = view.type === "PATH" || view.type === "PATH_RANKING";
  const nodes = new Set(usePaths ? paths.flatMap(item => item.nodeIds) : view.entityIds);
  const edges = new Set(usePaths ? paths.flatMap(item => item.steps.filter(step => step.resolution === "EXACT")
    .flatMap(step => step.relationIds)) : view.relationIds);
  const candidates = new Set(paths.flatMap(item => item.steps.filter(step => step.resolution === "AMBIGUOUS")
    .flatMap(step => step.relationIds)).filter(id => !edges.has(id)));
  const orders = new Map<string, number[]>();
  paths.forEach(item => item.nodeIds.forEach((id, position) => {
    const previous = orders.get(id) ?? [];
    if (!previous.includes(position + 1)) orders.set(id, [...previous, position + 1].sort((a, b) => a - b));
  }));
  return {
    nodes, edges, candidates, orders, subgraph,
    counted: new Set(paths.flatMap(item => item.countedNodeIds)),
    metrics: new Map(view.metrics.map(item => [item.nodeId, item[metric]])),
    changed: view.type === "STATE_CHANGE",
  };
}

export function objectiveEvidenceSequences(event: RunEvent | undefined): number[] {
  const review = event?.payload.review as { evidenceSequences?: unknown } | undefined;
  const found = event?.eventType === "OBJECTIVE_REVIEWED" && event.payload.status === "AVAILABLE"
    ? review?.evidenceSequences : event?.eventType === "OBJECTIVE_COMPLETION_RECORDED" ? event.payload.evidenceSequences : undefined;
  if (!Array.isArray(found) || !event) return [];
  return [...new Set(found.filter((value): value is number =>
    typeof value === "number" && Number.isSafeInteger(value) && value > 0 && value < event.sequence))];
}

export function replacementDiscoveryGraph(
  state: RunState, subject: string, journal: readonly RunEvent[], through: number, view?: GraphEvidenceView,
): RunState {
  const discovered = new Set<string>();
  function include(value: unknown, scope: unknown) {
    const analysis = (value as { replacementAnalysis?: { subjectId?: unknown; candidates?: unknown } } | undefined)
      ?.replacementAnalysis;
    if (analysis?.subjectId !== subject || !Array.isArray(analysis.candidates) || !Array.isArray(scope)) return;
    for (const candidate of analysis.candidates) {
      const id = (candidate as { id?: unknown } | null)?.id;
      if (typeof id === "string" && scope.includes(id)) discovered.add(id);
    }
  }
  for (const event of journal) {
    if (event.runId === state.runId && event.sequence <= through && event.eventType === "GRAPH_QUERY_RESULT"
        && event.payload.tool === "graph_replacement_options"
        && (event.payload.effectiveArguments as { entityId?: unknown } | undefined)?.entityId === subject) {
      include(event.payload.result, event.payload.scopeIds);
    }
  }
  if (view?.originRunId === state.runId && view.eventSequence === through && view.arguments.entityId === subject) {
    include(view.result, view.scopeIds);
  }
  const unrevealed = new Set(state.relations
    .filter(edge => edge.enabled && edge.targetId === subject && edge.sourceId !== subject
      && edge.relationType === "SUBSTITUTES_FOR" && !discovered.has(edge.sourceId))
    .map(edge => edge.sourceId));
  if (!unrevealed.size) return state;
  return {
    ...state,
    entities: state.entities.filter(entity => !unrevealed.has(entity.id)),
    relations: state.relations.filter(edge => !unrevealed.has(edge.sourceId) && !unrevealed.has(edge.targetId)),
  };
}

export function useGraphEvidence(runId: Ref<string>) {
  const view = shallowRef<GraphEvidenceView>();
  const mode = ref<"HIGHLIGHT" | "SUBGRAPH">("HIGHLIGHT");
  const path = ref<number | null>(0);
  const metric = ref<MetricName>("degree");
  const status = ref<"idle" | "loading" | "unavailable">("idle");
  const explicitView = ref(false);
  let reads: AbortController | undefined;
  let manual = false;

  const overlay = computed(() => view.value
    ? graphOverlay(view.value, path.value, mode.value === "SUBGRAPH", metric.value) : undefined);

  function clear(interaction = true) {
    if (interaction) manual = true;
    reads?.abort();
    reads = undefined;
    view.value = undefined;
    explicitView.value = false;
    status.value = "idle";
  }

  watch(runId, () => {
    manual = false;
    clear(false);
  }, { flush: "sync" });
  onBeforeUnmount(() => clear(false));

  async function show(point: EventCoordinate, automatic = false) {
    if (automatic && manual) return false;
    if (!automatic) manual = true;
    const run = runId.value;
    clear(false);
    const request = new AbortController();
    reads = request;
    const query = new URLSearchParams({ origin: point.runId, sequence: String(point.sequence) });
    status.value = "loading";
    try {
      const result = await api<GraphEvidenceView>("/runs/" + encodeURIComponent(run) + "/graph-evidence?" + query,
        "GET", undefined, {}, request.signal);
      if (request.signal.aborted || reads !== request || runId.value !== run) return false;
      if (!result || result.runId !== run || result.originRunId !== point.runId || result.eventSequence !== point.sequence ||
          result.snapshot?.runId !== point.runId || result.stateVersion !== result.snapshot.version ||
          result.simulationTime !== result.snapshot.simulationTime) throw Error("Invalid evidence coordinate");
      path.value = result.paths.length ? 0 : null;
      mode.value = "HIGHLIGHT";
      metric.value = "degree";
      explicitView.value = !automatic;
      view.value = result;
      status.value = "idle";
      return true;
    } catch {
      if (!request.signal.aborted && reads === request) status.value = "unavailable";
      return false;
    }
  }

  function invalidate() {
    clear();
    status.value = "unavailable";
  }

  const keepSelection = () => { manual = true; };
  return { view, overlay, status, path, mode, metric, explicitView, show, clear, invalidate, keepSelection };
}
