import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/vue";
import RunStudio from "./components/RunStudio.vue";
import { router } from "./router";

vi.mock("./components/Graph.vue", () => ({
  __esModule: true,
  default: { template: '<div aria-label="Fixture graph" />' },
}));

class Stream {
  static readonly CLOSED = 2;
  static opened: Stream[] = [];
  readyState = 1;
  private receive?: (event: MessageEvent) => void;
  onopen?: () => void;
  onerror?: () => void;
  close = vi.fn();

  constructor(readonly url: string) {
    Stream.opened.push(this);
  }

  addEventListener(_name: string, listener: (event: MessageEvent) => void) {
    this.receive = listener;
  }

  emit(event: ReturnType<typeof entry>) {
    this.receive?.(new MessageEvent("simulation", { data: JSON.stringify(event) }));
  }
}

const entry = (id: string, sequence: number) =>
  ({ runId: id, sequence, simulationTime: sequence, eventType: "RUN_STARTED", payload: {} });

function fixture(hangFirstReplay = false) {
  const runs = ["first", "second", "empty"].map((id) => ({
    id, scenarioId: "s", status: id === "empty" ? "READ_ONLY" : "PAUSED",
    step: id === "empty" ? 0 : 3, maxSteps: 8, version: id === "empty" ? 0 : 2,
    objective: "Inspect the locally authorized graph",
  }));
  const response = (value: unknown) => ({ ok: true, json: async () => value });
  const state = (runId: string, version: number) => ({
    runId, version, simulationTime: version,
    entities: version ? [{ id: runId + "-object", name: "Visible " + runId, type: "PERSON", properties: {} }] : [],
    relations: [],
  });
  let finishReplay: (() => void) | undefined;
  const fetcher = vi.fn(async (url: string, _options?: RequestInit) => {
    if (url === "/api/runs") return response(runs);
    if (url === "/api/runs/compare?left=first&right=second") return response({ leftId: "first", rightId: "second", entityDifferences: [], relationDifferences: [], leftMetrics: {}, rightMetrics: {}, comparableDataBaseline: false });
    if (url === "/api/branches") return response([{ run_id: "second", parent_run_id: "first", label: "Second branch" }]);
    const [, id, resource] = url.match(/^\/api\/runs\/([^/]+)(?:\/(.*))?$/) ?? [];
    const run = runs.find((item) => item.id === id);
    if (!run) return { ok: false, status: 404, json: async () => ({ message: "Run not found" }) };
    if (resource === "state") return response(state(id, run.version));
    if (resource?.startsWith("replay")) {
      if (hangFirstReplay && id === "first" && resource.endsWith("sequence=1"))
        return new Promise(resolve => { finishReplay = () => resolve(response(state(id, 0))); });
      return response(state(id, 0));
    }
    if (resource === "events") return response([{ ...entry(id, 1), simulationTime: 0, eventType: "RULE_MATCH_RECORDED" }, entry(id, 2)]);
    if (resource?.startsWith("events?")) return response([]);
    if (resource === "workbench") return response({ runId: id, eventSequence: 2, stateVersion: run.version, simulationTime: run.version, frozenRules: [] });
    if (resource === "action-capabilities") return response({ agents: [] });
    if (resource) return response([]);
    return response(run);
  });
  vi.stubGlobal("EventSource", Stream);
  vi.stubGlobal("fetch", fetcher);
  return { fetcher, releaseReplay: () => finishReplay?.() };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  Stream.opened = [];
  vi.unstubAllGlobals();
});

it("keeps both product routes and accepts a workbench run deep link", () => {
  expect(router.resolve("/workbench?run=first").matched).toHaveLength(1);
  expect(router.resolve("/workbench?run=first").query.run).toBe("first");
  expect(router.resolve("/studio?run=first").matched).toHaveLength(1);
});

it("opens the five workbench regions read-only on entry and restores collapsible panes", async () => {
  const { fetcher } = fixture();
  render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  await screen.findByRole("heading", { name: "Simulation Workbench" });
  expect(await screen.findByRole("region", { name: "Graph canvas" })).toBeTruthy();
  const collapse = screen.getByRole("button", { name: "Scenario & branches" });
  expect(collapse.getAttribute("aria-expanded")).toBe("true");
  await fireEvent.click(collapse);
  expect(collapse.getAttribute("aria-expanded")).toBe("false");
  await fireEvent.click(collapse);
  expect(collapse.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByRole("region", { name: "Replay timeline" })).toBeTruthy();
  const compare = screen.getByRole("button", { name: "Compare plans" });
  expect(compare.getAttribute("aria-pressed")).toBe("false");
  await fireEvent.click(compare);
  expect(await screen.findByRole("region", { name: "Plan comparison" })).toBeTruthy();
  expect(compare.getAttribute("aria-pressed")).toBe("true");
  await fireEvent.click(screen.getByRole("button", { name: "Compare current states" }));
  await screen.findByText("External knowledge baselines differ. Intervention effects are not directly comparable.");
  const left = document.querySelector("[data-side='left']");
  const right = document.querySelector("[data-side='right']");
  expect(left?.getAttribute("data-run-id")).toBe("first");
  expect(right?.getAttribute("data-run-id")).toBe("second");
  await waitFor(() => expect(Stream.opened).toHaveLength(1));
  expect(fetcher.mock.calls.every(([, options]) => options?.method === "GET")).toBe(true);
});

it("discards a replay response and stream messages from a previously selected run", async () => {
  const { fetcher, releaseReplay } = fixture(true);
  render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  const host = await screen.findByTestId("simulation-workbench");
  await waitFor(() => expect(Stream.opened).toHaveLength(1));
  const previous = within(host).getByRole("button", { name: "Previous event" });
  await fireEvent.click(previous);
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url === "/api/runs/first/replay?sequence=1")).toBe(true));
  await fireEvent.update(within(host).getByLabelText("Run / branch"), "second");
  await waitFor(() => expect(host.getAttribute("data-run-id")).toBe("second"));
  await waitFor(() => expect(Stream.opened).toHaveLength(2));
  expect(Stream.opened[0].close).toHaveBeenCalledOnce();
  const oldReplayRequest = fetcher.mock.calls.find(([url]) => url === "/api/runs/first/replay?sequence=1");
  expect(oldReplayRequest?.[1]?.signal?.aborted).toBe(true);
  releaseReplay();
  Stream.opened[0].emit(entry("first", 99));
  Stream.opened[1].emit(entry("first", 99));
  await waitFor(() => expect(host.getAttribute("data-version")).toBe("2"));
  expect(host.getAttribute("data-sequence")).toBe("2");
});

it("preserves a historical cursor while the same stream receives live events", async () => {
  fixture();
  render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  const host = await screen.findByTestId("simulation-workbench");
  await waitFor(() => expect(Stream.opened).toHaveLength(1));
  await fireEvent.click(within(host).getByRole("button", { name: "Previous event" }));
  await waitFor(() => expect(host.getAttribute("data-version")).toBe("0"));
  Stream.opened[0].emit(entry("first", 3));
  await waitFor(() => expect(within(host).getByRole("slider").getAttribute("max")).toBe("3"));
  expect(host.getAttribute("data-sequence")).toBe("1");
  expect(host.getAttribute("data-mode")).toBe("history");
  expect(within(host).getByRole("button", { name: "Compute one step" }).hasAttribute("disabled")).toBe(true);
});

it("loads the chosen track event at its exact sequence without letting filters move the cursor", async () => {
  const { fetcher } = fixture();
  render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  const host = await screen.findByTestId("simulation-workbench");
  await waitFor(() => expect(document.querySelector("[data-sequence='1'][data-track='eca']")).toBeTruthy());
  await fireEvent.click(document.querySelector("[data-sequence='1'][data-track='eca']")!);
  await waitFor(() => expect(host.getAttribute("data-mode")).toBe("history"));
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url === "/api/runs/first/replay?sequence=1")).toBe(true));
  await fireEvent.update(within(host).getByLabelText("Track"), "knowledge");
  expect(document.querySelector("[data-sequence='1'][data-track='eca']")).toBeNull();
  expect(host.getAttribute("data-sequence")).toBe("1");
  expect(screen.getByTestId("live-position").textContent).toContain("#2");
  expect(screen.getByTestId("playback-position").textContent).toContain("#1");
  expect(fetcher.mock.calls.every(([, options]) => options?.method === "GET")).toBe(true);
});

it("opens a real zero-version empty snapshot, and surfaces a missing explicit run", async () => {
  fixture();
  const view = render(RunStudio, { props: { lang: "en", initialId: "empty", workbenchMode: true } });
  const host = await screen.findByTestId("simulation-workbench");
  expect(await screen.findByText("This graph has no objects or relationships.")).toBeTruthy();
  expect(host.getAttribute("data-version")).toBe("0");
  await view.rerender({ initialId: "missing" });
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(host.getAttribute("data-run-id")).not.toBe("first");
});


it("reconnects on browser network recovery even if the old stream stays open behind a proxy", async () => {
  fixture();
  render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  await waitFor(() => expect(Stream.opened).toHaveLength(1));
  const host = screen.getByTestId("simulation-workbench");
  await fireEvent.click(within(host).getByRole("button", { name: "Previous event" }));
  await waitFor(() => expect(host.getAttribute("data-version")).toBe("0"));
  window.dispatchEvent(new Event("offline"));
  expect(Stream.opened[0].close).toHaveBeenCalledOnce();
  window.dispatchEvent(new Event("online"));
  expect(Stream.opened[1]?.url).toBe("/api/runs/first/stream?after=2");
  expect(host.getAttribute("data-sequence")).toBe("1");
});

it("reopens a closed stream at the last actual sequence and cancels retries when leaving", async () => {
  const { fetcher } = fixture();
  const view = render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  await waitFor(() => expect(Stream.opened).toHaveLength(1));
  vi.useFakeTimers();
  const first = Stream.opened[0];
  first.readyState = Stream.CLOSED;
  first.onerror?.();
  await vi.advanceTimersByTimeAsync(1500);
  expect(first.close).toHaveBeenCalledOnce();
  expect(Stream.opened[1].url).toBe("/api/runs/first/stream?after=2");
  Stream.opened[1].onopen?.();
  await vi.advanceTimersByTimeAsync(0);
  expect(fetcher.mock.calls.some(([url]) => url === "/api/runs/first/events?after=2")).toBe(true);
  Stream.opened[1].readyState = Stream.CLOSED;
  Stream.opened[1].onerror?.();
  view.unmount();
  await vi.advanceTimersByTimeAsync(3000);
  expect(Stream.opened).toHaveLength(2);
});

it.each(["displayed", "pending"] as const)("refreshes %s evaluation at the same historical position after a run grant is revoked", async (initial) => {
  const { fetcher } = fixture();
  const defaultFetch = fetcher.getMockImplementation()!;
  const point = "/api/runs/first/business-evaluation?sequence=1&version=0";
  const oldSubject = "Originally visible resource";
  let revoked = false;
  let releaseOld: (() => void) | undefined;
  const readOldBody = vi.fn();
  fetcher.mockImplementation(async (url, options) => {
    if (url !== point) return defaultFetch(url, options);
    const data = {
      status: "OBSERVED", legacyOutcome: "NO_CONDITIONS", tick: 0, sequence: 1, version: 0,
      contract: { objective: "Count visible resources", scope: "AUTHORIZED_TYPES", schemes: [], criteria: [] },
      subjects: revoked ? [] : [{ id: "external", name: oldSubject }],
      values: [{ metricId: "resources", name: "Visible resources", value: revoked ? 5 : 9, unit: "objects", status: "VALUE" }],
    };
    if (!revoked && initial === "pending") {
      return new Promise(resolve => {
        releaseOld = () => resolve({ ok: true, json: async () => { readOldBody(); return data; } });
      });
    }
    return { ok: true, json: async () => data };
  });

  render(RunStudio, { props: { lang: "en", initialId: "first", workbenchMode: true } });
  const host = await screen.findByTestId("simulation-workbench");
  await waitFor(() => expect(Stream.opened).toHaveLength(1));
  await fireEvent.click(within(host).getByRole("button", { name: "Previous event" }));
  await waitFor(() => expect(host.getAttribute("data-mode")).toBe("history"));
  const details = (await screen.findByText("Business objective and evaluation")).closest("details")!;
  details.open = true;
  await fireEvent(details, new Event("toggle"));
  await waitFor(() => expect(fetcher.mock.calls.filter(([url]) => url === point)).toHaveLength(1));
  const originalSignal = fetcher.mock.calls.find(([url]) => url === point)?.[1]?.signal;
  if (initial === "displayed") {
    await screen.findByText("9 objects");
    expect(screen.getByText(oldSubject)).toBeTruthy();
  } else {
    expect(releaseOld).toBeDefined();
  }

  const notice = { ...entry("first", 3), eventType: "EXTERNAL_GRANT_REVOKED", payload: { roleId: "master" } };
  Stream.opened[0].emit({ ...notice, runId: "second" });
  expect(originalSignal?.aborted).toBe(false);
  revoked = true;
  Stream.opened[0].emit(notice);
  await screen.findByText("5 objects");
  expect(originalSignal?.aborted).toBe(true);
  expect(screen.queryByText(oldSubject)).toBeNull();
  expect(screen.queryByText("9 objects")).toBeNull();
  expect(host.getAttribute("data-sequence")).toBe("1");
  expect(host.getAttribute("data-version")).toBe("0");
  expect(fetcher.mock.calls.filter(([url]) => url === point)).toHaveLength(2);

  if (initial === "pending") {
    releaseOld!();
    await waitFor(() => expect(readOldBody).toHaveBeenCalledOnce());
    expect(screen.getByText("5 objects")).toBeTruthy();
    expect(screen.queryByText("9 objects")).toBeNull();
    expect(screen.queryByText(oldSubject)).toBeNull();
  }
});
