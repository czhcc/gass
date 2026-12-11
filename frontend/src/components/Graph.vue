<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from "vue";
import cytoscape from "cytoscape";
import { businessState, stateColors } from "../workbenchPresentation";
import type { GraphOverlay } from "../graphEvidence";
import type { BranchOverlay, CandidateLayer, GraphViewport } from "../workbenchEvolution";
import type { Entity, Lang, World } from "../types";
const props = withDefaults(
  defineProps<{
    world: Pick<World, "id" | "name" | "domainCode" | "entities" | "relations">;
    lang?: Lang;
    highlightId?: string;
    baselineIds?: string[];
    workbench?: boolean;
    evidence?: GraphOverlay;
    candidate?: CandidateLayer;
    branchDiff?: BranchOverlay;
    positions?: ReadonlyMap<string, cytoscape.Position>;
    viewport?: GraphViewport;
    syncViewport?: boolean;
    locate?: { id: string };
  }>(),
  { lang: "zh", highlightId: "" },
);
const emit = defineEmits<{ select: [id: string]; relation: [id: string]; viewport: [view: GraphViewport] }>();
const element = ref<HTMLDivElement>();
const stateById = computed(() => new Map(props.world.entities.map(entity => [entity.id, businessState(entity.properties, props.lang)])));
const representedStates = computed(() => {
  const known = new Map<string, { tone: string; label: string }>();
  for (const [id, state] of stateById.value) {
    if (state && (!props.evidence?.subgraph || props.evidence.nodes.has(id))) known.set(state.label, state);
  }
  return [...known.values()];
});
let graph: cytoscape.Core | undefined;
let resize: ResizeObserver | undefined;
let initialFit = false;
let appliedPositions = props.positions;
let fullGraphViewport: { zoom: number; pan: cytoscape.Position } | undefined;
let applyingViewport = false;
const savedPositions = new Map<string, cytoscape.Position>();

function readViewport(): GraphViewport | undefined {
  if (!graph) return;
  const pan = graph.pan(), zoom = graph.zoom();
  return { x: (graph.width() / 2 - pan.x) / zoom, y: (graph.height() / 2 - pan.y) / zoom, zoom };
}

function fitPadding(canvas: cytoscape.Core) {
  const shortSide = Math.min(canvas.width(), canvas.height());
  return props.branchDiff ? Math.min(24, shortSide * 0.08) : Math.min(52, shortSide * 0.14);
}
function fitGraph() {
  if (graph && graph.nodes().length) graph.fit(undefined, fitPadding(graph));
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
          { selector: "node[businessColor]", style: { "outline-width": 2, "outline-offset": 3, "outline-color": "data(businessColor)" } },
          { selector: ".evidence-muted", style: { opacity: 0.48 } },
          { selector: "node.evidence-marked", style: { "border-width": 2, "border-color": "#92bcff" } },
          { selector: "edge.evidence-marked", style: { width: 4, "line-color": "#6cb6ff", "target-arrow-color": "#6cb6ff", opacity: 1 } },
          { selector: "edge.evidence-candidate", style: { "line-style": "dashed" as const, width: 2, "line-color": "#d9a968", "target-arrow-color": "#d9a968", opacity: 0.85 } },
          { selector: "node.evidence-counted", style: { "border-width": 4, "border-color": "#77e1b5" } },
          { selector: "node.evidence-changed", style: { "border-width": 4, "border-color": "#f4bc69" } },
          { selector: "node.preview", style: { "background-color": "#322b53", "border-width": 3, "border-style": "dashed" as const, "border-color": "#d1a7ff" } },
          { selector: "edge.preview", style: { "line-color": "#d1a7ff", "target-arrow-color": "#d1a7ff", "line-style": "dashed" as const, width: 2 } },
          { selector: "node.diff-added", style: { "border-width": 4, "border-color": "#69e3b4" } },
          { selector: "node.diff-removed", style: { "border-width": 4, "border-color": "#ff8899" } },
          { selector: "node.diff-changed", style: { "border-width": 4, "border-color": "#ffd287" } },
          { selector: "edge.diff-added", style: { width: 3, "line-color": "#69e3b4", "target-arrow-color": "#69e3b4" } },
          { selector: "edge.diff-removed", style: { width: 3, "line-color": "#ff8899", "target-arrow-color": "#ff8899" } },
          { selector: "edge.diff-changed", style: { width: 3, "line-color": "#ffd287", "target-arrow-color": "#ffd287", opacity: 0.85 } },
          { selector: ".focused", style: { "underlay-color": "#82c9ff", "underlay-opacity": 0.6, "underlay-padding": 5 } },
          { selector: "node[score]", style: { width: "mapData(score, 0, 1, 25, 52)", height: "mapData(score, 0, 1, 25, 52)",
            "background-color": "mapData(score, 0, 1, #48627c, #79d5f3)" } },
        ] : []),
      ],
    });
    graph.on("tap", "node", (e) => { if (!e.target.hasClass("preview")) emit("select", e.target.id()); });
    graph.on("tap", "edge", (e) => { if (!e.target.hasClass("preview")) emit("relation", e.target.id()); });
    graph.on("viewport", () => {
      if (!props.syncViewport || applyingViewport || !initialFit) return;
      const view = readViewport();
      if (view) emit("viewport", view);
    });
  }
  const evidence = props.evidence;
  const maximum = Math.max(0, ...(evidence?.metrics.values() ?? []));
  const vertices = props.world.entities.filter(entity => !evidence?.subgraph || evidence.nodes.has(entity.id));
  const vertexIds = new Set(vertices.map(entity => entity.id));
  const relations = props.world.relations.filter(edge => vertexIds.has(edge.sourceId) && vertexIds.has(edge.targetId)
    && (!evidence?.subgraph || evidence.edges.has(edge.id) || evidence.candidates.has(edge.id)));
  const next: cytoscape.ElementDefinition[] = [
    ...vertices.map((e) => {
      const order = evidence?.orders.get(e.id);
      const score = evidence?.metrics.get(e.id);
      const counted = evidence?.counted.has(e.id);
      const state = props.workbench ? stateById.value.get(e.id) : undefined;
      return {
        data: {
          id: e.id, kind: e.type,
          label: (order ? order.join("/") + " · " : "") + label(e) +
            (counted ? (props.lang === "zh" ? " [计数]" : " [counted]") : "") +
            (state ? "\n" + (state.label.length > 24 ? state.label.slice(0, 24) + "…" : state.label) : ""),
          ...(state ? { businessColor: stateColors[state.tone] } : {}),
          ...(score != null ? { score: maximum > 0 ? score / maximum : 0 } : {}),
        },
        classes: [
          evidence?.nodes.has(e.id) ? "evidence-marked" : evidence?.nodes.size ? "evidence-muted" : "",
          counted ? "evidence-counted" : "",
          evidence?.changed && evidence.nodes.has(e.id) ? "evidence-changed" : "",
          e.properties.reviewed ? "reviewed" : "",
          e.properties.exposed ? "exposed" : "",
          props.baselineIds && !props.baselineIds.includes(e.id) ? "added" : "",
          props.highlightId === e.id ? "focused" : "",
          props.branchDiff?.nodes.has(e.id) ? "diff-" + props.branchDiff.nodes.get(e.id) : "",
        ]
          .filter(Boolean)
          .join(" "),
      };
    }),
    ...relations.map((e) => ({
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
        evidence?.edges.has(e.id) ? "evidence-marked" : evidence?.candidates.has(e.id) ? "evidence-candidate"
          : evidence?.nodes.size ? "evidence-muted" : "",
        e.evidence === "HYPOTHESIS" ? "hypothesis" : "",
        props.highlightId === e.id ? "focused" : "",
        props.branchDiff?.edges.has(e.id) ? "diff-" + props.branchDiff.edges.get(e.id) : "",
      ]
        .filter(Boolean)
        .join(" "),
    })),
  ];
  next.push(
    ...(props.candidate?.nodes.map(node => ({ data: { id: node.id, label: node.label }, classes: "preview", selectable: false })) ?? []),
    ...(props.candidate?.edges.map(edge => ({ data: edge, classes: "preview", selectable: false })) ?? []),
  );
  const ids = new Set(next.map((e) => e.data.id));
  const addedNodes: string[] = [];
  let added = false;
  graph.batch(() => {
    graph!
      .elements()
      .filter((e) => !ids.has(e.id()))
      .forEach(e => {
        if (e.isNode() && !e.hasClass("preview")) savedPositions.set(e.id(), { ...e.position() });
        e.remove();
      });
    for (const item of next) {
      const existing = graph!.getElementById(item.data.id!);
      if (existing.length) {
        if (!("score" in item.data)) existing.removeData("score");
        if (!("businessColor" in item.data)) existing.removeData("businessColor");
        existing.data(item.data);
        existing.classes(item.classes ?? "");
      } else {
        const element = graph!.add(item);
        if (element.isNode()) addedNodes.push(element.id());
        added = true;
      }
    }
  });
  if (props.positions && graph.nodes().length) {
    applyingViewport = true;
    if (!initialFit || appliedPositions !== props.positions) {
      graph.nodes().positions(node => props.positions?.get(node.id()) ?? node.position());
      appliedPositions = props.positions;
    }
    if (!initialFit) fitGraph();
    initialFit = true;
    applyingViewport = false;
    return;
  }
  if (!props.workbench && added) graph.layout({ name: "circle", padding: 55 }).run();
  if (props.workbench && !initialFit && graph.nodes().length) {
    initialFit = true;
    graph.layout({ name: "circle", padding: fitPadding(graph) }).run();
  } else if (props.workbench && addedNodes.length) {
    const area = graph.extent();
    addedNodes.forEach((id, index) => {
      graph!.getElementById(id).position(savedPositions.get(id) ?? {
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
watch(() => [props.world, props.lang, props.highlightId, props.evidence, props.candidate, props.branchDiff, props.positions], update, { deep: true });
watch(() => props.viewport, view => {
  if (!view || !graph || !props.syncViewport) return;
  applyingViewport = true;
  graph.viewport({ zoom: view.zoom, pan: {
    x: graph.width() / 2 - view.x * view.zoom,
    y: graph.height() / 2 - view.y * view.zoom,
  } });
  applyingViewport = false;
});
watch(() => props.evidence, (evidence, previous) => {
  if (!graph) return;
  if (evidence?.subgraph) {
    if (!previous?.subgraph) fullGraphViewport = { zoom: graph.zoom(), pan: { ...graph.pan() } };
    if (graph.nodes().length) fitGraph();
  } else if (previous?.subgraph && fullGraphViewport) {
    graph.viewport(fullGraphViewport);
    fullGraphViewport = undefined;
  }
}, { flush: "post" });
watch(() => props.locate, point => {
  if (!point || !graph) return;
  const match = graph.getElementById(point.id);
  if (!match.length) return;
  const box = match.renderedBoundingBox();
  if (box.x1 >= 0 && box.y1 >= 0 && box.x2 <= graph.width() && box.y2 <= graph.height()) return;
  applyingViewport = true;
  graph.center(match);
  applyingViewport = false;
}, { flush: "post" });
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
      :data-highlight-id="highlightId || undefined"
      :data-preview-nodes="candidate?.nodes.length"
      :data-preview-edges="candidate?.edges.length"
      :data-diff-nodes="branchDiff?.nodes.size"
      :data-diff-edges="branchDiff?.edges.size"
      :data-evidence-nodes="evidence?.nodes.size"
      :data-evidence-edges="evidence?.edges.size"
      :data-evidence-candidates="evidence?.candidates.size"
      @keydown="workbench && keyboardPan($event)"
    />
    <div v-if="workbench" class="workbench-graph-tools">
      <button type="button" :aria-label="lang === 'zh' ? '放大图谱' : 'Zoom in'" @click="zoomGraph(1.25)">+</button>
      <button type="button" :aria-label="lang === 'zh' ? '缩小图谱' : 'Zoom out'" @click="zoomGraph(0.8)">−</button>
      <button type="button" @click="fitGraph">{{ lang === 'zh' ? '适应画布' : 'Fit graph' }}</button>
    </div>
    <div v-if="workbench && representedStates.length" class="workbench-state-legend"
      :aria-label="lang === 'zh' ? '业务状态图例' : 'Business state legend'">
      <span class="state-key">{{ lang === 'zh' ? '外圈与文字：业务状态' : 'Outer ring and label: business state' }}</span>
      <span v-for="state in representedStates" :key="state.label" :style="{ '--state-color': stateColors[state.tone] }">{{ state.label }}</span>
    </div>
    <p v-if="workbench && branchDiff" class="workbench-graph-legend">{{ lang === "zh" ? "内框 / 边线：绿新增 · 红删除 · 琥珀变化" : "Inner border / edge: green added · red removed · amber changed" }}</p>
    <p v-else-if="workbench && candidate" class="workbench-graph-legend">{{ lang === "zh" ? "紫色虚线：外部候选，尚未导入" : "Purple dashes: external candidate pending import" }}</p>
    <p v-else-if="workbench && evidence" class="workbench-graph-legend">
      {{ lang === 'zh' ? '内框：证据对象 · 实线：精确关系 · 琥珀虚线：候选关系 · 数字：路径步序'
        : 'Inner border: evidence object · Solid: verified relation · Amber dashes: candidates · Numbers: path order' }}
    </p>
    <p v-else-if="workbench" class="workbench-graph-legend">{{ lang === 'zh'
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
.workbench-graph-tools { position: absolute; right: 10px; top: 10px; display: flex; gap: 5px; }
.workbench-state-legend { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 8px; padding: 4px 8px; color: #c6d4e7; background: #131d2b; font-size: 11px; overflow-wrap: anywhere; }
.workbench-state-legend span:not(.state-key)::before { content: ""; display: inline-block; width: 7px; height: 7px; margin-right: 4px; border: 1.5px solid var(--state-color); border-radius: 50%; }
.workbench-graph-legend { color: #b2c4da; background: #131d2b; border-top: 1px solid #304158; padding: 5px 8px; font-size: 11px; }
.workbench-cytoscape:focus-visible { outline: 2px solid #9ac5ff; outline-offset: -3px; }
</style>
