<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { EventCoordinate, Lang } from '../types';
const props = defineProps<{ lang: Lang; runId: string; sequence: number }>();
const emit = defineEmits<{ event: [coordinate: EventCoordinate] }>();
interface Node {
  event: EventCoordinate; via?: EventCoordinate; edge: string; eventType: string; simulationTime: number;
  metadata: Record<string, unknown>;
}
const trace = ref<{ nodes: Node[]; restricted: boolean; truncated: boolean; nextOffset?: number | null }>();
const depth = ref(2);
const limit = ref(20);
const page = ref(0);
const status = ref<'idle' | 'loading' | 'failed'>('idle');
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
let request = 0;
watch(() => [props.runId, props.sequence], () => { request++; trace.value = undefined; status.value = 'idle'; });
onBeforeUnmount(() => { request++; });
async function load(offset = 0) {
  const token = ++request;
  status.value = 'loading';
  try {
    const value = await api<typeof trace.value>('/runs/' + encodeURIComponent(props.runId)
      + '/causality?sequence=' + props.sequence + '&depth=' + depth.value + '&limit=' + limit.value + '&offset=' + offset);
    if (request === token) { trace.value = value; page.value = offset; status.value = 'idle'; }
  } catch {
    if (request === token) status.value = 'failed';
  }
}
</script>

<template>
  <div class="space-y-2 rounded border border-slate-200 p-2">
    <form class="flex flex-wrap items-end gap-2" @submit.prevent="load()">
      <label>{{ text('因果深度', 'Causal depth') }}<input v-model.number="depth" type="number" min="0" max="5" required /></label>
      <label>{{ text('每页事件数', 'Events per page') }}<input v-model.number="limit" type="number" min="1" max="50" required /></label>
      <button type="submit" class="secondary" :disabled="status === 'loading'">{{ text('查询因果链', 'Trace causes and effects') }}</button>
    </form>
    <p v-if="status === 'loading'" role="status">{{ text('正在读取事件关联…', 'Reading event links…') }}</p>
    <p v-if="status === 'failed'" role="alert">{{ text('无法读取因果链。', 'Could not load the causal trace.') }}</p>
    <template v-if="trace">
      <p v-if="trace.restricted" role="status">{{ text('部分关联不可见或不在分支记录范围内。', 'Some links are unavailable in this authorized branch history.') }}</p>
      <p v-if="trace.truncated" role="status">{{ text('因果链达到查询上限。', 'The trace reached its result limit.') }}</p>
      <p v-if="!trace.nodes.length && !trace.restricted">{{ text('没有已记录的关联。', 'No links were recorded.') }}</p>
      <ul class="space-y-2">
        <li v-for="entry in trace.nodes" :key="entry.event.runId + ':' + entry.event.sequence" class="rounded bg-slate-50 p-2">
          <button type="button" class="secondary" @click="emit('event', entry.event)">
            {{ entry.edge === 'ROOT' ? text('当前事件', 'Selected event') : entry.edge === 'CAUSE' ? text('原因', 'Cause') : text('后果', 'Effect') }}
            #{{ entry.event.sequence }} · {{ entry.eventType }} · T{{ entry.simulationTime }}
          </button>
          <span v-if="entry.event.runId !== runId" class="ml-2 text-xs">{{ text('继承的祖先事件', 'Inherited ancestor event') }}</span>
          <details v-if="Object.keys(entry.metadata).length"><summary>{{ text('审计依据', 'Audit evidence') }}</summary>
            <pre class="max-h-48 overflow-auto">{{ JSON.stringify(entry.metadata, null, 2) }}</pre>
          </details>
        </li>
      </ul>
      <div class="flex gap-2">
        <button v-if="page" type="button" class="secondary" :disabled="status === 'loading'" @click="load(Math.max(0, page - limit))">{{ text('上一页', 'Previous page') }}</button>
        <button v-if="trace.nextOffset != null" type="button" class="secondary" :disabled="status === 'loading'" @click="load(trace.nextOffset)">{{ text('下一页', 'Next page') }}</button>
      </div>
    </template>
  </div>
</template>
