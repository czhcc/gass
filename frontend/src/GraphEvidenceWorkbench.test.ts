import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/vue";
import RunStudio from "./components/RunStudio.vue";
import type { GraphEvidenceView } from "./graphEvidence";

vi.mock("./components/Graph.vue", () => ({
  __esModule: true,
  default: { props: ["evidence", "world"], template: '<div data-testid="overlay">{{ evidence?.nodes.size ?? 0 }}<span data-testid="graph-objects">{{ world.entities.map(e => e.name).join(",") }}</span><span data-testid="graph-relations">{{ world.relations.map(e => e.id).join(",") }}</span></div>' },
}));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("automatically selects a valid final citation but respects clear and manual selection through later events", async () => {
  const run = { id: "r", scenarioId: "fixture", status: "COMPLETED", step: 1, maxSteps: 1, version: 2,
    objective: "Use the stored evidence", terminationReason: "MAX_STEPS" };
  const entity = { id: "a", name: "Node A", type: "PERSON", properties: {} };
  const snapshot = { runId: "r", version: 1, simulationTime: 3, entities: [entity], relations: [] };
  const current = { ...snapshot, version: 2, simulationTime: 7 };
  const e = (sequence: number, eventType: string, payload: Record<string, unknown> = {}) =>
    ({ runId: run.id, sequence, eventType, simulationTime: 3, agentId: null, payload });
  const journal = [e(1, "GRAPH_QUERY_RESULT"), e(2, "GRAPH_QUERY_RESULT"),
    e(3, "OBJECTIVE_REVIEWED", { status: "AVAILABLE", review: { conclusion: "A typed citation", evidenceSequences: [1] } })];
  let dispatch: ((message: MessageEvent) => void) | undefined;
  vi.stubGlobal("EventSource", class {
    addEventListener(_type: string, receive: (message: MessageEvent) => void) { dispatch = receive; }
    close() {}
  });
  const fetcher = vi.fn(async (url: string, _options?: RequestInit) => {
    const sequence = Number(new URL(url,"http://test").searchParams.get("sequence"));
    const projection: GraphEvidenceView = {
      type: "SUBGRAPH", runId: "r", originRunId: "r", eventSequence: sequence, simulationTime: 3, stateVersion: 1,
      historical: true, scopeIds: ["a"], scope: "AUTHORIZED_RUN_GRAPH", snapshot, entityIds: ["a"], relationIds: [],
      paths: [], metrics: [], causalLinks: [], limits: [], arguments: { depth: 2 }, result: {},
    };
    const body = url === "/api/runs" ? [run] : url === "/api/runs/r" ? run
      : url.includes("graph-evidence") ? projection : url.endsWith("/state") ? current
      : url.endsWith("/events") ? journal : url.includes("/replay") ? snapshot : [];
    return { ok: true, json: async () => body };
  });
  vi.stubGlobal("fetch", fetcher);
  render(RunStudio, { props: { lang: "en", initialId: "r", workbenchMode: true } });
  expect(await screen.findByRole("heading", { name: "Related subgraph" })).toBeTruthy();
  const host = screen.getByTestId("simulation-workbench");
  expect(host.getAttribute("data-sequence")).toBe("1");
  expect(host.getAttribute("data-version")).toBe("1");
  await fireEvent.update(screen.getByLabelText("Evidence references"), "2");
  await waitFor(() => expect(host.getAttribute("data-sequence")).toBe("2"));
  expect((screen.getByRole("button", { name: "Compute one step" }) as HTMLButtonElement).disabled).toBe(true);
  await fireEvent.click(screen.getByRole("button", { name: "Clear highlight" }));
  dispatch?.(new MessageEvent("simulation", { data: JSON.stringify(e(4, "OBJECTIVE_REVIEWED",
    { status: "AVAILABLE", review: { conclusion: "A later citation", evidenceSequences: [1] } })) }));
  expect(await screen.findByText("No structured evidence is selected.")).toBeTruthy();
  await waitFor(() => expect(host.getAttribute("data-sequence")).toBe("4"));
  expect(host.getAttribute("data-version")).toBe("2");
  expect(fetcher.mock.calls.filter(([url]) => url.includes("graph-evidence"))).toHaveLength(2);
  expect(fetcher.mock.calls.every(([, init]) => init?.method === "GET")).toBe(true);
});

it("reveals a replacement and its relationship at the actual query event, even at the same tick and state version", async () => {
  const run = { id: "r", scenarioId: "fixture", status: "PAUSED", step: 0, maxSteps: 1, version: 0 };
  const snapshot = { runId: "r", version: 0, simulationTime: 0, entities: [
    { id: "subject", name: "Failed service", type: "RESOURCE", properties: {} },
    { id: "consumer", name: "Dependent process", type: "PROCESS", properties: {} },
    { id: "reserve", name: "Standby service", type: "RESOURCE", properties: {} },
    { id: "other", name: "Other reserve", type: "RESOURCE", properties: {} },
  ], relations: [
    { id: "dependency", sourceId: "consumer", targetId: "subject", relationType: "DEPENDS_ON", enabled: true },
    { id: "replacement", sourceId: "reserve", targetId: "subject", relationType: "SUBSTITUTES_FOR", enabled: true },
    { id: "another-replacement", sourceId: "other", targetId: "subject", relationType: "SUBSTITUTES_FOR", enabled: true },
  ] };
  const event = (sequence: number, eventType: string, payload: Record<string, unknown> = {}, runId = "r") =>
    ({ runId, sequence, eventType, payload, agentId: null, simulationTime: 0 });
  const entries = [event(1, "RUN_STARTED"), event(2, "GRAPH_QUERY_RESULT", { tool: "graph_neighbors",
    result: { replacementAnalysis: { subjectId: "subject", candidates: [{ id: "reserve" }] } } })];
  let dispatch: (message: MessageEvent) => void = () => undefined;
  vi.stubGlobal("EventSource", class {
    addEventListener(_type: string, receive: (message: MessageEvent) => void) { dispatch = receive; }
    close() {}
  });
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, json: async () =>
    url === "/api/runs" ? [run] : url === "/api/runs/r" ? run
      : url.endsWith("/workbench") ? { runId: "r",
        evaluationPolicy: { objectiveContract: { proof: "REPLACEMENT_OPTIONS", binding: { entityId: "subject" } } } }
      : url.endsWith("/events") ? entries : url.endsWith("/state") || url.includes("/replay") ? snapshot : [] })));
  render(RunStudio, { props: { lang: "en", initialId: "r", workbenchMode: true } });
  const graph = await screen.findByTestId("graph-objects");
  const edges = screen.getByTestId("graph-relations");
  expect(graph.textContent).toBe("Failed service,Dependent process");
  expect(edges.textContent).toBe("dependency");

  const result = { replacementAnalysis: { subjectId: "subject", candidates: [{ id: "reserve" }] } };
  const observed = { tool: "graph_replacement_options", effectiveArguments: { entityId: "subject" },
    scopeIds: ["subject", "reserve"], result };
  dispatch(new MessageEvent("simulation", { data: JSON.stringify(event(3, "GRAPH_QUERY_RESULT", observed, "foreign-run")) }));
  expect(graph.textContent).not.toContain("Standby service");
  dispatch(new MessageEvent("simulation", { data: JSON.stringify(event(3, "GRAPH_QUERY_RESULT", observed)) }));
  await waitFor(() => expect(graph.textContent).toBe("Failed service,Dependent process,Standby service"));
  expect(edges.textContent).toBe("dependency,replacement");

  const timeline = screen.getByLabelText(/Event position/);
  await fireEvent.update(timeline, "2");
  await waitFor(() => expect(screen.getByTestId("graph-objects").textContent).toBe("Failed service,Dependent process"));
  await fireEvent.update(timeline, "3");
  await waitFor(() => expect(screen.getByTestId("graph-objects").textContent).toBe("Failed service,Dependent process,Standby service"));
});
