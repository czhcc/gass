<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { api, ApiError } from '../api';
import type { Lang } from '../types';
import type { CandidateBatch } from '../workbenchEvolution';

const props = defineProps<{ runId: string; version: number; lang: Lang; eventSequence?: number; coverageRevision?: number; compact?: boolean }>();
const emit = defineEmits<{ updated: []; preview: [batch?: CandidateBatch] }>();
interface Settings { sources: string[]; pending: string[]; maxDepth: number; maxEntities: number }
interface Preview {
  inputVersion: number; coverageRevision?: number; mappingRevision: number; conflicts: string[];
  providerCode?: string; committedEndpoints?: Record<string, string>;
  batch: CandidateBatch & { coverage: { completeness: string; queryScope?: string; hasMore?: boolean; truncated?: boolean } };
  changedFields?: Record<string, string[]>; readers?: Record<string, string[]>; actionRoles?: Record<string, string[]>;
}
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
const path = computed(() => '/runs/' + encodeURIComponent(props.runId) + '/knowledge');
const settings = ref<Settings>();
const candidate = ref('');
const preview = ref<Preview>();
const stale = computed(() => preview.value?.inputVersion !== props.version
  || props.coverageRevision != null && preview.value?.coverageRevision !== props.coverageRevision);
watch([preview, stale], ([value, expired]) => emit('preview', !value || expired ? undefined : {
  ...value.batch, providerCode: value.providerCode, committedEndpoints: value.committedEndpoints,
}));
onBeforeUnmount(() => emit('preview', undefined));
const proposedReaders = computed(() => [...new Set(Object.values(preview.value?.readers ?? {}).flat())]);
const proposedActors = computed(() => [...new Set(Object.values(preview.value?.actionRoles ?? {}).flat())]);
const source = ref('');
const operation = ref('SEARCH');
const selector = ref('');
const depth = ref(0);
const limit = ref(1);
const role = ref('');
const object = ref('');
const busy = ref(false);
const error = ref('');
const status = ref('');
let epoch = 0;
let settingsRequest = 0;

function refresh() {
  const current = epoch;
  const ticket = ++settingsRequest;
  void api<Settings>(path.value + '/settings').then(value => {
    if (current !== epoch || ticket !== settingsRequest) return;
    settings.value = value;
    if (!value.sources.includes(source.value)) source.value = value.sources[0] ?? '';
  }).catch(cause => {
    if (current !== epoch || ticket !== settingsRequest) return;
    settings.value = undefined;
    if (cause instanceof ApiError && [400, 401, 403].includes(cause.status)) {
      candidate.value = '';
      preview.value = undefined;
    }
  });
}
watch(() => props.runId, () => {
  epoch++;
  settings.value = undefined;
  candidate.value = '';
  preview.value = undefined;
  error.value = '';
  status.value = '';
  busy.value = false;
  refresh();
}, { immediate: true });
watch(() => props.eventSequence, refresh);
onBeforeUnmount(() => { epoch++; });

async function operate(kind: 'query' | 'review' | 'approve' | 'reject' | 'revoke', id = candidate.value) {
  if (busy.value || !settings.value) return;
  if (kind === 'approve' && stale.value) return;
  const current = epoch;
  const root = path.value;
  busy.value = true;
  error.value = '';
  status.value = '';
  try {
    if (kind === 'query') {
      const value = await api<{ id: string }>(root + '/query', 'POST', {
        providerCode: source.value,
        query: { operation: operation.value, selector: selector.value.trim(), depth: operation.value === 'EXPAND' ? depth.value : 0, limit: limit.value },
      });
      id = value.id;
    }
    if (current !== epoch) return;
    if (kind === 'review' || kind === 'query') {
      candidate.value = id;
      preview.value = undefined;
      const value = await api<Preview>(root + '/candidates/' + encodeURIComponent(id) + '/preview');
      if (current === epoch) preview.value = value;
    } else {
      if (kind === 'approve') {
        const receipt = await api<{ receiptId: string; changed: boolean }>(root + '/imports', 'POST', { candidateId: id });
        if (current === epoch) status.value = text('已处理导入回执', 'Import receipt') + ' ' + receipt.receiptId;
      } else if (kind === 'reject') {
        await api(root + '/candidates/' + encodeURIComponent(id) + '/reject', 'POST');
        if (current === epoch) status.value = text('已拒绝候选。', 'Candidate rejected.');
      } else {
        await api(root + '/grants/revoke', 'POST', { roleId: role.value.trim(), objectId: object.value.trim() });
        if (current === epoch) status.value = text('已撤销授权。', 'Grant revoked.');
      }
      if (current !== epoch) return;
      candidate.value = '';
      preview.value = undefined;
      emit('updated');
    }
  } catch (cause) {
    if (current === epoch) {
      error.value = String(cause);
      if (kind === 'review' || kind === 'query' || kind === 'approve') preview.value = undefined;
    }
  } finally {
    if (current === epoch) { busy.value = false; refresh(); }
  }
}
</script>

<template>
  <section v-if="settings" class="panel space-y-3" :class="{ 'knowledge-compact': compact }" :aria-label="text('外部知识', 'External knowledge')">
    <h3 class="font-semibold">{{ text('外部知识', 'External knowledge') }}</h3>
    <p class="text-sm">{{ text('数据源只读。查询候选后，需要单独批准合并到模拟图谱。', 'Sources are read-only. Query results require explicit approval to merge into the simulation graph.') }}</p>
    <component v-if="settings.sources.length" :is="compact ? 'details' : 'div'" class="knowledge-query">
      <summary v-if="compact">{{ text('查询其他候选', 'Search for other candidates') }}</summary>
    <form class="grid gap-2 sm:grid-cols-2" @submit.prevent="operate('query')">
      <label>{{ text('数据源', 'Source') }}<select v-model="source"><option v-for="code in settings.sources" :key="code">{{ code }}</option></select></label>
      <label>{{ text('查询操作', 'Query operation') }}<select v-model="operation">
        <option value="SEARCH">{{ text('搜索', 'Search') }}</option><option value="GET_ENTITY">{{ text('对象点查', 'Look up object') }}</option>
        <option value="EXPAND">{{ text('扩展相邻关系', 'Expand neighbors') }}</option>
      </select></label>
      <label>{{ text('搜索词或外部标识', 'Search text or external ID') }}<input v-model="selector" required maxlength="300" /></label>
      <label>{{ text('对象上限', 'Object limit') }}<input v-model.number="limit" type="number" min="1" :max="settings.maxEntities" required /></label>
      <label v-if="operation === 'EXPAND'">{{ text('扩展深度', 'Expansion depth') }}<input v-model.number="depth" type="number" min="0" :max="settings.maxDepth" required /></label>
      <button type="submit" class="secondary self-end" :disabled="busy">{{ text('查询候选', 'Query candidates') }}</button>
    </form>
    </component>
    <p v-else class="text-sm">{{ text('当前没有可用的已注册数据源。', 'No registered source is available.') }}</p>
    <p v-if="compact && settings.pending.length" class="knowledge-pending">{{ text('等待审批', 'Awaiting approval') }} · {{ settings.pending.length }}</p>
    <ul v-if="settings.pending.length" class="knowledge-choices flex flex-wrap gap-2">
      <li v-for="id in settings.pending" :key="id">
        <button type="button" class="secondary break-all" :disabled="busy" @click="operate('review', id)">{{ text('审查候选', 'Review candidate') }} {{ compact ? (settings.pending.length > 1 ? '#' + id.slice(0, 8) : '') : id }}</button>
      </li>
    </ul>
    <article v-if="preview" class="knowledge-preview space-y-2 rounded border p-3 text-sm">
      <template v-if="compact">
        <p class="knowledge-pending">{{ stale ? text('候选已过期', 'Candidate is stale') : text('等待明确审批', 'Awaiting explicit approval') }}</p>
        <ul v-if="preview.batch.entities.length" :aria-label="text('候选对象', 'Candidate objects')">
          <li v-for="entity in preview.batch.entities" :key="entity.externalId" class="font-semibold" data-testid="candidate-object-name">{{ entity.name || entity.externalId }}</li>
        </ul>
      </template>

      <h4 v-if="!compact" class="font-semibold">{{ text('候选及映射预览', 'Candidate and mapping preview') }}</h4>
      <p><template v-if="preview.providerCode">{{ preview.providerCode }} · </template>{{ text('源版本', 'Source version') }} {{ preview.batch.sourceVersion ?? 'UNKNOWN' }}<template v-if="!compact"> · {{ text('映射修订', 'Mapping revision') }} {{ preview.mappingRevision }}</template></p>
      <p>{{ text('覆盖范围', 'Coverage scope') }} {{ preview.batch.coverage.queryScope }} · {{ preview.batch.coverage.completeness }}
        <span v-if="preview.batch.coverage.truncated || preview.batch.coverage.hasMore"> · {{ text('结果不完整', 'Incomplete results') }}</span></p>
      <p v-if="compact">{{ text('候选导入范围', 'Proposed import') }} · {{ preview.batch.entities.length }} {{ text('对象', 'objects') }} / {{ preview.batch.relations.length }} {{ text('关系', 'relationships') }}</p>
      <ul v-if="!compact && preview.batch.entities.length" :aria-label="text('候选对象', 'Candidate objects')" class="list-disc pl-5">
        <li v-for="entity in preview.batch.entities" :key="entity.externalId" data-testid="candidate-object-name">{{ entity.name || entity.externalId }}</li>
      </ul>
      <p v-if="preview.conflicts.length" class="knowledge-pending">{{ text('现有值或身份冲突', 'Existing value or identity conflicts') }} · {{ compact ? preview.conflicts.length : preview.conflicts.join(', ') }}</p>
      <dl v-if="compact" class="knowledge-grants">
        <div><dt>{{ text('拟授权读取', 'Proposed readers') }}</dt><dd>{{ proposedReaders.join('、') || '—' }}</dd></div>
        <div><dt>{{ text('拟授权行动', 'Proposed action roles') }}</dt><dd>{{ proposedActors.join('、') || '—' }}</dd></div>
      </dl>
      <p v-if="stale" role="status">{{ text('图谱或授权已变化，请重新查询候选。', 'The graph or its grants changed. Query the candidate again.') }}</p>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="primary" :disabled="busy || stale" @click="operate('approve')">{{ text('批准导入', 'Approve import') }}</button>
        <button type="button" class="secondary" :disabled="busy" @click="operate('reject')">{{ text('拒绝候选', 'Reject candidate') }}</button>
      </div>
      <details><summary>{{ text('对象、关系、字段映射和拟授权', 'Objects, relations, mapped fields and proposed grants') }}</summary>
        <pre class="max-h-60 overflow-auto">{{ JSON.stringify({ ...(compact ? { candidateId: candidate,
          mappingRevision: preview.mappingRevision, conflicts: preview.conflicts } : {}),
          entities: preview.batch.entities, relations: preview.batch.relations,
          changedFields: preview.changedFields, readers: preview.readers, actionRoles: preview.actionRoles }, null, 2) }}</pre>
      </details>
    </article>
    <details>
      <summary>{{ text('撤销动态授权', 'Revoke dynamic grant') }}</summary>
      <form class="grid gap-2 sm:grid-cols-3" @submit.prevent="operate('revoke')">
        <label>{{ text('角色标识', 'Role ID') }}<input v-model="role" required /></label>
        <label>{{ text('对象标识', 'Object ID') }}<input v-model="object" required /></label>
        <button type="submit" class="secondary self-end" :disabled="busy">{{ text('撤销授权', 'Revoke grant') }}</button>
      </form>
    </details>
    <p v-if="status" role="status">{{ status }}</p>
    <p v-if="error" role="alert" class="break-words text-red-700">{{ error }}</p>
  </section>
</template>

<style scoped>
.knowledge-compact { display: flex; flex-direction: column; gap: 7px; padding: 10px; min-width: 0; overflow-wrap: anywhere; }
.knowledge-compact > * { margin: 0; }
.knowledge-compact .knowledge-query { order: 3; }
.knowledge-compact .knowledge-pending { color: #ffd698; font-size: 12px; font-weight: 600; }
.knowledge-compact .knowledge-preview { padding: 8px; }
.knowledge-compact :is(form, dl) { display: grid; grid-template-columns: minmax(0, 1fr); min-width: 0; }
.knowledge-grants dt { color: #aac1dc; font-size: 11px; }
.knowledge-compact :is(label,input,select) { min-width: 0; max-width: 100%; }
.knowledge-compact summary { cursor: pointer; }
</style>
