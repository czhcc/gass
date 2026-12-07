<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { Lang, RunEvent } from "../../types";
import { timelineTrack, tracks, type ScheduledWork, type TimelineTrack } from "../../workbenchEvolution";

const props = defineProps<{
  lang: Lang; runId: string; events: RunEvent[]; cursor: number; pending?: ScheduledWork[];
  titles: ReadonlyMap<number, { title: string }>;
}>();
const emit = defineEmits<{ select: [sequence: number] }>();
const text = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const labels = computed<Record<TimelineTrack, string>>(() => ({
  domain: text("领域事件", "Domain"),
  agent: text("研判与任务", "Reasoning & tasks"),
  eca: text("ECA 传播", "ECA"),
  action: text("Action 与状态", "Actions & state"),
  knowledge: text("知识与审批", "Knowledge"),
  system: text("运行与评价", "Run & evaluation"),
}));
const filter = ref<TimelineTrack | "all">("all");
const strip = ref<HTMLElement>();
const size = ref(12);
const start = ref<number>();
const showPending = ref(false);
const ordered = computed(() => [...props.events].filter(e => e.runId === props.runId).sort((a, b) => a.sequence - b.sequence));
const lastStart = computed(() => size.value ? Math.max(0, ordered.value.length - size.value) : 0);
const offset = computed(() => Math.min(start.value ?? lastStart.value, Math.max(0, ordered.value.length - 1)));
const windowEvents = computed(() => ordered.value.slice(offset.value, size.value ? offset.value + size.value : undefined));
const rows = computed(() => filter.value === "all" ? tracks : [filter.value]);
const grid = computed(() => ({ gridTemplateColumns: "112px repeat(" + Math.max(1, windowEvents.value.length) + ", 122px)" }));
const pending = computed(() => props.pending?.filter(work => ["PENDING", "PROCESSING", "AWAITING_ACTION"].includes(work.status)) ?? []);
watch(() => props.runId, () => { start.value = undefined; filter.value = "all"; showPending.value = false; });
watch(() => props.cursor, sequence => {
  const index = ordered.value.findIndex(event => event.sequence === sequence);
  if (index >= 0 && size.value && (index < offset.value || index >= offset.value + size.value))
    start.value = index >= lastStart.value ? undefined : index;
});
watch([() => props.cursor, () => props.runId], () => {
  const viewport = strip.value;
  const active = viewport?.querySelector<HTMLElement>("button[aria-pressed='true']") ?? viewport?.querySelector<HTMLElement>(".axis.selected");
  if (!viewport || !active) return;
  const visible = viewport.getBoundingClientRect(), marker = active.getBoundingClientRect();
  if (marker.right > visible.right) viewport.scrollLeft += marker.right - visible.right + 8;
  else if (marker.left < visible.left + 112) viewport.scrollLeft -= visible.left + 112 - marker.left + 8;
}, { flush: "post" });
function move(step: number) {
  const next = Math.min(lastStart.value, Math.max(0, offset.value + step));
  start.value = next === lastStart.value ? undefined : next;
}
</script>

<template>
  <div class="timeline-options">
    <label>{{ text("轨道", "Track") }} <select v-model="filter">
      <option value="all">{{ text("全部轨道", "All tracks") }}</option>
      <option v-for="track in tracks" :key="track" :value="track">{{ labels[track] }}</option>
    </select></label>
    <label>{{ text("浏览范围", "Browse range") }} <select v-model.number="size" @change="start = undefined">
      <option :value="12">{{ text("12 个事件", "12 events") }}</option>
      <option :value="30">{{ text("30 个事件", "30 events") }}</option>
    </select></label>
    <button type="button" :disabled="offset === 0" @click="move(-size)">{{ text("较早事件", "Earlier events") }}</button>
    <button type="button" :disabled="offset >= lastStart" @click="move(size)">{{ text("较新事件", "Later events") }}</button>
    <button v-if="pending.length" class="pending" type="button" :aria-expanded="showPending" aria-controls="workbench-pending-items"
      @click="showPending = !showPending">{{ text("待执行队列", "Pending work") }} · {{ pending.length }}</button>
  </div>
  <div v-if="showPending && pending.length" id="workbench-pending-items" class="pending-items" tabindex="0">
    <p v-for="item in pending" :key="item.id" :title="item.id">
      T{{ item.dueTime }} · {{ item.type }} · {{ item.status }} · {{ text("入队", "Enqueue") }} #{{ item.enqueueSequence }}
    </p>
  </div>
  <div ref="strip" class="timeline-scroll" tabindex="0" :aria-label="text('已发生事件', 'Recorded events')">
    <div v-if="windowEvents.length" class="timeline-grid" :style="grid">
      <strong class="rail axis">{{ text("模拟时间", "Simulation time") }}</strong>
      <span v-for="(event, index) in windowEvents" :key="event.sequence" class="axis"
        :class="{ selected: event.sequence === cursor, tick: index === 0 || windowEvents[index - 1]?.simulationTime !== event.simulationTime }"
        :title="text('列宽按事件排列，T 标记实际模拟时点', 'Columns follow event order. T marks the actual simulation time.')">
        T{{ event.simulationTime }} · #{{ event.sequence }}
      </span>
      <template v-for="track in rows" :key="track">
        <strong class="rail" :data-track="track">{{ labels[track] }}</strong>
        <div v-for="event in windowEvents" :key="event.sequence" class="cell" :class="{ selected: event.sequence === cursor }">
          <button v-if="timelineTrack(event.eventType) === track" type="button" class="timeline-event"
            :data-track="track" :data-sequence="event.sequence" :aria-pressed="event.sequence === cursor"
            :title="event.eventType" @click="emit('select', event.sequence)">{{ titles.get(event.sequence)?.title || event.eventType }}</button>
        </div>
      </template>
    </div>
    <p v-else>{{ text("暂无已记录的事件。", "No recorded events yet.") }}</p>
  </div>
</template>

<style scoped>
.timeline-options { display: flex; align-items: center; flex-wrap: wrap; gap: 5px 8px; color: #b2c4da; font-size: 11px; }
.timeline-options label { display: inline-flex; align-items: center; gap: 5px; }
.timeline-scroll { flex: 1; overflow: auto; min-height: 0; margin-top: 4px; font-size: 11px; }
.timeline-grid { display: grid; width: max-content; min-width: 100%; }
.rail, .axis, .cell { padding: 1px 4px; line-height: 17px; border-right: 1px solid #2a3f57; border-bottom: 1px solid #2a3f57; overflow: hidden; }
.rail { position: sticky; left: 0; z-index: 1; background: #172639; color: #b8cce3; white-space: nowrap; }
.axis { position: sticky; top: 0; z-index: 1; background: #172639; }
.rail.axis { z-index: 2; }
.tick { border-left: 2px solid #6588a7; }
.selected { background: #203b55; }
.timeline-event { display: block; max-width: 100%; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; padding: 0 4px !important; line-height: 16px; }
.timeline-event[data-track='domain'] { border-left: 3px solid #71b7ff; }
.timeline-event[data-track='agent'] { border-left: 3px solid #b996ff; }
.timeline-event[data-track='eca'] { border-left: 3px solid #71d9cb; }
.timeline-event[data-track='action'] { border-left: 3px solid #ffad7a; }
.timeline-event[data-track='knowledge'] { border-left: 3px solid #e7cd72; }
.pending { margin-left: auto; }
.pending-items { flex: none; max-height: 52px; overflow: auto; margin-top: 4px; padding: 3px 7px; background: #172639; border: 1px solid #506785; font-size: 11px; overflow-wrap: anywhere; }
</style>
