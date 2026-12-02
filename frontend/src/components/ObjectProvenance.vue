<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { Lang } from '../types';
const props = defineProps<{ runId: string; objectId: string; lang: Lang; sequence?: number; refresh?: number }>();
interface Source { origin: string; providerCode?: string; sourceVersion?: string; eventSequence: number;
  simulationTime: number; fields: string[]; sourceRunId?: string; receiptId: string; }
const rows = ref<Source[]>([]);
const pending = ref(false);
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
let revision = 0;
watch(() => [props.runId, props.objectId, props.sequence, props.refresh], async () => {
  const ticket = ++revision;
  rows.value = [];
  pending.value = true;
  const query = new URLSearchParams({ objectId: props.objectId });
  if (props.sequence !== undefined) query.set('sequence', String(props.sequence));
  try {
    const value = await api<Source[]>('/runs/' + encodeURIComponent(props.runId) + '/knowledge/provenance?' + query);
    if (ticket === revision && Array.isArray(value)) rows.value = value;
  } catch {
    if (ticket === revision) rows.value = [];
  } finally {
    if (ticket === revision) pending.value = false;
  }
}, { immediate: true });
onBeforeUnmount(() => { revision++; });
</script>

<template>
  <section class="space-y-2 text-sm" :aria-label="text('字段来源', 'Field provenance')">
    <h4 class="font-semibold">{{ text('字段来源', 'Field provenance') }}</h4>
    <p v-if="pending" role="status">{{ text('正在读取来源…', 'Reading provenance…') }}</p>
    <p v-else-if="!rows.length">{{ text('来源未知或不可见。', 'Provenance is unknown or unavailable.') }} · UNKNOWN</p>
    <ul v-else class="space-y-1">
      <li v-for="(row, index) in rows" :key="index" class="break-words rounded bg-slate-50 p-1">
        <strong>{{ row.origin }}</strong> · {{ row.fields?.join(', ') }} · T{{ row.simulationTime }} #{{ row.eventSequence }}
        <span v-if="row.providerCode"> · {{ row.providerCode }} / {{ row.sourceVersion ?? 'UNKNOWN' }}</span>
        <span v-if="row.sourceRunId && row.sourceRunId !== runId"> · {{ text('继承来源', 'Inherited origin') }}</span>
      </li>
    </ul>
  </section>
</template>
