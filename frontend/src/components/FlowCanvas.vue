<script setup lang="ts">
import { computed, useId } from "vue";
import type { RendererProps } from "../scenario";
const props = defineProps<RendererProps & { temporary?: boolean }>();
defineEmits<{ select: [string]; relation: [string] }>();
const marker = "arrow-" + useId();
const nodes = computed(() =>
  props.layout.nodes.flatMap((n) => {
    const e = props.state.entities.find((i) => i.id === n.id);
    if (!e) return [];
    const raw = e.properties[n.stateField],
      value = n.labelField ? e.properties[n.labelField] : null,
      unit = n.unitField ? e.properties[n.unitField] : "";
    const color = n.colors[String(raw)];
    const known = raw != null && /^#[0-9a-f]{6}$/i.test(color ?? "");
    const unknown = props.lang === "zh" ? "未知" : "Unknown";
    return [
      {
        ...n,
        name: e.name,
        color: known ? color : "#94a3b8",
        status: props.temporary
          ? n.stateField
            ? String(raw ?? unknown)
            : ""
          : known
            ? String(raw)
            : unknown + (raw == null ? "" : " · " + String(raw)),
        label: n.labelField
          ? value == null || unit == null
            ? unknown
            : String(value) + " " + unit
          : "",
      },
    ];
  }),
);
const links = computed(() =>
  props.layout.edges.flatMap((b) => {
    const edge = props.state.relations.find((r) => r.id === b.id);
    if (!edge) return [];
    const a = nodes.value.find(
      (n) => n.id === (b.reverse ? edge.targetId : edge.sourceId),
    );
    const z = nodes.value.find(
      (n) => n.id === (b.reverse ? edge.sourceId : edge.targetId),
    );
    if (!a || !z) return [];
    const dx = z.x - a.x,
      dy = z.y - a.y,
      span = Math.max(Math.abs(dx) / 86, Math.abs(dy) / 48);
    if (span <= 2) return [];
    return [
      {
        ...edge,
        x: a.x + dx / span,
        y: a.y + dy / span,
        toX: z.x - dx / span,
        toY: z.y - dy / span,
        reverse: b.reverse,
      },
    ];
  }),
);
</script>
<template>
  <div class="flow-surface">
    <svg
      viewBox="0 0 840 480"
      :aria-label="lang === 'zh' ? '流程布局图' : 'Process layout'"
      :style="{
        width: (zoom ?? 1) * 100 + '%',
        height: (zoom ?? 1) * 100 + '%',
      }"
    >
      <defs>
        <marker
          :id="marker"
          markerWidth="7"
          markerHeight="7"
          refX="6"
          refY="3"
          orient="auto"
        >
          <path d="M0 0L6 3L0 6Z" fill="#8295ac" />
        </marker>
      </defs>
      <g
        v-for="r in links"
        :key="r.id"
        tabindex="0"
        role="button"
        :aria-label="r.relationType"
        @click="$emit('relation', r.id)"
        @keydown.enter="$emit('relation', r.id)"
      >
        <title>
          {{ r.sourceId }} → {{ r.targetId }} · {{ r.relationType }}
        </title>
        <line
          :x1="r.x"
          :x2="r.toX"
          :y1="r.y"
          :y2="r.toY"
          :stroke="selected === r.id ? '#38bdf8' : '#8295ac'"
          :stroke-width="selected === r.id ? 5 : 3"
          :stroke-dasharray="r.enabled ? '' : '6 6'"
          :marker-end="r.enabled ? 'url(#' + marker + ')' : undefined"
        />
        <text :x="(r.x + r.toX) / 2" :y="(r.y + r.toY) / 2 - 10" font-size="13">
          {{
            r.enabled
              ? (r.reverse ? "↶ " : "") + r.relationType
              : lang === "zh"
                ? "已禁用"
                : "Disabled"
          }}
        </text>
      </g>
      <g
        v-for="n in nodes"
        :key="n.id"
        role="button"
        tabindex="0"
        :aria-label="n.name"
        :aria-pressed="selected === n.id"
        :transform="'translate(' + n.x + ' ' + n.y + ')'"
        @click="$emit('select', n.id)"
        @keydown.enter="$emit('select', n.id)"
      >
        <title>{{ n.name }} · {{ n.status }} {{ n.label }}</title>
        <rect
          x="-82"
          y="-44"
          width="164"
          height="88"
          rx="11"
          :stroke="selected === n.id ? '#38bdf8' : n.color"
          :stroke-width="selected === n.id ? 5 : 2"
          :fill="n.color"
          fill-opacity=".12"
        />
        <text y="-14" font-size="20" font-weight="600">
          {{ n.name.slice(0, 10) }}
        </text>
        <text y="12" font-size="17" :style="{ fill: n.color }">
          {{ n.status.slice(0, 18) }}
        </text>
        <text y="33" font-size="15">{{ n.label.slice(0, 18) }}</text>
      </g>
    </svg>
    <div class="legend">
      ↶
      {{
        lang === "zh"
          ? "反向展示原关系 · 虚线为禁用"
          : "Reversed relation · dashed means disabled"
      }}
      <span v-if="nodes.length < state.entities.length">
        ·
        {{
          lang === "zh"
            ? "部分对象未映射，请切换关联图"
            : "Unmapped items · switch to graph"
        }}</span
      >
    </div>
  </div>
</template>
<style scoped>
.flow-surface {
  position: relative;
  overflow: auto;
  flex: 1;
  min-height: 0;
  height: 100%;
  background: radial-gradient(#8394ab26 0.8px, transparent 1px) 0 0/18px 18px;
}
text {
  fill: currentColor;
  text-anchor: middle;
}
g {
  cursor: pointer;
}
g:focus rect,
g:hover rect {
  stroke: #38bdf8;
}
.legend {
  position: sticky;
  bottom: 2px;
  padding: 4px 10px;
  opacity: 0.85;
  font-size: 11px;
  width: max-content;
  max-width: 100%;
}
svg {
  display: block;
  max-height: calc(100% - 24px);
}
</style>
