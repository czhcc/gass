import { expect, it, vi } from "vitest";
import { render, fireEvent } from "@testing-library/vue";
import MapCanvas from "./components/MapCanvas.vue";
import { availableCanvases } from "./scenario";
it("uses mapped coordinates and drops hidden geometry", async () => {
  const layout = {
    version: 1,
    defaultCanvas: "map" as const,
    nodes: [],
    edges: [],
    geo: {
      base: "grid-v1",
      lon: "a",
      lat: "b",
      scale: 1,
      sites: { n: "n" },
      routes: [],
    },
  };
  expect(availableCanvases(layout)).toEqual(["map", "graph"]);
  const onSelect = vi.fn();
  const v = render(MapCanvas, {
    props: {
      layout,
      state: {
        entities: [
          {
            id: "n",
            name: "印厂",
            type: "press",
            properties: { a: 113, b: 23 },
          },
        ],
        relations: [],
      },
      lang: "zh",
      onSelect,
    },
  });
  await fireEvent.click(v.getByRole("button", { name: "印厂" }));
  expect(onSelect).toHaveBeenCalledWith("n");
  await v.rerender({ state: { entities: [], relations: [] } });
  expect(v.container.innerHTML).not.toContain("印厂");
});
