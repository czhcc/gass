import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/vue";
import { afterEach, expect, it, vi } from "vitest";
import BusinessReport from "./components/simulation-workbench/BusinessReport.vue";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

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
