import { describe, it, expect, vi, afterEach } from "vitest";
import {
  render,
  screen,
  fireEvent,
  waitFor,
  cleanup,
  within,
} from "@testing-library/vue";
import RunStudio from "./components/RunStudio.vue";
vi.mock("./components/Graph.vue", () => ({
  __esModule: true,
  default: { template: '<button @click="$emit(\'select\', \'document_f\')">Select document F</button>' },
}));
vi.mock("./components/Comparison.vue", () => ({
  __esModule: true,
  default: { template: "<div>comparison</div>" },
}));
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('shows readable key events and related objects, retaining all-event playback without computation', async () => {
  const run = { id: 'readable', scenarioId: 's', status: 'BUDGET_EXHAUSTED', terminationReason: 'MAX_STEPS', step: 6, maxSteps: 6, version: 1 };
  const entities = [{ id: 'a', type: 'PERSON', name: '人员 A', properties: {} }, { id: 'c', type: 'PERSON', name: '人员 C', properties: {} }];
  const state = { runId: run.id, entities, relations: [], simulationTime: 6, version: 1 };
  const events = [
    { runId: run.id, sequence: 17, simulationTime: 1, agentId: 'response', eventType: 'ACTION_PROPOSED', payload: { action: { actionType: 'REVOKE_SHARING', targetId: 'a', parameters: { recipientId: 'c' }, reason: 'Model original explanation' } } },
    { runId: run.id, sequence: 18, simulationTime: 1, agentId: 'response', eventType: 'ACTION_ACCEPTED', payload: { actionType: 'REVOKE_SHARING', targetId: 'a', affectedRelationIds: ['share'] } },
    { runId: run.id, sequence: 86, simulationTime: 6, agentId: null, eventType: 'RUN_BUDGET_EXHAUSTED', payload: { reasonCode: 'MAX_STEPS', actual: 6, limit: 6 } },
  ];
  const fetcher = vi.fn(async (url: string, _init?: RequestInit) => ({ ok: true, json: async () => url === '/api/runs' ? [run] : url.endsWith('/branches') ? [] : url.endsWith('/events') ? events
    : url.endsWith('/agents') ? [{ id: 'response', name: 'Response Agent', goal: 'Reduce simulated propagation risk using currently enabled channels. Review the updated state each round.', allowedActions: [] }]
    : url.endsWith('/action-capabilities') ? { agents: [] }
    : url.endsWith('/state') || url.includes('/replay?') ? state : run }));
  vi.stubGlobal('fetch', fetcher); vi.stubGlobal('EventSource', class { addEventListener() {} close() {} });
  render(RunStudio, { props: { lang: 'zh', initialId: run.id } });
  await fireEvent.click(await screen.findByRole('button', { name: /#18 行动已接受/ }));
  expect(screen.getByRole('heading', { name: '响应 Agent' })).toBeTruthy();
  const timeline = screen.getByRole('article', { name: '事件时间线' });
  const activity = screen.getByRole('complementary', { name: 'Agent 活动' });
  const graph = screen.getByRole('article', { name: '关联图' });
  expect(timeline.parentElement).toBe(activity.parentElement);
  expect(timeline.parentElement?.contains(graph)).toBe(false);
  expect(graph.compareDocumentPosition(timeline) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getByText('根据当前启用的通道降低模拟传播风险，每轮重新检查最新状态。')).toBeTruthy();
  expect(screen.getByText('Response Agent').closest('details')?.open).toBe(false);
  const selectedDetails = await screen.findByTestId('selected-event-details');
  expect(within(selectedDetails).getByRole('heading', { name: '行动已接受' })).toBeTruthy();
  expect(screen.getAllByText(/人员 A.*人员 C/).length).toBeGreaterThan(0);
  expect(screen.queryByRole('button', { name: /#17/ })).toBeNull();
  await fireEvent.update(screen.getByLabelText('事件范围'), 'all');
  await fireEvent.click(screen.getByRole('button', { name: /#17 行动等待校验/ }));
  await waitFor(() => expect(within(screen.getByTestId('selected-event-details')).getByRole('heading', { name: '行动等待校验' })).toBeTruthy());
  expect(fetcher.mock.calls.every(([url, init]) => init?.method === 'GET' && !url.endsWith('/step'))).toBe(true);
});
it('shows the engine verdict and the master’s cited evidence only at their recorded replay positions', async () => {
  const run = { id: 'goal', scenarioId: 's', objective: 'Verify file review', status: 'COMPLETED', terminationReason: 'OBJECTIVE_REVIEW_COMPLETED', step: 2, maxSteps: 6, version: 1 };
  const state = { runId: run.id, entities: [{ id: 'document_f', name: 'File F', type: 'DOCUMENT', properties: {} }], relations: [], simulationTime: 2, version: 1 };
  const events = [
    { runId: run.id, sequence: 1, simulationTime: 1, eventType: 'ACTION_ACCEPTED', payload: { actionType: 'MARK_REVIEWED', targetId: 'f' } },
    { runId: run.id, sequence: 2, simulationTime: 2, eventType: 'SCENARIO_EVALUATED', payload: { outcome: { result: 'SUCCEEDED', evaluatedRound: 2, version: 1, conditions: [{ id: 'review', nameZh: '文件已审查', nameEn: 'File reviewed', satisfied: true, evidence: 1, error: '' }] } } },
    { runId: run.id, sequence: 3, simulationTime: 2, eventType: 'OBJECTIVE_REVIEWED', payload: { status: 'AVAILABLE', mode: 'MOCK', review: { conclusion: 'The reviewed object is document_f.', history: 'The review action was executed.', finalState: 'File F is marked reviewed.', evidenceSequences: [1, 2], limitations: 'Simulation only.' } } },
  ];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => ({ ok: true, json: async () => url === '/api/runs' ? [run] : url.endsWith('/events') ? events
    : /\/(branches|agents|tasks)$/.test(url) ? [] : url.endsWith('/state') || url.includes('/replay?') ? state : { ...run, agents: [] } })));
  vi.stubGlobal('EventSource', class { addEventListener() {} close() {} });
  render(RunStudio, { props: { lang: 'en', initialId: run.id } });
  const panel = await screen.findByRole('region', { name: 'Objective results' });
  expect(within(panel).getByText('Verify file review')).toBeTruthy();
  expect(within(panel).getByText('File reviewed · Met')).toBeTruthy();
  expect(within(panel).getByText('The reviewed object is File F.')).toBeTruthy();
  expect(within(panel).getByText('Evaluated after round 2')).toBeTruthy();
  expect(within(panel).getByRole('heading', { name: 'Action history' })).toBeTruthy();
  expect(within(panel).getByText('The review action was executed.')).toBeTruthy();
  expect(within(panel).getByRole('heading', { name: 'Graph at the end' })).toBeTruthy();
  expect(within(panel).getByText('File F is marked reviewed.')).toBeTruthy();
  expect(within(panel).getByText('Original review text').closest('details')?.open).toBe(false);
  await fireEvent.click(within(panel).getByRole('button', { name: /#1 Action accepted/ }));
  expect(await within(panel).findByText('Not evaluated at this position')).toBeTruthy();
  expect(within(panel).queryByText('The reviewed object is File F.')).toBeNull();
  expect(within(panel).queryByRole('heading', { name: 'Action history' })).toBeNull();
});

it('keeps an empty read-only run accessible for replay without offering simulation controls', async () => {
  const run = { id: 'empty', scenarioId: 's', status: 'READ_ONLY', step: 0, maxSteps: 3, version: 0 };
  const state = { runId: run.id, simulationTime: 0, version: 0, entities: [], relations: [] };
  const start = { runId: run.id, sequence: 1, simulationTime: 0, eventType: 'RUN_STARTED', payload: {} };
  const fetcher = vi.fn(async (url: string, _init?: RequestInit) => ({ ok: true, json: async () =>
    url === '/api/runs' ? [run] : url.endsWith('/events') ? [start]
      : /\/(branches|agents|tasks|reasoning-requests)$/.test(url) ? []
      : url.endsWith('/state') || url.includes('/replay?') ? state
      : url.endsWith('/action-capabilities') ? { agents: [] } : run }));
  vi.stubGlobal('fetch', fetcher);
  vi.stubGlobal('EventSource', class { addEventListener() {} close() {} });
  render(RunStudio, { props: { lang: 'en', initialId: run.id } });

  expect(await screen.findByText('Read-only inspection')).toBeTruthy();
  expect(screen.getByText('This graph has no objects or relationships.')).toBeTruthy();
  for (const name of ['Compute one step', 'Resume computation', 'Pause computation', 'Stop run']) {
    expect((screen.getByRole('button', { name }) as HTMLButtonElement).disabled).toBe(true);
  }
  expect(screen.queryByRole('button', { name: /Fork at this event/ })).toBeNull();
  await fireEvent.click(screen.getByRole('button', { name: 'Previous event' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Show live state' })).toBeTruthy());
  expect(screen.getByTestId('world-version').textContent).toContain('0');
  expect(fetcher.mock.calls.every(([, init]) => init?.method === 'GET')).toBe(true);
});

describe("historical playback", () => {
  it.each([
    ['BUDGET_EXHAUSTED', 'MAX_RUNTIME', '预算耗尽', '实际推演耗时达到上限'],
    ['COMPLETED', 'ALL_AGENTS_ENDED', '任务完成', '所有 Agent 均已成功结束任务'],
    ['COMPLETED', null, '历史已结束', '旧记录未区分任务完成与预算耗尽，无法确定具体结束原因'],
  ])('explains terminal status %s with reason %s', async (status, terminationReason, label, explanation) => {
    const run = { id: 'r1', scenarioId: 's1', status, terminationReason, activeRuntimeMs: 11000, step: 1, maxSteps: 5, version: 0 };
    vi.stubGlobal('fetch', vi.fn(async (url: string) => ({ ok: true, json: async () => url === '/api/runs' ? [run]
      : url.endsWith('/branches') || url.endsWith('/agents') ? []
      : url.endsWith('/events') ? [{ runId: 'r1', sequence: 1, eventType: status === 'BUDGET_EXHAUSTED' ? 'RUN_BUDGET_EXHAUSTED' : 'RUN_COMPLETED', simulationTime: 1, agentId: null, payload: { reasonCode: terminationReason, actual: 11000, limit: 10000 } }]
      : url.endsWith('/state') || url.includes('/replay?') ? { runId: 'r1', entities: [], relations: [], version: 0, simulationTime: 1 }
      : url.endsWith('/action-capabilities') ? { domainCode: 'information', version: 0, agents: [] } : run })));
    vi.stubGlobal('EventSource', class { addEventListener() {} close() {} });
    render(RunStudio, { props: { lang: 'zh', initialId: 'r1' } });
    expect((await screen.findByTestId('termination-summary')).textContent).toContain(explanation);
    expect(screen.getByTestId('run-status').textContent).toContain(label);
    expect(screen.getByTestId('active-runtime').textContent).toContain('11.00');
    for (const name of ['计算单步', '继续计算', '停止运行'])
      expect((screen.getByRole('button', { name }) as HTMLButtonElement).disabled).toBe(true);
  });
  it("uses engine-provided object actions and refreshes their state after manual execution", async () => {
    let version = 0;
    const fetcher = vi.fn(async (url: string, options?: RequestInit) => {
      if (url.endsWith("/actions") && options?.method === "POST") version = 1;
      const state = { runId: "r1", simulationTime: 0, version, entities: [{ id: "document_f", type: "DOCUMENT", name: "文件 F", properties: { reviewed: version > 0 } }], relations: [] };
      const run = { id: "r1", scenarioId: "s", status: "PAUSED", step: 0, maxSteps: 5, version };
      const value = url === "/api/runs" ? [run] : url === "/api/branches" || url.endsWith("/events") ? []
        : url.endsWith("/agents") ? [{ id: "a", name: "Investigator", goal: "Review", modelId: "m", allowedActions: ["MARK_REVIEWED", "END"] }]
        : url.endsWith("/action-capabilities") ? { domainCode: "information", version, agents: [{ agentId: "a", capabilities: [{ targetKind: "ENTITY", targetId: "document_f", targetName: "文件 F", type: "DOCUMENT", available: version === 0, unavailableReason: version ? "Object is already reviewed" : "", sourceIds: [], action: { actionType: "MARK_REVIEWED", nameEn: "Mark reviewed", nameZh: "标记审查", description: "Review", parametersSchema: {}, preconditions: [], effect: "SET_REVIEWED" } }] }] }
        : url.endsWith("/state") || url.includes("/replay?") || url.endsWith("/actions") ? state : run;
      return { ok: true, json: async () => value };
    });
    vi.stubGlobal("fetch", fetcher);
    vi.stubGlobal("EventSource", class { addEventListener() {} close() {} });
    render(RunStudio, { props: { lang: "en", initialId: "r1" } });
    const execute = await screen.findByRole("button", { name: "Execute action" });
    await fireEvent.click(await screen.findByRole("button", { name: "Select document F" }));
    const details = await screen.findByRole("region", { name: "Object details" });
    expect(details.textContent).toContain("MARK_REVIEWED");
    expect(details.textContent).toContain("SET_REVIEWED");
    expect(screen.queryByLabelText("Parameters JSON")).toBeNull();
    await fireEvent.click(execute);
    await waitFor(() => expect(screen.getByTestId("world-version").textContent).toContain("1"));
    const submission = fetcher.mock.calls.find(([, options]) => options?.method === "POST")!;
    expect(submission[0]).toBe("/api/runs/r1/actions");
    expect(JSON.parse(String(submission[1]!.body))).toEqual({ agentId: "a", expectedVersion: 0, decision: {
      actionType: "MARK_REVIEWED", targetKind: "ENTITY", targetId: "document_f", parameters: {}, reason: "User-requested simulated action",
    } });
    expect((screen.getByRole("button", { name: "Execute action" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("seeks persisted history without triggering computation", async () => {
    const run = {
      id: "r1",
      scenarioId: "s1",
      status: "PAUSED",
      step: 1,
      maxSteps: 5,
      version: 1,
    };
    const data: Record<string, unknown> = {
      "/runs": [run],
      "/branches": [],
      "/runs/r1": run,
      "/runs/r1/agents": [],
      "/runs/r1/events": [
        {
          runId: "r1",
          sequence: 1,
          eventType: "WORLD_STATE_CHANGED",
          simulationTime: 1,
          agentId: "a",
          payload: { version: 1 },
        },
      ],
      "/runs/r1/state": {
        runId: "r1",
        simulationTime: 1,
        version: 1,
        entities: [],
        relations: [],
      },
      "/runs/r1/replay?sequence=0": {
        runId: "r1",
        simulationTime: 0,
        version: 0,
        entities: [],
        relations: [],
      },
      "/runs/r1/replay?sequence=1": {
        runId: "r1",
        simulationTime: 1,
        version: 1,
        entities: [],
        relations: [],
      },
      "/runs/r1/evaluation": {},
    };
    const fetcher = vi.fn().mockImplementation(async (url: string) => ({
      ok: true,
      json: async () => data[url.replace("/api", "")],
    }));
    vi.stubGlobal("fetch", fetcher);
    vi.stubGlobal(
      "EventSource",
      class {
        addEventListener() {}
        close() {}
        onerror = null;
      },
    );
    render(RunStudio, { props: { lang: "en", initialId: "r1" } });
    await waitFor(() =>
      expect(screen.getByTestId("world-version").textContent).toContain("1"),
    );
    await fireEvent.click(
      screen.getByRole("button", { name: "Previous event" }),
    );
    await waitFor(() =>
      expect(screen.getByTestId("world-version").textContent).toContain("0"),
    );
    expect(
      fetcher.mock.calls.every((call) => !String(call[0]).includes("/step")),
    ).toBe(true);
    fetcher.mockClear();
    vi.useFakeTimers();
    await fireEvent.click(screen.getByRole("button", { name: "Play" }));
    await vi.advanceTimersByTimeAsync(500);
    expect(screen.getByTestId("world-version").textContent).toContain("1");
    await vi.advanceTimersByTimeAsync(500);
    expect(screen.getByRole("button", { name: "Play" })).toBeTruthy();
    expect(fetcher.mock.calls.map(([url, options]) => [url, options?.method])).toEqual([
      ["/api/runs/r1/replay?sequence=1", "GET"],
    ]);
  });
});

it('backfills a stream gap and ignores duplicate or foreign events without overwriting historical playback', async () => {
  const run = { id: 'scoped', scenarioId: 's', status: 'PAUSED', step: 0, maxSteps: 5, version: 0 };
  const checkpoint = { runId: run.id, simulationTime: 0, version: 0, entities: [], relations: [] };
  const current = { ...checkpoint, simulationTime: 3, version: 1 };
  const event = (sequence: number, runId = run.id) => ({
    runId, sequence, eventType: 'WORLD_STATE_CHANGED', simulationTime: sequence, agentId: null,
    payload: { version: 1, after: { ...current, runId, simulationTime: sequence } },
  });
  const sources: TestStream[] = [];
  class TestStream {
    handler?: (message: MessageEvent) => void;
    onopen?: () => void;
    onerror?: () => void;
    constructor() { sources.push(this); }
    addEventListener(_name: string, handler: (message: MessageEvent) => void) { this.handler = handler; }
    close() {}
    emit(value: unknown) { this.handler?.(new MessageEvent('simulation', { data: JSON.stringify(value) })); }
  }
  let afterGap = false;
  let releaseState: (() => void) | undefined;
  let finalGap = false;
  const pausedSnapshot = new Promise<void>(resolve => { releaseState = resolve; });
  const fetcher = vi.fn(async (url: string) => ({ ok: true, json: async () => url === '/api/runs' ? [run]
    : /\/(branches|agents|tasks|reasoning-requests)$/.test(url) ? [] : url.endsWith('/events') ? [event(1)]
      : url.endsWith('/events?after=1') ? [event(2), event(3)] : url.endsWith('/events?after=3') && finalGap ? [event(4), event(5)]
        : url.endsWith('/state') ? (afterGap ? pausedSnapshot.then(() => current) : checkpoint)
        : url.includes('/replay?') ? checkpoint : url.endsWith('/workbench') ? { eventSequence: 3, round: 1 } : run }));
  vi.stubGlobal('fetch', fetcher);
  vi.stubGlobal('EventSource', TestStream);
  render(RunStudio, { props: { lang: 'en', initialId: run.id } });
  await waitFor(() => expect(sources.length).toBe(1));
  sources[0]!.emit(event(99, 'foreign'));
  afterGap = true;
  sources[0]!.emit(event(3));
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url.endsWith('/events?after=1'))).toBe(true));
  await screen.findByRole('button', { name: /#2 / });
  await fireEvent.click(screen.getByRole('button', { name: /#2 / }));
  finalGap = true;
  sources[0]!.emit(event(5));
  releaseState?.();
  await screen.findByRole('button', { name: /#5 / });
  sources[0]!.emit(event(1));
  sources[0]!.emit(event(4));
  await waitFor(() => expect(screen.getByTestId('world-version').textContent).toContain('0'));
  expect(screen.queryByRole('button', { name: /#99 / })).toBeNull();
  expect(screen.getAllByRole('button', { name: /#1 / })).toHaveLength(1);
});
