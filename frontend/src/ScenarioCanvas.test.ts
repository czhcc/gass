import { render, fireEvent } from "@testing-library/vue";
import { expect, it, vi } from "vitest";
import FlowCanvas from "./components/FlowCanvas.vue";
it("projects only known authorized records and updates labels without stale geometry", async () => {
  const select = vi.fn();
  const layout = {
    nodes: [
      {
        id: "ledger",
        x: 130,
        y: 90,
        stateField: "phase",
        labelField: "volume",
        unitField: "unit",
        colors: { open: "#16a34a" },
      },
    ],
    edges: [],
  };
  const state = {
    entities: [
      {
        id: "ledger",
        name: "账本",
        type: "BOOK",
        properties: { phase: "open", volume: 31, unit: "页" },
      },
    ],
    relations: [],
  };
  const view = render(FlowCanvas, {
    props: { layout, state, lang: "zh", onSelect: select },
  });
  await fireEvent.click(view.getByText("账本"));
  expect(select).toHaveBeenCalledWith("ledger");
  expect(view.container.textContent).toContain("31 页");
  await view.rerender({ state: { entities: [], relations: [] } });
  expect(view.container.textContent).not.toContain("账本");
  expect(view.container.innerHTML).not.toContain("ledger");
});
it("renders unknown values without applying arbitrary paint servers", () => {
  const layout = {
    nodes: [
      {
        id: "item",
        x: 130,
        y: 90,
        stateField: "phase",
        colors: { open: "url(https://invalid.test/x)" },
      },
    ],
    edges: [],
  };
  const state = {
    entities: [
      {
        id: "item",
        name: "货物",
        type: "STOCK",
        properties: { phase: "open" },
      },
    ],
    relations: [],
  };
  const view = render(FlowCanvas, { props: { layout, state, lang: "zh" } });
  expect(view.container.innerHTML).not.toContain("invalid.test");
  expect(view.container.textContent).toContain("未知");
});
it("uses only the default canvas when switching is disabled", async () => {
  const { availableCanvases } = await import("./scenario");
  const layout = { defaultCanvas: "flow" as const, nodes: [{}] };
  expect(availableCanvases(layout)).toEqual(["flow", "graph"]);
  expect(availableCanvases({ ...layout, singleCanvas: true })).toEqual([
    "flow",
  ]);
  expect(
    availableCanvases({ ...layout, nodes: [], defaultCanvas: "graph" }),
  ).toEqual(["graph"]);
});
it.each([[172,0],[0,96]])("keeps an edge at minimum spacing %i,%i", (dx,dy) => {
  const nodes = ["x","y"].map((id,i) => ({id,x:100+i*dx,y:100+i*dy,stateField:"s",colors:{}}));
  const layout = {nodes,edges:[{id:"r",reverse:false}]};
  const state = {
    entities: nodes.map(({id})=>({id,name:id,type:"T",properties:{}})),
    relations:[{id:"r",sourceId:"x",targetId:"y",relationType:"next",enabled:true,evidence:""}],
  };
  const view = render(FlowCanvas,{props:{layout,state,lang:"zh"}});
  expect(view.container.querySelector('g[aria-label="next"] line')).toBeTruthy();
});
