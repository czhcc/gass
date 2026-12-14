import { expect, it } from "vitest";
import { mapFrame, retainVisible } from "./temporaryLayout";

const frame = {
  entities: [{ id: "north" }, { id: "south" }],
  relations: [{ id: "link", sourceId: "north", targetId: "south" }],
};
it("maps a bounded, explicitly selected frame and permanently drops revoked bindings", () => {
  const initial = mapFrame(frame, "phase");
  expect(initial.nodes.map((n) => n.id)).toEqual(["north", "south"]);
  expect(initial.nodes[0].stateField).toBe("phase");
  const narrowed = retainVisible(initial, ["north"]);
  expect(narrowed.edges).toEqual([]);
  expect(JSON.stringify(narrowed)).not.toContain("south");
  expect(retainVisible(narrowed, ["north", "south"]).nodes).toHaveLength(1);
  expect(retainVisible(initial, []).nodes).toHaveLength(0);
});
it("does not invent bindings for dangling edges or silently exceed the grid", () => {
  expect(mapFrame({ ...frame, entities: [{ id: "north" }] }, "").edges).toEqual(
    [],
  );
  expect(() =>
    mapFrame(
      {
        entities: Array.from({ length: 13 }, (_, i) => ({ id: String(i) })),
        relations: [],
      },
      "",
    ),
  ).toThrow();
});
