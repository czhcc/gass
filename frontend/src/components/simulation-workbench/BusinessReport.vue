<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { api, observeGrantChanges } from "../../api";
import { formatMinor, observationLink, pointKey, recordedTransfers, type RecordedChange, type ReportPoint } from "../../reportExpression";
import type { Lang } from "../../types";

type Point = ReportPoint;
type ObjectView = { id: string; name: string; type?: string; properties?: Record<string, unknown> };
type NamedAction = { code: string; nameZh?: string; nameEn?: string; origin?: string; result?: string };
type Metric = { metricId: string; name: string; value?: string; group: string; unit: string; status: string };
type Fact = RecordedChange & {
  objects: ObjectView[]; limits?: string[]; action?: NamedAction;
  discovery?: { finding: string; incident: string; subject?: ObjectView; dependents: ObjectView[];
    candidates: (ObjectView & { state: string })[] };
  paths?: { maximum?: number; ties?: number; countedType?: string; rows: ObjectView[][] };
};
type Report = {
  point: Point; baseline?: Point; cut?: { parent: string; sequence: number }; objective?: string; runtimeStatus?: string;
  moneyScale?: number;
  goal?: { schemaVersion: number; scope: string; resolution: string; digest: string };
  initial: ObjectView[]; links: { id: string; from: string; to: string; type: string; enabled: boolean }[];
  facts: Fact[]; remaining: ObjectView[]; limits: string[];
  evaluation: { status: string; legacy?: string; revision?: number; metricRevisions?: Record<string, number>;
    termination?: string; pendingWork?: number; observation?: Point;
    values: Metric[];
    references?: (Point & { kind: string })[] };
  followups: { control: string; scheme: string; comparability: string; controlCriteria: string; schemeCriteria: string;
    controlPoint: Point; schemePoint: Point; controlThrough: number; schemeThrough: number; reasons: string[];
    actual?: { action: NamedAction; target: string; receipt: Point; remaining: ObjectView[];
      effects: { name: string; control: string; intervention: string; evidence: Point }[];
      metrics: { value: Metric; control?: Metric }[] } }[];
};

const props = defineProps<{ lang: Lang; runId: string; sequence?: number; version?: number;
  authorizationEpoch?: number }>();
const emit = defineEmits<{ evidence: [point: Point] }>();
const tr = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const report = ref<Report>();
const failed = ref(false);
const loading = ref(false);
const scopeRevision = ref(0);
let request: AbortController | undefined;

watch(() => [props.runId, props.sequence, props.version, props.authorizationEpoch, scopeRevision.value], async () => {
  request?.abort();
  report.value = undefined;
  failed.value = false;
  if (!props.runId) { loading.value = false; return; }
  const pending = request = new AbortController();
  loading.value = true;
  const expected = { id: props.runId, seq: props.sequence, version: props.version };
  const query = new URLSearchParams();
  if (expected.seq != null) query.set("sequence", String(expected.seq));
  if (expected.version != null) query.set("version", String(expected.version));
  try {
    const data = await api<Report>("/runs/" + encodeURIComponent(expected.id) + "/business-report?" + query,
      "GET", undefined, {}, pending.signal);
    if (request !== pending || pending.signal.aborted) return;
    if (data.point.runId !== expected.id || expected.seq != null && data.point.sequence !== expected.seq
        || expected.version != null && data.point.version !== expected.version) throw new Error("Observation mismatch");
    report.value = data;
  } catch {
    if (request === pending && !pending.signal.aborted) failed.value = true;
  } finally {
    if (request === pending) loading.value = false;
  }
}, { immediate: true, flush: "sync" });
watch(report, (value, _before, onCleanup) => {
  const points = value?.followups.flatMap(pair => [
    { runId: pair.control, after: pair.controlThrough }, { runId: pair.scheme, after: pair.schemeThrough },
  ]) ?? [];
  onCleanup(observeGrantChanges(points, () => scopeRevision.value++));
});
onBeforeUnmount(() => request?.abort());

const dictionary: Record<string, [string, string]> = {
  ACTION_PROPOSED: ["行动提案", "Proposed action"], ACTION_ACCEPTED: ["行动获准", "Action accepted"],
  ACTION_REJECTED: ["行动被拒绝", "Action rejected"], STATE_CHANGE: ["实际状态变化", "Committed state change"],
  RULE_ACTION_SCHEDULED: ["规则安排后续行动", "Rule scheduled an action"],
  KNOWLEDGE_IMPORTED: ["知识已导入", "Knowledge imported"], GRAPH_OBSERVATION: ["图谱查询观察", "Graph observation"],
  KNOWLEDGE_APPROVAL_REQUESTED: ["知识审批待处理", "Knowledge approval requested"],
  KNOWLEDGE_APPROVAL_REJECTED: ["知识审批已拒绝", "Knowledge approval rejected"],
  KNOWLEDGE_APPROVAL_EXPIRED: ["知识审批已过期", "Knowledge approval expired"],
  SIMULATION_EVENT_CREATED: ["记录到外生输入", "External input recorded"],
  SIMULATION_EVENT_DELIVERED: ["推演事件已投递", "Simulation event delivered"],
  SIMULATION_EVENT_HANDLED: ["推演事件已处理", "Simulation event handled"],
  DOMAIN_EVENT_PROCESSED: ["业务事件已处理", "Domain event processed"],
  CRITERIA_MET: ["观测结果达到业务条件", "The observation meets the business criteria"],
  CRITERIA_NOT_MET: ["观测结果尚未达到业务条件", "The observation does not meet the business criteria"],
  OBSERVED: ["已取得指标，未设成功判据", "Metrics observed with no success criteria"],
  OBSERVED_FOR_COMPARISON: ["已取得同方案比较所需的观测", "The evaluation observation is available"],
  NOT_CONFIGURED: ["未设置确定性评价条件", "No deterministic evaluation is configured"],
  NOT_REACHED: ["尚未到达评价时点", "The evaluation time has not been reached"],
  EVIDENCE_INSUFFICIENT: ["当前证据不足以判定", "Insufficient evidence for a conclusion"],
  PROVISIONAL: ["评价时点仍在运行，结果为暂定", "Provisional while the run is still active"],
  AVAILABLE: ["当前可用", "Available"], UNAVAILABLE: ["当前不可用", "Unavailable"],
  UNKNOWN: ["未知", "Unknown"], STANDBY: ["待机", "Standby"], ACTIVE: ["已启用", "Active"],
  DOWN: ["故障", "Down"], FAILED: ["失败", "Failed"], RUNNING: ["运行中", "Running"],
  UP: ["正常", "Operational"], STOPPED: ["已停机", "Stopped"], AFFECTED: ["受影响", "Affected"],
  PAUSED: ["暂停", "Paused"], COMPLETED: ["运行已结束", "Run ended"], CANCELLED: ["已取消", "Cancelled"],
  TRUE: ["是", "Yes"], FALSE: ["否", "No"], PERSON: ["人员", "People"],
  AUTHORIZED_SIMULATION: ["结论限于当前授权的模拟范围。", "Conclusions are limited to the authorized simulation."],
  REAL_WORLD_CALIBRATION_NOT_ESTABLISHED: ["没有可核验的现实校准依据。", "Real-world calibration has not been established."],
  EXTERNAL_COVERAGE_UNPROVEN: ["外部图谱覆盖未核实。", "External graph coverage is unverified."],
  SEARCH_INCOMPLETE: ["图谱搜索未完整执行。", "Graph search was incomplete."],
  TIES_TRUNCATED: ["有并列路径未在本次结果返回。", "Some tied paths were omitted from the returned result."],
  RESULT_TRUNCATED: ["本次返回结果有截断。", "Returned results were truncated."],
  ARGUMENTS_UNAVAILABLE: ["部分查询参数无可核验记录。", "Some query parameters are unavailable."],
  JOURNAL_EXCERPT: ["过程仅展示有证据的有限事件窗口。", "The process shows a bounded evidence window."],
  INITIAL_DISPLAY_LIMIT: ["初始对象及关系仅显示部分。", "Initial objects and links are shown in part."],
  REMAINING_DISPLAY_LIMIT: ["剩余需关注的对象仅显示部分。", "Remaining observations are shown in part."],
  "Ever in affected state": ["曾受影响对象", "Previously affected objects"],
  "Still in affected state": ["仍受影响对象", "Objects still affected"],
  "Restored objects": ["达到预期状态的对象", "Objects reaching the expected state"],
  objects: ["个对象", "objects"], people: ["人", "people"], MINOR: ["最小货币单位", "minor currency units"],
  status: ["状态", "Status"], affected: ["受影响", "Affected"], blocked: ["限制转发", "Forwarding blocked"],
  balanceCents: ["余额（最小货币单位）", "Balance (minor units)"],
  balanceMinor: ["余额（最小货币单位）", "Balance (minor units)"],
  amountMinor: ["金额（最小货币单位）", "Amount (minor units)"],
  amountCents: ["金额（最小货币单位）", "Amount (minor units)"], currency: ["币种", "Currency"],
  risk: ["风险标记", "Risk marker"], riskFlag: ["风险标记", "Risk marker"], riskFlags: ["风险标记", "Risk markers"],
  enabled: ["关系有效", "Link enabled"], relationType: ["关系类型", "Link type"],
  CREATED: ["新增", "Added"], REMOVED: ["删除", "Removed"],
  FINITE_HORIZON: ["到达终止时点", "Reached the horizon"], HORIZON_REACHED: ["到达预定时点", "Reached the horizon"],
};
const label = (input: string) => dictionary[input] ? tr(...dictionary[input]!) : input;
const format = (value: unknown) => value == null ? tr("未记录", "Unrecorded")
  : typeof value === "string" ? label(value)
  : Array.isArray(value) ? value.map(item => typeof item === "string" ? label(item) : JSON.stringify(item)).join(" · ")
  : typeof value === "object" ? JSON.stringify(value) : String(value);
const coordinate = (point: Point) => "T" + point.tick + "/v" + point.version + " #" + point.sequence;
const findings = computed(() => report.value?.facts.filter(f => f.discovery || f.paths || f.kind === "GRAPH_OBSERVATION") ?? []);
const availableCandidates = computed(() => findings.value.filter(fact => fact.discovery).at(-1)?.discovery?.candidates
  .filter(candidate => candidate.state === "AVAILABLE") ?? []);
const process = computed(() => report.value?.facts.filter(f => !findings.value.includes(f)) ?? []);
const indexed = computed(() => new Map(process.value.map(f => [pointKey(f.point), f])));
const coveredReceipts = computed(() => new Set(process.value.flatMap(fact => fact.receipt ? [pointKey(fact.receipt)] : [])));
const milestones = computed(() => process.value.filter(fact =>
  ["STATE_CHANGE", "KNOWLEDGE_IMPORTED", "ACTION_REJECTED", "SIMULATION_EVENT_CREATED"].includes(fact.kind)
  || fact.kind === "ACTION_ACCEPTED" && !coveredReceipts.value.has(pointKey(fact.point))));
const transfers = computed(() => report.value?.moneyScale == null ? [] : milestones.value.flatMap(recordedTransfers));
const checkedTransfers = computed(() => transfers.value.filter(transfer => transfer.balanced));
const verified = computed(() => report.value?.followups.find(pair => pair.comparability === "COMPARABLE"
  && pair.schemeCriteria === "CRITERIA_MET" && pair.controlCriteria === "CRITERIA_NOT_MET" && pair.actual?.effects.length));
const remaining = computed(() => verified.value?.actual?.remaining ?? report.value?.remaining ?? []);
const pointLabels = computed(() => new Map(report.value?.initial.map(o => [o.id, o.name])));
const restrictions = computed(() => [...new Set([...(report.value?.limits ?? []), ...findings.value.flatMap(f => f.limits ?? [])])]);
const followupUrl = (pair: Report["followups"][number]) => "#/workbench?run=" + encodeURIComponent(pair.control)
  + "&control=" + encodeURIComponent(pair.control) + "&scheme=" + encodeURIComponent(pair.scheme);
const money = (value: unknown, currency: string) => formatMinor(value, currency, report.value?.moneyScale, props.lang);
const actionName = (action?: NamedAction) => (props.lang === "zh" ? action?.nameZh : action?.nameEn)
  || tr("已记录措施", "Recorded measure");
const fieldName = (field: string) => label(field.replace(/^properties./, ''));
const displayChanges = (fact: Fact) => fact.changes.filter(change =>
  !["properties.balanceEvidence", "properties.evidence", "properties.sourceId", "properties.targetId"].includes(change.field));
function headline(fact: Fact) {
  const posted = report.value?.moneyScale == null ? [] : recordedTransfers(fact);
  if (posted.length) return posted.map(transfer => tr(
    transfer.source + " 向 " + transfer.target + " 转账 " + money(transfer.amount, transfer.currency),
    transfer.source + " transferred " + money(transfer.amount, transfer.currency) + " to " + transfer.target)).join(" · ");
  const changes = displayChanges(fact);
  if (fact.kind === "STATE_CHANGE" && changes.length) {
    const first = changes[0]!;
    const source = fact.cause ? indexed.value.get(pointKey(fact.cause)) : undefined;
    const relevant = source?.changes.filter(change => change.field === first.field);
    const prefix = fact.rule && relevant?.length === 1 && relevant[0]!.object !== first.object
      ? tr(relevant[0]!.name + " 的变化触发后续规则，", "The change to " + relevant[0]!.name + " triggered a rule. ") : "";
    const transition = changes.some(change => change.field === "properties.status")
      ? changes.filter(change => change.field === "properties.status") : changes;
    return prefix + transition.slice(0, 2).map(change => tr(
      change.name + "的" + fieldName(change.field) + "由" + format(change.before) + "变为" + format(change.after),
      change.name + " changed " + fieldName(change.field) + " from " + format(change.before) + " to " + format(change.after))).join(" · ");
  }
  const name = fact.action ? actionName(fact.action) : label(fact.kind);
  return fact.objects.length ? name + " · " + fact.objects.map(object => object.name).join(" / ") : name;
}
function conclusion() {
  const data = report.value;
  if (!data) return "";
  const pair = verified.value, actual = pair?.actual;
  if (pair && actual) {
    const outcomes = actual.effects.map(effect => effect.name + " " + format(effect.intervention)).join("、");
    const controls = actual.effects.map(effect => effect.name + " " + format(effect.control)).join("、");
    return tr("本次模拟中，" + actionName(actual.action) + "（" + actual.target + "）后，T" + pair.schemePoint.tick
      + " 时 " + outcomes + "。同一时点的未干预方案中，" + controls + "。",
      "In this simulation, " + actionName(actual.action) + " (" + actual.target + ") led to " + outcomes
      + " at T" + pair.schemePoint.tick + ". In the control at the same point, " + controls + ".");
  }
  if (data.followups.length && !data.followups.some(f => f.comparability === "COMPARABLE"))
    return tr("这些观测暂不能用于推断干预改善。","These observations do not support a comparative effect.");
  if (data.followups.some(f => f.schemeCriteria === "CRITERIA_NOT_MET"))
    return tr("本次模拟验证尚未达到目标。", "The verified scheme did not meet the objective.");
  if (transfers.value.length) {
    const amounts = transfers.value.map(row => money(row.amount, row.currency)).filter(Boolean).join(" / ");
    if (amounts) return tr("本次模拟记录转账 " + amounts + "。其中 " + checkedTransfers.value.length
      + " 笔已根据实际余额变化核对为同币种借贷相抵。",
      "Recorded simulated transfers: " + amounts + ". For " + checkedTransfers.value.length
      + " transfers, the balance changes confirm equal debits and credits in the same currency.");
  }
  const ranked = findings.value.filter(f => f.paths?.maximum != null && f.paths.ties != null).at(-1);
  if (ranked?.paths) {
    const { maximum, ties, countedType } = ranked.paths;
    const scope = ranked.limits?.includes("SEARCH_INCOMPLETE")
      ? tr("在授权图谱已返回的路径中，", "Among paths returned in the authorized graph, ")
      : tr("在当前授权图谱的该次查询中，", "In this query of the authorized graph, ");
    return countedType === "PERSON"
      ? scope + tr("单条路径最多涉及 " + maximum + " 名人员，记录了 " + ties + " 条并列路径。",
        "the highest count is " + maximum + " people, with " + ties + " recorded tied paths.")
      : scope + tr("单条路径的最高计数为 " + maximum + "，记录了 " + ties + " 条并列路径。",
        "the highest path count is " + maximum + ", with " + ties + " recorded tied paths.");
  }
  if (data.evaluation.status !== "NOT_CONFIGURED") return label(data.evaluation.status);
  const available = availableCandidates.value;
  if (available.length) return tr("已发现当前可用的候选 " + available.map(c => c.name).join("、") + "，实施效果待验证。",
    "Available candidates: " + available.map(c => c.name).join(", ") + ". Their effects have yet to be verified.");
  if (findings.value.some(f => f.discovery)) return tr("这次研判尚未确认可立即使用的处理方案。", "This investigation did not confirm a candidate that is ready to use.");
  if (findings.value.some(f => f.paths)) return tr("已取得授权图谱的路径结果。", "Path results are available for the authorized graph.");
  return label(data.evaluation.status);
}
</script>

<template>
  <section class="business-report" :aria-label="tr('业务报告','Business report')">
    <div class="report-heading">
      <h3>{{ tr("业务报告","Business report") }}</h3>
      <span v-if="report">{{ coordinate(report.point) }}</span>
    </div>
    <p v-if="loading" role="status">{{ tr("正在读取实际业务证据…","Reading recorded business evidence…") }}</p>
    <p v-if="failed" role="status">{{ tr("业务报告暂不可用，请核对运行及证据位置。","The report is unavailable at this run and position.") }}</p>
    <template v-if="report">
      <p v-if="report.objective" class="report-objective">{{ report.objective }}</p>
      <p class="report-conclusion">{{ conclusion() }}</p>
      <p v-if="report.runtimeStatus && report.runtimeStatus !== 'HISTORICAL' && report.runtimeStatus !== 'COMPLETED'">
        {{ label(report.runtimeStatus) }}
      </p>
      <section v-if="report.followups.length">
        <h4>{{ tr("后续模拟验证","Later simulation verification") }}</h4>
        <article v-for="pair in report.followups" :key="pair.scheme" class="report-row">
          <div class="report-evidence">
            <a :href="observationLink(pair.controlPoint)">{{ tr("对照","Control") }} {{ coordinate(pair.controlPoint) }}</a>
            <a :href="observationLink(pair.schemePoint)">{{ tr("干预","Intervention") }} {{ coordinate(pair.schemePoint) }}</a>
          </div>
          <template v-if="verified === pair && pair.actual">
            <p v-for="metric in pair.actual.metrics" :key="metric.value.metricId + '/' + metric.value.group">
              {{ label(metric.value.name) }} · {{ metric.control?.value ?? '—' }} → {{ metric.value.value ?? '—' }} {{ label(metric.value.unit) }}
            </p>
            <div class="report-evidence">
              <a :href="observationLink(pair.actual.receipt)">{{ tr("措施收据","Intervention receipt") }} #{{ pair.actual.receipt.sequence }}</a>
              <a v-for="effect in pair.actual.effects" :key="effect.name + effect.evidence.sequence"
                :href="observationLink(effect.evidence)">{{ effect.name }} · {{ tr("状态证据","State evidence") }} #{{ effect.evidence.sequence }}</a>
            </div>
          </template>
          <p v-else-if="pair.comparability === 'COMPARABLE'">{{ tr('对照','Control') }} · {{ label(pair.controlCriteria) }}
            <br>{{ tr('干预','Intervention') }} · {{ label(pair.schemeCriteria) }}</p>
          <a :href="followupUrl(pair)">{{ tr("查看后续方案和证据","Review the later schemes and evidence") }}</a>
        </article>
      </section>
      <section v-if="report.evaluation.values.length">
        <h4>{{ tr("关键指标","Key metrics") }}</h4>
        <ul class="report-list">
          <li v-for="metric in report.evaluation.values" :key="metric.metricId + '/' + metric.group">
            {{ label(metric.name) }} ·
            <strong v-if="metric.unit === 'MINOR' && money(metric.value, metric.group)">{{ money(metric.value, metric.group) }}</strong>
            <template v-else>{{ metric.group }} <strong>{{ metric.value ?? label(metric.status) }}</strong> {{ label(metric.unit) }}</template>
          </li>
        </ul>
        <button v-if="report.evaluation.observation" class="report-location"
          @click="emit('evidence', report.evaluation.observation)">{{ coordinate(report.evaluation.observation) }}</button>
      </section>
      <section v-if="remaining.length" :aria-label="tr('剩余问题及风险标记','Remaining issues and risk markers')">
        <h4>{{ verified ? tr("干预后仍需关注","Remaining after intervention")
          : report.followups.length ? tr("原研判观察到的问题","Issues at the investigation point")
          : tr("剩余问题及风险标记","Remaining issues and risk markers") }}</h4>
        <ul class="report-list"><li v-for="object in remaining" :key="object.id">
          {{ object.name }} <span v-if="object.properties?.status"> · {{ format(object.properties.status) }}</span>
          <span v-if="object.properties?.riskFlags || object.properties?.riskFlag || object.properties?.risk"> ·
            {{ tr("已记录风险标记","Recorded risk markers") }} {{ format(object.properties.riskFlags ?? object.properties.riskFlag ?? object.properties.risk) }}</span>
        </li></ul>
      </section>
      <section v-if="findings.length">
        <h4>{{ tr("研判发现","Findings") }}</h4>
        <article v-for="fact in findings" :key="fact.point.sequence" class="report-row">
          <template v-if="fact.discovery">
            <p>{{ fact.discovery.subject?.name }} · {{ fact.discovery.incident === 'OBSERVED_FAILURE'
              ? tr('已观测故障','Observed failure') : tr('假设情形','Hypothetical scenario') }}</p>
            <p v-if="fact.discovery.dependents.length">{{ tr("已记录依赖","Recorded dependencies") }} ·
              {{ fact.discovery.dependents.map(o => o.name + (o.properties?.status ? " (" + format(o.properties.status) + ")" : "")).join(' / ') }}</p>
            <ul v-if="fact.discovery.candidates.length" class="report-list">
              <li v-for="candidate in fact.discovery.candidates" :key="candidate.id">{{ candidate.name }} · {{ label(candidate.state) }}</li>
            </ul>
            <p v-else>{{ tr("此次查询未提供可核实的候选。","This query did not supply a verifiable candidate.") }}</p>
            <p v-if="verified || !availableCandidates.length">{{ tr("在此研判时点，候选方案的实施效果尚未验证。","At this investigation point, candidate effects have yet to be verified.") }}</p>
          </template>
          <template v-else-if="fact.paths">
            <p v-if="fact.paths.maximum != null">{{ tr("最高计数","Highest count") }} <strong>{{ fact.paths.maximum }}</strong>
              {{ label(fact.paths.countedType || '') }} · {{ tr("并列","Tied paths") }} {{ fact.paths.ties }}</p>
            <ul class="report-list">
              <li v-for="(row, index) in fact.paths.rows" :key="index">{{ row.map(o => o.name).join(' → ') }}</li>
            </ul>
          </template>
          <p v-else>{{ label(fact.kind) }} · {{ fact.objects.map(o => o.name).join('、') }}</p>
          <button class="report-location" @click="emit('evidence', fact.point)">{{ coordinate(fact.point) }}</button>
        </article>
      </section>
      <details v-if="milestones.length" class="report-detail" open>
        <summary>{{ verified ? tr("研判阶段关键过程","Investigation milestones") : tr("关键业务过程","Business milestones") }}</summary>
        <ol class="report-steps">
          <li v-for="fact in milestones" :key="fact.point.sequence" class="report-row">
            <p><strong>T{{ fact.point.tick }}</strong> · {{ headline(fact) }}</p>
            <details>
              <summary>{{ tr("事件及证据","Event and evidence") }}</summary>
              <p>{{ label(fact.kind) }} <code v-if="fact.action"> · {{ fact.action.code }}</code>
                <span v-if="fact.rule"> · {{ fact.rule }}</span></p>
              <ul v-if="fact.changes.length" class="report-list">
                <li v-for="change in fact.changes" :key="change.object + ':' + change.field">
                  {{ change.name }} · {{ fieldName(change.field) }} · {{ format(change.before) }} → {{ format(change.after) }}
                </li>
              </ul>
              <div class="report-evidence">
                <button class="report-location" @click="emit('evidence', fact.point)">{{ coordinate(fact.point) }}</button>
                <button v-if="fact.cause" class="report-location" @click="emit('evidence', fact.cause)">
                  {{ tr('实际因果来源','Recorded cause') }} #{{ fact.cause.sequence }}
                </button>
                <button v-if="fact.receipt" class="report-location" @click="emit('evidence', fact.receipt)">
                  {{ tr('对应收据','Receipt') }} #{{ fact.receipt.sequence }}
                </button>
              </div>
            </details>
          </li>
        </ol>
      </details>
      <details v-if="report.initial.length || report.cut" class="report-detail">
        <summary>{{ tr("初始条件及依赖","Initial conditions and dependencies") }}</summary>
        <p v-if="report.cut">{{ tr('共同父切点','Parent cut') }} #{{ report.cut.sequence }}</p>
        <ul class="report-list">
          <li v-for="object in report.initial" :key="object.id">{{ object.name }}
            <span v-if="object.properties?.status"> · {{ format(object.properties.status) }}</span>
            <span v-else-if="typeof object.properties?.currency === 'string'"> ·
              {{ money(object.properties.balanceMinor ?? object.properties.balanceCents, object.properties.currency)
                ?? (format(object.properties.currency) + ' ' + format(object.properties.balanceMinor ?? object.properties.balanceCents)) }}</span></li>
          <li v-for="link in report.links" :key="link.id">{{ pointLabels.get(link.from) }} → {{ pointLabels.get(link.to) }}
            · {{ link.type }}</li>
        </ul>
      </details>
      <details class="report-detail">
        <summary>{{ tr("依据、适用范围及限制","Evidence, scope and limitations") }}</summary>
        <ul class="report-list"><li v-for="limit in restrictions" :key="limit">{{ label(limit) }}</li></ul>
        <p v-if="report.evaluation.termination">{{ tr("终止原因","Termination") }} · {{ label(report.evaluation.termination) }}</p>
        <p v-if="report.evaluation.pendingWork">{{ tr("仍有待执行工作","Pending work remains") }} · {{ report.evaluation.pendingWork }}</p>
        <p v-if="report.goal">{{ tr("目标契约","Objective contract") }} · v{{ report.goal.schemaVersion }} · {{ report.goal.scope }}</p>
        <p v-if="report.evaluation.revision != null">{{ tr("评价版本","Evaluation revision") }} · {{ report.evaluation.revision }}</p>
        <p v-if="report.evaluation.legacy">{{ tr("原引擎评价","Legacy evaluation") }} · {{ report.evaluation.legacy }}</p>
        <ul v-if="report.moneyScale != null" class="report-list">
          <li v-for="metric in report.evaluation.values.filter(value => value.unit === 'MINOR')" :key="metric.metricId + '/' + metric.group">
            {{ label(metric.name) }} {{ metric.group }} · {{ metric.value ?? label(metric.status) }} {{ label(metric.unit) }}
          </li>
        </ul>
        <button v-for="reference in report.evaluation.references" :key="reference.runId + ':' + reference.sequence"
          class="report-location" @click="emit('evidence', reference)">{{ coordinate(reference) }}</button>
      </details>
    </template>
  </section>
</template>

<style scoped>
.business-report { display:grid; gap:.65rem; min-width:0; overflow-wrap:anywhere; }
.business-report h3 { color:var(--work-text); font-size:1rem; }
.business-report h4 { color:var(--work-accent); font-size:.84rem; margin-bottom:.25rem; }
.report-heading,.report-evidence { display:flex; flex-wrap:wrap; align-items:center; gap:.35rem .55rem; }
.report-heading span { margin-left:auto; color:var(--work-muted); font-variant-numeric:tabular-nums; }
.report-objective { font-weight:600; }
.report-conclusion { padding:.48rem .6rem; border-left:3px solid var(--work-accent,#8ebcff); background:#1b2940; border-radius:3px; }
.report-row { display:grid; gap:.25rem; min-width:0; border-top:1px solid var(--work-border); padding:.35rem 0; }
.report-list,.report-steps { margin:0; padding-inline-start:1.15rem; }
.report-location { width:max-content; max-width:100%; min-height:23px; color:var(--work-accent); font-size:.75rem; }
.report-detail { border-top:1px solid var(--work-border); padding-top:.35rem; }
.report-detail summary { cursor:pointer; font-weight:600; }
</style>
