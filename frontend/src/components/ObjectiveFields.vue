<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { GoalCondition, Lang, ObjectiveContract, ObjectiveDraft } from '../types';
import ObjectiveContractView from './ObjectiveContractView.vue';

const props = defineProps<{ lang: Lang; worldId: string; modelId: string; maxSteps: number | string; busy: boolean; validRounds: boolean }>();
const objective = defineModel<string>('objective', { required: true });
const conditions = defineModel<GoalCondition[]>('conditions', { required: true });
const generating = defineModel<boolean>('generating', { required: true });
const objectiveScope = defineModel<string>('objectiveScope', { default: '' });
const draft = ref<ObjectiveDraft>();
const contract = ref<ObjectiveContract>();
const previewing = ref(false);
const error = ref('');
let request = 0;
let conditionNumber = 0;
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
const canDraft = computed(() => !!(props.worldId && props.modelId && props.validRounds && objective.value.trim()));
watch(() => [objective.value, props.worldId, props.modelId, props.maxSteps, objectiveScope.value], () => {
  request++;
  generating.value = false;
  draft.value = undefined;
  contract.value = undefined;
  previewing.value = false;
  error.value = '';
});
onBeforeUnmount(() => { request++; generating.value = false; });

async function preview() {
  if (!props.worldId || !objective.value.trim() || previewing.value || generating.value) return;
  const current = ++request;
  previewing.value = true;
  error.value = '';
  try {
    const value = await api<ObjectiveContract>('/scenario-objectives/preview', 'POST', {
      worldId: props.worldId, objective: objective.value.trim(),
      ...(objectiveScope.value ? { objectiveScope: objectiveScope.value } : {}),
    });
    if (current === request) contract.value = value;
  } catch (cause) {
    if (current === request) error.value = props.lang === 'zh' ? '未能读取目标或生成条件，请检查场景与模型设置。' : String(cause);
  } finally {
    if (current === request) previewing.value = false;
  }
}
async function generate() {
  if (!canDraft.value || props.busy || generating.value || previewing.value) return;
  const current = ++request;
  error.value = '';
  generating.value = true;
  try {
    const value = await api<ObjectiveDraft>('/scenario-objectives/draft', 'POST', {
      worldId: props.worldId, modelId: props.modelId, objective: objective.value.trim(), maxSteps: props.maxSteps,
    });
    if (current !== request) return;
    draft.value = value;
    if (!objectiveScope.value) contract.value = value.objectiveContract;
    conditions.value = value.conditions;
  } catch (cause) {
    if (current === request) error.value = props.lang === 'zh' ? '未能读取目标或生成条件，请检查场景与模型设置。' : String(cause);
  } finally {
    if (current === request) generating.value = false;
  }
}
function addCondition() {
  let id: string;
  do { id = `manual_${++conditionNumber}`; } while (conditions.value.some(condition => condition.id === id));
  conditions.value = [...conditions.value, { id, nameZh: '', nameEn: '', expression: '', evidenceExpression: '' }];
}
</script>

<template>
  <fieldset class="grid gap-3 rounded border border-slate-200 p-3" :disabled="busy">
    <legend class="px-1 font-medium">{{ text('目标与判定条件', 'Objective and conditions') }}</legend>
    <label>{{ text('推演目标', 'Simulation objective') }}
      <textarea v-model="objective" rows="3" maxlength="2000"
        :placeholder="$slots.business ? text('例如：设备 A 故障了，有没有别的办法？', 'For example: Device A failed. What else could we try?')
          : text('写出截止轮次要验证的问题，以及希望看到的依据。', 'Describe what to verify at the deadline and the evidence you want to see.')" />
    </label>
    <template v-if="objective.trim()">
      <slot name="business" />
      <details :open="!$slots.business || !!objectiveScope || conditions.length > 0 || !!contract">
        <summary v-if="$slots.business">{{ text('高级目标与判定条件', 'Advanced objective and conditions') }}</summary>
      <label>{{ text('声明的目标范围', 'Declared objective scope') }}<select v-model="objectiveScope">
        <option value="">{{ text('依据目标和配置解析', 'Resolve from objective and configuration') }}</option>
        <option value="RUN_GRAPH">{{ text('当前模拟图谱', 'Current run graph') }}</option>
        <option value="EXTERNAL_GRAPH">{{ text('外部全图', 'Complete external graph') }}</option>
      </select></label>
      <p v-if="objectiveScope" class="text-xs text-slate-600">
        {{ text('显式声明目标范围的场景使用严格事件调度。预览只读取配置。', 'Scenarios with a declared objective scope use strict event scheduling. Preview only reads configuration.') }}
      </p>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="secondary" :disabled="!worldId || generating || previewing" @click="preview">
          {{ text('预览目标契约', 'Preview objective contract') }}
        </button>
        <button type="button" class="secondary" :disabled="!canDraft || generating || previewing" @click="generate">
          {{ generating ? text('正在生成…', 'Drafting…') : text('生成判定条件', 'Draft conditions') }}
        </button>
        <button type="button" class="secondary" :disabled="generating || conditions.length >= 10" @click="addCondition">{{ text('添加条件', 'Add condition') }}</button>
      </div>
      <ObjectiveContractView v-if="contract" :lang="lang" :contract="contract" />
      <p class="text-xs text-slate-600">{{ conditions.length
        ? text('引擎在截止轮检查全部条件。重新生成会替换当前条件。', 'The engine checks every condition at the horizon. Drafting again replaces the current conditions.')
        : text('没有条件时仍可保存目标，结果页会显示“无可判定条件”和主研判结论。', 'An objective with no conditions can still be saved. Results show that no engine conditions were set, alongside the master review.') }}</p>
      <p v-if="draft?.mode === 'MOCK'" class="text-sm" role="status">{{ text('模拟模型提供所选领域的模板条件，请按目标编辑。', 'The mock model supplies template conditions for this domain. Edit them to match your objective.') }}</p>
      <div v-if="draft?.unresolved.length" class="rounded border border-amber-200 bg-amber-50 p-2 text-sm" role="status">
        <p class="font-medium">{{ text('需要补充的内容', 'Requirements needing clarification') }}</p>
        <ul class="ml-5 list-disc"><li v-for="(item, index) in draft.unresolved" :key="index">{{ item }}</li></ul>
      </div>
      <p v-if="error" class="break-words text-sm text-red-700" role="alert">{{ error }}</p>
      <fieldset v-for="(condition, index) in conditions" :key="condition.id" class="grid gap-2 rounded border border-slate-200 p-3" :disabled="generating">
        <legend class="px-1 text-sm">{{ text('判定条件', 'Condition') }} {{ index + 1 }}</legend>
        <label>{{ text('中文名称', 'Chinese label') }}<input v-model="condition.nameZh" maxlength="200" /></label>
        <label>{{ text('英文名称', 'English label') }}<input v-model="condition.nameEn" maxlength="200" /></label>
        <label>{{ text('布尔判定式（CEL）', 'Boolean condition (CEL)') }}<textarea v-model="condition.expression" maxlength="2048" rows="2" required /></label>
        <label>{{ text('依据取值式（CEL，可选）', 'Evidence value (CEL, optional)') }}<textarea v-model="condition.evidenceExpression" maxlength="2048" rows="2" /></label>
        <button type="button" class="justify-self-start text-sm text-red-700" @click="conditions = conditions.filter(entry => entry.id !== condition.id)">{{ text('移除条件', 'Remove condition') }}</button>
      </fieldset>
      </details>
    </template>
  </fieldset>
</template>
