<script setup lang="ts">
import { computed, ref } from "vue";
import type { Lang } from "../../types";

const props = defineProps<{
  lang: Lang;
  runId?: string;
  version?: number;
  sequence: number;
  live: boolean;
}>();
const text = computed(() => props.lang === "zh" ? {
  title: "推演工作台", views: "工作台视图", analysis: "研判分析", evolution: "演化推演", compare: "方案比较",
  panels: "工作区面板", scenario: "场景与分支",
  insights: "分析面板", graph: "图谱画布", timeline: "历史回放时间线",
  summary: "研判结果", tasks: "任务", objects: "对象", evidence: "证据", knowledge: "审批",
} : {
  title: "Simulation Workbench", views: "Workbench views", analysis: "Analysis", evolution: "Evolution", compare: "Compare plans",
  panels: "Workspace panels", scenario: "Scenario & branches",
  insights: "Analysis panel", graph: "Graph canvas", timeline: "Replay timeline",
  summary: "Results", tasks: "Tasks", objects: "Objects", evidence: "Evidence", knowledge: "Approvals",
});

const panel = ref<"summary" | "tasks" | "objects" | "evidence" | "knowledge">("summary");
const view = defineModel<"analysis" | "evolution" | "compare">("view", { default: "analysis" });
const left = ref(true);
const right = ref(true);
const timeline = ref(true);
const timelineExpanded = ref(false);
function inspectObject() {
  right.value = true;
  panel.value = "objects";
}
function inspectEvent() {
  right.value = true;
  panel.value = "evidence";
}
function inspectBusiness() {
  right.value = true;
  panel.value = "summary";
}
defineExpose({ inspectObject, inspectEvent, inspectBusiness });
</script>

<template>
  <section class="simulation-workbench" data-testid="simulation-workbench"
    :data-run-id="runId" :data-version="version" :data-sequence="sequence" :data-mode="live ? 'live' : 'history'"
    :class="{ 'without-left': !left, 'without-right': !right, 'without-timeline': !timeline, 'expanded-timeline': timelineExpanded }">
    <header class="workbench-toolbar">
      <h2>{{ text.title }}</h2>
      <div class="workbench-views" role="group" :aria-label="text.views">
        <button :aria-pressed="view === 'analysis'" @click="view = 'analysis'; panel = 'summary'">{{ text.analysis }}</button>
        <button :aria-pressed="view === 'evolution'" @click="view = 'evolution'; panel = 'tasks'">{{ text.evolution }}</button>
        <button :aria-pressed="view === 'compare'" @click="view = 'compare'">{{ text.compare }}</button>
      </div>
      <div class="workbench-controls"><slot name="controls" /></div>
    </header>
    <div class="workbench-status">
      <div class="workbench-indicators"><slot name="status" /></div>
      <div class="workbench-toggles" role="group" :aria-label="text.panels">
        <button v-if="runId" :aria-pressed="right && panel === 'summary'" @click="inspectBusiness">
          {{ lang === 'zh' ? '业务视角' : 'Business view' }}
        </button>
        <button v-if="runId" :aria-pressed="right && panel === 'evidence'" @click="inspectEvent">
          {{ lang === 'zh' ? '技术视角' : 'Technical view' }}
        </button>
        <button :aria-expanded="left" aria-controls="workbench-scenario" @click="left = !left">{{ text.scenario }}</button>
        <button :aria-expanded="right" aria-controls="workbench-insights" @click="right = !right">{{ text.insights }}</button>
        <button :aria-expanded="timeline" aria-controls="workbench-timeline" @click="timeline = !timeline">{{ text.timeline }}</button>
      </div>
    </div>
    <slot name="errors" />
    <div class="workbench-grid">
      <aside v-show="left" id="workbench-scenario" class="workbench-side workbench-scenario" :aria-label="text.scenario">
        <h3 class="workbench-heading">{{ text.scenario }}</h3>
        <div class="workbench-scroll"><slot name="scenario" /></div>
      </aside>
      <section class="workbench-graph" :aria-label="text.graph">
        <slot v-if="view === 'compare'" name="comparison" />
        <slot v-else name="canvas" />
      </section>
      <aside v-show="right" id="workbench-insights" class="workbench-side workbench-insights" :aria-label="text.insights">
        <div class="workbench-panels" role="group" :aria-label="text.insights">
          <button v-for="item in (['summary','tasks','objects','evidence','knowledge'] as const)" :key="item"
            :aria-pressed="panel === item" @click="panel = item">{{ text[item] }}</button>
        </div>
        <div class="workbench-scroll">
          <slot :name="panel" />
        </div>
      </aside>
    </div>
    <section v-show="timeline" id="workbench-timeline" class="workbench-timeline" :aria-label="text.timeline">
      <slot name="timeline" :expanded="timelineExpanded" :toggle-height="() => timelineExpanded = !timelineExpanded" />
    </section>
  </section>
</template>

<style scoped>
.simulation-workbench {
  --work-bg: #0b111b;
  --work-panel: #131d2b;
  --work-border: #304158;
  --work-text: #e5edf7;
  --work-muted: #a1b2c6;
  --work-accent: #8ebcff;
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-height: 0;
  color: var(--work-text);
  font-size: 13px;
}
.workbench-toolbar, .workbench-status, .workbench-side, .workbench-graph, .workbench-timeline {
  background: var(--work-panel);
  border: 1px solid var(--work-border);
  border-radius: 8px;
  min-width: 0;
}
.workbench-toolbar, .workbench-status, .workbench-views, .workbench-controls, .workbench-toggles, .workbench-indicators, .workbench-panels {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.workbench-toolbar, .workbench-status { padding: 7px 10px; }
.workbench-toolbar h2 { color: var(--work-text); font-size: 16px; font-weight: 650; margin-right: 10px; }
.workbench-controls, .workbench-toggles { margin-left: auto; }
.workbench-grid {
  display: grid;
  min-height: 0;
  flex: 1 1 auto;
  gap: 7px;
  grid-template-areas: "scenario graph insights";
  grid-template-rows: minmax(0, 1fr);
  grid-template-columns: clamp(165px, 14vw, 242px) minmax(0, 1fr) clamp(265px, 20vw, 330px);
}
.without-left .workbench-grid { grid-template-areas: "graph insights"; grid-template-columns: minmax(0, 1fr) clamp(265px, 20vw, 330px); }
.without-right .workbench-grid { grid-template-areas: "scenario graph"; grid-template-columns: clamp(165px, 14vw, 242px) minmax(0, 1fr); }
.without-left.without-right .workbench-grid { grid-template-areas: "graph"; grid-template-columns: minmax(0, 1fr); }
.workbench-scenario { grid-area: scenario; }
.workbench-insights { grid-area: insights; }
.workbench-graph {
  grid-area: graph;
  position: relative;
  background-color: #0d1623;
  background-image: radial-gradient(#293b51 1px, transparent 1px);
  background-size: 22px 22px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.workbench-side { display: flex; flex-direction: column; min-height: 0; }
.workbench-heading, .workbench-panels { margin: 0; padding: 8px; border-bottom: 1px solid var(--work-border); font-weight: 600; }
.workbench-scroll { flex: 1 1 0; overflow: auto; min-height: 0; padding: 10px; overflow-wrap: anywhere; }
.workbench-timeline {
  display: flex;
  flex-direction: column;
  flex: 0 0 clamp(180px, 25vh, 245px);
  overflow: hidden;
  min-height: 0;
  padding: 9px 10px;
}
.expanded-timeline .workbench-timeline { flex-basis: clamp(225px, 34vh, 360px); }
.simulation-workbench :deep(button:not([role="tab"])), .simulation-workbench :deep(select) {
  border: 1px solid #415775;
  border-radius: 5px;
  background: #1a2b40;
  color: var(--work-text);
  padding: 3px 7px;
}
.simulation-workbench :deep(button:hover:not(:disabled)),
.simulation-workbench :deep(button[aria-pressed="true"]), .simulation-workbench :deep(.workbench-emphasis) {
  background: #224c76;
  border-color: #78aaf6;
  color: #f2f7ff;
}
.simulation-workbench :deep(button:disabled) { cursor: default; }
.simulation-workbench :deep(:is(a, button, select, input, summary):focus-visible) { outline: 2px solid #9ac5ff; outline-offset: 2px; }
.simulation-workbench :deep(a) { color: #a7ccff; }
.simulation-workbench :deep(select) { width: auto; max-width: 100%; min-width: 0; }
.simulation-workbench :deep(.panel),
.workbench-scroll :deep([class*="bg-slate-50"]), .workbench-scroll :deep([class*="bg-white"]),
.workbench-scroll :deep([class*="bg-amber-50"]), .workbench-scroll :deep([class*="bg-blue-50"]) {
  background: #172437;
  color: var(--work-text);
  border-color: var(--work-border);
}
.workbench-scroll :deep([class*="text-slate-"]), .workbench-scroll :deep([class*="text-blue-"]) { color: var(--work-muted); }
.workbench-scroll :deep([class*="text-red-"]), .simulation-workbench :deep([role="alert"]) { color: #ffacae; }
.workbench-scroll :deep([class*="text-amber-"]), .workbench-scroll :deep([class*="text-orange-"]) { color: #ffd798; }
.workbench-scroll :deep(input:not([type="checkbox"]):not([type="range"])), .workbench-scroll :deep(textarea) {
  background: #19293d;
  color: var(--work-text);
  border-color: var(--work-border);
}
.workbench-scroll :deep(pre) { white-space: pre-wrap; overflow-wrap: anywhere; }
@media (max-width: 1050px), (max-height: 700px) {
  .simulation-workbench { height: auto; }
  .workbench-grid { grid-template-rows: minmax(410px, 55vh); }
  .workbench-scroll { max-height: 55vh; }
  .workbench-timeline { min-height: 155px; }
}
@media (max-width: 760px) {
  .simulation-workbench .workbench-grid { display: flex; flex-direction: column; }
  .workbench-graph { order: -1; min-height: 370px; }
  .workbench-scroll { flex: 0 1 auto; max-height: 34vh; }
  .workbench-controls, .workbench-toggles { margin-left: 0; }
}
</style>
