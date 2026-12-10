<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { Lang } from '../types';

type ScenarioInput = Record<string, unknown>;
type Proposal = {
  mode: string; origin: string; kind: string; subjects: { name: string; type: string }[];
  schemes: string[]; observations: { kind: string; expectedState?: string; groupBy?: string }[];
  tick?: number | null; issues: string[]; notice?: string; proofOnly: boolean;
  modelKind?: string; confirmation?: string;
};
const props = defineProps<{ lang: Lang; scenario: ScenarioInput | null; modelId: string; disabled?: boolean }>();
const emit = defineEmits<{
  confirmed: [value: Record<string, unknown> | undefined];
  pending: [value: boolean];
  investigate: [clarification: string];
}>();
const result = ref<Proposal>();
const clarification = ref('');
const useLocalModel = ref(false);
const loading = ref(false);
const approved = ref(false);
const engaged = ref(false);
const failed = ref(false);
let request: AbortController | undefined;

const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
const messages: Record<string, [string, string]> = {
  OBSERVATION_TIME: ['希望在推演的哪个模拟时点检查结果？例如 T3。', 'At what simulation time should the result be observed, for example T3?'],
  TIME_CONFLICT: ['目标给出了不一致或超出范围的观察时点，请在原目标中保留一个。', 'Keep a single valid observation time in the original goal.'],
  ACCOUNT_SUBJECT: ['请明确要分析的授权账户名称。', 'Which authorized account should be analyzed?'],
  COUNT_SCOPE: ['请明确要统计的业务对象，可直接补充名称。', 'Which named business objects should be counted?'],
  AMBIGUOUS_SUBJECT: ['存在同名对象，请先用独有名称区分，或在高级配置中选择实际对象。', 'Use unique object names, or identify the exact object in advanced settings.'],
  OBSERVED_STATE: ['请明确要观察哪个对象，以及希望它达到什么业务状态。', 'Which object and business state should be checked?'],
  COMPARE_SCHEMES: ['请明确要对照的可执行方案。只有已获授权的操作才能作为方案。', 'Which authorized alternatives should be compared?'],
  PROPAGATION_SOURCE: ['请说明传播从哪个已授权对象开始。', 'Which authorized object starts the propagation?'],
  IMPACT_DEFINITION: ['请说明怎样算作受到传播影响，例如收到并转发，还是仅收到。', 'What counts as affected by propagation, receipt alone or also forwarding?'],
  DISCOVERY_SUBJECT: ['哪个对象发生了故障？只需补充它的名称。', 'Which object failed? Its name is enough.'],
  DISCOVERY_CONDITIONS: ['先查找方案时可以移除高级设置中的成功判据。', 'Clear the advanced success criteria to investigate options first.'],
  DISCOVERY_READER: ['当前场景没有能查询这个对象的角色。请检查读取权限。', 'No query role can read this object. Check the scenario access settings.'],
  PATH_BOUNDARY: ['请补充实际起点和分析范围，例如「从文档甲出发，在当前授权图谱内」。路径研判无需设置成功判据。', 'Supply an actual starting object and the authorized graph scope. A path investigation needs no success criterion.'],
  PATH_CONDITIONS: ['此路径研判不需要成功判据。请在高级设置中检查已填写的判据。', 'Review the success criteria already entered in advanced settings. The path investigation needs none.'],
  UNSUPPORTED_OBJECTIVE: ['暂不能可靠转换该目标。可改写目标，或使用高级业务评价配置。', 'There is no reliable structured reading yet. Revise the goal or use advanced evaluation settings.'],
  UNSUPPORTED_MEASURE: ['目标中的指标缺少可用的数据字段或有效的条件，请修正后重试。', 'The requested measure requires available fields and supported conditions.'],
  AUTHORIZED_SCOPE: ['当前配置没有可用于该草案的授权对象。', 'No authorized objects are available for this draft.'],
  EXTERNAL_SCOPE_UNSUPPORTED: ['当前评价草案仅使用授权推演数据，不能证明外部全量结论。请明确可用范围。', 'This draft uses authorized simulation data. A complete external conclusion requires independent proof.'],
  MODEL_NOT_AVAILABLE: ['当前模型不可用于本地目标理解。可依据下方确定性草案继续，或手工配置。', 'The selected model is unavailable for local drafting. Use the grounded draft below or configure it manually.'],
  MODEL_INVALID: ['本地模型返回未通过校验，未采纳其结果。可修正目标后重试。', 'The local model response failed validation and was discarded. You can revise the goal and retry.'],
  MODEL_UNAVAILABLE: ['本地模型请求失败或超时，未生成模型草案。', 'The local model request failed or timed out.'],
  MODEL_UNCERTAIN: ['本地模型未能确定目标含义。', 'The local model could not determine the meaning of this goal.'],
  MODEL_BUSY: ['本地模型正在处理其他草案。', 'The local model is busy.'],
  MODEL_CONTEXT_TOO_LARGE: ['用于本地目标理解的数据过多，请缩小范围。', 'The local drafting context is too large. Narrow the scope.'],
};
const message = (code: string) => messages[code] ? text(...messages[code])
  : text('草案需要进一步补充，请核对目标与场景。', 'Check the goal and scenario before continuing.');
const kinds: Record<string, [string, string]> = {
  ALTERNATIVE_DISCOVERY: ['查看故障状态、受影响对象和已记录的替代关系', 'Check the incident state, dependencies and recorded replacement relationships'],
  PATH: ['依据实际图谱与范围分析路径', 'Analyze paths against actual graph evidence'],
  BALANCE: ['按币种核对余额和已记录的变化', 'Review balances and recorded changes by currency'],
  STATE: ['核对对象是否达到预期状态', 'Check whether the object reaches the expected state'],
  COUNT: ['统计选定范围内的对象', 'Count objects in the selected scope'],
  IMPACT: ['统计实际传播影响的对象，定义和方案需先明确', 'Count actual propagation impact once its definition and schemes are clear'],
};
const modes: Record<string, [string, string]> = {
  ANALYSIS: ['研判分析', 'Investigation'],
  COMPARE: ['方案比较', 'Scheme comparison'],
  EVOLUTION: ['单次演化与状态评价', 'Single-run state evaluation'],
  UNDETERMINED: ['待澄清', 'Needs clarification'],
};
const statusNames: Record<string, [string, string]> = {
  RUNNING: ['运行中', 'Running'], STOPPED: ['停机', 'Stopped'], ACTIVE: ['已启用', 'Active'],
  UP: ['可用', 'Available'], FAILED: ['故障', 'Failed'], DOWN: ['不可用', 'Down'],
};
const input = computed(() => ({ scenario: props.scenario, clarification: clarification.value, modelId: props.modelId,
  useLocalModel: useLocalModel.value }));
const signature = computed(() => JSON.stringify(input.value));
const discoveryOnly = computed(() => result.value?.issues.includes('DISCOVERY_ONLY') ?? false);
const discoveryTooLong = computed(() => discoveryOnly.value && clarification.value.trim().length > 0
  && String(props.scenario?.objective ?? '').trim().length + clarification.value.trim().length + 2 > 2000);
function invalidate() {
  const pending = request;
  request = undefined;
  pending?.abort();
  loading.value = false;
  approved.value = false;
  result.value = undefined;
  failed.value = false;
  emit('confirmed', undefined);
  emit('pending', engaged.value);
}
watch(signature, invalidate, { flush: 'sync' });
onBeforeUnmount(() => { const pending = request; request = undefined; pending?.abort(); });

async function generate() {
  if (!props.scenario || props.disabled || loading.value) return;
  engaged.value = true;
  invalidate();
  const pending = new AbortController();
  request = pending;
  loading.value = true;
  try {
    const response = await api<Proposal>('/scenario-objectives/business/preview', 'POST', input.value, {}, pending.signal);
    if (request === pending) result.value = response;
  } catch {
    if (request === pending && !pending.signal.aborted) failed.value = true;
  } finally {
    if (request === pending) loading.value = false;
  }
}
function confirm() {
  if (!result.value?.confirmation || result.value.issues.length) return;
  approved.value = true;
  emit('confirmed', { request: JSON.parse(signature.value), modelKind: result.value.modelKind, confirmation: result.value.confirmation });
  emit('pending', false);
}
function reset() {
  if (discoveryOnly.value) emit('investigate', clarification.value.trim());
  engaged.value = false;
  invalidate();
}
</script>

<template>
  <section class="grid gap-2 rounded-lg border border-slate-200 p-3" :aria-label="text('业务目标草案', 'Business objective draft')">
    <p class="text-sm text-slate-700">{{ text('根据上方目标和场景生成业务草案，核对后即可创建场景。', 'Draft from the goal and scenario above, then review it before creating the scenario.') }}</p>
    <label v-if="modelId" class="inline-flex items-center gap-2 text-sm">
      <input v-model="useLocalModel" type="checkbox" class="w-auto" />
      {{ text('使用已配置的本地模型辅助理解', 'Use the configured local model to assist') }}
    </label>
    <div class="flex flex-wrap gap-2">
      <button type="button" class="primary" :disabled="!scenario || disabled || loading" @click="generate">
        {{ loading ? text('正在理解目标…', 'Interpreting the goal…') : text('生成业务评价草案', 'Draft business evaluation') }}
      </button>
      <button v-if="engaged" type="button" class="secondary" :disabled="discoveryTooLong" @click="reset">
        {{ discoveryOnly ? text('按研判目标继续', 'Continue with investigation') : text('沿用原场景创建', 'Use original scenario setup') }}
      </button>
    </div>
    <p v-if="failed" role="alert">{{ text('无法生成草案。请检查场景配置，或使用高级配置。', 'The draft could not be generated. Check the scenario or use advanced settings.') }}</p>
    <div v-if="result" class="grid gap-2 text-sm">
      <strong>{{ text(...(modes[result.mode] ?? modes.UNDETERMINED)) }}</strong>
      <p>{{ scenario?.objective }}</p>
      <p v-if="result.origin === 'LOCAL_MODEL'">{{ text('本地模型辅助理解，业务条件经服务端校验。', 'The local model assisted interpretation. The server validates the business conditions.') }}</p>
      <p v-if="result.notice" role="status">{{ result.kind === 'ALTERNATIVE_DISCOVERY' && result.notice === 'MODEL_NOT_AVAILABLE'
        ? text('当前模型不能辅助理解，仍可保留这个研判问题。', 'The model cannot assist right now. You can still keep this investigation question.')
        : message(result.notice) }}</p>
      <p v-if="result.subjects.length">{{ text('实际业务对象', 'Business subjects') }} · {{ result.subjects.map(subject => subject.name).join('、') }}</p>
      <p v-if="result.schemes.length">{{ text('拟比较方案', 'Alternatives to compare') }} · {{ result.schemes.join(' / ') }}</p>
      <p v-for="(item, index) in result.observations" :key="index" v-show="kinds[item.kind]">
        {{ text(...(kinds[item.kind] ?? modes.UNDETERMINED)) }}
        <span v-if="item.expectedState"> · {{ statusNames[item.expectedState] ? text(...statusNames[item.expectedState]) : item.expectedState }}</span>
      </p>
      <p v-if="result.tick != null">{{ text('评价时点', 'Observation time') }} · T{{ result.tick }}</p>
      <p v-if="discoveryOnly" role="status">{{ text('还不知道替代方案也可以先创建研判场景。', 'You can create an investigation before you know the alternatives.') }}</p>
      <p v-else-if="result.kind === 'ALTERNATIVE_DISCOVERY' && result.proofOnly">{{ text('在当前授权图谱中查找有据可查的方案，研判期间不执行干预。', 'Investigate documented options in the authorized graph without executing interventions.') }}</p>
      <p v-else-if="result.kind === 'ALTERNATIVE_DISCOVERY'">{{ text('知道故障对象即可开始，不用先填写替代方案。', 'You only need to identify what failed to get started.') }}</p>
      <p v-else-if="result.proofOnly">{{ text('以授权图谱的实际查询结果为证，不设置成功判据。', 'Use actual authorized graph results as evidence; no success criterion is added.') }}</p>
      <p v-else-if="result.mode === 'COMPARE'">{{ text('依据授权的模拟数据评价。拟比较的方案需分别实际运行。', 'Evaluation uses authorized simulation data. Alternatives must each be executed before comparison.') }}</p>
      <p v-else>{{ text('评价使用授权的模拟数据以及已经发生并记录的业务变化。', 'Evaluation uses authorized simulation data and recorded business changes.') }}</p>
      <p v-if="discoveryTooLong" role="status">{{ text('请缩短原目标或补充信息，使合并后的目标不超过 2000 字。', 'Shorten the goal or clarification so the combined text stays within 2,000 characters.') }}</p>
      <ul v-if="result.issues.length && !discoveryOnly" class="space-y-1 rounded bg-amber-50 p-2 text-amber-900" role="status">
        <li v-for="issue in result.issues" :key="issue">{{ message(issue) }}</li>
      </ul>
      <button v-if="result.confirmation && !result.issues.length" type="button" class="secondary justify-self-start"
        :disabled="approved" @click="confirm">{{ approved ? text('已确认草案', 'Draft confirmed') : text('确认业务草案', 'Confirm business draft') }}</button>
    </div>
    <label v-if="engaged && (!discoveryOnly || discoveryTooLong) && (!approved && (!result || result.issues.length > 0) || clarification)" class="text-sm">
      {{ text('补充业务信息', 'Clarify business details') }}
      <textarea v-model="clarification" rows="2" maxlength="1200"
        :placeholder="result?.kind === 'ALTERNATIVE_DISCOVERY' ? text('例如：设备 A 故障。', 'For example: Device A failed.')
          : text('例如：在 T3 查看流程是否恢复。', 'For example: check at T3 whether the process recovers.')" />
    </label>
  </section>
</template>
