import { render, fireEvent, cleanup } from "@testing-library/vue";
import { afterEach, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import ScenarioEditor from "./components/ScenarioEditor.vue";
import { api } from "./api";
import type { Draft } from "./scenario";

vi.mock("./api", () => ({ api: vi.fn() }));
vi.mock("./stores/workspace", () => ({
  useWorkspaceStore: () => ({ models: [] }),
}));
vi.mock("vue-router", () => ({
  useRoute: () => ({ query: {} }),
  useRouter: () => ({}),
}));
vi.mock("./components/Graph.vue", () => ({ default: { template: "<div/>" } }));
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});
const order = (): Draft =>
  JSON.parse(
    readFileSync(
      "../backend/bootstart/src/test/resources/fulfillment.json",
      "utf8",
    ),
  );
async function editor(data = order()) {
  vi.mocked(api).mockResolvedValueOnce(data);
  const view = render(ScenarioEditor, { props: { lang: "zh" } });
  await view.findByLabelText("场景名称");
  return view;
}
it("can start a standalone editable draft without the example endpoint", async () => {
  vi.mocked(api).mockRejectedValueOnce(Error("missing"));
  const v = render(ScenarioEditor, { props: { lang: "zh" } });
  await v.findByRole("alert");
  await fireEvent.click(v.getByText("新建通用场景"));
  expect(v.getByLabelText("场景名称")).toBeTruthy();
  await fireEvent.click(v.getByText(/3 · 事件/));
  await fireEvent.click(v.getByText("新增规则"));
  expect(v.getByLabelText("规则名称")).toBeTruthy();
  expect(api).toHaveBeenCalledTimes(1);
});
it("edits types, links and objects without leaving layout or permission references", async () => {
  const d = order(),
    v = await editor(d);
  await fireEvent.update(v.getByLabelText("新对象类型"), "STOCK");
  await fireEvent.click(v.getByText("新增类型并创建对象"));
  const id = d.world.entities.at(-1)!.id;
  expect(d.world.entityTypes).toContain("STOCK");
  await fireEvent.update(v.getByLabelText("对象类型"), "ORDER");
  expect(d.world.entities.at(-1)?.type).toBe("ORDER");
  await fireEvent.click(v.getByText("删除对象"));
  expect(d.agents[0].visibleEntityIds).not.toContain(id);
  await fireEvent.click(v.getByText("删除关系"));
  expect(d.world.relations).toHaveLength(0);
  expect(d.layout.edges).toHaveLength(0);
  await fireEvent.click(v.getByText("删除对象"));
  expect(d.layout.nodes.some((n) => n.id === "sh_72")).toBe(false);
  expect(d.rules[0].grant.visibleEntityIds).not.toContain("sh_72");
});
it("edits parameter schema, new metrics and exact success criteria", async () => {
  const d = order(),
    v = await editor(d);
  await fireEvent.click(v.getByText(/2 · 对象/));
  await fireEvent.update(v.getByLabelText("参数编码"), "count");
  await fireEvent.update(v.getByLabelText("参数类型"), "integer");
  await fireEvent.click(v.getByText("新增参数"));
  await fireEvent.click(v.getByLabelText("必填 count"));
  const schema = d.world.ontology.types.find((t) => t.type === "PARCEL")!
    .actions[0].parametersSchema;
  expect(schema.properties).toEqual({ count: { type: "integer" } });
  expect(schema.required).toEqual(["count"]);
  await fireEvent.click(v.getByText(/5 · 推演/));
  await fireEvent.click(v.getByText("新增指标"));
  await fireEvent.update(v.getAllByLabelText("观察方式")[1], "EVER");
  await fireEvent.click(v.getByText("新增判定条件"));
  await fireEvent.update(v.getAllByLabelText("比较运算符")[1], "LE");
  await fireEvent.update(v.getAllByLabelText("阈值")[1], "0.000000000001");
  expect(d.evaluation.definitions[1].observation).toBe("EVER");
  expect(d.evaluation.criteria[1]).toMatchObject({
    operator: "LE",
    threshold: "0.000000000001",
  });
});
it("rejects malformed nested data atomically, retaining the previous editable draft", async () => {
  const v = await editor();
  for (const corrupt of [
    (d: Draft) => Object.assign(d.agents[0].runtime!, { tools: 1 }),
    (d: Draft) => Object.assign(d.world.entities[0], { properties: null }),
    (d: Draft) => Object.assign(d.rules[0], { grant: null }),
    (d: Draft) => Object.assign(d.evaluation, { definitions: [null] }),
    (d: Draft) =>
      Object.assign(d.world.ontology.types[0].actions[0].program!, {
        operations: [null],
      }),
    (d: Draft) => Object.assign(d.layout, { edges: {} }),
  ]) {
    const d = order();
    d.world.name = "bad";
    corrupt(d);
    await fireEvent.update(v.getByLabelText("JSON"), JSON.stringify(d));
    await fireEvent.click(v.getByText("应用到草稿"));
    expect(v.getByRole("alert").textContent).toBeTruthy();
    expect((v.getByLabelText("场景名称") as HTMLInputElement).value).toBe(
      order().world.name,
    );
  }
});
it("protects edited drafts on reset, synchronizes rejection messages and adds a scoped role", async () => {
  const d = order(),
    v = await editor(d);
  await fireEvent.update(v.getByLabelText("场景名称"), "edited");
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  await fireEvent.click(v.getByText("使用设备故障模板"));
  expect(confirm).toHaveBeenCalled();
  confirm.mockRestore();
  expect(api).toHaveBeenCalledTimes(1);
  await fireEvent.click(v.getByText(/2 · 对象/));
  await fireEvent.update(v.getByLabelText("拒绝原因"), "请核对状态");
  expect(
    d.world.ontology.types[1].actions[0].program!.conditions[0],
  ).toMatchObject({ messageZh: "请核对状态", messageEn: "请核对状态" });
  await fireEvent.click(v.getByText(/4 · 智能体/));
  await fireEvent.click(v.getByText("新增角色"));
  expect(d.agents.at(-1)?.allowedActions).toEqual([]);
  expect(d.agents.at(-1)?.visibleEntityIds).toEqual([]);
});
it("rejects overlaps and unknown rendering keys, then binds free space", async () => {
  const { editableDraft } = await import("./scenario");
  const d = order();
  expect(editableDraft(d)).toBe(true);
  const [a, b] = d.layout.nodes;
  Object.assign(a, { x: b.x + 10, y: b.y + 5 });
  expect(editableDraft(d)).toBe(false);
  const other = order();
  Object.assign(other.layout.nodes[0], { html: "test" });
  expect(editableDraft(other)).toBe(false);
  const third = order();
  Object.assign(third.layout.edges[0], { href: "test" });
  expect(editableDraft(third)).toBe(false);
  const data = order();
  data.layout.nodes.pop();
  const v = await editor(data);
  await fireEvent.update(v.getByLabelText("当前对象"), "sh_88");
  await fireEvent.click(v.getByText(/6 · 可视化/));
  await fireEvent.click(v.getByText("绑定图元"));
  expect(data.layout.nodes).toHaveLength(3);
  expect(editableDraft(data)).toBe(true);
});
it("edits color mappings, removes layout bindings and locates invalid positions before submission", async () => {
  const d = order(),
    v = await editor(d);
  await fireEvent.click(v.getByText(/6 · 可视化/));
  await fireEvent.update(v.getByLabelText("状态值"), "OPENED");
  await fireEvent.click(v.getByText("新增颜色"));
  expect(d.layout.nodes[1].colors.OPENED).toBeTruthy();
  await fireEvent.update(v.getByLabelText("Y"), "350");
  await fireEvent.click(v.getByText(/7 · 确认/));
  await fireEvent.click(v.getByText("校验配置"));
  expect(v.getByRole("alert").textContent).toContain("重叠");
  expect(api).toHaveBeenCalledTimes(1);
  await fireEvent.click(v.getByText("解除图元绑定"));
  expect(d.layout.nodes).toHaveLength(2);
  expect(d.layout.edges).toHaveLength(0);
});
it("attributes configured suggestions and shows both schemes", async () => {
  const v = await editor();
  vi.mocked(api).mockResolvedValueOnce({
    issues: [],
    origin: "CONFIGURED",
    schemes: ["甲", "乙"],
    subjects: [],
    observations: [],
    tick: 3,
  });
  await fireEvent.click(v.getByText(/5 · 推演/));
  await fireEvent.click(v.getByText("解析目标草案"));
  expect(v.getByRole("status").textContent).toMatch(
    /根据已配置方案及指标建议，请核对.*甲.*乙/,
  );
});
it("shows revision differences and routes a failed preflight to the relevant step", async () => {
  const v = await editor();
  await fireEvent.click(v.getByText(/2 · 对象/));
  await fireEvent.update(v.getByLabelText("动作说明"), "验证换批");
  await fireEvent.click(v.getByText(/7 · 确认/));
  expect(v.getByText(/已修改.*description/)).toBeTruthy();
  vi.mocked(api).mockRejectedValueOnce(Error("Invalid observation tick"));
  await fireEvent.click(v.getByText("校验配置"));
  expect(await v.findByLabelText("推演目标")).toBeTruthy();
  expect(v.getByRole("alert").textContent).toContain("Invalid observation tick");
});
it("defaults to autonomous dispatch and allows manual comparison", async()=>{
 const d=JSON.parse(readFileSync("../backend/app/src/main/resources/templates/dispatch.json","utf8"));
 const v=await editor(d);
 await fireEvent.click(v.getByText(/4 · 智能体/));
 expect((v.getByLabelText("决策模式") as HTMLSelectElement).value).toBe("AUTO");
 await fireEvent.update(v.getByLabelText("决策目标"),"TIME");
 expect(d.search.policy.priority).toBe("TIME");
 await fireEvent.update(v.getByLabelText("决策模式"),"MANUAL");
 expect(d.search.policy.mode).toBe("MANUAL");
 expect(d.evaluation.mode).toBe("COMPARE");
 await fireEvent.update(v.getByLabelText("决策模式"),"AUTO");
 expect(d.evaluation.mode).toBe("EVOLUTION");
});
