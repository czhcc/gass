<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { Lang } from '../types';
import type { EvaluationDraft, MetricDefinition } from '../businessEvaluation';

const props = defineProps<{ lang: Lang; scenarioId: string }>();
const emit = defineEmits<{ started: [runId: string] }>();
const proposal = ref<EvaluationDraft>();
const busy = ref(false);
const error = ref('');
const verified = ref('');
const confirmed = ref(0);
const confirmedFingerprint = ref('');
let id = 0;
let request: AbortController | undefined;
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
const endpoint = computed(() => '/scenarios/' + encodeURIComponent(props.scenarioId) + '/business-evaluation');
const scope = computed(() => proposal.value?.contract.scope);
const contract = computed(() => proposal.value?.contract);
const fingerprint = computed(() => JSON.stringify(contract.value));
const canConfirm = computed(() => !!verified.value && verified.value === fingerprint.value && proposal.value?.issues.length === 0);
const canStart = computed(() => confirmed.value > 0 && canConfirm.value && fingerprint.value === confirmedFingerprint.value);
const issues = computed(() => verified.value === fingerprint.value || !verified.value ? proposal.value?.issues ?? [] : []);

function evaluationIssue(problem: string) {
  if (props.lang !== 'zh') return problem;
  const labels: [string, string][] = [
    ['original business objective', '请输入原始业务目标。'],
    ['type of business objective', '请选择业务目标类型。'],
    ['authorized object types', '请选择授权对象类型或明确的业务对象。'],
    ['subject bindings', '部分对象无效或已不在授权范围内。'],
    ['logical observation time', '请输入有效的模拟评价时点。'],
    ['uniquely named schemes', '请填写两到八个名称不重复的方案。'],
    ['one and twenty metrics', '请选择一到二十个指标。'],
    ['fields and types', '请选择已绑定对象具备的业务字段。'],
    ['currency grouping', '金额必须按币种分组并使用最小货币单位。'],
    ['success criterion', '请补充可衡量的成功判据，或选择无需判据的研判分析。'],
    ['valid metric, comparator', '请为判据选择有效的指标、比较方式和阈值。'],
  ];
  return labels.find(([part]) => problem.includes(part))?.[1] ?? '指标设置不完整或不受支持，请核对字段、统计方式和取值。';
}
function fieldLabel(code: string) {
  const names: Record<string, [string, string]> = {
    status: ['业务状态', 'Business status'],
    currency: ['币种', 'Currency'],
    balanceMinor: ['余额（最小货币单位）', 'Balance (minor units)'],
    amountMinor: ['金额（最小货币单位）', 'Amount (minor units)'],
    enabled: ['已启用', 'Enabled'],
  };
  return names[code] ? text(...names[code]) : code;
}
function subjectLabel(item: EvaluationDraft['subjects'][number]) {
  const duplicate = proposal.value?.subjects.filter(subject => item.name === subject.name && item.type === subject.type).length ?? 0;
  return item.name + ' · ' + item.type + (duplicate > 1 ? ' · ' + item.id : '');
}
function fields(metric: MetricDefinition) { return proposal.value?.fields[metric.entityType] ?? []; }
function addMetric() {
  if (!contract.value) return;
  let key: string;
  do { key = 'metric-' + ++id; } while (contract.value.definitions.some(metric => metric.id === key));
  contract.value.definitions.push({
    id: key, revision: 0, name: '', entityType: '', aggregate: 'COUNT', observation: 'SNAPSHOT',
    field: '', groupBy: '', denominatorField: '', unit: 'objects', filterField: '', filterValue: '',
    missingPolicy: 'UNKNOWN', scale: 4, direction: 'OBSERVE',
  });
}
function removeMetric(metricId: string) {
  if (!contract.value) return;
  contract.value.definitions = contract.value.definitions.filter(metric => metric.id !== metricId);
  contract.value.criteria = contract.value.criteria.filter(criterion => criterion.metricId !== metricId);
}
function addCriterion() {
  contract.value?.criteria.push({ metricId: '', operator: 'GE', threshold: null });
}
function clearFields(metric: MetricDefinition) {
  metric.field = '';
  metric.denominatorField = '';
  metric.filterField = '';
  metric.filterValue = '';
  metric.groupBy = '';
}
function fieldChanged(metric: MetricDefinition) {
  if (metric.field === 'balanceMinor' || metric.field === 'amountMinor') {
    metric.groupBy = 'currency';
    metric.unit = 'MINOR';
  }
}
async function load(mode: 'GET' | 'PUT' | 'POST') {
  if (busy.value && mode !== 'GET') return;
  const pending = new AbortController();
  request?.abort();
  request = pending;
  const source = fingerprint.value;
  if (mode === 'GET') {
    proposal.value = undefined;
    verified.value = '';
    confirmed.value = 0;
    confirmedFingerprint.value = '';
  }
  busy.value = true;
  error.value = '';
  try {
    const next = await api<EvaluationDraft>(endpoint.value + (mode === 'POST' ? '/preview' : ''), mode,
      mode === 'GET' ? undefined : contract.value, {}, pending.signal);
    if (request !== pending || (mode === 'POST' && source !== fingerprint.value)) return;
    proposal.value = next;
    verified.value = fingerprint.value;
    if (mode !== 'POST') {
      confirmed.value = next.contract.revision;
      confirmedFingerprint.value = fingerprint.value;
    }
  } catch (cause) {
    if (request === pending && !pending.signal.aborted) error.value = text('操作未完成。请检查场景、指标或已发布版本后重试。', String(cause));
  } finally {
    if (request === pending) busy.value = false;
  }
}
async function start() {
  if (!canStart.value || busy.value) return;
  busy.value = true;
  error.value = '';
  const pending = new AbortController();
  request = pending;
  try {
    const run = await api<{ id: string; status: string }>('/scenarios/' + encodeURIComponent(props.scenarioId) + '/runs?evaluationRevision=' + confirmed.value,
      'POST', undefined, {}, pending.signal);
    if (request !== pending) return;
    if (run.status !== 'READ_ONLY') await api('/runs/' + run.id + '/initial-input', 'POST', undefined, {}, pending.signal);
    if (request === pending) emit('started', run.id);
  } catch (cause) {
    if (request === pending && !pending.signal.aborted) error.value = text('操作未完成。请检查场景、指标或已发布版本后重试。', String(cause));
  } finally {
    if (request === pending) busy.value = false;
  }
}
watch(() => props.scenarioId, () => void load('GET'), { immediate: true });
onBeforeUnmount(() => { const pending = request; request = undefined; pending?.abort(); });
</script>

<template>
  <section class="mt-4 space-y-3 rounded border p-3" :aria-label="text('配置业务评价', 'Configure business evaluation')">
    <p v-if="busy && !contract" role="status">{{ text('正在读取业务对象…', 'Loading business subjects…') }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <fieldset v-if="contract" class="grid gap-3" :disabled="busy">
      <legend class="font-medium">{{ text('业务评价', 'Business evaluation') }}</legend>
      <label>{{ text('原始业务目标', 'Original business objective') }}
        <textarea v-model="contract.objective" maxlength="2000" rows="3" />
      </label>
      <label>{{ text('目标类型', 'Objective type') }}
        <select v-model="contract.mode">
          <option value="EVOLUTION">{{ text('单次推演', 'Single simulation') }}</option>
          <option value="ANALYSIS">{{ text('研判分析', 'Analysis') }}</option>
          <option value="COMPARE">{{ text('方案比较', 'Scheme comparison') }}</option>
        </select>
      </label>
      <label v-if="contract.mode === 'COMPARE'">{{ text('拟比较的方案（每行一个）', 'Proposed schemes (one per line)') }}
        <textarea :value="contract.schemes.join('\n')" rows="2" @change="contract.schemes = ($event.target as HTMLTextAreaElement).value.split(/\r?\n/).map(s => s.trim()).filter(Boolean)" />
      </label>
      <label>{{ text('评价范围', 'Evaluation scope') }}
        <select v-model="contract.scope" @change="contract.subjectIds = []">
          <option value="SELECTED_OBJECTS">{{ text('明确选择对象', 'Select explicit subjects') }}</option>
          <option value="AUTHORIZED_TYPES">{{ text('指标所选类型的授权对象', 'Authorized objects of selected metric types') }}</option>
        </select>
      </label>
      <label v-if="scope === 'SELECTED_OBJECTS'">{{ text('业务对象（可多选）', 'Business subjects (multiple selection)') }}
        <select v-model="contract.subjectIds" multiple size="4">
          <option v-for="item in proposal?.subjects" :key="item.id" :value="item.id">{{ subjectLabel(item) }}</option>
        </select>
      </label>
      <p>{{ text('存在同名对象时请核对类型和辅助标识。范围仅涵盖该运行实际授权的模拟对象。', 'For duplicate names, check the type and disambiguating identifier. Only authorized objects in this simulation are covered.') }}</p>
      <label>{{ text('评价时点（模拟刻）', 'Observation time (logical ticks)') }}
        <input :value="contract.tick ?? ''" type="number" min="0" max="1000000000"
          @input="contract.tick = ($event.target as HTMLInputElement).value === '' ? null : Number(($event.target as HTMLInputElement).value)" />
      </label>
      <label>{{ text('业务假设与限制', 'Business assumptions and limits') }}<textarea v-model="contract.limits" maxlength="1000" rows="2" /></label>
      <fieldset v-for="metric in contract.definitions" :key="metric.id" class="grid gap-2 rounded border p-2">
        <legend>{{ metric.name || text('评价指标', 'Evaluation metric') }}</legend>
        <label>{{ text('指标名称', 'Metric name') }}<input v-model="metric.name" maxlength="160" /></label>
        <label>{{ text('对象类型', 'Subject type') }}
          <select v-model="metric.entityType" @change="clearFields(metric)">
            <option value="">—</option>
            <option v-for="type in Object.keys(proposal?.fields ?? {})" :key="type">{{ type }}</option>
          </select>
        </label>
        <label>{{ text('统计方式', 'Aggregation') }}
          <select v-model="metric.aggregate">
            <option value="COUNT">{{ text('计数', 'Count') }}</option><option value="SUM">{{ text('求和', 'Sum') }}</option>
            <option value="AVG">{{ text('平均值', 'Average') }}</option><option value="MAX">{{ text('最大值', 'Maximum') }}</option>
            <option value="RATIO">{{ text('比率', 'Ratio') }}</option>
          </select>
        </label>
        <label>{{ text('观测方式', 'Observation') }}
          <select v-model="metric.observation">
            <option value="SNAPSHOT">{{ text('评价时点的实际状态', 'State at the observation time') }}</option>
            <option value="FINAL">{{ text('终态仍有实际影响', 'Actually affected at the end') }}</option>
            <option value="EVER">{{ text('曾实际受影响（去重）', 'Ever actually affected (distinct)') }}</option>
            <option value="DURATION">{{ text('实际影响持续时间', 'Duration of actual impact') }}</option>
          </select>
        </label>
        <label v-if="metric.aggregate !== 'COUNT'">{{ text('数值字段', 'Value field') }}
          <select v-model="metric.field" @change="fieldChanged(metric)">
            <option value="">—</option><option v-for="f in fields(metric)" :key="f" :value="f">{{ fieldLabel(f) }}</option>
          </select>
        </label>
        <label v-if="metric.aggregate === 'RATIO'">{{ text('分母字段', 'Denominator field') }}
          <select v-model="metric.denominatorField"><option value="">—</option><option v-for="f in fields(metric)" :key="f" :value="f">{{ fieldLabel(f) }}</option></select>
        </label>
        <label>{{ text('分组字段（可选）', 'Grouping field (optional)') }}
          <select v-model="metric.groupBy"><option value="">—</option><option v-for="f in fields(metric)" :key="f" :value="f">{{ fieldLabel(f) }}</option></select>
        </label>
        <label>{{ text('匹配字段（可选）', 'Match field (optional)') }}
          <select v-model="metric.filterField" @change="metric.filterValue = metric.filterField ? metric.filterValue : ''"><option value="">—</option><option v-for="f in fields(metric)" :key="f" :value="f">{{ fieldLabel(f) }}</option></select>
        </label>
        <label v-if="metric.filterField">{{ text('字段等于', 'Field equals') }}<input v-model="metric.filterValue" /></label>
        <label>{{ text('结果单位', 'Unit') }}<input v-model="metric.unit" maxlength="40" /></label>
        <label>{{ text('评价方向', 'Evaluation direction') }}
          <select v-model="metric.direction">
            <option value="OBSERVE">{{ text('仅观察', 'Observe only') }}</option>
            <option value="MIN">{{ text('越低越好', 'Lower is better') }}</option>
            <option value="MAX">{{ text('越高越好', 'Higher is better') }}</option>
            <option value="TARGET">{{ text('达到指定目标', 'Meet the specified target') }}</option>
          </select>
        </label>
        <label v-if="metric.aggregate === 'AVG' || metric.aggregate === 'RATIO'">
          {{ text('保留小数位（四舍五入）', 'Decimal places (round half up)') }}
          <input v-model.number="metric.scale" type="number" step="1" min="0" max="12" />
        </label>
        <label>{{ text('缺失值处理', 'Missing values') }}
          <select v-model="metric.missingPolicy">
            <option value="UNKNOWN">{{ text('报告未知', 'Report unknown') }}</option>
            <option value="SKIP_WITH_COVERAGE">{{ text('仅统计已观测值并标注覆盖', 'Use observed samples and report coverage') }}</option>
          </select>
        </label>
        <button type="button" class="secondary" @click="removeMetric(metric.id)">{{ text('移除该指标', 'Remove this metric') }}</button>
      </fieldset>
      <button type="button" class="secondary" :disabled="contract.definitions.length >= 20" @click="addMetric">{{ text('添加指标', 'Add metric') }}</button>
      <fieldset v-for="(criterion, index) in contract.criteria" :key="index" class="grid gap-2 rounded border p-2">
        <legend>{{ text('成功判据', 'Success criterion') }} {{ index + 1 }}</legend>
        <label>{{ text('选择指标', 'Criterion metric') }}<select v-model="criterion.metricId">
          <option value="">—</option><option v-for="metric in contract.definitions" :key="metric.id" :value="metric.id">{{ metric.name }}</option>
        </select></label>
        <label>{{ text('分组值（可选）', 'Group value (optional)') }}<input v-model="criterion.group" /></label>
        <label>{{ text('比较方式', 'Comparison') }}<select v-model="criterion.operator">
          <option value="EQ">{{ text('等于', 'Equals') }}</option><option value="GE">{{ text('至少', 'At least') }}</option><option value="LE">{{ text('不超过', 'At most') }}</option>
        </select></label>
        <label>{{ text('阈值', 'Threshold') }}<input :value="criterion.threshold ?? ''" type="number" step="any"
          @input="criterion.threshold = ($event.target as HTMLInputElement).value === '' ? null : ($event.target as HTMLInputElement).value" /></label>
        <button type="button" class="secondary" @click="contract.criteria.splice(index, 1)">{{ text('移除判据', 'Remove criterion') }}</button>
      </fieldset>
      <button type="button" class="secondary" :disabled="contract.criteria.length >= 20" @click="addCriterion">{{ text('添加成功判据', 'Add success criterion') }}</button>
      <ul v-if="issues.length" role="status">
        <li v-for="(problem, index) in issues" :key="index">{{ evaluationIssue(problem) }}</li>
      </ul>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="secondary" @click="load('POST')">{{ text('预览并检查', 'Preview and validate') }}</button>
        <button type="button" class="primary" :disabled="!canConfirm" @click="load('PUT')">{{ text('确认并发布版本', 'Confirm and publish revision') }}</button>
        <button type="button" class="secondary" :disabled="!canStart" @click="start">{{ text('按此版本创建运行', 'Create run with this revision') }}</button>
      </div>
      <p v-if="confirmed > 0" role="status">{{ text('已确认版本', 'Confirmed revision') }} {{ confirmed }} · {{ text('仅应用到新运行', 'Applies to new runs') }}</p>
    </fieldset>
  </section>
</template>
