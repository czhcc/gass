import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/vue";
import SchemeComparison from "./components/simulation-workbench/SchemeComparison.vue";
import BranchComparison from "./components/simulation-workbench/BranchComparison.vue";
import type { Run, SchemePair } from "./types";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("answers the ranked objective with the authoritative impact change and percentage", async () => {
  const evaluated = (runId: string, name: string, value: string, rank: number, improvement: string, relative: string) => ({
    runId, name, rank, comparability: "COMPARABLE", reasons: [], criteria: "OBSERVED",
    receipts: [], evaluation: { sequence: 12, tick: 4, version: 2, references: [] },
    measures: [{ value: { metricId: "observed", name: "Observed impact", value, unit: "objects" },
      direction: "MIN", change: { improvement, relative } }],
  });
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, json: async () => ({
    objective: "Which branch reduces impact?", tick: 4, metric: "observed",
    schemes: [evaluated("base", "Control", "4", 2, "0", "0"),
      evaluated("choice", "New barrier Ω", "1", 1, "3", "0.75")],
  }) })));
  render(SchemeComparison, { props: { lang: "en", control: "base", scheme: "choice", runs: [], auto: true } });
  expect(await screen.findByText(/New barrier Ω.*3 objects.*75%/)).toBeTruthy();
});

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
