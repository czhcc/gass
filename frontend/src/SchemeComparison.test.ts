import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/vue";
import SchemeComparison from "./components/simulation-workbench/SchemeComparison.vue";
import BranchComparison from "./components/simulation-workbench/BranchComparison.vue";
import type { Run, SchemePair } from "./types";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("displays evidence coordinates and an incompatible knowledge basis", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({
    objective: "How can the service recover?", tick: 3, cut: { parent: "p", sequence: 9 },
    schemes: [{ runId: "other", name: "Alternate", comparability: "NOT_COMPARABLE",
      reasons: ["DIFFERENT_KNOWLEDGE"], criteria: "CRITERIA_MET", receipts: [], measures: [],
      evaluation: { tick: 3, version: 6, sequence: 14, legacyOutcome: "NO_CONDITIONS", references: [] } }],
  }) })));
  render(SchemeComparison, { props: { lang: "en", control: "base", scheme: "other", runs: [] } });
  await fireEvent.click(screen.getByRole("button", { name: "Evaluate selected schemes" }));
  expect(await screen.findByText("Different knowledge baseline")).toBeTruthy();
  expect(screen.getByText(/NO_CONDITIONS/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "T3/v6 #14" }).getAttribute("href")).toBe("#/workbench?run=other&event=14");
  expect(screen.queryByText("75%")).toBeNull();
});

it("honors a linked comparison when an earlier validation pair is still mounted", async () => {
  const fetch = vi.fn(async () => ({ ok: true, json: async () => ({ schemes: [] }) }));
  vi.stubGlobal("fetch", fetch);
  const runs = ["a", "b", "c", "d"].map(id => ({ id } as Run));
  const pair = { control: "a", scheme: "b" } as SchemePair;
  const view = render(BranchComparison, {
    props: { lang: "en", runId: "a", runs, labels: {}, branches: [], pair },
  });
  await view.rerender({ runId: "c", selection: { control: "c", scheme: "d" } });
  expect((screen.getByLabelText("Right run") as HTMLSelectElement).value).toBe("d");
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining("control=c&scheme=d"), expect.anything(),
  ));
});
