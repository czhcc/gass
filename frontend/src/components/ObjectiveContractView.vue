<script setup lang="ts">
import type { Lang, ObjectiveContract } from '../types';
const props = defineProps<{ lang: Lang; contract: ObjectiveContract; frozen?: boolean }>();
const text = (zh: string, en: string) => props.lang === 'zh' ? zh : en;
</script>

<template>
  <section class="space-y-2 rounded border border-slate-200 p-3 text-sm" :aria-label="frozen
    ? text('冻结目标契约', 'Frozen objective contract') : text('目标契约预览', 'Objective contract preview')">
    <h3 class="font-semibold">{{ frozen ? text('冻结目标契约', 'Frozen objective contract') : text('目标契约预览', 'Objective contract preview') }}</h3>
    <div v-if="contract.resolution !== 'RESOLVED'" role="status" class="text-amber-800">
      <p v-if="contract.reason">{{ contract.reason }}</p>
      <p>
      {{ frozen ? text('修改场景后新建运行可更新契约。', 'Edit the scenario and create a new run to change this contract.')
        : text('请明确查询范围、目标对象及适用时点。', 'Specify the query scope, objects and applicable observation time.') }}
      </p>
    </div>
    <dl class="grid grid-cols-2 gap-2 sm:grid-cols-3">
      <div><dt>{{ text('契约状态', 'Contract status') }}</dt><dd data-testid="proof-resolution">{{ contract.resolution }}</dd></div>
      <div><dt>{{ text('范围', 'Scope') }}</dt><dd data-testid="proof-scope">{{ contract.scope }}</dd></div>
      <div><dt>{{ text('完整性要求', 'Completeness requirement') }}</dt><dd>{{ contract.completeness ?? '—' }}</dd></div>
      <div><dt>{{ text('证明类型', 'Proof type') }}</dt><dd data-testid="proof-operation">{{ contract.proof ?? '—' }}</dd></div>
      <div v-if="contract.binding?.to"><dt>{{ text('目标终点', 'Bound endpoint') }}</dt><dd data-testid="proof-endpoint">{{ contract.binding.to }}</dd></div>
      <div><dt>{{ text('观察时点', 'Observation tick') }}</dt><dd>{{ contract.timing?.observationTick ?? '—' }}</dd></div>
      <div><dt>{{ text('最早评价时点', 'Earliest evaluation tick') }}</dt><dd>{{ contract.timing?.notBeforeTick ?? '—' }}</dd></div>
      <div><dt>{{ text('解析器版本', 'Parser version') }}</dt><dd>{{ contract.parserVersion }}</dd></div>
    </dl>
    <details v-if="contract.binding">
      <summary>{{ text('已绑定查询参数', 'Bound query parameters') }}</summary>
      <pre class="overflow-auto">{{ JSON.stringify(contract.binding, null, 2) }}</pre>
    </details>
  </section>
</template>
