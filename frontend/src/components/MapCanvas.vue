<script setup lang="ts">
import { computed, ref, useId } from "vue";
import type { RendererProps, Layout } from "../scenario";
const props = defineProps<RendererProps & { layout: Layout }>();
defineEmits<{ select: [string]; relation: [string] }>();
const marker = "heading" + useId();
const lines = ref(true),
  labels = ref(true);
const points = computed(() => {
  const g = props.layout.geo;
  if (!g || g.base !== "grid-v1" || !(g.scale > 0)) return [];
  const entities = new Map(props.state.entities.map((e) => [e.id, e]));
  return Object.entries(g.sites).flatMap(([id, site]) => {
    const e = entities.get(id),
      p = entities.get(site)?.properties;
    if (
      !p ||
      !e ||
      typeof p[g.lon] !== "number" ||
      typeof p[g.lat] !== "number"
    )
      return [];
    const lon = Number(p[g.lon]) / g.scale,
      lat = Number(p[g.lat]) / g.scale;
    if (!(Math.abs(lon) <= 180 && Math.abs(lat) <= 90)) return [];
    const node = props.layout.nodes.find((n) => n.id === id);
    const status = node ? String(e.properties[node.stateField] ?? "?") : "";
    const paint = node?.colors[status];
    const value = node?.labelField
      ? String(e.properties[node.labelField] ?? "?")
      : "";
    return [
      {
        id,
        site,
        name: e.name,
        lon,
        lat,
        status,
        value,
        color: paint && /^#[a-f0-9]{6}$/i.test(paint) ? paint : "#93b9cc",
      },
    ];
  });
});
// Local equirectangular projection. Keep labels in a separate column for co-located records.
const view = computed(() => {
  const a = points.value;
  if (!a.length) return;
  const xs = a.map((p) => p.lon),
    ys = a.map((p) => p.lat);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2,
    cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const ratio = Math.max(0.01, Math.cos((cy * Math.PI) / 180));
  const scale = Math.min(
    375 / Math.max(0.01, (Math.max(...xs) - Math.min(...xs)) * ratio),
    345 / Math.max(0.01, Math.max(...ys) - Math.min(...ys)),
  );
  const pins = a.map((p) => ({
    ...p,
    offset: 0,
    x: 235 + (p.lon - cx) * ratio * scale,
    y: 212 - (p.lat - cy) * scale,
  }));
  const used: number[] = [];
  for (const p of pins)
    if (p.site === p.id || !pins.some((v) => v.id === p.site)) {
      let offset = 0;
      while (used.some((y) => Math.abs(y - p.y - offset) < 22))
        offset += p.y > 212 ? -23 : 23;
      used.push(p.y + offset);
      p.offset = offset;
    }
  const routes = props.state.relations.flatMap((r) => {
    if (!r.enabled || !props.layout.geo?.routes.includes(r.id)) return [];
    const from = pins.find((p) => p.id === r.sourceId),
      to = pins.find((p) => p.id === r.targetId);
    if (!from || !to) return [];
    const path =
      from.x === to.x && from.y === to.y
        ? "m0 0 c-60 -55 60 -55 0 0"
        : " Q " +
          ((from.x + to.x) / 2 + (from.x < to.x ? -45 : 45)) +
          " " +
          (from.y + to.y) / 2 +
          " " +
          to.x +
          " " +
          to.y;
    return [
      {
        id: r.id,
        color: from.color,
        d: "M " + from.x + " " + from.y + " " + path,
      },
    ];
  });
  return { pins, routes, cx, cy, ratio, scale };
});
</script>
<template>
  <div class="atlas" data-testid="map">
    <header>
      WGS84 · grid-v1
      <label><input type="checkbox" v-model="lines" />模拟连线</label
      ><label><input type="checkbox" v-model="labels" />标注</label>
      <span>未定位 {{ state.entities.length - points.length }}</span>
    </header>
    <div class="pane" v-if="view">
      <svg
        viewBox="0 0 470 430"
        :style="{
          height: (zoom || 1) * 100 + '%',
          width: (zoom || 1) * 100 + '%',
        }"
      >
        <defs>
          <marker
            :id="marker"
            viewBox="0 0 10 10"
            refX="9"
            refY="5"
            markerWidth="4"
            markerHeight="4"
            orient="auto"
          >
            <path d="M0 0L10 5L0 10Z" fill="#cee9ff" />
          </marker>
        </defs>
        <g v-for="i in 5" :key="i" fill="#8ca6b9" font-size="11">
          <path
            :d="'M' + i * 80 + ' 0v430 M0 ' + i * 78 + 'h470'"
            stroke="#294358"
            fill="none"
          />
          <text :x="i * 80" y="425">
            {{
              (view.cx + (i * 80 - 235) / view.scale / view.ratio).toFixed(3)
            }}°
          </text>
          <text x="3" :y="i * 78 - 4">
            {{ (view.cy - (i * 78 - 212) / view.scale).toFixed(3) }}°
          </text>
        </g>
        <text x="15" y="24" fill="#bee3eb">↑ N</text>
        <g v-if="lines">
          <path
            v-for="r in view.routes"
            :key="r.id"
            :data-edge="r.id"
            :d="r.d"
            fill="none"
            :stroke="selected === r.id ? 'white' : r.color"
            :stroke-width="selected === r.id ? 6 : 4"
            stroke-dasharray="7 3"
            :marker-end="'url(#' + marker + ')'"
            @click="$emit('relation', r.id)"
          >
            <title>{{ r.id }}</title>
          </path>
        </g>
        <g
          v-for="p in view.pins.filter(
            (p) =>
              p.id === p.site ||
              p.id === selected ||
              !view?.pins.some((v) => v.id === p.site),
          )"
          :key="p.id"
          :transform="'translate(' + p.x + ',' + p.y + ')'"
          @click="$emit('select', p.id)"
        >
          <circle
            :r="selected === p.id ? 10 : 5"
            :fill="p.color"
            stroke="white"
          />
          <path
            v-if="labels && p.offset"
            :d="'M0 0L' + (p.x < 235 ? -10 : 10) + ' ' + p.offset"
            stroke="#b6c4d2"
          />
          <text
            v-if="
              labels &&
              (p.site === p.id || !view?.pins.some((v) => v.id === p.site))
            "
            :x="p.x < 235 ? -10 : 10"
            :text-anchor="p.x < 235 ? 'end' : 'start'"
            :y="p.offset - 6"
            fill="white"
            font-size="14"
          >
            {{ p.name }}
          </text>
        </g>
      </svg>
    </div>
    <p v-else>无可用坐标 · 请检查映射或切换画布</p>
    <aside>
      <button
        v-for="p in points"
        :key="p.id"
        :data-point="p.id"
        :class="{ focused: selected === p.id }"
        @click="$emit('select', p.id)"
        :title="p.lon + '°, ' + p.lat + '°'"
      >
        <i :style="{ background: p.color }" /><span>{{ p.name }}</span>
        {{ p.value }} <small>{{ p.status }}</small>
      </button>
    </aside>
  </div>
</template>
<style scoped>
.atlas {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(120px, 32%);
  grid-template-rows: auto minmax(0, 1fr);
  height: 100%;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  background: #102235;
  color: #dcebf3;
  font-size: 12px;
}
header {
  grid-column: 1/-1;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  padding: 6px 10px;
  background: #192e41;
}
.pane,
aside {
  overflow: auto;
}
svg {
  display: block;
}
aside {
  padding: 4px;
}
button {
  background: #1a3248;
  display: block;
  color: inherit;
  border: 1px solid transparent;
  padding: 5px;
  text-align: left;
  width: 100%;
  margin-bottom: 3px;
  font-size: 12px;
}
small {
  color: #a3c8de;
}
i {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 5px;
}
.focused,
button:hover {
  border-color: #67e8f9;
}
g[transform],
path[data-edge] {
  cursor: pointer;
}
</style>
