<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { api, observeGrantChanges } from "../../api";
import { lastRuleImpact, observationLink, type RecordedChange, type ReportPoint } from "../../reportExpression";
import type { Lang, Run } from "../../types";

type Evidence = { runId: string; sequence: number; kind: string };
type Value = { metricId: string; name: string; value?: string; group?: string; unit: string };
type Measure = { value: Value; direction: string; change: { difference?: string; improvement?: string; relative?: string } };
type Report = { objective?: string; tick?: number; metric?: string; group?: string; cut?: { parent: string; sequence: number }; schemes: {
  runId: string; name: string; runStatus: string; comparability: string; reasons: string[];
  criteria: string; rank?: number; measures: Measure[]; receipts: Evidence[]; authorizationThrough?: number;
  evaluation: { tick: number; sequence: number; version: number; legacyOutcome: string; references: Evidence[];
    pendingWork?: number; contract?: { limits?: string; definitions?: { id: string; aggregate?:string; filterField?: string; filterValue?: unknown }[] } };
}[] };

const props = defineProps<{ lang: Lang; control: string; scheme: string; runs: Run[];
  labels?: Record<string, string>; auto?: boolean; initialMetric?: string }>();
const text = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const more = ref<string[]>([]);
const rankBy = ref("");
const report = ref<Report>();
const busy = ref(false);
const error = ref("");
const observedImpacts = ref<(NonNullable<ReturnType<typeof lastRuleImpact>> & { name: string })[]>([]);
let request: AbortController | undefined;
const labels: Record<string, [string, string]> = {
  COMPARABLE: ["可比","Comparable"], LIMITED: ["有限可比","Limited comparison"], NOT_COMPARABLE: ["不可比","Not comparable"],
  DIFFERENT_PARENT_CUT: ["没有共同且一致的历史切点","No matching historical cut"],
  DIFFERENT_FROZEN_CONFIGURATION: ["冻结世界、规则或执行配置不同","Different frozen world, rules or execution settings"],
  DIFFERENT_EVALUATION_CONTRACT: ["业务目标或指标契约不同","Different evaluation contract"],
  DIFFERENT_OBSERVATION_TIME: ["实际评价时点不同","Different observation time"],
  DIFFERENT_KNOWLEDGE: ["知识基线不同","Different knowledge baseline"],
  DIFFERENT_AUTHORITY: ["有效授权范围不同","Different effective authorization"],
  DIFFERENT_EXTERNAL_INPUTS: ["外生输入不同","Different external inputs"],
  RUN_NOT_COMPLETED: ["存在未完成的运行","A run has not completed"],
  EXECUTION_FAILED_OR_UNCONTROLLED: ["存在失败行动或未经控制的模型及外查输入","Failed action or uncontrolled model/provider input"],
  OBSERVATION_INSUFFICIENT: ["未取得完整业务观察","Incomplete business observation"],
  METRIC_PARTIAL_OR_UNKNOWN: ["有指标未知或不完整","Unknown or incomplete metric"],
  CRITERIA_MET: ["实际状态满足目标","Observed state meets criteria"],
  CRITERIA_NOT_MET: ["实际状态尚未满足目标","Observed state does not meet criteria"],
  OBSERVED: ["有测量值，未设置达成条件","Measured; no achievement threshold"],
  EVIDENCE_INSUFFICIENT: ["证据不足","Insufficient evidence"],
  "Restored objects": ["达到预期状态的对象","Restored objects"],
  "Ever in affected state": ["曾受影响对象","Ever in affected state"],
  "Still in affected state": ["仍受影响对象","Still in affected state"],
  "objects": ["个对象","objects"],
  "people": ["人","people"],
  "Authorized simulation only. A replacement does not repair the failed source.": [
    "结果限于授权模拟。启用替代资源后，原故障仍须单独检查。",
    "Results apply to the authorized simulation. Check the original fault separately after a replacement."],
};
const label = (code: string) => labels[code] ? text(...labels[code]!) : code;
const location = (id: string, sequence: number) => "#/workbench?run=" + encodeURIComponent(id) + "&event=" + sequence;
const percent = (value: string) => new Intl.NumberFormat(props.lang === "zh" ? "zh-CN" : "en", {
  style: "percent", maximumFractionDigits: 2,
}).format(Number(value));
const metricRows = computed(() => {
  const rows = new Map<string, { key: string; name: string; group?: string; unit: string }>();
  for (const item of report.value?.schemes ?? []) for (const { value } of item.measures) {
    const key = bucket(value);
    rows.set(key, { key, name: value.name, group: value.group, unit: value.unit });
  }
  return [...rows.values()];
});
const bucket = (v: Value) => JSON.stringify([v.metricId, v.group || "", v.unit]);
const lookup = (item: Report["schemes"][number], key: string) => item.measures.find(m => bucket(m.value) === key);
const rankedMeasure = (current: Report, item: Report["schemes"][number]) => item.measures
  .find(m => m.value.metricId === current.metric && (m.value.group || "") === (current.group || ""));
const rankings = computed(() => report.value?.schemes
  .filter(item => item.rank != null && item.comparability === "COMPARABLE") ?? []);
const rankedChart = computed(() => {
  const current = report.value;
  if (!current?.metric) return [];
  const chart = rankings.value.flatMap(item => {
    const measure = rankedMeasure(current, item);
    const value = measure?.value.value;
    return value != null && Number.isFinite(Number(value)) && Number(value) >= 0
      ? [{ name: item.name, value, improvement: measure?.change.relative }] : [];
  });
  const maximum = Math.max(0, ...chart.map(row => Number(row.value)));
  return maximum > 0 ? chart.map(row => ({ ...row, width: Number(row.value) / maximum * 100 })) : [];
});
const conclusion = computed(() => {
  const current = report.value;
  const ordered = rankings.value.filter(row => row.rank === 1);
  if (current && ordered.length) {
    const best = ordered.map(row => {
      const measure = rankedMeasure(current, row);
      if (!measure || !(Number(measure.change.improvement) > 0)) return row.name;
      const unit = measure.value.unit ? " " + label(measure.value.unit) : "";
      const amount = measure.change.improvement + unit;
      const ratio = measure.change.relative != null ? " (" + percent(measure.change.relative) + ")" : "";
      const metric = label(measure.value.name);
      return text(row.name + "的" + metric + "较对照" + (measure.direction === "MIN" ? "减少 " : "增加 ") + amount + ratio,
        row.name + (measure.direction === "MIN" ? " reduced " : " increased ") + metric + " by " + amount + ratio + " versus control");
    });
    return text("本次已执行可比方案排名第一", "First among the executed comparable schemes") + " · " + best.join(" / ");
  }
  const control = report.value?.schemes[0];
  const outcomes = report.value?.schemes.slice(1).filter(s => s.comparability === "COMPARABLE" && s.criteria === "CRITERIA_MET");
  if(control?.evaluation.contract?.definitions?.some(d=>d.aggregate==="DERIVED")&&!outcomes?.length)
    return text("尚无可比且满足全部约束的干预方案。请核对各支收据及限制。","No comparable intervention meets all criteria. Review receipts and limitations.")
  if (control?.criteria === "CRITERIA_NOT_MET" && outcomes?.length) {
    return outcomes.map(s => s.name).join(" / ") + " · " + text("达到业务条件；对照支尚未达到。","Met the business criteria; the control did not.");
  }
  return text("查看共同评价时点的实际结果及限制。", "Review the observed results and limits at the evaluation point.");
});
watch(() => [props.control, props.scheme], () => {
  request?.abort(); request = undefined; busy.value = false;
  more.value = []; report.value = undefined; error.value = "";
  rankBy.value = props.initialMetric ? JSON.stringify([props.initialMetric, ""]) : "";
  if (props.auto) void compare();
}, { immediate: true });
onBeforeUnmount(() => request?.abort());
watch(report, (value, _before, onCleanup) => {
  observedImpacts.value = [];
  const evidence = new AbortController();
  const points = value?.schemes.flatMap(scheme => scheme.authorizationThrough == null
    ? [] : [{runId: scheme.runId, after: scheme.authorizationThrough}]) ?? [];
  const stop = observeGrantChanges(points, () => {
    request?.abort();
    request = undefined;
    busy.value = false;
    report.value = undefined;
    void compare();
  });
  onCleanup(() => { evidence.abort(); stop(); });
  if (value?.metric) void loadObservedImpacts(value, evidence.signal);
});

async function loadObservedImpacts(current: Report, signal: AbortSignal) {
  const ranked = current.schemes.slice(1).filter(item => item.comparability === "COMPARABLE"
    && item.rank != null && item.rank !== 1 && Number(rankedMeasure(current, item)?.change.improvement) === 0);
  const reports = await Promise.all(ranked.slice(0, 3).map(async item => {
    const metric = item.evaluation.contract?.definitions?.find(d => d.id === current.metric);
    if (!metric?.filterField || metric.filterValue == null) return;
    const { sequence, version } = item.evaluation;
    try {
      const observation = await api<{ point: ReportPoint; facts: RecordedChange[] }>(
        "/runs/" + encodeURIComponent(item.runId) + "/business-report?sequence=" + sequence + "&version=" + version,
        "GET", undefined, {}, signal);
      if (observation.point.runId !== item.runId || observation.point.sequence !== sequence
          || observation.point.version !== version) return;
      const impact = lastRuleImpact(observation.facts, metric.filterField, metric.filterValue);
      if (impact) return { ...impact, name: item.name };
    } catch { /* The comparison remains usable without an optional, authorized cause. */ }
  }));
  if (!signal.aborted && report.value === current) observedImpacts.value = reports.filter(row => row !== undefined);
}

async function compare() {
  if (busy.value || !props.control || !props.scheme || props.control === props.scheme) return;
  const pending = request = new AbortController();
  busy.value = true; error.value = "";
  const params = new URLSearchParams({ control: props.control });
  [props.scheme, ...more.value].slice(0,8).forEach(id => params.append("scheme", id));
  if (rankBy.value) {
    const [metric,group] = JSON.parse(rankBy.value) as [string,string?];
    params.set("metric", metric);
    if (group) params.set("group", group);
  }
  try {
    const data = await api<Report>("/runs/business-comparison?" + params, "GET", undefined, {}, pending.signal);
    if (request === pending) report.value = data;
  } catch {
    if (!pending.signal.aborted) error.value = text("无法读取方案评价，请检查运行及业务契约。","Unable to read the scheme evaluations.");
  } finally {
    if (request === pending) busy.value = false;
  }
}
</script>

<template>
  <section class="scheme-effects" :aria-label="text('实际业务效果','Observed business effects')">
    <h3>{{ text('实际业务效果','Observed business effects') }}</h3>
    <form class="flex gap-2 flex-wrap items-end" @submit.prevent="compare">
      <details v-if="runs.some(run => run.id !== control && run.id !== scheme)">
        <summary>{{ text('另选已执行方案','Select additional executed schemes') }}</summary>
        <label v-for="run in runs.filter(r => r.id !== control && r.id !== scheme)" :key="run.id" class="block">
          <input v-model="more" type="checkbox" :value="run.id" :disabled="busy || more.length >= 7 && !more.includes(run.id)" />
          {{ labels?.[run.id] || run.objective || run.id }}
        </label>
      </details>
      <label v-if="report?.schemes[0]?.measures.some(m => ['MIN','MAX'].includes(m.direction))">
        {{ text('按业务指标排名','Ranking metric') }}
        <select v-model="rankBy">
          <option value="">{{ text('只比较，不排名','Comparison without ranking') }}</option>
          <option v-for="m in report.schemes[0].measures.filter(m => ['MIN','MAX'].includes(m.direction))"
            :key="JSON.stringify([m.value.metricId,m.value.group || ''])" :value="JSON.stringify([m.value.metricId,m.value.group || ''])">
            {{ label(m.value.name) }} {{ m.value.group }}
          </option>
        </select>
      </label>
      <button type="submit" :disabled="busy || !control || !scheme || control === scheme">{{ text('评价所选方案','Evaluate selected schemes') }}</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="busy" role="status">{{ text('正在读取实际观察…','Reading actual observations…') }}</p>
    <template v-if="report">
      <p v-if="report.objective">{{ report.objective }}</p>
      <p class="scheme-conclusion">{{ conclusion }}</p>
      <p v-for="impact in observedImpacts" :key="impact.effect.runId + ':' + impact.effect.sequence">
        {{ text(impact.name + '下仍记录到 ' + impact.from + ' → ' + impact.to + ' 的规则传播。',
          impact.name + ' still recorded rule-driven propagation from ' + impact.from + ' to ' + impact.to + '.') }}
        <a :href="observationLink(impact.cause)">{{ text('起因','Cause') }} #{{ impact.cause.sequence }}</a>
        · <a :href="observationLink(impact.effect)">{{ text('实际影响','Observed effect') }} #{{ impact.effect.sequence }}</a>
      </p>
      <p v-if="report.cut">{{ text('共同切点','Common cut') }} <a :href="location(report.cut.parent,report.cut.sequence)">#{{ report.cut.sequence }}</a>
        · {{ text('评价时点','Evaluation tick') }} T{{ report.tick ?? '—' }}</p>
      <div v-if="metricRows.length" class="scheme-table" tabindex="0" :aria-label="text('指标对照','Metric comparison')">
        <table><thead><tr>
          <th scope="col">{{ text('指标','Metric') }}</th>
          <th v-for="item in report.schemes" :key="item.runId" scope="col">{{ item.name }}
            <small>{{ label(item.comparability) }} · {{label(item.criteria)}}<span v-if="item.rank"> · {{ text('名次','Rank') }} {{ item.rank }}</span></small></th>
        </tr></thead><tbody><tr v-for="row in metricRows" :key="row.key">
          <th scope="row">{{ label(row.name) }} {{ row.group }} <small>{{ label(row.unit) }}</small></th>
          <td v-for="item in report.schemes" :key="item.runId">
            {{ lookup(item,row.key)?.value.value ?? '—' }}
            <small v-if="lookup(item,row.key)?.change.relative != null">
              {{ text('相对改善','Relative improvement') }} {{ percent(lookup(item,row.key)!.change.relative!) }}
            </small>
          </td>
        </tr></tbody></table>
      </div>
      <details v-if="rankedChart.length" class="scheme-chart">
        <summary>{{ text('可比方案指标图','Comparable scheme chart') }}</summary>
        <div v-for="bar in rankedChart" :key="bar.name" class="scheme-bar">
          <span>{{ bar.name }}</span><span class="bar-track" aria-hidden="true"><i :style="{width: bar.width + '%'}"></i></span>
          <strong>{{ bar.value }}</strong>
        </div>
      </details>
      <details v-for="item in report.schemes" :key="item.runId" class="scheme-details">
        <summary>
        <strong>{{ item.name }} · {{ label(item.comparability) }}<span v-if="item.rank"> · {{ text('名次','Rank') }} {{ item.rank }}</span></strong>
        <span v-if="item.reasons.length"> · {{ label(item.reasons[0]!) }}</span>
        · <a :href="location(item.runId,item.evaluation.sequence)">T{{ item.evaluation.tick }}/v{{ item.evaluation.version }} #{{ item.evaluation.sequence }}</a>
        </summary>
        <p>{{ label(item.criteria) }} · {{ item.runStatus }} · {{ text('原引擎结果','Legacy verdict') }} {{ item.evaluation.legacyOutcome }}</p>
        <p><a :href="location(item.runId,item.evaluation.sequence)">{{ text('查看该方案的历史报告','Open the scheme at its report observation') }}</a></p>
        <p v-if="item.evaluation.pendingWork">{{ text('评价点后仍有待执行工作','Work still pending after the observation') }} · {{ item.evaluation.pendingWork }}</p>
        <ul v-if="item.reasons.length"><li v-for="reason in item.reasons" :key="reason">{{ label(reason) }}</li></ul>
        <ul><li v-for="m in item.measures" :key="JSON.stringify([m.value.metricId,m.value.group])">
          {{ label(m.value.name) }} {{ m.value.group }} · {{ m.value.value ?? text('未知','Unknown') }} {{ label(m.value.unit) }}
          <span v-if="m.change.difference != null"> · {{ text('差值','Difference') }} {{ m.change.difference }}</span>
          <span v-if="m.change.relative != null"> · {{ text('相对改善','Relative improvement') }} {{ percent(m.change.relative) }}</span>
        </li></ul>
        <details v-if="item.receipts.length || item.evaluation.references.length">
          <summary>{{ text('收据及观察依据','Receipts and observation evidence') }}</summary>
          <ul><li v-for="(ref,index) in [...item.receipts,...item.evaluation.references]" :key="index">
            <a :href="location(ref.runId,ref.sequence)">{{ ref.kind }} #{{ ref.sequence }}</a>
          </li></ul>
        </details>
      </details>
      <p v-if="report.schemes[0]?.evaluation.contract?.limits">{{ label(report.schemes[0].evaluation.contract.limits) }}</p>
    </template>
  </section>
</template>

<style scoped>
.scheme-effects { display:grid; gap:.35rem; min-width:0; overflow-wrap:anywhere; }
.scheme-conclusion { font-weight:600; padding:.35rem .5rem; background:#1b2a42; border-left:3px solid #8ebcff; }
.scheme-table { overflow:auto; max-height:10rem; border:1px solid #304158; border-radius:4px; }
table { border-collapse:collapse; width:100%; text-align:left; font-variant-numeric:tabular-nums; }
th, td { padding:.2rem .45rem; vertical-align:top; border-bottom:1px solid #304158; }
thead th { position:sticky; top:0; background:#19263a; }
th:first-child { min-width:7rem; }
small { display:block; color:var(--work-muted); }
.scheme-details { border-top:1px solid #304158; }
summary { cursor:pointer; }
.scheme-bar { display:grid; grid-template-columns:minmax(5rem,1fr) 3fr 2.2rem; align-items:center; gap:.35rem; }
.bar-track { background:#24344e; height:.55rem; border-radius:4px; overflow:hidden; }
.bar-track i { background:#91b9ff; height:100%; display:block; }
</style>
