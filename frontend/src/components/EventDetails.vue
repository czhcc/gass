<script setup lang="ts">
import { computed } from 'vue';
import { describeEvent, type EventContext } from '../eventPresentation';
import type { FrozenRuleLabel, Lang, RunEvent } from '../types';
const props = defineProps<{ event: RunEvent; context: EventContext; lang: Lang; frozenRules?: FrozenRuleLabel[] }>();
const detail = computed(() => describeEvent(props.event, props.context, props.lang));
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
const payload = computed(() => props.event.payload);
const ruleName = computed(() => props.frozenRules?.find(rule =>
  rule.id === payload.value.ruleId && rule.revision === payload.value.ruleRevision)?.name);
const query = computed(() => payload.value.result as Record<string, unknown> | undefined);
const origin = computed(() => payload.value.actionOrigin ?? payload.value.origin ??
  (props.event.eventType === 'WORLD_EXPANDED' ? 'EXTERNAL_IMPORT' : undefined));
</script>
<template>
  <section class="space-y-3 rounded-lg border p-4 text-sm" :class="detail.tone === 'danger' ? 'border-red-200 bg-red-50/40' : detail.tone === 'warning' ? 'border-amber-200 bg-amber-50/40' : 'border-slate-200 bg-slate-50/40'" :aria-label="lang === 'zh' ? '事件详情' : 'Event details'">
    <div class="flex flex-wrap items-center gap-3"><h4 class="font-semibold">{{ detail.title }}</h4><span class="text-xs text-slate-500">#{{ event.sequence }} · {{ lang === 'zh' ? '模拟时间' : 'Simulation time' }} {{ event.simulationTime }}</span></div>
    <p class="text-xs text-slate-500">{{ lang === 'zh' ? '执行方' : 'Actor' }}：<span>{{ detail.actor }}</span></p>
    <dl v-if="origin || payload.ruleId || payload.actionRunId || payload.requestId" class="grid gap-2 break-all sm:grid-cols-2">
      <div v-if="origin"><dt>{{ text('事件来源', 'Event origin') }}</dt><dd>{{ origin }}</dd></div>
      <div v-if="payload.ruleId">
        <dt>{{ text('规则修订', 'Rule revision') }}</dt>
        <dd><strong v-if="ruleName" class="block" data-testid="workflow-label">{{ ruleName }}</strong>
          <span :class="{ 'text-xs text-slate-500': ruleName }">{{ payload.ruleId }} @{{ payload.ruleRevision ?? 'UNKNOWN' }}</span>
        </dd>
      </div>
      <div v-if="payload.requestId"><dt>{{ text('研判请求', 'Reasoning request') }}</dt><dd>{{ payload.requestId }}</dd></div>
      <div v-if="payload.actionRunId || payload.receiptId"><dt>{{ text('收据', 'Receipt') }}</dt><dd>{{ payload.actionRunId ?? payload.receiptId }}</dd></div>
    </dl>
    <p class="leading-relaxed">{{ detail.summary }}</p>
    <dl class="grid gap-2 sm:grid-cols-2"><div v-for="fact in detail.facts" :key="fact.label" class="min-w-0"><dt class="text-xs text-slate-500">{{ fact.label }}</dt><dd class="break-words">{{ fact.value }}</dd></div></dl>
    <div v-if="detail.changes.length"><h5 class="mb-2 font-medium">{{ lang === 'zh' ? '实际变更' : 'Committed changes' }}</h5><ul class="list-disc space-y-1 pl-5"><li v-for="(change, i) in detail.changes" :key="i" class="break-words">{{ change }}</li></ul></div>
    <details v-if="['GRAPH_QUERY_RESULT', 'EXTERNAL_GRAPH_QUERY', 'EXTERNAL_GRAPH_QUERY_RESULT'].includes(event.eventType)">
      <summary>{{ text('实际执行的查询及证据范围', 'Executed query and evidence scope') }}</summary>
      <p v-if="!payload.effectiveArguments">{{ text('此历史记录没有规范化查询参数。', 'Normalized query arguments are unavailable in this historical record.') }}</p>
      <pre class="max-h-64 overflow-auto">{{ JSON.stringify({ effectiveArguments: payload.effectiveArguments,
        scopeIds: payload.scopeIds, stateVersion: query?.stateVersion ?? query?.version ?? payload.inputVersion ?? payload.version,
        observationTime: event.simulationTime, externalCoverage: query?.externalCoverage ?? payload.coverage ?? 'UNKNOWN',
        queryResult: query }, null, 2) }}</pre>
    </details>
    <section v-if="event.eventType === 'OBJECTIVE_COMPLETION_DEFERRED'"
      :aria-label="text('完成证明核验', 'Completion verification')" class="space-y-1">
      <p role="status">{{ text('需要补充可核验的证明。', 'The completion request requires additional verifiable evidence.') }}</p>
      <p v-if="payload.goalScope">{{ text('结论要求的范围', 'Requested conclusion scope') }} · {{ payload.goalScope }}</p>
      <p v-if="payload.reasonCode || payload.reason || payload.status">
        {{ text('拒绝原因', 'Rejection reason') }} · {{ payload.reasonCode ?? payload.reason ?? payload.status }}
      </p>
      <p v-if="payload.remediation">{{ payload.remediation }}</p>
    </section>
    <details v-if="detail.reasoning"><summary class="cursor-pointer text-slate-600">{{ lang === 'zh' ? '行动理由（原文）' : 'Action rationale (original)' }}</summary><p class="mt-2 whitespace-pre-wrap break-words leading-relaxed">{{ detail.reasoning }}</p></details>
    <details v-if="detail.originalReason"><summary class="cursor-pointer text-slate-600">{{ lang === 'zh' ? '引擎原始说明' : 'Original engine explanation' }}</summary><p class="mt-2 whitespace-pre-wrap break-words">{{ detail.originalReason }}</p></details>
    <details><summary class="cursor-pointer text-xs text-slate-500">{{ lang === 'zh' ? '技术详情（原始事件 JSON）' : 'Technical details (original event JSON)' }}</summary><pre class="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-all text-xs">{{ JSON.stringify(event, null, 2) }}</pre></details>
  </section>
</template>
