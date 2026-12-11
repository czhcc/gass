<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { api } from "../../api";
import type { ActionCapability, Agent, Lang, ObjectActionInput, SchemePair } from "../../types";
import ObjectActions from "../ObjectActions.vue";

type Proposal = { evidenceSequence: number; version: number; currentTick: number; objective: string;
  candidateName: string; dependentNames: string[]; choices: { agentId: string; capability: ActionCapability }[] };

const props = defineProps<{ run: string; candidate: string; sequence: number; lang: Lang }>();
const emit = defineEmits<{ compare: [pair: SchemePair]; close: [] }>();
const text = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const proposal = ref<Proposal>();
const pair = ref<SchemePair>();
const tick = ref<number>();
const state = ref("RUNNING");
const busy = ref(false);
const error = ref("");
let read: AbortController | undefined;
let attempt: { body: string; key: string } | undefined;
const base = computed(() => "/runs/" + encodeURIComponent(props.run) + "/scheme-validation");
const catalog = computed(() => {
  const list = proposal.value?.choices ?? [];
  const byAgent = [...new Set(list.map(c => c.agentId))];
  return { version: proposal.value?.version ?? 0, domainCode: "", agents:
    byAgent.map(id => ({agentId:id, capabilities:list.filter(c => c.agentId === id).map(c => c.capability)})) };
});
const agents = computed<Agent[]>(() => catalog.value.agents.map(a => ({
  id: a.agentId, name: text("已授权人工角色", "Authorized manual role"), goal: "", modelId: "", allowedActions: [],
})));

watch(() => [props.run, props.candidate, props.sequence], async () => {
  read?.abort(); const pending = read = new AbortController();
  proposal.value = undefined; pair.value = undefined; attempt = undefined; error.value = ""; busy.value = true;
  try {
    const params = new URLSearchParams({ sequence: String(props.sequence), candidate: props.candidate });
    const draft = await api<Proposal>(base.value + "?" + params, "GET", undefined, {}, pending.signal);
    if (read === pending && !pending.signal.aborted) {
      proposal.value = draft;
      tick.value = draft.currentTick + 1;
    }
  } catch {
    if (!pending.signal.aborted) error.value = text("当前证据或候选状态不能用于模拟验证。", "Current evidence or availability does not support verification.");
  } finally {
    if (read === pending) busy.value = false;
  }
}, { immediate: true });
onBeforeUnmount(() => read?.abort());

async function confirm(action: ObjectActionInput) {
  if (!proposal.value || busy.value || tick.value == null || !Number.isSafeInteger(tick.value)
      || tick.value <= proposal.value.currentTick) return;
  const body = { evidenceSequence: props.sequence, version: action.expectedVersion, candidate: props.candidate,
    agentId: action.agentId, actionType: action.decision.actionType, parameters: action.decision.parameters,
    tick: tick.value, restoredState: state.value };
  const serialized = JSON.stringify(body);
  if (attempt?.body !== serialized) attempt = { body: serialized, key: crypto.randomUUID() };
  busy.value = true; error.value = "";
  try {
    pair.value = await api<SchemePair>(base.value, "POST", body, { "Idempotency-Key": attempt.key });
  } catch {
    error.value = text("确认失败，请核对授权、参数及评价时点。", "Confirmation failed. Check permission, parameters and the evaluation tick.");
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section class="grid gap-2 border border-current/25 p-2 rounded" :aria-label="text('模拟验证提案','Simulation validation proposal')">
    <div class="flex flex-wrap gap-2 justify-between">
      <strong>{{ text('模拟验证提案', 'Simulation validation proposal') }}</strong>
      <button type="button" :disabled="busy" @click="emit('close')">{{ text('关闭','Close') }}</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="busy" role="status">{{ text('正在核查方案…','Checking the scheme…') }}</p>
    <template v-if="pair">
      <p role="status">{{ pair.interventionAccepted ? text('干预行动已提交。最终效果待评价。', 'Intervention applied. Final effects await evaluation.')
        : text('干预被引擎拒绝。可核对失败收据。', 'The engine rejected the intervention. Review its receipt.') }}</p>
      <button type="button" @click="emit('compare',pair)">{{ text('打开干预与对照方案', 'Open intervention and control') }}</button>
    </template>
    <template v-else-if="proposal">
      <p>{{ proposal.candidateName }} · {{ text('候选待确认','Candidate awaits confirmation') }} · #{{ proposal.evidenceSequence }}</p>
      <p>{{ text('观察对象','Observe') }} {{ proposal.dependentNames.join('、') }}</p>
      <p v-if="!proposal.choices.length" role="status">{{ text('当前无可执行且已授权的接替行动。','No authorized replacement action is currently available.') }}</p>
      <template v-else>
        <label>{{ text('评价时点（模拟刻）','Evaluation tick') }} <input type="number" v-model.number="tick" :min="proposal.currentTick + 1" :disabled="busy" /></label>
        <label>{{ text('预期业务状态','Expected business state') }}
          <select v-model="state" :disabled="busy">
            <option value="RUNNING">{{ text('运行中','Running') }}</option>
            <option value="UP">{{ text('正常','Operational') }}</option>
            <option value="ACTIVE">{{ text('已激活','Active') }}</option>
            <option value="AVAILABLE">{{ text('可用','Available') }}</option>
          </select>
        </label>
        <p>{{ text('确认仅作用于新建干预分支，同时保留同切点的对照分支。','Confirmation affects a new intervention branch and keeps a control at the same cut.') }}</p>
        <ObjectActions :lang="lang" :catalog="catalog" :agents="agents" scoped :target-id="candidate" target-kind="ENTITY"
          :busy="busy || tick == null || !Number.isSafeInteger(tick) || tick <= proposal.currentTick"
          :submit-label="text('确认并创建两支', 'Confirm and create both schemes')" @submit="confirm" />
      </template>
    </template>
  </section>
</template>
