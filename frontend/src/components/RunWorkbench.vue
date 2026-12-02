<script setup lang="ts">
import type { Lang, ReasoningRequest, Workbench } from '../types';
import ObjectiveContractView from './ObjectiveContractView.vue';
const props = defineProps<{ metadata: Workbench; requests: ReasoningRequest[]; lang: Lang; live: boolean; sequence: number }>();
const emit = defineEmits<{ event: [sequence: number] }>();
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
</script>

<template>
  <div class="panel space-y-3" :aria-label="text('运行状态和研判请求', 'Run status and reasoning requests')">
    <ObjectiveContractView v-if="metadata.evaluationPolicy?.objectiveContract"
      :contract="metadata.evaluationPolicy.objectiveContract" :lang="lang" frozen />
    <p v-else class="text-sm text-slate-600">{{ text('此运行没有可展示的目标契约。', 'No objective contract is available for this run.') }}</p>
    <p v-if="!live" class="text-sm" role="status">{{ text('正在查看已记录的历史状态。', 'Viewing recorded historical state.') }} #{{ sequence }}</p>
    <template v-else>
      <dl class="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div><dt>{{ text('模拟时间', 'Simulation time') }}</dt><dd>{{ metadata.simulationTime }}</dd></div>
        <div><dt>{{ text('研判轮次', 'Reasoning round') }}</dt><dd>{{ metadata.round }}</dd></div>
        <div><dt>{{ text('图谱版本', 'Graph version') }}</dt><dd>{{ metadata.stateVersion }}</dd></div>
        <div><dt>{{ text('事件序号', 'Event sequence') }}</dt><dd>{{ metadata.eventSequence }}</dd></div>
        <div><dt>{{ text('覆盖修订', 'Coverage revision') }}</dt><dd>{{ metadata.coverage?.revision ?? 'UNKNOWN' }}</dd></div>
        <div><dt>{{ text('待处理事件', 'Pending events') }}</dt><dd>{{ metadata.pendingEvents }}</dd></div>
        <div><dt>{{ text('待执行规则', 'Pending rules') }}</dt><dd>{{ metadata.pendingRules }}</dd></div>
        <div><dt>{{ text('待处理研判', 'Pending reasoning') }}</dt><dd>{{ metadata.pendingReasoning }}</dd></div>
        <div><dt>{{ text('队列状态', 'Queue state') }}</dt><dd>{{ metadata.queueState }}</dd></div>
      </dl>
      <p class="text-xs text-slate-600">{{ metadata.mode === 'EVENT_DRIVEN'
        ? text('计算单步处理下一个调度时点的工作。若该时点有待研判请求，会按调度顺序处理。', 'Compute one step processes work at the next scheduled tick, including reasoning requests when due.')
        : text('计算单步推进一轮研判。历史播放只读取已记录状态。', 'Compute one step advances one reasoning round. Playback reads recorded state.') }}</p>
      <p v-if="metadata.awaitingKnowledgeApproval" role="status">{{ text('正在等待知识导入审批。', 'Waiting for knowledge import approval.') }}</p>
      <h3 class="font-semibold">{{ text('研判请求', 'Reasoning requests') }}</h3>
      <p v-if="!requests.length" class="text-sm">{{ text('暂无研判请求。', 'No reasoning requests.') }}</p>
      <ul v-else class="space-y-2">
        <li v-for="request in requests" :key="request.requestId" class="rounded border border-slate-200 p-2 text-sm">
          <p><strong>{{ request.status }}</strong> · T{{ request.dueSimulationTime }} · {{ request.ruleId }} @{{ request.ruleRevision }}</p>
          <p class="break-all">{{ request.requestId }} · {{ text('尝试次数', 'Attempts') }} {{ request.attempts }}</p>
          <ul v-if="request.taskIds.length" class="text-xs"><li v-for="task in request.taskIds" :key="task">{{ task }}</li></ul>
          <button v-for="source in request.sources.filter(item => item.runId === metadata.runId)" :key="source.sequence"
            type="button" class="secondary" @click="emit('event', source.sequence)">
            {{ text('唤醒事件', 'Wake-up event') }} #{{ source.sequence }}
          </button>
        </li>
      </ul>
    </template>
  </div>
</template>
