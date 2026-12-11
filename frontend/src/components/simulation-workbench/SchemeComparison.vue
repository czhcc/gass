<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";
import { api } from "../../api";
import type { Lang, Run } from "../../types";

type Evidence = { runId: string; sequence: number; kind: string };
type Value = { metricId: string; name: string; value?: string; group?: string; unit: string };
type Measure = { value: Value; direction: string; change: { difference?: string; improvement?: string; relative?: string } };
type Report = { objective?: string; tick?: number; cut?: { parent: string; sequence: number }; schemes: {
  runId: string; name: string; runStatus: string; comparability: string; reasons: string[];
  criteria: string; rank?: number; measures: Measure[]; receipts: Evidence[];
  evaluation: { tick: number; sequence: number; version: number; legacyOutcome: string; references: Evidence[];
    pendingWork?: number; contract?: { limits?: string } };
}[] };

const props = defineProps<{ lang: Lang; control: string; scheme: string; runs: Run[];
  labels?: Record<string, string>; auto?: boolean; initialMetric?: string }>();
const text = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const more = ref<string[]>([]);
const rankBy = ref("");
const report = ref<Report>();
const busy = ref(false);
const error = ref("");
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
};
const label = (code: string) => labels[code] ? text(...labels[code]!) : code;
const location = (id: string, sequence: number) => "#/workbench?run=" + encodeURIComponent(id) + "&event=" + sequence;
const percent = (value: string) => new Intl.NumberFormat(props.lang === "zh" ? "zh-CN" : "en", {
  style: "percent", maximumFractionDigits: 2,
}).format(Number(value));
watch(() => [props.control, props.scheme], () => {
  request?.abort(); request = undefined; busy.value = false;
  more.value = []; report.value = undefined; error.value = "";
  rankBy.value = props.initialMetric ? JSON.stringify([props.initialMetric, ""]) : "";
  if (props.auto) void compare();
}, { immediate: true });
onBeforeUnmount(() => request?.abort());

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
  <section class="grid gap-2 min-w-0" :aria-label="text('实际业务效果','Observed business effects')">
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
      <p v-if="report.cut">{{ text('共同切点','Common cut') }} <a :href="location(report.cut.parent,report.cut.sequence)">#{{ report.cut.sequence }}</a>
        · {{ text('评价时点','Evaluation tick') }} T{{ report.tick ?? '—' }}</p>
      <p>{{ text('改善与排名仅基于符合条件的已执行可比方案。','Effects and rankings apply to eligible, completed comparable schemes only.') }}</p>
      <p v-if="report.schemes[0]?.evaluation.contract?.limits">{{ report.schemes[0].evaluation.contract.limits }}</p>
      <div v-for="item in report.schemes" :key="item.runId" class="grid gap-1 border-t border-current/15 pt-2">
        <strong>{{ item.name }} · {{ label(item.comparability) }}<span v-if="item.rank"> · {{ text('名次','Rank') }} {{ item.rank }}</span></strong>
        <p>{{ label(item.criteria) }} · {{ item.runStatus }} · {{ text('原引擎结果','Legacy verdict') }} {{ item.evaluation.legacyOutcome }}</p>
        <p><a :href="location(item.runId,item.evaluation.sequence)">T{{ item.evaluation.tick }}/v{{ item.evaluation.version }} #{{ item.evaluation.sequence }}</a></p>
        <p v-if="item.evaluation.pendingWork">{{ text('评价点后仍有待执行工作','Work still pending after the observation') }} · {{ item.evaluation.pendingWork }}</p>
        <ul v-if="item.reasons.length"><li v-for="reason in item.reasons" :key="reason">{{ label(reason) }}</li></ul>
        <ul><li v-for="m in item.measures" :key="JSON.stringify([m.value.metricId,m.value.group])">
          {{ label(m.value.name) }} {{ m.value.group }} · {{ m.value.value ?? text('未知','Unknown') }} {{ m.value.unit }}
          <span v-if="m.change.difference != null"> · {{ text('差值','Difference') }} {{ m.change.difference }}</span>
          <span v-if="m.change.relative != null"> · {{ text('相对改善','Relative improvement') }} {{ percent(m.change.relative) }}</span>
        </li></ul>
        <details v-if="item.receipts.length || item.evaluation.references.length">
          <summary>{{ text('收据及观察依据','Receipts and observation evidence') }}</summary>
          <ul><li v-for="(ref,index) in [...item.receipts,...item.evaluation.references]" :key="index">
            <a :href="location(ref.runId,ref.sequence)">{{ ref.kind }} #{{ ref.sequence }}</a>
          </li></ul>
        </details>
      </div>
    </template>
  </section>
</template>
