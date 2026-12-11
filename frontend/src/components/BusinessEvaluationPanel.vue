<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { Lang } from '../types';
import type { EvaluationReference, EvaluationResult } from '../businessEvaluation';

const props = defineProps<{ lang: Lang; runId: string; sequence?: number; version?: number; authorizationEpoch?: number }>();
const emit = defineEmits<{ evidence: [point: EvaluationReference] }>();
const result = ref<EvaluationResult>();
const error = ref('');
const loading = ref(false);
let read: AbortController | undefined;
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
function unitLabel(unit: string) {
  if (unit === 'MINOR') return text('最小货币单位', 'minor currency units');
  if (unit === 'objects') return text('个', 'objects');
  if (unit === 'object-ticks') return text('对象·刻', 'object-ticks');
  return unit;
}
function symbol(op: string) { return ({ EQ: '=', GE: '≥', LE: '≤' } as Record<string, string>)[op] ?? op; }
function status(value: string) {
  const words: Record<string, [string, string]> = {
    NOT_CONFIGURED: ['此运行未配置业务评价', 'No business evaluation was configured for this run'],
    NOT_REACHED: ['尚未达到评价时点', 'The observation time has not been reached'],
    EVIDENCE_INSUFFICIENT: ['证据不足或已不可见', 'Evidence is insufficient or no longer visible'],
    LIMIT_REACHED: ['达到计算上限，结果不完整', 'Calculation limit reached; the result is incomplete'],
    PROVISIONAL: ['当前时点的暂定观测', 'Provisional observation'],
    OBSERVED: ['已观测', 'Observed'],
    OBSERVED_FOR_COMPARISON: ['已记录单次方案指标', 'Metrics observed for this scheme'],
    CRITERIA_MET: ['已满足业务指标判据', 'Business metric criteria met'],
    CRITERIA_NOT_MET: ['未满足业务指标判据', 'Business metric criteria not met'],
    UNKNOWN: ['未知', 'Unknown'], UNDEFINED: ['无定义', 'Undefined'], PARTIAL: ['部分覆盖', 'Partial coverage'],
    ERROR: ['计算错误', 'Calculation error'], VALUE: ['有值', 'Observed value'],
    NO_CONDITIONS: ['引擎未设置判定条件', 'No engine conditions'],
    NOT_EVALUATED: ['引擎尚未判定', 'Engine evaluation unavailable at this position'],
    SUCCEEDED: ['引擎条件已满足', 'Engine conditions met'], FAILED: ['引擎条件未满足', 'Engine conditions not met'],
  };
  return words[value] ? text(...words[value]) : value;
}
watch(() => [props.runId, props.sequence, props.version, props.authorizationEpoch] as const, async ([run, sequence, version]) => {
  read?.abort();
  const request = new AbortController();
  read = request;
  result.value = undefined;
  error.value = '';
  loading.value = true;
  const params = new URLSearchParams();
  if (sequence !== undefined) params.set('sequence', String(sequence));
  if (version !== undefined) params.set('version', String(version));
  try {
    const query = params.size ? '?' + params.toString() : '';
    const response = await api<EvaluationResult>('/runs/' + encodeURIComponent(run) + '/business-evaluation' + query,
      'GET', undefined, {}, request.signal);
    if (request === read && !request.signal.aborted) result.value = response;
  } catch (cause) {
    if (request === read && !request.signal.aborted) error.value = String(cause);
  } finally {
    if (request === read) loading.value = false;
  }
}, { immediate: true });
onBeforeUnmount(() => { const request = read; read = undefined; request?.abort(); });
</script>

<template>
  <section class="evaluation-view" :aria-label="text('业务评价', 'Business evaluation')">
    <p v-if="loading" role="status">{{ text('正在读取业务评价…', 'Reading business evaluation…') }}</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <template v-else-if="result">
      <h4 class="font-medium">{{ status(result.status) }}</h4>
      <template v-if="result.contract">
        <p class="objective">{{ result.contract.objective }}</p>
        <p>{{ text('目标版本', 'Revision') }} {{ result.contract.revision }} · {{ text('目标时点', 'Target time') }} T{{ result.contract.tick }}</p>
        <p>{{ text('观测', 'Observed') }} T{{ result.tick }} · v{{ result.version }} · #{{ result.sequence }}</p>
        <p>{{ text('范围', 'Scope') }} · {{ result.contract.scope === 'SELECTED_OBJECTS' ? text('明确选择的授权对象', 'Selected authorized subjects') : text('授权域内所选类型', 'Selected types within authorized scope') }}</p>
        <p v-if="result.subjects.length">{{ result.subjects.map(subject => subject.name).join(' · ') }}</p>
        <p v-if="result.contract.schemes.length">{{ text('拟比较方案', 'Proposed schemes') }} · {{ result.contract.schemes.join(' · ') }}</p>
        <p v-if="result.contract.limits">{{ result.contract.limits }}</p>
        <p v-for="criterion in result.contract.criteria" :key="JSON.stringify(criterion)">
          {{ text('判据', 'Criterion') }} · {{ result.contract.definitions.find(metric => metric.id === criterion.metricId)?.name }}
          {{ criterion.group }} {{ symbol(criterion.operator) }} {{ criterion.threshold }}
        </p>
        <ul v-if="result.values.length">
          <li v-for="item in result.values" :key="item.metricId + ':' + item.group">
            <strong>{{ item.name }} {{ item.group }}</strong>
            <p>{{ item.value == null ? status(item.status) : item.value + ' ' + unitLabel(item.unit) }}
              <small v-if="item.value != null && item.status !== 'VALUE'"> · {{ status(item.status) }}</small>
            </p>
            <small v-if="item.observed !== undefined">{{ text('观测 / 适用 / 缺失', 'Observed / eligible / missing') }} {{ item.observed }} / {{ item.eligible }} / {{ item.missing }}</small>
            <small v-if="item.importDelta != null && item.actionDelta != null">
              {{ text('知识导入变化', 'Knowledge import delta') }} {{ item.importDelta }} ·
              {{ text('业务行动变化', 'Business action delta') }} {{ item.actionDelta }}
            </small>
          </li>
        </ul>
        <details v-if="result.references?.length">
          <summary>{{ text('原始依据与版本', 'Original evidence and versions') }}</summary>
          <p v-if="result.coverageRevision >= 0">{{ text('数据覆盖修订', 'Coverage revision') }} {{ result.coverageRevision }}</p>
          <ul>
            <li v-for="point in result.references" :key="point.runId + ':' + point.sequence + ':' + point.kind">
              <button v-if="point.sequence > 0" type="button" class="secondary" @click="emit('evidence', point)">
                #{{ point.sequence }} · T{{ point.tick }} · v{{ point.version }}
              </button>
            </li>
          </ul>
        </details>
      </template>
      <p>{{ status(result.legacyOutcome) }}</p>
      <p v-if="result.terminationReason">{{ text('结束原因', 'Stop reason') }} · {{ result.terminationReason }}</p>
      <p v-if="result.pendingWork != null">{{ text('待办工作', 'Pending work') }} · {{ result.pendingWork }}</p>
    </template>
  </section>
</template>

<style scoped>
.evaluation-view { display: grid; gap: .45rem; overflow-wrap: anywhere; }
.evaluation-view .objective { white-space: pre-wrap; }
.evaluation-view ul { display: grid; gap: .35rem; max-height: 19rem; overflow: auto; }
.evaluation-view li { border-bottom: 1px solid currentColor; padding: .35rem 0; }
.evaluation-view small { display: block; }
</style>
