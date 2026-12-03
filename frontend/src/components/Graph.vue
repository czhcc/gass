<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from "vue";
import cytoscape from "cytoscape";
import type { Entity, Lang, World } from "../types";
const props = withDefaults(
  defineProps<{
    world: Pick<World, "id" | "name" | "domainCode" | "entities" | "relations">;
    lang?: Lang;
    highlightId?: string;
    baselineIds?: string[];
    workbench?: boolean;
  }>(),
  { lang: "zh", highlightId: "" },
);
const emit = defineEmits<{ select: [id: string]; relation: [id: string] }>();
const element = ref<HTMLDivElement>();
let graph: cytoscape.Core | undefined;
let resize: ResizeObserver | undefined;
let initialFit = false;

function fitGraph() {
  if (graph && graph.nodes().length) graph.fit(undefined, 52);
}
function zoomGraph(factor: number) {
  if (!graph) return;
  graph.zoom({
    level: Math.max(0.15, Math.min(4, graph.zoom() * factor)),
    renderedPosition: { x: graph.width() / 2, y: graph.height() / 2 },
  });
}
function keyboardPan(event: KeyboardEvent) {
  const movement: Record<string, [number, number]> = {
    ArrowLeft: [32, 0], ArrowRight: [-32, 0], ArrowUp: [0, 32], ArrowDown: [0, -32],
  };
  const offset = movement[event.key];
  if (!offset || !graph) return;
  event.preventDefault();
  graph.panBy({ x: offset[0], y: offset[1] });
}
function label(entity: Entity) {
  let name = entity.name;
  if (typeof entity.properties.balanceMinor === "number")
    name +=
      "\n" +
      (entity.properties.balanceMinor / 100).toLocaleString(
        props.lang === "zh" ? "zh-CN" : "en-US",
      ) +
      " " +
      String(entity.properties.currency ?? "");
  if (entity.properties.exposed)
    name += props.lang === "zh" ? "\n[模拟暴露]" : "\n[simulated exposure]";
  else if (entity.properties.reviewed)
    name += props.lang === "zh" ? "\n[已审核]" : "\n[reviewed]";
  if (entity.properties.riskFlag)
    name +=
      props.lang === "zh" ? "\n[模拟风险标记]" : "\n[simulated risk flag]";
  return name;
}
function update() {
  if (!element.value) return;
  if (!graph) {
    graph = cytoscape({
      container: element.value,
      elements: [],
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "text-wrap": "wrap",
            "text-max-width": "140px",
            "background-color": props.workbench ? "#5798ff" : "#64748b",
            color: props.workbench ? "#e5edf7" : "#172338",
            "font-size": props.workbench ? 12 : 11,
            "text-valign": "bottom",
            "text-margin-y": 8,
            "transition-property": "background-color, border-color",
            "transition-duration": 200,
          },
        },
        {
          selector: "edge",
          style: {
            label: "data(label)",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            width: 1.5,
            "line-color": props.workbench ? "#647e9e" : "#94a3b8",
            "target-arrow-color": props.workbench ? "#647e9e" : "#94a3b8",
            ...(props.workbench ? { color: "#bdd0e8" } : {}),
            "font-size": props.workbench ? 10 : 8,
          },
        },
        { selector: "node.reviewed", style: { "background-color": "#f59e0b" } },
        { selector: "node.exposed", style: { "background-color": "#dc2626" } },
        {
          selector: "node.added",
          style: { "border-width": 3, "border-color": "#10b981" },
        },
        {
          selector: "node.focused",
          style: { "border-width": 4, "border-color": "#2563eb" },
        },
        {
          selector: "edge.focused",
          style: {
            "line-color": "#2563eb",
            "target-arrow-color": "#2563eb",
            width: 3,
          },
        },
        { selector: "edge.hypothesis", style: { "line-style": "dashed" } },
        {
          selector: "edge.disabled",
          style: { opacity: 0.35, "line-style": "dashed" },
        },
        ...(props.workbench ? [
          { selector: "node[kind = 'PERSON']", style: { "background-color": "#6bcfaf" } },
          { selector: "node[kind = 'DOCUMENT']", style: { "background-color": "#7baaff", shape: "round-rectangle" as const } },
          { selector: "node[kind = 'ORGANIZATION']", style: { "background-color": "#f4bc69" } },
          { selector: "node.exposed", style: { "background-color": "#f17c80" } },
        ] : []),
      ],
    });
    graph.on("tap", "node", (e) => emit("select", e.target.id()));
    graph.on("tap", "edge", (e) => emit("relation", e.target.id()));
  }
  const next = [
    ...props.world.entities.map((e) => ({
      data: { id: e.id, label: label(e), kind: e.type },
      classes: [
        e.properties.reviewed ? "reviewed" : "",
        e.properties.exposed ? "exposed" : "",
        props.baselineIds && !props.baselineIds.includes(e.id) ? "added" : "",
        props.highlightId === e.id ? "focused" : "",
      ]
        .filter(Boolean)
        .join(" "),
    })),
    ...props.world.relations.map((e) => ({
      data: {
        id: e.id,
        source: e.sourceId,
        target: e.targetId,
        label:
          e.relationType +
          (!e.enabled
            ? props.lang === "zh"
              ? " [已关闭]"
              : " [disabled]"
            : ""),
      },
      classes: [
        e.enabled ? "" : "disabled",
        e.evidence === "HYPOTHESIS" ? "hypothesis" : "",
        props.highlightId === e.id ? "focused" : "",
      ]
        .filter(Boolean)
        .join(" "),
    })),
  ];
  const ids = new Set(next.map((e) => e.data.id));
  const addedNodes: string[] = [];
  let added = false;
  graph.batch(() => {
    graph!
      .elements()
      .filter((e) => !ids.has(e.id()))
      .remove();
    for (const item of next) {
      const existing = graph!.getElementById(item.data.id);
      if (existing.length) {
        existing.data(item.data);
        existing.classes(item.classes);
      } else {
        const element = graph!.add(item);
        if (element.isNode()) addedNodes.push(item.data.id);
        added = true;
      }
    }
  });
  if (!props.workbench && added) graph.layout({ name: "circle", padding: 55 }).run();
  if (props.workbench && !initialFit && graph.nodes().length) {
    initialFit = true;
    graph.layout({ name: "circle", padding: 67 }).run();
  } else if (props.workbench && addedNodes.length) {
    const area = graph.extent();
    addedNodes.forEach((id, index) => {
      graph!.getElementById(id).position({
        x: area.x2 - area.w * 0.22,
        y: area.y1 + area.h * (index + 1) / (addedNodes.length + 1),
      });
    });
  }
}
onMounted(() => {
  update();
  if (typeof ResizeObserver !== "undefined") {
    resize = new ResizeObserver(() => {
      graph?.resize();
      if (!props.workbench) {
        graph?.layout({ name: "circle", padding: 55 }).run();
        graph?.fit(undefined, 45);
      }
    });
    resize.observe(element.value!);
  }
});
watch(() => [props.world, props.lang, props.highlightId], update, {
  deep: true,
});
onBeforeUnmount(() => {
  resize?.disconnect();
  graph?.destroy();
});
</script>
<template>
  <div :class="{ 'workbench-graph-surface': workbench }">
    <div
      ref="element"
      :class="workbench ? 'workbench-cytoscape' : 'h-[460px] w-full'"
      :role="workbench ? 'group' : 'img'"
      :tabindex="workbench ? 0 : undefined"
      :aria-label="world.name"
      @keydown="workbench && keyboardPan($event)"
    />
    <div v-if="workbench" class="workbench-graph-tools">
      <button type="button" :aria-label="lang === 'zh' ? '放大图谱' : 'Zoom in'" @click="zoomGraph(1.25)">+</button>
      <button type="button" :aria-label="lang === 'zh' ? '缩小图谱' : 'Zoom out'" @click="zoomGraph(0.8)">−</button>
      <button type="button" @click="fitGraph">{{ lang === 'zh' ? '适应画布' : 'Fit graph' }}</button>
    </div>
    <p v-if="workbench" class="workbench-graph-legend">{{ lang === 'zh'
      ? '蓝色矩形：文件 · 绿色：人员 · 琥珀：机构 · 虚线/半透明：假设或关闭关系'
      : 'Blue rectangle: document · Green: person · Amber: organization · Dashed/faded: hypothesis or disabled relation' }}</p>
    <p v-else class="mt-3 text-xs text-slate-600">
      {{
        lang === "zh"
          ? "图例：蓝灰=普通对象；蓝框=当前行动；橙=已审核；红=模拟暴露；绿框=新增对象；虚线/半透明=假设或关闭关系。模拟不等于事实。"
          : "Legend: slate=object; blue border=current action; amber=reviewed; red=simulated exposure; green border=new object; dashed/faded=hypothesis or disabled edge. Simulation is not fact."
      }}
    </p>
  </div>
</template>

<style scoped>
.workbench-graph-surface { display: flex; flex-direction: column; position: relative; min-height: 0; }
.workbench-cytoscape { flex: 1; min-height: 0; }
.workbench-graph-tools { position: absolute; right: 10px; bottom: 40px; display: flex; gap: 5px; }
.workbench-graph-legend { color: #b2c4da; background: #131d2b; border-top: 1px solid #304158; padding: 5px 8px; font-size: 11px; }
.workbench-cytoscape:focus-visible { outline: 2px solid #9ac5ff; outline-offset: -3px; }
</style>
