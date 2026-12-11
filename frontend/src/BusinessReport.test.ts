import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/vue";
import { afterEach, expect, it, vi } from "vitest";
import BusinessReport from "./components/simulation-workbench/BusinessReport.vue";
import { lastRuleImpact, type RecordedChange } from "./reportExpression";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("describes a propagation link only for an exactly matching recorded cause", () => {
  const root = { runId: "branch", version: 4, sequence: 7, tick: 2 };
  const cause: RecordedChange = { kind: "STATE_CHANGE", point: root, changes: [
    { object: "first", name: "First Ω", operation: "UPDATED", field: "properties.affected", before: "FALSE", after: "TRUE" },
  ] };
  const endpoint: RecordedChange = { kind: "STATE_CHANGE", point: { ...root, version: 5, sequence: 14, tick: 3 },
    rule: "Authorized test propagation", cause: { ...root, runId: "other" }, receipt: { ...root, sequence: 13 },
    changes: [{ object: "second", name: "Second Ω", operation: "UPDATED", field: "properties.affected", before: "FALSE", after: "TRUE" }] };
  expect(lastRuleImpact([cause, endpoint], "affected", "TRUE")).toBeUndefined();
  expect(lastRuleImpact([cause, { ...endpoint, cause: { ...root, version: 3 } }], "affected", "TRUE")).toBeUndefined();
  expect(lastRuleImpact([cause, { ...endpoint, cause: root }], "affected", "TRUE"))
    .toMatchObject({ from: "First Ω", to: "Second Ω", cause: root, effect: endpoint.point });
});

it("keeps the historical candidate unverified and locates the recorded source", async () => {
  const point = { runId: "origin", sequence: 9, tick: 1, version: 3 };
  const data = { point: { ...point, runId: "view" }, objective: "Can the service be restored?",
    initial: [], links: [], remaining: [], limits: [], followups: [],
    evaluation: { status: "NOT_CONFIGURED", values: [] },
    facts: [{ kind: "CANDIDATE", point, objects: [{ id: "res", name: "Spare X" }],
      changes: [], discovery: { finding: "SUPPORTED_CANDIDATES", incident: "OBSERVED_FAILURE",
        candidates: [{ id: "res", name: "Spare X", state: "AVAILABLE" }], dependents: [] } }] };
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => data })));
  const page = render(BusinessReport, { props: { lang: "en", runId: "view", sequence: 9, version: 3 } });
  expect(await screen.findByText("Can the service be restored?")).toBeTruthy();
  expect(screen.getByText(/effects have yet to be verified/i)).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Measures taken" })).toBeNull();
  const evidence = screen.getByRole("button", { name: "T1/v3 #9" });
  await fireEvent.click(evidence);
  expect(page.emitted("evidence")).toEqual([[point]]);
});

it("discards a late response after a grant revision, even at the same historical coordinate", async () => {
  const point = { runId: "branch", sequence: 8, tick: 1, version: 2 };
  const data = { point, initial: [], links: [], remaining: [], limits: [], followups: [],
    evaluation: { status: "NOT_CONFIGURED", values: [] }, facts: [] };
  let resolve!: (value: unknown) => void;
  const stale = new Promise(resolution => { resolve = resolution; });
  const fetch = vi.fn()
    .mockImplementationOnce(() => stale)
    .mockResolvedValue({ ok: true, json: async () => ({ ...data, objective: "Current authorized observation" }) });
  vi.stubGlobal("fetch", fetch);
  const page = render(BusinessReport, { props: { lang: "en", runId: "branch", sequence: 8, authorizationEpoch: 10 } });
  await page.rerender({ authorizationEpoch: 11 });
  expect(await screen.findByText("Current authorized observation")).toBeTruthy();
  resolve({ ok: true, json: async () => ({ ...data, objective: "Withdrawn object details" }) });
  await waitFor(() => expect(fetch.mock.calls[0]![1].signal.aborted).toBe(true));
  expect(screen.queryByText("Withdrawn object details")).toBeNull();
});

it("answers with the verified measure and the intervention snapshot's remaining issues", async () => {
  const point = { runId: "parent", sequence: 12, tick: 1, version: 2 };
  const control = { ...point, runId: "control", tick: 5 };
  const scheme = { ...control, runId: "scheme", version: 4 };
  const stopped = { id: "svc", name: "Dispatch Ω", properties: { status: "STOPPED" } };
  const fault = { id: "source", name: "Pump Z", properties: { status: "DOWN" } };
  const pair = { control: "control", scheme: "scheme", comparability: "COMPARABLE", reasons: [],
    controlCriteria: "CRITERIA_NOT_MET", schemeCriteria: "CRITERIA_MET", controlPoint: control, schemePoint: scheme,
    actual: { action: { code: "INTERNAL_CODE", nameEn: "Start reserve" }, target: "Unit X",
      receipt: { ...scheme, sequence: 4 }, effects: [{ name: stopped.name, control: "STOPPED", intervention: "RUNNING",
        evidence: { ...scheme, sequence: 10 } }], remaining: [fault], metrics: [] } };
  const data = { point, objective: "How can Dispatch Ω resume?", initial: [], links: [],
    remaining: [fault, stopped], limits: [], facts: [], followups: [pair],
    evaluation: { status: "NOT_CONFIGURED", values: [] } };
  const fetch = vi.fn().mockResolvedValueOnce({ ok: true, json: async () => data })
    .mockResolvedValue({ ok: true, json: async () => ({ ...data, followups: [{ ...pair, comparability: "NOT_COMPARABLE" }] }) });
  vi.stubGlobal("fetch", fetch);
  const page = render(BusinessReport, { props: { lang: "en", runId: "parent", authorizationEpoch: 1 } });
  const conclusion = await screen.findByText(/Start reserve.*Unit X.*Dispatch Ω.*Running.*Stopped/);
  expect(conclusion).toBeTruthy();
  const remaining = screen.getByRole("region", { name: "Remaining issues and risk markers" });
  expect(remaining.textContent).toContain("Pump Z");
  expect(remaining.textContent).not.toContain("Dispatch Ω");
  expect(screen.queryByText("INTERNAL_CODE")).toBeNull();
  await page.rerender({ authorizationEpoch: 2 });
  expect(await screen.findByText(/do not support a comparative effect/i)).toBeTruthy();
  expect(screen.queryByText(/Start reserve.*Unit X.*Dispatch Ω/)).toBeNull();
});

it("shows exact business amounts and keeps minor units in the evidence details", async () => {
  const point = { runId: "bank", sequence: 9, tick: 1, version: 3 };
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({
    point, moneyScale: 2, objective: "Review account balances", initial: [], links: [], remaining: [],
    limits: [], followups: [], facts: [], evaluation: { status: "OBSERVED", values: [
      { metricId: "sum", name: "Balance", group: "USD", unit: "MINOR", value: "9007199254740993123", status: "VALUE" },
    ] },
  }) })));
  render(BusinessReport, { props: { lang: "en", runId: "bank" } });
  expect(await screen.findByText("USD 90,071,992,547,409,931.23")).toBeTruthy();
  expect(screen.getByText(/9007199254740993123/).closest("details")?.open).toBe(false);
});
