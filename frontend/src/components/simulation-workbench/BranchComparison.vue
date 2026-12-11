<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from "vue";
import { api } from "../../api";
import type { BusinessOutcome, CompareResult, Difference, Lang, Run, RunState, SchemePair, Workbench } from "../../types";
import { branchOverlay, type GraphViewport } from "../../workbenchEvolution";
import { businessState, comparisonFields } from "../../workbenchPresentation";
import SchemeComparison from "./SchemeComparison.vue";

const Graph = defineAsyncComponent(() => import("../Graph.vue"));
const props = defineProps<{ lang: Lang; runId: string; runs: Run[]; labels: Record<string, string>; branches: { run_id: string; parent_run_id?: string; parent_sequence?: number }[];
  pair?: SchemePair; selection?: Pick<SchemePair, "control" | "scheme"> }>();
const text = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const left = ref("");
const right = ref("");
const busy = ref(false);
const error = ref("");
const advancing = ref(false);
const businessRefresh = ref(0);
const synchronize = ref(true);
const viewports = ref<{ left?: GraphViewport; right?: GraphViewport }>({});
const selected = ref({ left: "", right: "" });
const located = ref<{ left?: {id: string}; right?: {id: string} }>({});
type Side = "left" | "right";
interface Observation { state: RunState; metadata: Workbench; outcome?: BusinessOutcome }
const result = ref<{ report: CompareResult; left: Observation; right: Observation }>();
let request: AbortController | undefined;
watch(() => props.runId, id => {
  left.value = id;
  if (right.value === id || !right.value) right.value = props.runs.find(run => run.id !== id)?.id ?? "";
}, { immediate: true });
watch(() => props.pair ?? props.selection, pair => {
  if (!pair) return;
  left.value = pair.control;
  right.value = pair.scheme;
}, { immediate: true });
watch([left, right], () => {
  request?.abort();
  result.value = undefined;
  busy.value = false;
  error.value = "";
});
onBeforeUnmount(() => request?.abort());

async function advancePair() {
  if (!props.pair || advancing.value) return;
  advancing.value = true;
  error.value = "";
  const ids = [props.pair.control, props.pair.scheme];
  try {
    for (const id of ids) {
      const path = "/runs/" + encodeURIComponent(id);
      if ((await api<Run>(path)).status === "PAUSED") await api(path + "/resume", "POST");
    }
    for (let attempt = 0; attempt < 25; attempt++) {
      if ((await Promise.all(ids.map(id => api<Run>("/runs/" + encodeURIComponent(id)))))
        .every(run => !["PAUSED", "RUNNING"].includes(run.status))) break;
      await new Promise(resolve => setTimeout(resolve, 400));
    }
    await compare();
    businessRefresh.value++;
  } catch {
    error.value = text("无法启动所选模拟分支。", "Unable to start the selected simulation branches.");
  } finally {
    advancing.value = false;
  }
}

async function compare() {
  if (!left.value || !right.value || left.value === right.value) return;
  request?.abort();
  const controller = request = new AbortController();
  const { signal } = controller;
  const a = left.value, b = right.value;
  const read = <T,>(path: string) => api<T>(path, "GET", undefined, {}, signal);
  async function observe(id: string): Promise<Observation> {
    const uri = "/runs/" + encodeURIComponent(id);
    const [state, metadata, outcome] = await Promise.all([
      read<RunState>(uri + "/state"), read<Workbench>(uri + "/workbench"), read<BusinessOutcome>(uri + "/outcome"),
    ]);
    if (state.runId !== id || metadata.runId !== id) throw new Error(text("运行身份不一致", "Run identity mismatch"));
    if (metadata.stateVersion !== state.version || metadata.simulationTime !== state.simulationTime)
      throw new Error(text("读取时运行已变化，请重试。", "The run changed during the read. Please retry."));
    return { state, metadata, outcome: outcome?.version === state.version ? outcome : undefined };
  }
  const stable = (a: Observation, b: Observation) =>
    a.state.version === b.state.version && a.state.simulationTime === b.state.simulationTime
      && a.metadata.eventSequence === b.metadata.eventSequence;
  busy.value = true;
  error.value = "";
  result.value = undefined;
  selected.value = { left: "", right: "" };
  located.value = {};
  viewports.value = {};
  try {
    const [beforeA, beforeB] = await Promise.all([observe(a), observe(b)]);
    const report = await read<CompareResult>("/runs/compare?left=" + encodeURIComponent(a) + "&right=" + encodeURIComponent(b));
    const [afterA, afterB] = await Promise.all([observe(a), observe(b)]);
    if (signal.aborted) return;
    if (report.leftId !== a || report.rightId !== b || !stable(beforeA, afterA) || !stable(beforeB, afterB))
      throw new Error(text("比较时运行已变化，请在状态稳定后重试。", "A run changed during comparison. Retry once both states are stable."));
    result.value = { report, left: afterA, right: afterB };
  } catch (cause) {
    if (!signal.aborted) error.value = String(cause);
  } finally {
    if (!signal.aborted) busy.value = false;
  }
}

const pairings = computed(() => {
  const current = result.value;
  if (!current) return [];
  return (["left", "right"] as const).map(side => {
    const { state, metadata, outcome } = current[side];
    return {
      side, state, metadata, outcome,
      overlay: branchOverlay(current.report.entityDifferences, current.report.relationDifferences, side),
      metrics: side === "left" ? current.report.leftMetrics : current.report.rightMetrics,
      world: { id: state.runId, name: (props.labels[state.runId] ?? state.runId), domainCode: "", ...state },
    };
  });
});
const positions = computed(() => {
  const ids = [...new Set(pairings.value.flatMap(item => item.state.entities.map(node => node.id)))].sort();
  const radius = Math.max(90, ids.length * 14);
  return new Map(ids.map((id, index) => {
    const angle = (index / ids.length) * 2 * Math.PI - Math.PI / 2;
    return [id, { x: radius * Math.cos(angle), y: radius * Math.sin(angle) }];
  }));
});
const differsInTime = computed(() => result.value && result.value.left.state.simulationTime !== result.value.right.state.simulationTime);
const differsInObjective = computed(() => result.value &&
  JSON.stringify(result.value.left.metadata.evaluationPolicy) !== JSON.stringify(result.value.right.metadata.evaluationPolicy));
const differsInRules = computed(() => {
  if (!result.value) return false;
  const rules = (meta: Workbench) => (meta.frozenRules ?? []).map(rule => rule.id + ":" + rule.revision).sort().join(",");
  return rules(result.value.left.metadata) !== rules(result.value.right.metadata);
});
const sharedCut = computed(() => {
  if (!result.value) return;
  const a = props.branches.find(branch => branch.run_id === result.value?.report.leftId);
  const b = props.branches.find(branch => branch.run_id === result.value?.report.rightId);
  if (a?.parent_run_id && a.parent_run_id === b?.parent_run_id && a.parent_sequence != null && a.parent_sequence === b.parent_sequence)
    return { parent: a.parent_run_id, sequence: a.parent_sequence };
});
const visibleDifferences = computed(() => {
  if (!result.value) return [];
  const { report, left, right } = result.value;
  const entities = new Map([...left.state.entities, ...right.state.entities].map(node => [node.id, node.name]));
  const edges = new Map([...left.state.relations, ...right.state.relations].map(edge => [edge.id, edge]));
  return [...report.entityDifferences, ...report.relationDifferences].map(item => {
    const edge = edges.get(item.id);
    const name = entities.get(item.id) ?? (edge
      ? `${entities.get(edge.sourceId) ?? edge.sourceId} → ${entities.get(edge.targetId) ?? edge.targetId} · ${edge.relationType}`
      : item.id);
    return { ...item, name, fields: comparisonFields(item) };
  });
});
function locate(id: string) {
  const targets = pairings.value.map(item => [item.side, item.state.entities.some(node => node.id === id)
    || item.state.relations.some(edge => edge.id === id)] as const);
  for (const [side, present] of targets) {
    selected.value[side] = present ? id : "";
    located.value[side] = present ? { id } : undefined;
  }
}
function displayField(field: string, value: unknown) {
  if (value === undefined) return "—";
  if (field === "status") return businessState({ status: value }, props.lang)?.label ?? String(value);
  if (field === "enabled" && typeof value === "boolean") return value ? text("启用", "Enabled") : text("禁用", "Disabled");
  return typeof value === "string" ? value : JSON.stringify(value);
}
function updateViewport(side: Side, viewport: GraphViewport) {
  if (synchronize.value) viewports.value = { ...viewports.value, [side === "left" ? "right" : "left"]: viewport };
}
function focus(side: Side, id: string) {
  selected.value[side] = id;
  if (!synchronize.value) return;
  const peer = pairings.value.find(item => item.side !== side);
  if (peer) selected.value[peer.side] = peer.state.entities.some(item => item.id === id)
    || peer.state.relations.some(item => item.id === id) ? id : "";
}
function formatValue(value: unknown) {
  return value == null ? text("不存在", "Absent") : JSON.stringify(value, null, 2);
}
function changeLabel(item: Difference) {
  return item.before == null ? text("新增", "Added") : item.after == null ? text("删除", "Removed") : text("变化", "Changed");
}
</script>

<template>
  <section class="branch-comparison" :aria-label="text('方案比较', 'Plan comparison')">
    <form class="comparison-toolbar" @submit.prevent="compare">
      <label>{{ text("左侧运行", "Left run") }} <select v-model="left">
        <option value="">—</option><option v-for="run in runs" :key="run.id" :value="run.id">{{ labels[run.id] ?? run.id }}</option>
      </select></label>
      <label>{{ text("右侧运行", "Right run") }} <select v-model="right">
        <option value="">—</option><option v-for="run in runs" :key="run.id" :value="run.id">{{ labels[run.id] ?? run.id }}</option>
      </select></label>
      <button class="workbench-emphasis" :disabled="busy || !left || !right || left === right">{{ text("比较当前状态", "Compare current states") }}</button>
      <label><input type="checkbox" v-model="synchronize" /> {{ text("同步视图", "Sync views") }}</label>
    </form>
    <button v-if="pair && left === pair.control && right === pair.scheme" type="button" :disabled="advancing"
      @click="advancePair">{{ advancing ? text('正在运行两支…','Running both schemes…') : text('运行两支至评价时点','Run both schemes to evaluation') }}</button>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="busy" role="status">{{ text("正在读取两个运行…", "Reading both runs…") }}</p>
    <p v-if="!result && !busy" class="comparison-note">{{ text("选择两个运行，比较服务端记录的当前快照。", "Select two runs to compare their current server snapshots.") }}</p>
    <template v-if="result">
      <div class="comparison-note">
        <strong>{{ text("当前状态比较", "Current state comparison") }}</strong> ·
        {{ result.report.entityDifferences.length }} {{ text("个对象差异", "object differences") }} ·
        {{ result.report.relationDifferences.length }} {{ text("个关系差异", "relationship differences") }}
        <p v-if="result.report.comparableDataBaseline === false" role="status">{{ text("外部知识基线不同，不能直接比较干预效果。", "External knowledge baselines differ. Intervention effects are not directly comparable.") }}</p>
        <span v-if="sharedCut" :title="sharedCut.parent"> · {{ text("共同父运行切点", "Shared parent cut") }} · #{{ sharedCut.sequence }}</span>
        <p v-if="differsInTime">{{ text("模拟时点不同。", "Simulation times differ.") }}</p>
        <p v-if="differsInObjective">{{ text("评价策略或目标范围不同。", "Evaluation policies or objective scopes differ.") }}</p>
        <p v-if="differsInRules">{{ text("冻结规则修订不同。", "Frozen rule revisions differ.") }}</p>
        <p>{{ text("图谱差异需结合分支基线、规则与评价条件解读。", "Interpret graph differences with branch baselines, rules and evaluation conditions.") }}</p>
      </div>
      <div class="comparison-graphs">
        <article v-for="item in pairings" :key="item.side + item.state.runId" :data-side="item.side" :data-run-id="item.state.runId">
          <header>
            <strong>{{ item.side === "left" ? text("左", "Left") : text("右", "Right") }} · {{ labels[item.state.runId] ?? item.state.runId }}</strong>
            <span v-if="item.metadata.status">{{ item.metadata.status }}</span>
            <span>T{{ item.state.simulationTime }} · v{{ item.state.version }} · #{{ item.metadata.eventSequence }}</span>
            <details><summary>{{ text("运行标识", "Run ID") }}</summary><code>{{ item.state.runId }}</code></details>
            <span v-if="item.metadata.coverage">{{ text("覆盖修订", "Coverage revision") }} {{ item.metadata.coverage.revision }}</span>
          </header>
          <Graph v-if="item.state.entities.length" class="comparison-canvas" workbench :world="item.world" :lang="lang"
            :branch-diff="item.overlay" :positions="positions" :viewport="viewports[item.side]"
            :sync-viewport="synchronize" :highlight-id="selected[item.side]" :locate="located[item.side]"
            @select="focus(item.side, $event)" @relation="focus(item.side, $event)" @viewport="updateViewport(item.side, $event)" />
          <p v-else>{{ text("此运行图谱为空。", "This run graph is empty.") }}</p>
          <p class="comparison-outcome">{{ text("业务评价", "Business evaluation") }} ·
            {{ item.outcome?.result ?? text("当前快照暂无评价", "No evaluation for this snapshot") }}
          </p>
        </article>
      </div>
      <div v-if="visibleDifferences.length" class="comparison-summary" tabindex="0" :aria-label="text('实际属性差异', 'Actual property differences')">
        <table>
          <thead><tr>
            <th scope="col">{{ text("对象或关系", "Object or relationship") }}</th>
            <th scope="col">{{ text("属性", "Field") }}</th>
            <th scope="col">{{ text("左侧值", "Left value") }}</th>
            <th scope="col">{{ text("右侧值", "Right value") }}</th>
          </tr></thead>
          <tbody v-for="item in visibleDifferences" :key="item.id" :data-difference-id="item.id">
            <tr v-for="(field, index) in item.fields.length ? item.fields : [{ field: '', property: false, left: undefined, right: undefined }]"
              :key="field.field + ':' + field.property">
              <th v-if="index === 0" scope="rowgroup" :rowspan="Math.max(1, item.fields.length)">
                <button type="button" :title="item.id" :aria-pressed="selected.left === item.id || selected.right === item.id"
                  @click="locate(item.id)">{{ item.name }}</button>
                <small>{{ changeLabel(item) }}</small>
              </th>
              <td>{{ field.field === 'status' ? text('状态', 'Status') : field.field === 'enabled' ? text('启用状态', 'Availability') : field.field || '—' }}</td>
              <td :title="displayField('', field.left)">{{ displayField(field.field, field.left) }}</td>
              <td :title="displayField('', field.right)">{{ displayField(field.field, field.right) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <details class="comparison-diff">
        <summary>{{ text("评价与业务指标详情", "Evaluation and business metrics") }}</summary>
        <div class="comparison-values"><pre v-for="item in pairings" :key="item.side">{{ formatValue({ outcome: item.outcome, metrics: item.metrics }) }}</pre></div>
      </details>
      <details class="comparison-diff">
        <summary>{{ text("对象与关系差异详情", "Object and relationship changes") }}</summary>
        <div v-for="[key, title, changes] in [
          ['entities', text('对象', 'Objects'), result.report.entityDifferences],
          ['relations', text('关系', 'Relationships'), result.report.relationDifferences],
        ] as const" :key="key">
          <h4>{{ title }}</h4>
          <details v-for="item in changes" :key="item.id">
            <summary>{{ changeLabel(item) }} · {{ item.id }}</summary>
            <button type="button" @click="locate(item.id)">{{ text("定位", "Locate") }}</button>
            <div class="comparison-values"><pre>{{ formatValue(item.before) }}</pre><pre>{{ formatValue(item.after) }}</pre></div>
          </details>
        </div>
      </details>
    </template>
    <SchemeComparison v-if="left && right && left !== right" :key="businessRefresh"
      :lang="lang" :control="left" :scheme="right" :runs="runs" :labels="labels"
      :auto="businessRefresh > 0 || Boolean(selection)" />
  </section>
</template>

<style scoped>
.branch-comparison { flex: 1; display: flex; flex-direction: column; overflow: auto; min-height: 0; padding: 8px; gap: 7px; }
.comparison-toolbar, article header { display: flex; align-items: baseline; flex-wrap: wrap; gap: 5px 10px; }
.comparison-toolbar label { display: inline-flex; align-items: center; gap: 5px; }
.comparison-toolbar select { max-width: min(24vw, 180px); }
.comparison-note, article header, .comparison-outcome, .comparison-diff { background: #172437; padding: 6px; color: #c9d9eb; }
.comparison-note [role="status"] { color: #ffd798; }
.comparison-graphs, .comparison-values { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.comparison-graphs { flex: 1 0 auto; min-height: 282px; }
.comparison-summary { flex: 0 0 auto; min-height: 48px; max-height: 118px; overflow: auto; background: #172437; border: 1px solid #304158; border-radius: 6px; }
.comparison-summary table { width: 100%; font-size: 12px; table-layout: fixed; text-align: left; }
.comparison-summary :is(th, td) { padding: 3px 7px; overflow-wrap: anywhere; border-bottom: 1px solid #304158; vertical-align: top; }
.comparison-summary thead { position: sticky; top: 0; background: #20334a; }
.comparison-summary thead th:first-child { width: 34%; }
.comparison-summary button { text-align: left; }
.comparison-summary small { margin-left: 5px; color: #bbcae2; }
article { display: flex; flex-direction: column; min-width: 0; overflow: hidden; border: 1px solid #304158; border-radius: 6px; }
article code { font-size: 10px; overflow-wrap: anywhere; }
.comparison-canvas { flex: 1; min-height: 165px; }
article pre, .comparison-diff pre { max-height: 10rem; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
