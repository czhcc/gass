<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from "vue";
import MapCanvas from "../MapCanvas.vue"
import FlowCanvas from '../FlowCanvas.vue'
import type { EvaluationResult } from '../../businessEvaluation'
import { api, observeGrantChanges } from "../../api";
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
interface Observation { evaluation?:EvaluationResult; state: RunState; metadata: Workbench; outcome?: BusinessOutcome }
const result = ref<{ report: CompareResult; left: Observation; right: Observation }>();
const comparisonCanvas=ref<'flow'|'graph'|'map'>('graph')
const zoom=ref(1)
const commonLayout=computed(()=>{
 const a=result.value?.left.metadata.setup, b=result.value?.right.metadata.setup
 if(a&&b&&a.tick===b.tick&&(a.layout.nodes.length||a.layout.geo)&&JSON.stringify(a.layout)===JSON.stringify(b.layout))return a.layout
})
const ready=computed(()=>pairings.value.every(item=>!item.metadata.setup||
 (item.state.simulationTime===item.metadata.setup.tick&&item.evaluation?.tick===item.metadata.setup.tick
 &&item.evaluation?.version===item.state.version && item.evaluation?.values.length)))
let request: AbortController | undefined;
let unsubscribe=()=>{}

watch(() => [props.runId, props.selection, props.pair] as const, ([id, selection, pair]) => {
  const chosen = selection ?? pair;
  left.value = chosen?.control ?? id;
  right.value = chosen?.scheme ?? props.runs.find(run => run.id !== id)?.id ?? "";
}, { immediate: true });
watch([left, right], () => {
  unsubscribe();
  request?.abort();
  result.value = undefined;
  busy.value = false;
  error.value = "";
});
onBeforeUnmount(() => { unsubscribe(); request?.abort() });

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
  unsubscribe();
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
    const evaluation=metadata.setup ? await read<EvaluationResult>(uri+'/business-evaluation?sequence='+metadata.eventSequence+'&version='+state.version) : undefined
    if(metadata.canvasScope){
      const projection=await read<RunState>(uri+'/state?version='+state.version+'&canvas=true')
      if(projection.runId!==id||projection.version!==state.version) throw new Error(text("授权快照失效","Stale authorized snapshot"))
      state.entities=projection.entities
      state.relations=projection.relations
      const ids=new Set(metadata.canvasScope)
      state.entities=state.entities.filter(e=>ids.has(e.id))
      state.relations=state.relations.filter(r=>ids.has(r.sourceId)&&ids.has(r.targetId))
    }
    return { state, metadata, evaluation, outcome: outcome?.version === state.version ? outcome : undefined };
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
    if(afterA.metadata.canvasScope||afterB.metadata.canvasScope){
      const common=new Set([...afterA.state.entities,...afterA.state.relations].map(item=>item.id))
      const visible=new Set([...afterB.state.entities,...afterB.state.relations].filter(i=>common.has(i.id)).map(i=>i.id))
      report.entityDifferences=report.entityDifferences.filter(d=>visible.has(d.id))
      report.relationDifferences=report.relationDifferences.filter(d=>visible.has(d.id))
    }
    result.value = { report, left: afterA, right: afterB };
    comparisonCanvas.value=commonLayout.value?.defaultCanvas??'graph'
    zoom.value=1
    if(afterA.metadata.canvasScope||afterB.metadata.canvasScope||afterA.metadata.setup||afterB.metadata.setup)
      unsubscribe=observeGrantChanges([afterA,afterB].map(x=>({runId:x.state.runId,after:x.metadata.eventSequence})),()=>{
        if(!signal.aborted){result.value=undefined;businessRefresh.value++;void compare()}
      })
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
      side, state, metadata, outcome, evaluation:current[side].evaluation,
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
    <SchemeComparison v-if="left && right && left !== right" :key="businessRefresh"
      :lang="lang" :control="left" :scheme="right" :runs="runs" :labels="labels"
      :auto="businessRefresh > 0 || Boolean(selection)" />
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
      <div v-if="!ready" class="comparison-note">{{text('待评价 · 尚未到达共同评价时点或证据不足','Pending · observation time or evidence unavailable')}}</div>
      <div v-if="commonLayout" class="comparison-toolbar">
        <select v-if="!commonLayout.singleCanvas" v-model="comparisonCanvas" :aria-label="text('比较画布','Comparison canvas')"><option v-if="commonLayout.geo" value="map">双地图</option><option v-if="commonLayout.nodes.length" value="flow">{{text('双流程布局图','Process layouts')}}</option><option value="graph">{{text('双关联图','Graphs')}}</option></select>
        <label v-if="comparisonCanvas!=='graph'">{{text('共同尺度','Shared zoom')}}<input type="range" min="1" max="2" step="0.1" v-model.number="zoom"></label>
      </div>
      <div v-else-if="result.left.metadata.setup || result.right.metadata.setup">{{text('布局或观察时点不一致，使用关联图','Different layouts or ticks · graph fallback')}}</div>
      <div class="comparison-graphs">
        <article v-for="item in pairings" :key="item.side + item.state.runId" :data-side="item.side" :data-run-id="item.state.runId">
          <header>
            <strong>{{ item.side === "left" ? text("左", "Left") : text("右", "Right") }} · {{ labels[item.state.runId] ?? item.state.runId }}</strong>
            <span>T{{ item.state.simulationTime }} · v{{ item.state.version }} · #{{ item.metadata.eventSequence }}</span>
            <details><summary>{{ text("运行详情", "Run details") }}</summary><code>{{ item.state.runId }}</code>
              <span v-if="item.metadata.status"> · {{ item.metadata.status }}</span></details>
            <span v-if="item.metadata.coverage">{{ text("覆盖修订", "Coverage revision") }} {{ item.metadata.coverage.revision }}</span>
          </header>
          <div v-if="item.evaluation && ready" class="observation-values"><span v-for="m in item.evaluation.values" :key="m.metricId">{{m.name}} <b>{{m.value??'—'}}</b> </span></div>
          <MapCanvas v-if="commonLayout && comparisonCanvas==='map'" :layout="commonLayout" :state="item.state" :lang="lang" :zoom="zoom" :selected="selected[item.side]" @select="focus(item.side,$event)" @relation="focus(item.side,$event)"/>
          <FlowCanvas v-else-if="commonLayout && comparisonCanvas==='flow'" :layout="commonLayout" :state="item.state" :lang="lang" :zoom="zoom" :selected="selected[item.side]" @select="focus(item.side,$event)" @relation="focus(item.side,$event)" />
          <Graph v-else-if="item.state.entities.length" class="comparison-canvas" workbench :world="item.world" :lang="lang"
            :branch-diff="item.overlay" :positions="positions" :viewport="viewports[item.side]"
            :sync-viewport="synchronize" :highlight-id="selected[item.side]" :locate="located[item.side]"
            @select="focus(item.side, $event)" @relation="focus(item.side, $event)" @viewport="updateViewport(item.side, $event)" />
          <p v-else>{{ text("此运行图谱为空。", "This run graph is empty.") }}</p>
          <details class="comparison-outcome"><summary>{{ text("原引擎评价", "Legacy evaluation") }}</summary>
            {{ item.outcome?.result ?? text("当前快照暂无评价", "No evaluation for this snapshot") }}
          </details>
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
  </section>
</template>

<style scoped>
.branch-comparison { flex: 1; display: flex; flex-direction: column; overflow: auto; min-height: 0; padding: 8px; gap: 7px; }
.comparison-toolbar, article header { display: flex; align-items: baseline; flex-wrap: wrap; gap: 5px 10px; }
.comparison-toolbar label { display: inline-flex; align-items: center; gap: 5px; }
.comparison-toolbar select { max-width: min(24vw, 180px); }
.comparison-note, article header, .comparison-outcome, .comparison-diff { background: #172437; padding: 6px; color: #c9d9eb; }
.comparison-note [role="status"] { color: #ffd798; }
.observation-values{display:flex;flex-wrap:wrap;gap:4px 10px;padding:6px;color:#bdd1e6}.observation-values b{color:#7dd3fc}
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
