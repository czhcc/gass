import { describe, expect, it } from "vitest";
import { businessState, comparisonFields } from "./workbenchPresentation";

describe("workbench state presentation", () => {
  it("uses exact persisted property values with separate status families", () => {
    expect(["RUNNING", "FAILED", "STOPPED", "DEGRADED", "ACTIVE", "STANDBY"]
      .map(status => businessState({ status }, "en")?.tone))
      .toEqual(["normal", "fault", "stopped", "affected", "active", "neutral"]);
    expect(businessState({ status: "UP" }, "zh")?.label).toBe("正常");
  });

  it("does not infer operational state from a name, arbitrary prose or another property", () => {
    expect(businessState({ name: "Failed device", exposed: true }, "en")).toBeUndefined();
    expect(businessState({ status: true }, "en")).toBeUndefined();
    expect(businessState({ status: "possibly failed" }, "en"))
      .toEqual({ tone: "neutral", label: "possibly failed" });
    expect(businessState({ status: "UNKNOWN" }, "en")?.tone).toBe("neutral");
  });

  it("extracts changed business fields without discarding zero, false or null", () => {
    expect(comparisonFields({
      id: "x", before: { id: "x", properties: { status: "STOPPED", count: 0, changed: { a: 1, b: 2 }, flag: null } },
      after: { id: "x", properties: { status: "RUNNING", count: 2, changed: { b: 2, a: 1 }, flag: false } },
    })).toEqual([
      { field: "status", property: true, left: "STOPPED", right: "RUNNING" },
      { field: "count", property: true, left: 0, right: 2 },
      { field: "flag", property: true, left: null, right: false },
    ]);
  });

  it("keeps relationship updates and attachments distinct from absent-side values", () => {
    expect(comparisonFields({ id: "r", before: { id: "r", enabled: true, targetId: "a" },
      after: { id: "r", enabled: false, targetId: "b" } })).toEqual([
      { field: "enabled", property: false, left: true, right: false },
      { field: "targetId", property: false, left: "a", right: "b" },
    ]);
    expect(comparisonFields({ id: "r", before: null, after: { relationType: "LINK", enabled: true } }))
      .toContainEqual({ field: "relationType", property: false, left: undefined, right: "LINK" });
  });
});
