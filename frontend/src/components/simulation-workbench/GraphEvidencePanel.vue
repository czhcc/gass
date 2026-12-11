<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { GraphEvidenceView, MetricName } from "../../graphEvidence";
import type { EventCoordinate, Lang, SchemePair } from "../../types";
import SchemeValidation from "./SchemeValidation.vue";

const props = defineProps<{
  lang: Lang;
  objective?: string | null;
  runStatus?: string;
  review?: unknown;
  reviewStatus?: unknown;
  replacementDiscovery?: boolean;
  validationRun?: string;
  conclusionReference?: number;
  verdict?: unknown;
  choices: { sequence: number; label: string }[];
  view?: GraphEvidenceView;
  selectedNode?: string;
  mode: "HIGHLIGHT" | "SUBGRAPH";
  path: number | null;
  metric: MetricName;
  status: "idle" | "loading" | "unavailable";
}>();
const emit = defineEmits<{
  locate: [sequence: number];
  coordinate: [coordinate: EventCoordinate];
  node: [id: string];
  clear: [];
  compare: [pair: SchemePair];
  'update:path': [path: number | null];
  'update:metric': [metric: MetricName];
  'update:mode': [mode: "HIGHLIGHT" | "SUBGRAPH"];
}>();

const text = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const validating = ref("");
watch(() => [props.view?.eventSequence, props.validationRun], () => { validating.value = ""; });
const names = computed(() => new Map(props.view?.snapshot.entities.map(object => [object.id, object.name]) ?? []));
const observedObjects = computed(() => new Map(props.view?.snapshot.entities.map(object => [object.id, object]) ?? []));
const name = (id: string) => names.value.get(id) ?? id;
const replacement = computed(() => props.view?.result.replacementAnalysis as {
  subjectId: string; status: string; incident: string; finding: string;
  dependents: string[]; candidates: { id: string; availability: string }[];
} | undefined);
const availabilityText = (value: string) => ({
  AVAILABLE: text('当前可用', 'Currently available'),
  UNAVAILABLE: text('当前不可用', 'Currently unavailable'),
  UNVERIFIED: text('可用性待核实', 'Availability unverified'),
})[value];
const observedStatus = (id: string) => {
  const value = String(observedObjects.value.get(id)?.properties.status ?? '');
  return ({
    DOWN: text('故障', 'Failed'), FAILED: text('故障', 'Failed'),
    STOPPED: text('停机', 'Stopped'), RUNNING: text('运行中', 'Running'),
    STANDBY: text('待机', 'On standby'), UP: text('正常', 'Operational'),
  })[value] ?? (value || text('状态待核实', 'State unverified'));
};
const types: Record<string, [string, string]> = {
  PATH: ["路径", "Path"], PATH_RANKING: ["路径排名", "Path ranking"],
  NODE_RANKING: ["节点排名", "Node ranking"], SUBGRAPH: ["关联子图", "Related subgraph"],
  STATE_CHANGE: ["状态变化", "State change"], CAUSAL_CHAIN: ["因果链", "Causal chain"],
};
const restrictions: Record<string, [string, string]> = {
  AMBIGUOUS_RELATION: ["存在多条可行关系，原查询未区分，虚线表示候选。", "Multiple relations fit a step. Dashed edges are candidates."],
  RELATION_UNAVAILABLE: ["部分关系无法从原快照核实，仅标出已证实节点。", "Some steps lack verifiable relation IDs. Only verified nodes are located."],
  TIES_TRUNCATED: ["并列结果已截断，只展示已返回的路径。", "Ties were truncated. Only returned paths are displayed."],
  SEARCH_INCOMPLETE: ["搜索未完成。深度或预算限制见原始结果。", "Search was incomplete. See depth and budget flags in the raw result."],
  RESULT_TRUNCATED: ["结果已分页或截断。", "Results are paginated or truncated."],
  PAGED_RELATION_ENDPOINT: ["部分已返回关系的端点不在本页，画布未绘制这些关系。", "Some returned relations lack endpoints on this page and are omitted from the canvas."],
  EXTERNAL_COVERAGE_UNPROVEN: ["外部覆盖完整性未证实。", "External coverage is unverified."],
  INFERRED_METRICS: ["中心性与桥接是图算法推断。实际业务干预效果需独立验证。", "Centrality and bridges are graph inferences. Business effects require independent evidence."],
  ARGUMENTS_UNAVAILABLE: ["旧记录缺少规范化查询参数。", "Normalized query parameters are missing from this record."],
  REMOVED_FROM_SNAPSHOT: ["有对象或关系已从此快照移除。", "Some changed objects or relations were removed from this snapshot."],
  CAUSAL_RESTRICTED: ["部分因果关联超出当前授权或历史范围。", "Some causal links are unavailable in the authorized history."],
  CAUSAL_TRUNCATED: ["因果链达到读取上限。", "The causal trace reached its read limit."],
};
const ranking = computed(() => props.view?.result.pathRanking as { maxCount?: number; tieCount?: number; rankByType?: string; complete?: boolean } | undefined);
const nodes = computed(() => [...(props.view?.metrics ?? [])].sort((a,b) => b[props.metric] - a[props.metric] || a.nodeId.localeCompare(b.nodeId)));
const limitText = (code: string) => restrictions[code]?.[props.lang === "zh" ? 0 : 1] ?? code;
const reviewFields = computed(() => props.review as { conclusion?: string; limitations?: string } | undefined);
const verdictFields = computed(() => props.verdict as { result?: string; version?: number } | undefined);
</script>

<template>
  <section class="graph-evidence-panel" :aria-label="text('研判与结构化证据', 'Review and structured evidence')">
    <div v-if="objective" class="review-objective">
      <p class="muted">{{ text('推演目标', 'Objective') }}</p>
      <p>{{ objective }}</p>
    </div>
    <p v-if="reviewStatus" class="muted">
      {{ reviewStatus === 'AVAILABLE' ? text('已记录最终研判', 'Final review recorded')
        : text('最终研判暂不可用', 'Final review unavailable') }}
    </p>
    <p v-if="runStatus" class="muted">{{ text('运行状态', 'Run status') }} · {{ runStatus }}</p>
    <p v-if="replacementDiscovery && !replacement && reviewFields?.conclusion">{{ reviewFields.conclusion }}</p>
  <section v-if="replacement && view" class="evidence-list" :aria-label="text('处理方案研判', 'Replacement investigation')">
    <h3>{{ text('处理方案研判', 'Replacement investigation') }}</h3>
    <p>{{ name(replacement.subjectId) }} · {{ observedStatus(replacement.subjectId) }}
      <span v-if="replacement.incident === 'HYPOTHETICAL'"> · {{ text('假设性研判', 'Hypothetical') }}</span>
    </p>
    <p v-if="replacement.dependents.length">{{ text('直接依赖对象及实际状态', 'Direct dependents and observed state') }}</p>
    <button v-for="id in replacement.dependents" :key="id" type="button" @click="emit('node', id)">{{ name(id) }} · {{ observedStatus(id) }}</button>
    <p v-if="view.limits.includes('RESULT_TRUNCATED')">{{ text('查询结果不完整。', 'Search results are incomplete.') }}</p>
    <p v-else-if="!replacement.candidates.length">{{ text('当前授权范围未找到有明确替代关系的候选。', 'No documented replacement was found in the authorized scope.') }}</p>
    <div v-for="candidate in replacement.candidates" :key="candidate.id" class="grid gap-1">
      <button type="button" @click="emit('node',candidate.id)">
        <strong>{{ name(candidate.id) }} · {{ availabilityText(candidate.availability) }}</strong>
        <span>{{ text('图谱记录了替代关系', 'Supported by a recorded replacement relationship') }}</span>
      </button>
      <button v-if="validationRun && runStatus === 'COMPLETED' && view.originRunId === validationRun
        && replacement.incident === 'OBSERVED_FAILURE' && candidate.availability === 'AVAILABLE'
        && !view.limits.includes('RESULT_TRUNCATED')"
        type="button" @click="validating = candidate.id">{{ text('验证此方案', 'Validate this scheme') }}</button>
      <SchemeValidation v-if="validationRun && validating === candidate.id" :lang="lang" :run="validationRun"
        :candidate="candidate.id" :sequence="view.eventSequence" @close="validating = ''" @compare="emit('compare',$event)" />
    </div>
    <p class="muted">{{ text('以上为当前图谱及快照的研判，实施效果尚未验证。', 'These findings reflect the current graph snapshot. Intervention effects have yet to be verified.') }}</p>
  </section>
    <button v-if="conclusionReference" type="button" @click="emit('locate',conclusionReference)">
      {{ text('定位结论依据', 'Locate cited conclusion') }} #{{ conclusionReference }}
    </button>
    <label v-if="choices.length" class="evidence-field">
      {{ text('证据引用', 'Evidence references') }}
      <select :value="view?.eventSequence ?? ''" @change="emit('locate', Number(($event.target as HTMLSelectElement).value))">
        <option disabled value="">{{ text('选择结构化证据', 'Choose structured evidence') }}</option>
        <option v-for="item in choices" :key="item.sequence" :value="item.sequence">#{{ item.sequence }} {{ item.label }}</option>
      </select>
    </label>
    <p v-if="status === 'loading'" role="status">{{ text('正在读取已记录的证据…', 'Reading recorded evidence…') }}</p>
    <p v-else-if="status === 'unavailable'" role="alert">
      {{ text('该证据已失效、不可见或缺少匹配的历史记录。', 'Evidence is expired, inaccessible, or missing a matching historical record.') }}
    </p>
    <p v-else-if="!view" class="muted">
      {{ text('尚未定位结构化证据。', 'No structured evidence is selected.') }}
    </p>

    <template v-if="view">
      <div class="evidence-heading">
        <h3>{{ types[view.type]?.[lang === 'zh' ? 0 : 1] ?? view.type }}</h3>
        <span>#{{ view.eventSequence }} · T{{ view.simulationTime }} · v{{ view.stateVersion }}</span>
      </div>
      <ul v-if="ranking" class="evidence-stats">
        <li><strong>{{ ranking.maxCount }}</strong>{{ text('最优计数', 'Best count') }}</li>
        <li><strong>{{ ranking.tieCount }}</strong>{{ text('并列最优', 'Optimal ties') }}</li>
      </ul>
      <p v-if="ranking" class="muted">{{ text('计数类型', 'Counting type') }} · {{ ranking.rankByType }}</p>
      <p v-if="ranking?.complete" class="muted">{{ text('授权查询范围内搜索完整', 'Search complete within the authorized query scope') }}</p>
      <div class="evidence-controls" role="group" :aria-label="text('图谱呈现', 'Graph display')">
        <button type="button" :aria-pressed="mode === 'HIGHLIGHT'" @click="emit('update:mode','HIGHLIGHT')">{{ text('证据高亮', 'Highlight') }}</button>
        <button type="button" :aria-pressed="mode === 'SUBGRAPH'" @click="emit('update:mode','SUBGRAPH')">{{ text('证据子图', 'Evidence subgraph') }}</button>
        <button type="button" @click="emit('clear')">{{ text('清除高亮', 'Clear highlight') }}</button>
      </div>
      <div v-if="view.paths.length" class="evidence-list">
        <button v-if="view.paths.length > 1" type="button" :aria-pressed="path === null" @click="emit('update:path',null)">
          {{ text('高亮全部已返回并列路径', 'Highlight all returned ties') }}
        </button>
        <button v-for="(item,index) in view.paths" :key="index" type="button" :aria-pressed="path === index" @click="emit('update:path',index)">
          <strong>{{ text('路径', 'Path') }} {{ index + 1 }}</strong><span>{{ item.nodeIds.map(name).join(' → ') }}</span>
          <small v-if="item.countedNodeIds.length">{{ text('计数对象', 'Counted objects') }} · {{ item.countedNodeIds.map(name).join('、') }}</small>
        </button>
      </div>
      <p v-else-if="view.type === 'PATH' || view.type === 'PATH_RANKING'" class="muted">{{ text('此范围未返回路径。', 'No path was returned for this scope.') }}</p>
      <template v-if="view.type === 'NODE_RANKING'">
        <label class="evidence-field">{{ text('排序与图谱度量', 'Ranking and graph metric') }}
          <select :value="metric" @change="emit('update:metric', ($event.target as HTMLSelectElement).value as MetricName)">
            <option value="degree">{{ text('度数', 'Degree') }}</option>
            <option value="betweenness">{{ text('介数中心性', 'Betweenness') }}</option>
          </select>
        </label>
        <ol class="evidence-list">
          <li v-for="item in nodes" :key="item.nodeId">
            <button type="button" :aria-pressed="selectedNode === item.nodeId" :title="item.nodeId" @click="emit('node',item.nodeId)">
              <strong>{{ name(item.nodeId) }}</strong>
              <span>{{ text('度数', 'Degree') }} {{ item.degree }} · {{ text('介数', 'Betweenness') }} {{ item.betweenness.toLocaleString() }}</span>
              <small v-if="item.bridge">{{ text('桥接候选', 'Bridge candidate') }}</small>
            </button>
          </li>
        </ol>
      </template>
      <template v-if="view.type === 'SUBGRAPH' || view.type === 'STATE_CHANGE'">
        <p v-if="view.type === 'SUBGRAPH'" class="muted">
          {{ text('已定位对象 / 关系', 'Located objects / relations') }} · {{ view.entityIds.length }} / {{ view.relationIds.length }}
          <span v-if="view.arguments.depth != null"> · {{ text('深度', 'Depth') }} {{ view.arguments.depth }}</span>
        </p>
        <p v-else class="muted">
          {{ text('记录的变更对象 / 关系', 'Recorded changed objects / relations') }} · {{ view.entityIds.length }} / {{ view.relationIds.length }}
          <span v-if="view.result.actionOrigin"> · {{ view.result.actionOrigin }}</span>
        </p>
        <div class="evidence-controls">
          <button v-for="id in view.entityIds" :key="id" type="button" :aria-pressed="selectedNode === id" :title="id" @click="emit('node',id)">{{ name(id) }}</button>
        </div>
      </template>
      <div v-if="view.type === 'CAUSAL_CHAIN'" class="evidence-list">
        <button v-for="link in view.causalLinks" :key="link.runId + '/' + link.sequence" type="button"
          @click="emit('coordinate',{runId:link.runId, sequence:link.sequence})">
          {{ link.edge }} · #{{ link.sequence }} · T{{ link.simulationTime }} · {{ link.eventType }}
        </button>
      </div>
      <p class="muted">
        {{ text('授权运行图谱', 'Authorized run graph') }} · {{ view.scopeIds.length }} {{ text('个对象', 'objects') }}
        <span v-if="view.historical"> · {{ text('历史证据', 'Historical evidence') }}</span>
      </p>
      <ul v-if="view.limits.length" class="evidence-limits"><li v-for="limit in view.limits" :key="limit">{{ limitText(limit) }}</li></ul>
      <details>
        <summary>{{ text('参数、来源与原始技术详情', 'Arguments, source and raw details') }}</summary>
        <p>{{ view.originRunId }} · #{{ view.eventSequence }} · v{{ view.stateVersion }}</p>
        <pre>{{ JSON.stringify({ arguments: view.arguments, results: view.result, paths: view.paths, scopeIds: view.scopeIds }, null, 2) }}</pre>
      </details>
    </template>
    <details v-if="reviewFields?.conclusion">
      <summary>{{ text('Master Agent 原始研判', 'Original Master review') }}</summary>
      <p>{{ reviewFields.conclusion }}</p><p v-if="reviewFields.limitations">{{ reviewFields.limitations }}</p>
    </details>
    <details v-if="verdictFields?.result">
      <summary>{{ text('引擎业务判定', 'Engine verdict') }}</summary>
      <p>{{ verdictFields.result }} · v{{ verdictFields.version }}</p>
    </details>
  </section>
</template>

<style scoped>
.graph-evidence-panel { display: grid; gap: 10px; min-width: 0; overflow-wrap: anywhere; }
.muted, .evidence-heading span { color: #a9bdd6; font-size: 12px; }
.review-objective > p:last-child { max-height: 5.4em; overflow: auto; font-weight: 600; }
.evidence-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; flex-wrap: wrap; }
.evidence-heading h3 { font-weight: 680; font-size: 15px; }
.evidence-field, .evidence-list { display: grid; gap: 5px; min-width: 0; }
.evidence-field select { max-width: 100%; }
.evidence-list button[aria-pressed="true"] { border-left: 4px solid #a8caff; }
.evidence-list { max-height: 205px; overflow: auto; padding: 2px; }
.evidence-list button { width: 100%; display: grid; gap: 2px; text-align: start; }
.evidence-list small { color: #c3e6d5; }
.evidence-controls { display: flex; flex-wrap: wrap; gap: 5px; }
.evidence-stats { display: flex; align-items: center; gap: 8px; }
.evidence-stats li { display: grid; gap: 1px; flex: 1; padding: 5px 9px; border: 1px solid #385675; border-radius: 6px; background: #192d43; }
.evidence-stats strong { color: #bfdcff; font-size: 21px; font-variant-numeric: tabular-nums; }
.evidence-limits { display: grid; gap: 4px; border-left: 2px solid #ad7e46; padding-left: 8px; font-size: 12px; color: #f6d5a7; }
details { border-top: 1px solid #344760; padding-top: 6px; }
summary { cursor: pointer; color: #b8d4fd; }
pre { max-height: 240px; overflow: auto; }
</style>
