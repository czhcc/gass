import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/vue";
import SchemeComparison from "./components/simulation-workbench/SchemeComparison.vue";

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
