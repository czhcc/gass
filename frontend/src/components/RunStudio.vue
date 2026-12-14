<script setup lang="ts">
import { availableCanvases } from '../scenario';
import { mapFrame, retainVisible, type TemporaryLayout } from '../temporaryLayout';
import MapCanvas from "./MapCanvas.vue";
import FlowCanvas from './FlowCanvas.vue';
import BusinessEvaluationPanel from './BusinessEvaluationPanel.vue';
import {
  computed,
  defineAsyncComponent,
  onBeforeUnmount,
  onMounted,
  nextTick,
  ref,
  watch,
} from "vue";
import { api, ApiError } from "../api";
import { mergeEvents } from "../playback";
import RunWorkbench from "./RunWorkbench.vue";
import ObjectiveContractView from "./ObjectiveContractView.vue";
import SimulationWorkbench from "./simulation-workbench/SimulationWorkbench.vue";
import GraphEvidencePanel from "./simulation-workbench/GraphEvidencePanel.vue";
import BusinessReport from "./simulation-workbench/BusinessReport.vue";
import EvolutionTimeline from "./simulation-workbench/EvolutionTimeline.vue";
import BranchComparison from "./simulation-workbench/BranchComparison.vue";
import { candidateLayer, type CandidateBatch, type ScheduledWork } from "../workbenchEvolution";
import { objectiveEvidenceSequences, replacementDiscoveryGraph, useGraphEvidence } from "../graphEvidence";
import KnowledgeWorkbench from "./KnowledgeWorkbench.vue";
import ObjectProvenance from "./ObjectProvenance.vue";
import CausalTrace from "./CausalTrace.vue";
import { usePlayback } from "../usePlayback";
import ObjectActions from "./ObjectActions.vue";
import EntityDetails from "./EntityDetails.vue";
import EventDetails from './EventDetails.vue';
import HierarchyTrace from './HierarchyTrace.vue';
import ObjectiveResult from './ObjectiveResult.vue';
import { describeEvent, failureDiagnosticMessages, isKeyEvent, terminationMessages } from '../eventPresentation';
import { agentDisplayName, agentGoalDescription, modelModeLabel } from '../agentPresentation';
import type {
  Agent,
  ActionCatalog,
  ObjectActionInput,
  CompareResult,
  Lang,
  Run,
  RunEvent,
  RunState,
  Scenario,
  TaskRecord,
  Workbench, ReasoningRequest, EventCoordinate,
  SchemePair,
} from "../types";
const Graph = defineAsyncComponent(() => import("./Graph.vue"));
const Comparison = defineAsyncComponent(() => import("./Comparison.vue"));
const props = defineProps<{ lang: Lang; initialId?: string; initialSequence?: number;
  initialComparison?: Pick<SchemePair, "control" | "scheme">; workbenchMode?: boolean; scenarios?: Scenario[] }>();
const emit = defineEmits<{ selectRun: [runId: string] }>();
const labelFor = (zh: string, en: string) => props.lang === "zh" ? zh : en;
const workbenchUi = ref<InstanceType<typeof SimulationWorkbench>>();
const viewMode = ref<"analysis" | "evolution" | "compare">(props.initialComparison ? "compare" : "analysis");
const activeSchemes = ref<SchemePair>();
const queuedWork = ref<ScheduledWork[]>([]);
const previewBatch = ref<CandidateBatch>();
const latestState = ref<RunState>();
const actionKeys = new Map<string, string>();
const loadingRun = ref(false);
const loadingFrame = ref(false);
const frameError = ref(false);
const businessEvaluationOpen = ref(false);
const connectionStatus = ref<"idle" | "connecting" | "connected" | "reconnecting">("idle");
const branchRows = ref<{ run_id: string; parent_run_id?: string; parent_sequence?: number; label: string }[]>([]);
const actionCatalog = ref<ActionCatalog>();
const tasks = ref<TaskRecord[]>([]);
const eventDetailsTarget = ref<HTMLElement>();
const runs = ref<Run[]>([]),
  selected = ref(props.initialId ?? ""),
  info = ref<Run>(),
  agents = ref<Agent[]>([]),
  events = ref<RunEvent[]>([]),
  state = ref<RunState>(),
  baselineIds = ref<string[]>([]),
  cursor = ref(0),
  live = ref(true),
  busy = ref(false),
  error = ref(""),
  connection = ref(""),
  selectedEntityId = ref(""),
  label = ref(""),
  other = ref(""),
  comparison = ref<CompareResult>(),
  branchLabels = ref<Record<string, string>>({});
const graphEvidence = useGraphEvidence(selected);
const { view: evidenceView, overlay, status: evidenceStatus, path: evidencePath, mode: evidenceMode, metric: evidenceMetric } = graphEvidence;
const reportSequence = computed(() => !live.value ? cursor.value
  : graphEvidence.explicitView.value && evidenceView.value?.originRunId === selected.value ? evidenceView.value.eventSequence : undefined);
const rawFrame = computed(() => props.workbenchMode ? evidenceView.value?.snapshot ?? state.value : state.value);
const canvasFrame = ref<RunState>();
const displayState = computed(() => {
  const frame=rawFrame.value, meta=workbench.value;
  if(!frame || !props.workbenchMode)return frame;
  if ((temporary.value || authorizationEpoch.value) && (!meta?.canvasScope || meta.runId !== selected.value)) return undefined;
  if(meta?.canvasScope && meta.runId===selected.value){
    if((authorizationEpoch.value??0)>meta.eventSequence)return undefined;
    const safe=canvasFrame.value;
    if (!safe || safe.runId!==frame.runId || safe.version!==frame.version) return undefined;
    const ids = new Set(meta.canvasScope);
    const shown = new Set(frame.entities.map(e=>e.id).filter(id=>ids.has(id)));
    const edges = new Set(frame.relations.map(r=>r.id));
    return {...safe,simulationTime:frame.simulationTime,entities:safe.entities.filter(e=>shown.has(e.id)),
      relations:safe.relations.filter(r=>edges.has(r.id)&&shown.has(r.sourceId)&&shown.has(r.targetId))};
  }
  return frame;
});
const displayingHistory = computed(() => !live.value || !!evidenceView.value);
const authorizationEpoch = computed(() => events.value
  .filter(event => ["EXTERNAL_GRANT_REVOKED", "WORLD_EXPANDED"].includes(event.eventType)).at(-1)?.sequence);
const previewLayer = computed(() => {
  const graph = displayState.value;
  if (!previewBatch.value || displayingHistory.value || !graph || viewMode.value === "compare") return;
  return candidateLayer(previewBatch.value, new Set([...graph.entities, ...graph.relations].map(object => object.id)));
});
const inspectorSequence = computed(() => evidenceView.value?.eventSequence ?? (live.value ? undefined : cursor.value));
const intervention = ref({
  agentId: "",
  actionType: "",
  targetId: "",
  parameters: "{}",
});
const selectedEntity = computed(() => displayState.value?.entities.find(e => e.id === selectedEntityId.value));
const selectedRelationId = ref('');
const selectedRelation = computed(() => displayState.value?.relations.find(edge => edge.id === selectedRelationId.value));
const inheritedFrame = ref<{ point: EventCoordinate; state: RunState }>();
let causalRevision = 0;
const deletionId = ref<string | null>(null), deletionError = ref("");
const dialog = ref<HTMLElement>(), cancelButton = ref<HTMLButtonElement>(), runSelect = ref<HTMLSelectElement>();
let deletionTrigger: HTMLElement | undefined;
const workbench = ref<Workbench>();
const setup=computed(()=>workbench.value?.runId===selected.value ? workbench.value?.setup : undefined);
const canvas=ref<'flow'|'graph'|'map'>('graph');
watch(()=>[selected.value,setup.value?.layout.defaultCanvas] as const,([,kind],old)=>{
 if(!old||old[0]!==selected.value||old[1]!==kind)canvas.value=kind??'graph'
},{immediate:true});
type Choice={id:string;edge:string;target:string;action:string;accepted:boolean;message:string;forecast:string|null;estimate:string|null;unit:string;minutes:string|null;version:number}
const choices=ref<Choice[]>()
const choiceKey=computed(()=>JSON.stringify([selected.value,displayState.value?.version,displayingHistory.value,workbench.value?.eventSequence,authorizationEpoch.value]))
let lookup=0
watch(choiceKey,()=>{lookup++;choices.value=undefined},{flush:'sync'})
async function discover(){
 const token=++lookup
 try{
 const data=await api<Choice[]>('/setups/'+encodeURIComponent(selected.value)+'/candidates')
 if(token===lookup)choices.value=data.filter(x=>x.version===displayState.value?.version && displayState.value?.entities.some(e=>e.id===x.id))
 }catch(e){if(token===lookup)error.value=String(e)}
}
const manualAgents=computed(()=>setup.value?agents.value.filter(a=>a.runtime?.role==='MANUAL'):agents.value);
const lastDecision=computed(()=>[...events.value].reverse().find(e=>e.payload.actionOrigin==='USER_INTERVENTION'&&['ACTION_ACCEPTED','ACTION_REJECTED'].includes(e.eventType)));
const requests = ref<ReasoningRequest[]>([]);
let source: EventSource | undefined,
  revision = 0,
  liveRevision = 0,
  disposed = false;
let refreshLive: (() => Promise<void> | undefined) | undefined;
let runReads: AbortController | undefined;
let replayRead: AbortController | undefined;
let streamRetry: ReturnType<typeof setTimeout> | undefined;
let removeConnectivityListeners: (() => void) | undefined;

function closeStream() {
  removeConnectivityListeners?.();
  removeConnectivityListeners = undefined;
  clearTimeout(streamRetry);
  streamRetry = undefined;
  source?.close();
  source = undefined;
}
const t = computed(() =>
  props.lang === "zh"
    ? {
        title: "推演工作台",
        run: "运行 / 分支",
        none: "请先在场景配置中创建运行",
        compute: "计算单步",
        resume: "继续计算",
        pause: "暂停计算",
        stop: "停止运行",
        refresh: "刷新",
        remove: "删除运行",
        confirm: "确认删除",
        cancel: "取消",
        deleteHelp: "将永久删除此运行及其事件、快照和回放记录，无法恢复。场景和世界会保留。有子分支时需先删除子分支；正在计算时需先暂停或停止。",
        hasBranches: "请先删除此运行的子分支。",
        activeRun: "请先暂停或停止此运行，再删除。",
        live: "查看实时状态",
        history: "历史回放（不调用模型）",
        version: "状态版本",
        time: "模拟时间",
        play: "播放",
        pauseReplay: "暂停播放",
        prev: "上一事件",
        next: "下一事件",
        position: "事件位置",
        speed: "播放速度",
        agents: "Agent 活动",
        events: "事件时间线",
        empty: "暂无事件",
        object: "对象状态",
        fork: "从此事件创建分支",
        label: "分支名称",
        compare: "比较结果",
        other: "对比运行",
        intervention: "模拟干预",
        actor: "执行 Agent",
        action: "Action",
        target: "目标 ID",
        params: "参数 JSON",
        submit: "提交模拟行动",
        notice:
          "模拟模式用于功能验证，不代表真实 LLM 自主决策。回放仅读取已持久化事件和快照。",
        connected: "实时事件已连接",
        reconnecting: "事件连接恢复中",
        reason: "观察 / 行动 / 工具 / 裁定",
        branch: "分支",
        noObject: "点击图节点查看属性",
      }
    : {
        title: "Simulation studio",
        run: "Run / branch",
        none: "Create a run in Scenarios first",
        compute: "Compute one step",
        resume: "Resume computation",
        pause: "Pause computation",
        stop: "Stop run",
        refresh: "Refresh",
        remove: "Delete run",
        confirm: "Confirm deletion",
        cancel: "Cancel",
        deleteHelp: "Permanently delete this run and its events, snapshots and replay history? This cannot be undone. The scenario and world will be retained. Delete child branches first, and pause or stop computation before deleting.",
        hasBranches: "Delete child branches first.",
        activeRun: "Pause or stop this run before deleting it.",
        live: "Show live state",
        history: "Historical replay (no model calls)",
        version: "State version",
        time: "Simulation time",
        play: "Play",
        pauseReplay: "Pause playback",
        prev: "Previous event",
        next: "Next event",
        position: "Event position",
        speed: "Playback speed",
        agents: "Agent activity",
        events: "Event timeline",
        empty: "No events",
        object: "Object state",
        fork: "Fork at this event",
        label: "Branch name",
        compare: "Compare results",
        other: "Compare run",
        intervention: "Simulated intervention",
        actor: "Acting agent",
        action: "Action",
        target: "Target ID",
        params: "Parameters JSON",
        submit: "Submit simulated action",
        notice:
          "Mock mode validates functionality and is not real LLM autonomy. Replay reads persisted events and snapshots only.",
        connected: "Live events connected",
        reconnecting: "Reconnecting events",
        reason: "Observation / action / tools / adjudication",
        branch: "Branch",
        noObject: "Select a graph node to inspect properties",
      },
);
const maxSequence = computed(() => events.value.at(-1)?.sequence ?? 0);
const shownEvents = computed(() =>
  events.value.filter((e) => e.sequence <= cursor.value),
);
const latest = computed(() => shownEvents.value.at(-1));
const inspectedEvent = computed(() => {
  const origin = evidenceView.value?.originRunId;
  const position = evidenceView.value?.eventSequence ?? (!live.value ? cursor.value : undefined);
  return !origin || origin === selected.value ? events.value.find(event => event.sequence === position) : undefined;
});
const eventScope = ref('key');
const eventContext = computed(() => ({ events: events.value, agents: agents.value, entities: state.value?.entities ?? [], relations: state.value?.relations ?? [], catalog: actionCatalog.value }));
const eventDescriptions = computed(() => new Map(events.value.map(event => [event.sequence, describeEvent(event, eventContext.value, props.lang)])));
const timelineEvents = computed(() => eventScope.value === 'all' ? events.value : events.value.filter(isKeyEvent));
const highlight = computed(() => {
  const p = [...shownEvents.value]
    .reverse()
    .find((e) =>
      [
        "ACTION_ACCEPTED",
        "ACTION_REJECTED",
        "USER_INTERVENTION",
        "ACTION_PROPOSED",
        "AGENT_DECISION",
        "USER_INTERVENTION",
      ].includes(e.eventType),
    )?.payload;
  const action = (p?.action ?? p?.decision) as
    | { targetId?: string }
    | undefined;
  return action?.targetId ?? String(p?.targetId ?? "");
});
const replacementSubject = computed(() => {
  const contract = workbench.value?.evaluationPolicy?.objectiveContract;
  const subject = contract?.binding?.entityId;
  return props.workbenchMode && contract?.proof === "REPLACEMENT_OPTIONS" && typeof subject === "string"
    ? subject : undefined;
});
const graphWorld = computed(() => {
  const frame = displayState.value;
  if (!frame) return;
  const graph = replacementSubject.value
    ? replacementDiscoveryGraph(frame, replacementSubject.value, events.value,
      evidenceView.value?.eventSequence ?? cursor.value, evidenceView.value)
    : frame;
  return { ...graph, id: selected.value, name: t.value.title, domainCode: "" };
});
const temporary = ref<TemporaryLayout>();
const mappedField = ref('');
const activeLayout = computed(() => setup.value?.layout ?? temporary.value);
// 画布始终读取当前授权下的指定版本。通用审计日志中的原始快照不作为授权数据源。
const canvasKey = computed(() => {
  const meta=workbench.value, frame=rawFrame.value;
  if (!props.workbenchMode || !meta?.canvasScope || !frame || meta.runId!==selected.value ||
    (authorizationEpoch.value??0)>meta.eventSequence) return "";
  return JSON.stringify([selected.value,frame.runId,frame.version,authorizationEpoch.value,meta.canvasScope]);
});
watch(canvasKey, async (key,_,onCleanup) => {
  canvasFrame.value=undefined;
  const frame=rawFrame.value;
  if(!key || !frame) return;
  const controller=new AbortController();
  onCleanup(()=>controller.abort());
  try {
    const snapshot=await api<RunState>('/runs/'+encodeURIComponent(frame.runId)+'/state?version='+frame.version+'&canvas=true',
      'GET',undefined,{},controller.signal);
    if (!controller.signal.aborted && key===canvasKey.value && snapshot.runId===frame.runId && snapshot.version===frame.version)
      canvasFrame.value=snapshot;
  } catch(cause) {
    if(!controller.signal.aborted) error.value=String(cause);
  }
},{flush:'sync'});
const fieldOptions = computed(() => Array.from(new Set(graphWorld.value?.entities.flatMap(e =>
  Object.keys(e.properties).filter(k => ['string','number','boolean'].includes(typeof e.properties[k]))) ?? [])));
const longitude=ref(""),latitude=ref("")
function mapVisibleFrame() {
  if (!graphWorld.value || setup.value || !workbench.value?.canvasScope) return;
  temporary.value = mapFrame(graphWorld.value, mappedField.value);
  if(longitude.value && latitude.value){
   const t=temporary.value
   t.geo={base:"grid-v1",lon:longitude.value,lat:latitude.value,scale:1,sites:Object.fromEntries(t.nodes.map(n=>[n.id,n.id])),routes:t.edges.map(e=>e.id)}
   canvas.value='map'
 }else canvas.value = 'flow';
}
watch(selected, () => {
  temporary.value = undefined;
  mappedField.value = '';longitude.value='';latitude.value='';
  canvas.value = 'graph';
}, {flush:'sync'});
watch(authorizationEpoch,()=>{longitude.value="";latitude.value=""},{flush:"sync"})
watch(() => workbench.value?.canvasScope, scope => {
  if (temporary.value && scope) temporary.value = retainVisible(temporary.value,scope);
}, {flush:'sync'});
const scenario = computed(() => props.scenarios?.find(item => item.id === info.value?.scenarioId));
const branchFamily = computed(() => {
  const current = branchRows.value.find(item => item.run_id === selected.value);
  return branchRows.value.filter(item => item.run_id === selected.value || item.parent_run_id === selected.value
    || (!!current?.parent_run_id && item.parent_run_id === current.parent_run_id));
});
const workbenchConnection = computed(() => ({
  idle: labelFor("未连接", "Disconnected"),
  connecting: labelFor("连接中", "Connecting"),
  connected: t.value.connected,
  reconnecting: t.value.reconnecting,
}[connectionStatus.value]));
const shownRound = computed(() => {
  if (evidenceView.value) {
    const evidence = evidenceView.value;
    return evidence.originRunId === selected.value
      ? events.value.find(event => event.sequence === evidence.eventSequence)?.payload.round : undefined;
  }
  if (live.value) return workbench.value?.round ?? info.value?.step;
  return [...shownEvents.value].reverse().find(event => typeof event.payload.round === "number")?.payload.round;
});
const publicReview = computed(() => [...shownEvents.value].reverse().find(event => event.eventType === "OBJECTIVE_REVIEWED"));
const reviewOutcome = computed(() => [...shownEvents.value].reverse().find(event => event.eventType === "SCENARIO_EVALUATED")?.payload.outcome);
const presentableEvent = (event: RunEvent) => ["GRAPH_QUERY_RESULT", "WORLD_STATE_CHANGED", "WORLD_EXPANDED", "ACTION_ACCEPTED"].includes(event.eventType);
const proofEvent = computed(() => [...shownEvents.value].reverse().find(event => event.eventType === "OBJECTIVE_COMPLETION_RECORDED"));
const reviewCitations = computed(() => new Set([
  ...objectiveEvidenceSequences(publicReview.value), ...objectiveEvidenceSequences(proofEvent.value),
]));
const conclusionReference = computed(() => [...reviewCitations.value].find(sequence =>
  shownEvents.value.some(event => event.sequence === sequence && presentableEvent(event))));
const evidenceChoices = computed(() => shownEvents.value.filter(event => presentableEvent(event) || reviewCitations.value.has(event.sequence))
  .sort((a,b) => Number(reviewCitations.value.has(b.sequence)) - Number(reviewCitations.value.has(a.sequence)) || b.sequence - a.sequence)
  .map(event => ({ sequence: event.sequence, label: eventDescriptions.value.get(event.sequence)?.title ?? event.eventType })));

let automaticReview = "";
watch(selected, () => { automaticReview = ""; }, { flush: "sync" });
watch([selected, info, publicReview, proofEvent, live], () => {
  if (!props.workbenchMode || !live.value || !["COMPLETED", "BUDGET_EXHAUSTED"].includes(info.value?.status ?? "")) return;
  const key = selected.value + ":" + publicReview.value?.sequence + ":" + proofEvent.value?.sequence;
  if (key === automaticReview || !reviewCitations.value.size) return;
  automaticReview = key;
  const points = [...reviewCitations.value].filter(seq => events.value.some(event => event.sequence === seq && presentableEvent(event)));
  const runId = selected.value;
  void (async () => {
    for (const sequence of points) {
      if (selected.value !== runId || !live.value || await graphEvidence.show({ runId, sequence }, true)) break;
    }
  })();
});
const evidenceTaskCursor = computed(() => evidenceView.value
  ? (evidenceView.value.originRunId === selected.value ? evidenceView.value.eventSequence : -1) : cursor.value);
const taskCount = computed(() => tasks.value.filter(task => task.createdSequence <= evidenceTaskCursor.value).length);
const readOnly = computed(() => info.value?.status === 'READ_ONLY');
const terminal = computed(
  () =>
    info.value &&
    ["COMPLETED", "BUDGET_EXHAUSTED", "STOPPED", "FAILED"].includes(info.value.status),
);
function runStatus(run: Run) {
  if (run.status === 'READ_ONLY') return props.lang === 'zh' ? '只读查看' : 'Read-only inspection';
  if (run.terminationReason === 'OBJECTIVE_NOT_VERIFIABLE') return props.lang === 'zh' ? '无可判定条件' : 'No engine conditions';
  if (run.terminationReason === 'OBJECTIVE_REVIEW_COMPLETED') return props.lang === 'zh' ? '目标研判完成' : 'Objective review completed';
  if (run.terminationReason === 'OBJECTIVE_MET') return props.lang === 'zh' ? '效果已达成' : 'Effects achieved';
  if (run.terminationReason === 'OBJECTIVE_NOT_MET') return props.lang === 'zh' ? '效果未达成' : 'Effects not achieved';
  if (run.status === 'COMPLETED') return run.terminationReason === 'ALL_AGENTS_ENDED'
    ? (props.lang === 'zh' ? '任务完成' : 'Task completed') : (props.lang === 'zh' ? '历史已结束' : 'Ended (legacy)');
  if (run.status === 'BUDGET_EXHAUSTED') return props.lang === 'zh' ? '预算耗尽' : 'Budget exhausted';
  return run.status;
}
const terminationSummary = computed(() => {
  if (!info.value || !terminal.value) return '';
  const diagnostic = terminationEvent.value?.payload.diagnosticCode;
  if (typeof diagnostic === 'string' && failureDiagnosticMessages[diagnostic])
    return failureDiagnosticMessages[diagnostic][props.lang === 'zh' ? 0 : 1];
  const code = info.value.terminationReason;
  return code ? terminationMessages[code]?.[props.lang === 'zh' ? 0 : 1] ?? code
    : props.lang === 'zh' ? '旧记录未区分任务完成与预算耗尽，无法确定具体结束原因' : 'This legacy record did not distinguish completion from budget exhaustion; the exact reason is unknown.';
});
const terminationEvent = computed(() => [...events.value].reverse().find(e =>
  ['RUN_COMPLETED', 'RUN_BUDGET_EXHAUSTED', 'RUN_FAILED', 'RUN_STOPPED'].includes(e.eventType)));
const allowed = computed(
  () =>
    agents.value.find((a) => a.id === intervention.value.agentId)
      ?.allowedActions ?? [],
);
const { playing, speed, stopPlayback, play } = usePlayback(cursor, maxSequence, seek, () => disposed);
async function listRuns() {
  runs.value = await api<Run[]>("/runs");
  const branches = await api<typeof branchRows.value>("/branches");
  branchRows.value = branches;
  branchLabels.value = Object.fromEntries(
    branches.map((b) => [b.run_id, b.label]),
  );
}
async function loadRun() {
  const generation = ++revision;
  const runId = selected.value;
  const path = '/runs/' + encodeURIComponent(runId);
  const active = () => !disposed && generation === revision && selected.value === runId;
  seekRevision++;
  causalRevision++;
  inheritedFrame.value = undefined;
  closeStream();
  runReads?.abort();
  replayRead?.abort();
  const reads = new AbortController();
  runReads = reads;
  const read = <T,>(tail = "") => api<T>(path + tail, "GET", undefined, {}, reads.signal);
  refreshLive = undefined;
  loadingFrame.value = false;
  frameError.value = false;
  live.value = true;
  stopPlayback();
  comparison.value = undefined;
  error.value = "";
  selectedEntityId.value = "";
  selectedRelationId.value = "";
  actionCatalog.value = undefined;
  info.value = undefined;
  state.value = undefined;
  latestState.value = undefined;
  queuedWork.value = [];
  previewBatch.value = undefined;
  agents.value = [];
  tasks.value = [];
  requests.value = [];
  workbench.value = undefined;
  events.value = [];
  baselineIds.value = [];
  connection.value = "";
  connectionStatus.value = runId ? "connecting" : "idle";
  cursor.value = 0;
  loadingRun.value = !!runId;
  if (!runId) return;

  let grantRevision = 0;
  function readLive() {
    const ticket = ++liveRevision;
    const grantAtRead = grantRevision;
    if (props.workbenchMode) void read<{ work?: ScheduledWork[] }>("/scheduling").then(data => {
      if (active() && liveRevision === ticket) queuedWork.value = Array.isArray(data.work) ? data.work : [];
    }).catch(() => { if (active() && liveRevision === ticket) queuedWork.value = []; });
    void Promise.all([
      read<Workbench>('/workbench'),
      read<ReasoningRequest[]>('/reasoning-requests'),
      read<TaskRecord[]>('/tasks'),
    ]).then(([metadata, requestList, taskList]) => {
      if (!active() || liveRevision !== ticket || grantAtRead !== grantRevision) return;
      if (metadata?.runId === runId) workbench.value = metadata;
      if (Array.isArray(requestList)) requests.value = requestList;
      if (Array.isArray(taskList)) tasks.value = taskList;
    }).catch(cause => {
      if (!active() || liveRevision !== ticket || !(cause instanceof ApiError) || ![401, 403].includes(cause.status)) return;
      workbench.value = undefined;
      requests.value = [];
      tasks.value = [];
    });
  }
  function append(incoming: RunEvent[]) {
    const newest = maxSequence.value;
    const additions = incoming.filter(event => event.runId === runId && Number.isSafeInteger(event.sequence) && event.sequence > newest);
    if (!additions.length) return;
    if (props.workbenchMode && (evidenceView.value || evidenceStatus.value === "loading")
        && additions.some(event => ["EXTERNAL_GRANT_REVOKED", "WORLD_EXPANDED"].includes(event.eventType)))
      graphEvidence.invalidate();
    if (additions.some(event => event.eventType === 'EXTERNAL_GRANT_REVOKED')) {
      grantRevision++;
      selectedEntityId.value=""; selectedRelationId.value=""; previewBatch.value=undefined;
      actionCatalog.value = undefined;
    }
    events.value = mergeEvents(events.value, additions);
    for (const event of additions) {
      const current = latestState.value;
      if (!current) continue;
      const snapshot = event.payload.after as RunState | undefined;
      const next = ['WORLD_STATE_CHANGED', 'WORLD_EXPANDED'].includes(event.eventType)
        && snapshot?.runId === runId && snapshot.version >= current.version ? snapshot : current;
      latestState.value = { ...next, simulationTime: Math.max(current.simulationTime, next.simulationTime, event.simulationTime) };
    }
    if (live.value) {
      cursor.value = maxSequence.value;
      if (latestState.value) state.value = latestState.value;
    }
  }
  let reconnecting = false;
  function markReconnecting() {
    reconnecting = true;
    connection.value = t.value.reconnecting;
    connectionStatus.value = "reconnecting";
  }
  let reconcile: Promise<void> | undefined;
  let observedThrough = 0;
  const buffered = new Map<number, RunEvent>();
  function drain() {
    const batch: RunEvent[] = [];
    let next = maxSequence.value + 1;
    while (buffered.has(next)) {
      batch.push(buffered.get(next)!);
      buffered.delete(next++);
    }
    append(batch);
  }
  function backfill() {
    if (reconcile || !active()) return reconcile;
    let consideredThrough = observedThrough;
    let catalogGrant = grantRevision;
    reconcile = (async () => {
      try {
        do {
          const after = maxSequence.value;
          consideredThrough = observedThrough;
          const batch = await read<RunEvent[]>('/events?after=' + after);
          if (!active()) return;
          for (const event of batch) if (event.runId === runId && event.sequence > maxSequence.value) buffered.set(event.sequence, event);
          drain();
          if (maxSequence.value === after) break;
        } while (maxSequence.value < observedThrough || maxSequence.value % 2000 === 0);
        catalogGrant = grantRevision;
        const [current, run, catalog] = await Promise.all([
          read<RunState>('/state'), read<Run>(), read<ActionCatalog>('/action-capabilities'),
        ]);
        if (!active()) return;
        if (current.runId === runId && current.version >= (latestState.value?.version ?? 0)
            && current.simulationTime >= (latestState.value?.simulationTime ?? 0)) {
          latestState.value = current;
          if (live.value) state.value = current;
        }
        if (run.id === runId && run.version >= (info.value?.version ?? 0) && run.step >= (info.value?.step ?? 0)) {
          info.value = run;
          runs.value = runs.value.map(item => item.id === run.id ? run : item);
        }
        if (grantRevision === catalogGrant && catalog?.version >= (state.value?.version ?? 0)) actionCatalog.value = catalog;
        readLive();
        if (!reconnecting) {
          connection.value = t.value.connected;
          connectionStatus.value = "connected";
        }
      } catch {
        if (active()) {
          connection.value = t.value.reconnecting;
          connectionStatus.value = "reconnecting";
        }
      } finally {
        reconcile = undefined;
        if (active() && (grantRevision !== catalogGrant || observedThrough > consideredThrough && maxSequence.value < observedThrough)) backfill();
      }
    })();
    return reconcile;
  }

  try {
    const [r, a, e, s, baseline, catalog, taskList, metadata] = await Promise.all([
      read<Run>(), read<Agent[]>('/agents'), read<RunEvent[]>('/events'), read<RunState>('/state'),
      read<RunState>('/replay?sequence=0'), read<ActionCatalog>('/action-capabilities'), read<TaskRecord[]>('/tasks'),
      props.workbenchMode ? read<Workbench>('/workbench').catch(() => undefined) : undefined,
    ]);
    if (!active()) return;
    if (r.id !== runId || s.runId !== runId || baseline.runId !== runId)
      throw new Error(labelFor("服务返回的运行身份不一致", "The service returned a mismatched run"));
    info.value = r;
    runs.value = runs.value.map(item => item.id === r.id ? r : item);
    actionCatalog.value = catalog;
    agents.value = a;
    tasks.value = Array.isArray(taskList) ? taskList : [];
    if (metadata?.runId === runId) workbench.value = metadata;
    events.value = mergeEvents([], e.filter(event => event.runId === runId));
    state.value = s;
    latestState.value = s;
    baselineIds.value = baseline.entities.map(entity => entity.id);
    cursor.value = maxSequence.value;
    live.value = true;
    const previousAgent = a.find(agent => agent.id === intervention.value.agentId) ?? a[0];
    intervention.value.agentId = previousAgent?.id ?? "";
    if (!previousAgent?.allowedActions.includes(intervention.value.actionType))
      intervention.value.actionType = previousAgent?.allowedActions[0] ?? "";
    readLive();
    refreshLive = backfill;
    if (props.workbenchMode && runId === props.initialId && props.initialSequence != null)
      void chooseTimelineEvent(props.initialSequence);
    function connectStream() {
      if (!active() || typeof EventSource === 'undefined') return;
      if (props.workbenchMode && navigator.onLine === false) { markReconnecting(); return; }
      const stream = new EventSource('/api' + path + '/stream?after=' + maxSequence.value);
      source = stream;
      stream.addEventListener('simulation', message => {
        if (!active() || source !== stream) return;
        let event: RunEvent;
        try { event = JSON.parse((message as MessageEvent).data) as RunEvent; }
        catch { return; }
        if (!event || event.runId !== runId || !Number.isSafeInteger(event.sequence) || event.sequence <= maxSequence.value
            || typeof event.eventType !== 'string' || !event.payload || !Number.isFinite(event.simulationTime)) return;
        observedThrough = Math.max(observedThrough, event.sequence);
        buffered.set(event.sequence, event);
        if (event.sequence > maxSequence.value + 1) {
          backfill();
          return;
        }
        const reference = event.sequence;
        drain();
        if (maxSequence.value > reference) backfill();
        if (event.eventType.startsWith('RUN_') || ['ACTION_ACCEPTED', 'WORLD_EXPANDED', 'WORLD_STATE_CHANGED', 'EXTERNAL_GRANT_REVOKED'].includes(event.eventType))
          backfill();
        else if (/^(REASONING_REQUEST_|KNOWLEDGE_|MASTER_TASK_|SUBTASK_|RULE_|DOMAIN_EVENT_|SIMULATION_)/.test(event.eventType)) readLive();
      });
      stream.onopen = () => {
        if (!active() || source !== stream) return;
        const recovered = reconnecting;
        reconnecting = false;
        connection.value = t.value.connected;
        connectionStatus.value = "connected";
        if (recovered || events.value.length === 2000) backfill();
      };
      stream.onerror = () => {
        if (!active() || source !== stream) return;
        markReconnecting();
        if (props.workbenchMode && stream.readyState === EventSource.CLOSED && streamRetry === undefined) {
          streamRetry = setTimeout(() => {
            streamRetry = undefined;
            if (active() && source === stream) {
              stream.close();
              connectStream();
            }
          }, 1500);
        }
      };
    }
    if (typeof EventSource !== "undefined") {
      if (props.workbenchMode) {
        // Proxies can leave an idle SSE socket open through a browser network change.
        const offline = () => {
          markReconnecting();
          clearTimeout(streamRetry);
          streamRetry = undefined;
          const previous = source;
          source = undefined;
          previous?.close();
        };
        const online = () => { if (active() && !source) connectStream(); };
        window.addEventListener("offline", offline);
        window.addEventListener("online", online);
        removeConnectivityListeners = () => {
          window.removeEventListener("offline", offline);
          window.removeEventListener("online", online);
        };
      }
      connectStream();
    } else connectionStatus.value = "idle";
  } catch (e) {
    if (active()) {
      error.value = String(e);
      connectionStatus.value = "idle";
    }
  } finally {
    if (active()) loadingRun.value = false;
  }
}
let seekRevision = 0;
async function seek(sequence: number, stop = true) {
  if (props.workbenchMode) graphEvidence.clear();
  if (stop) stopPlayback();
  causalRevision++;
  inheritedFrame.value = undefined;
  const ticket = ++seekRevision;
  const id = selected.value;
  replayRead?.abort();
  replayRead = new AbortController();
  live.value = false;
  loadingFrame.value = true;
  frameError.value = false;
  error.value = "";
  cursor.value = Math.max(0, Math.min(maxSequence.value, sequence));
  try {
    const s = await api<RunState>(
      "/runs/" + encodeURIComponent(id) + "/replay?sequence=" + cursor.value + (workbench.value?.canvasScope ? "&canvas=true" : ""),
      "GET", undefined, {}, replayRead.signal,
    );
    if (ticket === seekRevision && id === selected.value && !disposed) {
      if (s.runId !== id) throw new Error(labelFor("回放快照的运行身份不一致", "The replay snapshot belongs to another run"));
      state.value = s;
      selectedEntityId.value = "";
      selectedRelationId.value = "";
    }
  } catch (e) {
    if (ticket === seekRevision && id === selected.value && !disposed) {
      error.value = String(e);
      frameError.value = true;
    }
  } finally {
    if (ticket === seekRevision && id === selected.value && !disposed) loadingFrame.value = false;
  }
}
function selectRun(id: string) {
  activeSchemes.value = undefined;
  selected.value = id;
  emit("selectRun", id);
  void loadRun();
}
async function showConfirmedSchemes(pair: SchemePair) {
  try {
    await listRuns();
    activeSchemes.value = pair;
    viewMode.value = "compare";
  } catch (cause) {
    error.value = String(cause);
  }
}
async function chooseTimelineEvent(sequence: number) {
  const id = selected.value;
  const ticket = seekRevision + 1;
  await seek(sequence);
  if (disposed || selected.value !== id || seekRevision !== ticket || frameError.value || live.value) return;
  workbenchUi.value?.inspectEvent();
  await showLocalEvidence(sequence);
}
async function showGraphEvidence(point: EventCoordinate) {
  stopPlayback();
  selectedEntityId.value = "";
  selectedRelationId.value = "";
  await graphEvidence.show(point);
}
function clearEvidence() {
  graphEvidence.clear();
  selectedEntityId.value = "";
  selectedRelationId.value = "";
}
function showLocalEvidence(sequence: number) {
  return showGraphEvidence({ runId: selected.value, sequence });
}
async function showObjectiveEvidence(sequence: number) {
  if (props.workbenchMode && events.value.some(event => event.sequence === sequence)) {
    workbenchUi.value?.inspectEvent();
    await showLocalEvidence(sequence);
    return;
  }
  await seek(sequence);
  await nextTick();
  eventDetailsTarget.value?.scrollIntoView?.({ block: 'start' });
}
async function showCausalEvent(point: EventCoordinate) {
  if (props.workbenchMode) {
    await showGraphEvidence(point);
    return;
  }
  const runId = selected.value;
  if (point.runId === runId) {
    if (events.value.some(event => event.sequence === point.sequence)) await showObjectiveEvidence(point.sequence);
    return;
  }
  const ticket = ++causalRevision;
  try {
    const query = new URLSearchParams({ origin: point.runId, sequence: String(point.sequence) });
    const snapshot = await api<RunState>('/runs/' + encodeURIComponent(runId) + '/causal-snapshot?' + query,
      'GET', undefined, {}, runReads?.signal);
    if (ticket === causalRevision && selected.value === runId && snapshot.runId === point.runId)
      inheritedFrame.value = { point, state: snapshot };
  } catch (cause) {
    if (ticket === causalRevision && selected.value === runId) error.value = String(cause);
  }
}
async function command(action: string) {
  if (busy.value) return;
  const runId = selected.value;
  busy.value = true;
  error.value = "";
  try {
    await api(
      "/runs/" + encodeURIComponent(runId) + "/" + action,
      "POST",
      {},
      action === "step" ? { "Idempotency-Key": crypto.randomUUID() } : {},
    );
    if (disposed || selected.value !== runId) return;
    if (props.workbenchMode && refreshLive) await refreshLive();
    else await loadRun();
    await listRuns();
  } catch (e) {
    if (!disposed && selected.value === runId) error.value = String(e);
  } finally {
    busy.value = false;
  }
}
async function fork() {
  if (busy.value || (props.workbenchMode && (viewMode.value === "compare" || live.value || loadingFrame.value || frameError.value || readOnly.value))) return;
  const parent = selected.value;
  busy.value = true;
  error.value = "";
  try {
    const child = await api<Run>(
      "/runs/" + encodeURIComponent(parent) + "/fork",
      "POST",
      { sequence: cursor.value, label: label.value },
      { "Idempotency-Key": crypto.randomUUID() },
    );
    if (disposed || parent !== selected.value) return;
    await listRuns();
    selected.value = child.id;
    emit("selectRun", child.id);
    label.value = "";
    await loadRun();
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}
async function compare() {
  busy.value = true;
  error.value = "";
  try {
    comparison.value = await api<CompareResult>(
      "/runs/compare?left=" +
        encodeURIComponent(selected.value) +
        "&right=" +
        encodeURIComponent(other.value),
    );
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}
async function intervene() {
  busy.value = true;
  error.value = "";
  try {
    await api(
      "/runs/" + selected.value + "/actions",
      "POST",
      {
        agentId: intervention.value.agentId,
        expectedVersion: state.value?.version,
        decision: {
          actionType: intervention.value.actionType,
          targetId: intervention.value.targetId,
          parameters: JSON.parse(intervention.value.parameters),
          reason: "User-requested simulated intervention",
        },
      },
      { "Idempotency-Key": crypto.randomUUID() },
    );
    await loadRun();
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}
async function executeObjectAction(input: ObjectActionInput) {
  if (busy.value || (props.workbenchMode && (displayingHistory.value || viewMode.value === "compare"
      || info.value?.status !== "PAUSED" || state.value?.version !== input.expectedVersion))) return;
  const runId = selected.value;
  const identity = JSON.stringify([runId, input]);
  const key = actionKeys.get(identity) ?? crypto.randomUUID();
  actionKeys.set(identity, key);
  busy.value = true;
  error.value = "";
  try {
    await api("/runs/" + encodeURIComponent(runId) + "/actions", "POST", input, { "Idempotency-Key": key });
    actionKeys.delete(identity);
    if (disposed || runId !== selected.value) return;
    if (props.workbenchMode && refreshLive) await refreshLive();
    else await loadRun();
    await listRuns();
  } catch (e) {
    if (e instanceof ApiError && e.status < 500) actionKeys.delete(identity);
    if (!disposed && runId === selected.value) error.value = String(e);
  } finally { busy.value = false; }
}
function selectEntity(id: string) {
  if (id) workbenchUi.value?.inspectObject();
  selectedEntityId.value = id;
  selectedRelationId.value = '';
}
function selectRelation(id: string) {
  if (id) workbenchUi.value?.inspectObject();
  selectedRelationId.value = id;
  selectedEntityId.value = '';
}
async function openDeletion(event: MouseEvent) {
  if (!selected.value || busy.value) return;
  deletionTrigger = event.currentTarget as HTMLElement;
  deletionId.value = selected.value;
  deletionError.value = "";
  await nextTick();
  cancelButton.value?.focus();
}
async function closeDeletion() {
  if (busy.value) return;
  deletionId.value = null;
  await nextTick();
  deletionTrigger?.focus();
}
function dialogKeydown(event: KeyboardEvent) {
  if (event.key === "Escape") { event.preventDefault(); void closeDeletion(); }
  if (event.key === "Tab") {
    event.preventDefault();
    const buttons = Array.from(dialog.value?.querySelectorAll<HTMLButtonElement>("button:not(:disabled)") ?? []);
    const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
    if (buttons.length) buttons[(index + (event.shiftKey ? -1 : 1) + buttons.length) % buttons.length]?.focus();
  }
}
async function deleteRun() {
  if (!deletionId.value || busy.value) return;
  busy.value = true;
  deletionError.value = "";
  const id = deletionId.value;
  try {
    await api<void>("/runs/" + id, "DELETE");
  } catch (e) {
    deletionError.value = e instanceof ApiError && e.code === "RUN_HAS_BRANCHES" ? t.value.hasBranches
      : e instanceof ApiError && e.code === "RUN_ACTIVE" ? t.value.activeRun : String(e);
    busy.value = false;
    await nextTick();
    cancelButton.value?.focus();
    return;
  }
  // Clear the deleted view immediately, even if refreshing the catalog fails.
  runs.value = runs.value.filter(run => run.id !== id);
  delete branchLabels.value[id];
  if (other.value === id) other.value = "";
  selected.value = "";
  await loadRun();
  deletionId.value = null;
  try {
    await listRuns();
    selected.value = runs.value[0]?.id ?? "";
    await loadRun();
  } catch (e) { error.value = String(e); }
  finally {
    busy.value = false;
    await nextTick();
    runSelect.value?.focus();
  }
}
onMounted(async () => {
  const generation = revision;
  try {
    await listRuns();
    if (disposed || generation !== revision) return;
    if (!props.workbenchMode && !runs.value.some(run => run.id === selected.value))
      selected.value = runs.value[0]?.id ?? "";
    await loadRun();
  } catch (e) {
    error.value = String(e);
  }
});
watch(() => props.initialId, (next) => {
  if (next === selected.value || (!next && !selected.value)) return;
  activeSchemes.value = undefined;
  selected.value = next ?? (props.workbenchMode ? "" : runs.value[0]?.id ?? "");
  void loadRun();
});
watch(() => props.initialComparison, selection => {
  if (props.workbenchMode && selection) viewMode.value = "compare";
});
watch(() => props.initialSequence, sequence => {
  if (props.workbenchMode && sequence != null) viewMode.value = "evolution";
  if (props.workbenchMode && !loadingRun.value && props.initialId === selected.value && sequence != null)
    void chooseTimelineEvent(sequence);
});
onBeforeUnmount(() => {
  disposed = true;
  revision++;
  seekRevision++;
  causalRevision++;
  closeStream();
  runReads?.abort();
  replayRead?.abort();
  stopPlayback();
});
</script>
<template>
<SimulationWorkbench v-if="workbenchMode" ref="workbenchUi" v-model:view="viewMode" :lang="lang" :run-id="info?.id"
    :version="loadingFrame || frameError ? undefined : rawFrame?.version"
    :sequence="evidenceView?.eventSequence ?? cursor" :live="!displayingHistory">
    <template #controls>
      <select :aria-label="t.run" :value="selected" :disabled="busy" @change="selectRun(($event.target as HTMLSelectElement).value)">
        <option value="">{{ labelFor('选择运行 / 分支', 'Select run / branch') }}</option>
        <option v-for="run in runs" :key="run.id" :value="run.id">
          {{ branchLabels[run.id] ?? scenarios?.find(item => item.id === run.scenarioId)?.name ?? run.id.slice(0, 8) }}
          · {{ run.id.slice(0, 8) }}
        </option>
        <option v-if="selected && !runs.some(run => run.id === selected)" :value="selected">{{ selected }}</option>
      </select>
      <button type="button" :disabled="!selected || busy || loadingRun" @click="loadRun">{{ t.refresh }}</button>
      <button type="button" class="workbench-emphasis" :disabled="busy || viewMode === 'compare' || displayingHistory || !info || info.status !== 'PAUSED'" @click="command('step')">{{ t.compute }}</button>
      <button type="button" :disabled="busy || viewMode === 'compare' || displayingHistory || !info || info.status !== 'PAUSED'" @click="command('resume')">{{ t.resume }}</button>
      <button type="button" :disabled="busy || viewMode === 'compare' || displayingHistory || info?.status !== 'RUNNING'" @click="command('pause')">{{ t.pause }}</button>
      <button type="button" :disabled="busy || viewMode === 'compare' || displayingHistory || !info || terminal || readOnly" @click="command('stop')">{{ t.stop }}</button>
    </template>
    <template #status>
      <span v-if="info" class="wb-status wb-run">{{ info.status }}</span>
      <span v-if="latestState && displayingHistory" class="wb-status" data-testid="live-position">
        {{ labelFor('实时位置', 'Live position') }} T{{ latestState.simulationTime }} · v{{ latestState.version }} · #{{ maxSequence }}
      </span>
      <span v-if="!live" class="wb-status wb-attention" data-testid="playback-position">
        {{ labelFor('回放位置', 'Replay position') }} T{{ loadingFrame || frameError ? '—' : state?.simulationTime ?? '—' }}
        · v{{ loadingFrame || frameError ? '—' : state?.version ?? '—' }} · #{{ cursor }}
      </span>
      <span v-if="evidenceView" class="wb-status" data-testid="evidence-position">
        {{ labelFor('证据快照', 'Evidence snapshot') }} T{{ evidenceView.simulationTime }} · v{{ evidenceView.stateVersion }}
        · #{{ evidenceView.eventSequence }}<template v-if="evidenceView.originRunId !== selected"> · {{ evidenceView.originRunId }}</template>
      </span>
      <span v-if="!displayingHistory" class="wb-status" :title="t.time">T{{ loadingFrame || frameError ? '—' : rawFrame?.simulationTime ?? '—' }}</span>
      <span v-if="!displayingHistory" class="wb-status" :title="t.version">v{{ loadingFrame || frameError ? '—' : rawFrame?.version ?? '—' }}</span>
      <span class="wb-status">{{ labelFor('轮次', 'Round') }} {{ shownRound ?? '—' }}</span>
      <span v-if="!displayingHistory" class="wb-status">{{ labelFor('事件', 'Event') }} #{{ evidenceView?.eventSequence ?? cursor }}</span>
      <span v-if="!displayingHistory && workbench?.queueState" class="wb-status" :title="labelFor('待处理事件 / 规则 / 研判', 'Pending events / rules / reasoning')">
        {{ workbench.queueState }} · {{ workbench.pendingEvents }}/{{ workbench.pendingRules }}/{{ workbench.pendingReasoning }}
      </span>
      <span v-if="!displayingHistory && workbench?.awaitingKnowledgeApproval" class="wb-status wb-attention">{{ labelFor('研判待知识审批', 'Reasoning approval pending') }}</span>
      <span v-if="!displayingHistory && workbench?.awaitingKnowledgeApproval === false" class="wb-status">{{ labelFor('研判无待审批', 'No reasoning approval pending') }}</span>
      <span v-if="!displayingHistory && workbench?.coverage" class="wb-status">{{ labelFor('覆盖修订', 'Coverage rev.') }} {{ workbench.coverage.revision }}</span>
      <span class="wb-status" :class="{ 'wb-attention': connectionStatus === 'reconnecting' }" role="status">{{ workbenchConnection }}</span>
    </template>
    <template #errors>
      <p v-if="error" class="wb-error" role="alert">{{ error }}</p>
    </template>
    <template #scenario>
      <div v-if="setup" class="wb-stack">
        <strong>{{setup.name}} · T{{setup.tick}}</strong>
        <p>{{setup.objective}}</p>
        <strong v-if="setup.decisionMode==='AUTO' && !terminal">{{labelFor('智能体自主决策 · 继续计算即可自动执行','Autonomous agents · Resume to run')}}</strong>
        <strong v-if="setup.decisionMode==='OBSERVE'">{{labelFor('自然演化','Observe only')}}</strong>
        <details><summary>{{labelFor('冻结修订','Frozen revisions')}} · v{{setup.layout.version}}</summary>
        <p v-for="(v,k) in setup.revisions" :key="k" class="break-all">{{k}} · {{v}}</p></details>
        <a v-if="!('restricted' in setup)" class="text-sky-300" :href="'#/setup?copy='+selected">{{labelFor('复制初始配置重跑','Copy initial setup')}}</a>
      </div>
      <div v-if="info" class="wb-stack">
        <div>
          <p class="wb-eyebrow">{{ labelFor('当前场景', 'Current scenario') }}</p>
          <p class="wb-strong">{{ scenario?.name ?? info.scenarioId }}</p>
        </div>
        <div v-if="info.objective">
          <p class="wb-eyebrow">{{ labelFor('推演目标', 'Objective') }}</p>
          <p class="wb-clamp">{{ info.objective }}</p>
          <details class="wb-details">
            <summary>{{ labelFor('目标全文与分析范围', 'Full objective and scope') }}</summary>
            <p class="wb-full">{{ info.objective }}</p>
            <ObjectiveContractView v-if="workbench?.evaluationPolicy?.objectiveContract"
              :contract="workbench.evaluationPolicy.objectiveContract" :lang="lang" frozen />
            <p v-else class="wb-muted">{{ labelFor('暂无可用的冻结目标契约', 'No frozen objective contract is available') }}</p>
          </details>
        </div>
        <details class="wb-details">
          <summary>{{ labelFor('运行与冻结规则', 'Run details and frozen rules') }}</summary>
          <p class="wb-full">{{ info.id }}</p>
          <p v-if="scenario?.scheduling">{{ scenario.scheduling.mode }} · {{ scenario.scheduling.timeUnit }}</p>
          <ul v-if="workbench?.frozenRules?.length" class="wb-full">
            <li v-for="rule in workbench.frozenRules" :key="rule.id">{{ rule.name ?? rule.id }} · v{{ rule.revision }}</li>
          </ul>
        </details>
        <div>
          <p class="wb-eyebrow">{{ t.branch }}</p>
          <ul v-if="branchFamily.length" class="wb-branches">
            <li v-for="branch in branchFamily" :key="branch.run_id">
              <button type="button" :aria-pressed="branch.run_id === selected" :disabled="busy || branch.run_id === selected"
                @click="selectRun(branch.run_id)">{{ branch.label || branch.run_id.slice(0, 8) }}</button>
              <p class="wb-muted wb-branch-meta">
                {{ runs.find(run => run.id === branch.run_id)?.status ?? '—' }}
                <span v-if="branch.parent_run_id"> · {{ branch.parent_run_id === selected ? labelFor('子分支', 'Child branch') : labelFor('父运行', 'Parent') + ' ' + (branchLabels[branch.parent_run_id] || branch.parent_run_id.slice(0, 8)) }}
                  · {{ labelFor('切点', 'Cut') }} #{{ branch.parent_sequence }}</span>
              </p>
              <details class="wb-branch-ids">
                <summary>{{ labelFor('运行标识', 'Run identifiers') }}</summary>
                <p>{{ branch.run_id }}</p>
                <p v-if="branch.parent_run_id">{{ labelFor('父运行', 'Parent') }} {{ branch.parent_run_id }}</p>
              </details>
            </li>
          </ul>
          <p v-else class="wb-muted">{{ labelFor('当前运行没有关联分支', 'No related branches for this run') }}</p>
          <form v-if="viewMode !== 'compare' && !live && !readOnly && !loadingFrame && !frameError && state" class="wb-field wb-fork" @submit.prevent="fork">
            <label>{{ labelFor('分支名称', 'Branch name') }} <input v-model.trim="label" maxlength="100" required /></label>
            <button type="submit" :disabled="busy || !label">{{ t.fork }} #{{ cursor }} · T{{ state.simulationTime }} · v{{ state.version }}</button>
          </form>
        </div>
      </div>
      <a v-else href="#/scenarios">{{ labelFor('打开场景配置', 'Open scenarios') }}</a>
    </template>
    <template #comparison>
      <BranchComparison :lang="lang" :run-id="selected" :runs="runs" :labels="branchLabels" :branches="branchRows"
        :pair="activeSchemes" :selection="initialComparison" />
    </template>
    <template #canvas>
      <div class="wb-canvas-title">
        <select v-if="activeLayout && availableCanvases(activeLayout).length>1" v-model="canvas" :aria-label="labelFor('画布','Canvas')"><option v-if="activeLayout.geo" value="map">{{labelFor('地理地图','Map')}}</option><option v-if="activeLayout.nodes.length" value="flow">{{labelFor('流程布局图','Process layout')}}</option><option value="graph">{{labelFor('关联图','Graph')}}</option></select>
        <h3 v-else>{{ labelFor('运行图谱', 'Run graph') }}</h3>
        <button v-if="setup && !displayingHistory && displayState" @click="discover">查询候选</button>
        <dialog v-if="choices" open style="z-index:9;margin:auto;top:15%;max-width:90%;background:#142c40;color:#e4eef5;border:1px solid #597488;border-radius:8px">
        <button style="float:right" @click="choices=undefined">关闭</button>
        <h3>授权关系与动作试算 · {{choices.length}}</h3><p>预测按立即执行、无额外等待估算，以实际收据和评价为准。请从同一历史事件创建分支，选中对象后确认实际干预。</p>
        <p v-for="x in choices" :key="x.edge"><button @click="selectEntity(x.id);choices=undefined">{{x.id}} → {{x.target}}</button>
         {{x.edge}} · {{x.action}} · 报价 {{x.estimate??'未知'}} {{x.unit}} · {{x.minutes??'未知'}} min · 预测合计 {{x.forecast??'—'}} · {{x.accepted?'满足条件':x.message}}</p></dialog>
        <template v-if="!setup && workbench?.canvasScope && graphWorld && graphWorld.entities.length>0 && graphWorld.entities.length<=12">
          <select v-model="mappedField" :aria-label="labelFor('临时显示字段','Temporary field')">
            <option value="">{{labelFor('仅对象名','Names only')}}</option>
            <option v-for="field in fieldOptions" :key="field">{{ field }}</option>
          </select>
          <select aria-label="经度" v-model="longitude"><option value="">经度</option><option v-for="k in fieldOptions">{{k}}</option></select>
          <select aria-label="纬度" v-model="latitude"><option value="">纬度</option><option v-for="k in fieldOptions">{{k}}</option></select>
          <button type="button" @click="mapVisibleFrame">{{labelFor('临时映射可见对象','Map visible objects temporarily')}}</button>
        </template>
        <span v-if="evidenceView" class="wb-status wb-attention">
          {{ labelFor('证据快照', 'Evidence snapshot') }} #{{ evidenceView.eventSequence }} · T{{ evidenceView.simulationTime }} · v{{ evidenceView.stateVersion }}
        </span>
        <span v-else class="wb-status" :class="{ 'wb-attention': !live }">
          {{ live ? (readOnly ? labelFor('只读运行', 'Read-only run') : labelFor('实时状态', 'Live state')) : t.history }}
        </span>
        <span v-if="graphWorld && !loadingFrame && !frameError" class="wb-muted">
          {{ graphWorld.entities.length }} {{ labelFor('对象', 'objects') }} · {{ graphWorld.relations.length }} {{ labelFor('关系', 'relations') }}
        </span>
        <button v-if="evidenceView" class="wb-return-live" @click="clearEvidence">{{ replacementSubject
          ? labelFor('退出证据高亮', 'Exit evidence highlight') : labelFor('恢复原始全图', 'Restore full graph') }}</button>
        <button v-if="!live" class="wb-return-live" :disabled="loadingRun" @click="loadRun">{{ t.live }}</button>
      </div>
      <div v-if="loadingRun || loadingFrame" class="wb-placeholder" role="status">{{ labelFor('正在读取运行快照…', 'Loading the run snapshot…') }}</div>
      <div v-else-if="frameError" class="wb-placeholder">{{ labelFor('无法读取该历史快照', 'This historical snapshot could not be loaded') }}</div>
      <div v-else-if="graphWorld && !graphWorld.entities.length && !graphWorld.relations.length && !previewLayer" class="wb-placeholder">
        {{ labelFor('图谱中暂无对象或关系。', 'This graph has no objects or relationships.') }}
      </div>
      <MapCanvas v-else-if="activeLayout && graphWorld && canvas==='map'" class="wb-graph-fill" :layout="activeLayout" :state="graphWorld" :lang="lang" :selected="selectedEntityId||selectedRelationId" @select="selectEntity" @relation="selectRelation"/>
      <FlowCanvas v-else-if="activeLayout && graphWorld && canvas==='flow'" class="wb-graph-fill" :layout="activeLayout" :temporary="!!temporary" :state="graphWorld" :lang="lang" :selected="selectedEntityId||selectedRelationId" @select="selectEntity" @relation="selectRelation"/>
      <Graph v-else-if="graphWorld" :key="selected" class="wb-graph-fill" workbench :world="graphWorld" :evidence="overlay" :candidate="previewLayer" :lang="lang"
        :highlight-id="selectedEntityId || selectedRelationId" :baseline-ids="baselineIds"
        @select="selectEntity" @relation="selectRelation" />
      <div v-else class="wb-placeholder">{{ selected ? labelFor('运行状态暂不可用', 'Run state unavailable') : t.none }}</div>
    </template>
    <template #summary>
      <BusinessReport v-if="selected && info?.id === selected"
        :lang="lang" :run-id="selected"
        :sequence="reportSequence"
        :authorization-epoch="!displayingHistory ? events.at(-1)?.sequence : authorizationEpoch"
        @evidence="point => point.runId === selected && point.sequence === 0 ? seek(0) : (workbenchUi?.inspectEvent(), showCausalEvent(point))" />
      <details v-if="selected && info?.id === selected" class="wb-details"
        @toggle="businessEvaluationOpen = ($event.target as HTMLDetailsElement).open">
        <summary>{{ labelFor('业务目标与评价', 'Business objective and evaluation') }}</summary>
        <BusinessEvaluationPanel v-if="businessEvaluationOpen && rawFrame && !loadingFrame && !frameError
          && (!evidenceView || evidenceView.originRunId === selected)" :key="selected"
          :lang="lang" :run-id="selected" :sequence="inspectorSequence ?? workbench?.eventSequence"
          :version="rawFrame.version" :authorization-epoch="authorizationEpoch"
          @evidence="point => point.runId === selected && point.kind === 'OBSERVATION' ? chooseTimelineEvent(point.sequence) : showCausalEvent(point)" />
        <p v-else-if="businessEvaluationOpen && evidenceView && evidenceView.originRunId !== selected" class="wb-muted">
          {{ labelFor('祖先证据独立展示，请切换到当前分支时间线查看本次业务评价。', 'This evidence belongs to an ancestor. Select a position on the current branch to read its evaluation.') }}
        </p>
      </details>
      <GraphEvidencePanel :lang="lang" :objective="info?.objective" :run-status="info?.status" :replacement-discovery="workbench?.evaluationPolicy?.objectiveContract?.proof === 'REPLACEMENT_OPTIONS'"
        :validation-run="selected" @compare="showConfirmedSchemes"
        :choices="evidenceChoices" :conclusion-reference="conclusionReference" :review="publicReview?.payload.review" :review-status="publicReview?.payload.status" :verdict="reviewOutcome"
        :view="evidenceView" :selected-node="selectedEntityId" :status="evidenceStatus" :path="evidencePath" :mode="evidenceMode" :metric="evidenceMetric"
        @update:path="graphEvidence.keepSelection(); evidencePath = $event"
        @update:mode="graphEvidence.keepSelection(); evidenceMode = $event"
        @update:metric="graphEvidence.keepSelection(); evidenceMetric = $event"
        @locate="showLocalEvidence" @coordinate="showCausalEvent"
        @node="selectEntity" @clear="clearEvidence" />
    </template>
    <template #tasks>
      <div v-if="state && !loadingFrame && !frameError" class="wb-stack">
        <p class="wb-eyebrow">{{ labelFor('当前时点任务', 'Tasks at this position') }} · {{ taskCount }}</p>
        <p v-if="evidenceTaskCursor < 0" class="wb-muted">{{ labelFor('当前快照来自祖先运行', 'This snapshot belongs to an ancestor run') }}</p>
        <HierarchyTrace v-else :tasks="tasks" :events="events" :agents="agents" :cursor="evidenceTaskCursor" :lang="lang"
          locate-tasks :entities="displayState?.entities ?? []" :relations="displayState?.relations ?? []" :catalog="!displayingHistory ? actionCatalog : undefined"
          :hide-outcome="!!info?.objective || !!setup" @evidence="showObjectiveEvidence" />
        <details v-if="workbench" class="wb-details">
          <summary>{{ labelFor('研判请求与运行元数据', 'Reasoning requests and run metadata') }}</summary>
          <RunWorkbench :metadata="workbench" :requests="requests" :lang="lang" :live="!displayingHistory" :sequence="Math.max(0,evidenceTaskCursor)" @event="showObjectiveEvidence" />
        </details>
      </div>
    </template>
    <template #objects>
      <p v-if="setup && !displayingHistory && lastDecision" role="status">#{{lastDecision.sequence}} · {{lastDecision.payload.actionType}} · {{lastDecision.payload.reason}}</p>
      <div v-if="displayState && !loadingFrame && !frameError" class="wb-stack">
        <button v-if="evidenceView" type="button" @click="workbenchUi?.inspectEvent()">
          {{ labelFor('返回当前证据', 'Return to evidence') }} #{{ evidenceView.eventSequence }}
        </button>
        <label class="wb-field">{{ labelFor('选择对象', 'Select object') }}
          <select :value="selectedEntityId" @change="selectEntity(($event.target as HTMLSelectElement).value)">
            <option value="">—</option>
            <option v-for="entity in graphWorld?.entities ?? []" :key="entity.id" :value="entity.id">{{ entity.name }} · {{ entity.id }}</option>
          </select>
        </label>
        <label class="wb-field">{{ labelFor('选择关系', 'Select relation') }}
          <select :value="selectedRelationId" @change="selectRelation(($event.target as HTMLSelectElement).value)">
            <option value="">—</option>
            <option v-for="edge in graphWorld?.relations ?? []" :key="edge.id" :value="edge.id">{{ edge.relationType }} · {{ edge.id }}</option>
          </select>
        </label>
        <template v-if="selectedEntity">
          <EntityDetails :entity="selectedEntity" :lang="lang" :catalog="!displayingHistory ? actionCatalog : undefined" :live="!displayingHistory" />
          <ObjectProvenance v-if="!setup && (!evidenceView || evidenceView.originRunId === selected)" :run-id="selected" :object-id="selectedEntity.id" :lang="lang"
            :sequence="inspectorSequence" :refresh="!displayingHistory ? workbench?.eventSequence : undefined" />
        </template>
        <template v-else-if="selectedRelation">
          <p>{{ selectedRelation.sourceId }} → {{ selectedRelation.targetId }}</p>
          <p>{{ selectedRelation.relationType }} · {{ selectedRelation.enabled ? labelFor('已启用', 'Enabled') : labelFor('已禁用', 'Disabled') }}</p>
          <ObjectProvenance v-if="!setup && (!evidenceView || evidenceView.originRunId === selected)" :run-id="selected" :object-id="'relation:' + selectedRelation.id" :lang="lang"
            :sequence="inspectorSequence" :refresh="!displayingHistory ? workbench?.eventSequence : undefined" />
        </template>
        <ObjectActions v-if="(!setup || setup.decisionMode==='MANUAL' || (!setup.decisionMode && !('restricted' in setup))) && viewMode !== 'compare' && !displayingHistory && info?.status === 'PAUSED' && actionCatalog?.agents && actionCatalog.version === displayState.version && (selectedEntity || selectedRelation)"
          :key="selectedEntityId || selectedRelationId" scoped :allow-attempt="!!setup" :catalog="actionCatalog" :agents="manualAgents" :lang="lang" :busy="busy"
          :target-id="selectedEntityId || selectedRelationId" :target-kind="selectedEntity ? 'ENTITY' : 'RELATION'" @submit="executeObjectAction" />
      </div>
    </template>
    <template #evidence>
      <button type="button" @click="workbenchUi?.inspectBusiness()">{{ labelFor('返回业务报告', 'Return to the business report') }}</button>
      <GraphEvidencePanel :lang="lang" :objective="info?.objective" :run-status="info?.status" :replacement-discovery="workbench?.evaluationPolicy?.objectiveContract?.proof === 'REPLACEMENT_OPTIONS'"
        :choices="evidenceChoices" :conclusion-reference="conclusionReference" :review="publicReview?.payload.review" :review-status="publicReview?.payload.status" :verdict="reviewOutcome"
        :view="evidenceView" :selected-node="selectedEntityId" :status="evidenceStatus" :path="evidencePath" :mode="evidenceMode" :metric="evidenceMetric"
        @update:path="graphEvidence.keepSelection(); evidencePath = $event"
        @update:mode="graphEvidence.keepSelection(); evidenceMode = $event"
        @update:metric="graphEvidence.keepSelection(); evidenceMetric = $event"
        @locate="showLocalEvidence" @coordinate="showCausalEvent"
        @node="selectEntity" @clear="clearEvidence" />
      <details v-if="inspectedEvent" :key="inspectedEvent.runId + ':' + inspectedEvent.sequence" class="wb-details wb-record">
        <summary>{{ labelFor('实际事件与因果', 'Recorded event and causality') }} #{{ inspectedEvent.sequence }}</summary>
        <EventDetails :event="inspectedEvent" :context="eventContext" :lang="lang" :frozen-rules="workbench?.frozenRules" />
        <CausalTrace :run-id="selected" :sequence="inspectedEvent.sequence" :lang="lang" @event="showCausalEvent" />
      </details>
    </template>
    <template #knowledge>
      <KnowledgeWorkbench compact v-if="viewMode !== 'compare' && workbench?.coverage && !displayingHistory && state && !readOnly" :key="selected" :run-id="selected"
        :version="state.version" :lang="lang" :event-sequence="workbench.eventSequence"
        :coverage-revision="workbench.coverage.revision" @updated="refreshLive?.()" @preview="previewBatch = $event" />
      <p v-if="previewLayer?.omittedRelations" class="wb-muted">{{ previewLayer.omittedRelations }}
        {{ labelFor('条候选关系缺少可核验端点，详见原始候选。', 'candidate relationships lack verifiable endpoints. See the raw candidate.') }}
      </p>
      <p v-else class="wb-muted">{{ displayingHistory || readOnly
        ? labelFor('只读视图不可操作知识审批', 'Knowledge approval is unavailable in read-only views')
        : labelFor('当前运行没有可用的知识审批信息', 'No knowledge approval information is available for this run') }}</p>
    </template>
    <template #timeline="{ expanded, toggleHeight }">
      <div class="wb-timeline-tools">
        <h3>{{ t.events }}</h3>
        <button type="button" :disabled="cursor === 0" @click="seek(cursor - 1)">{{ t.prev }}</button>
        <button type="button" :disabled="maxSequence === 0" @click="play">{{ playing ? t.pauseReplay : t.play }}</button>
        <button type="button" :disabled="cursor >= maxSequence" @click="seek(cursor + 1)">{{ t.next }}</button>
        <select :aria-label="t.speed" v-model.number="speed"><option :value="1">1x</option><option :value="2">2x</option><option :value="4">4x</option></select>
        <label class="wb-slider">{{ t.position }} #{{ cursor }} / {{ maxSequence }}
          <input type="range" min="0" :max="maxSequence" :value="cursor" :disabled="maxSequence === 0"
            @input="seek(Number(($event.target as HTMLInputElement).value))" />
        </label>
        <button v-if="!live || evidenceView" type="button" :disabled="loadingRun" @click="loadRun">{{ t.live }}</button>
        <button type="button" :aria-pressed="expanded" @click="toggleHeight">
          {{ expanded ? labelFor('缩小时间线', 'Reduce timeline height') : labelFor('增高时间线', 'Increase timeline height') }}
        </button>
        <span v-if="viewMode === 'compare'" class="wb-muted">{{ labelFor('主工作台时间线', 'Main workspace timeline') }} · {{ selected }}</span>
      </div>
      <EvolutionTimeline :lang="lang" :run-id="selected" :events="events" :cursor="cursor"
        :titles="eventDescriptions" :pending="!displayingHistory ? queuedWork : undefined" @select="chooseTimelineEvent" />
    </template>
  </SimulationWorkbench>
  <section v-else :inert="deletionId !== null ? true : undefined" class="space-y-5">
    <div class="panel">
      <div class="flex flex-wrap items-end gap-4">
        <h2 class="mr-auto text-xl font-semibold">{{ t.title }}</h2>
        <label class="min-w-64"
          >{{ t.run
          }}<select ref="runSelect" :disabled="busy" :aria-label="t.run" v-model="selected" @change="selectRun(selected)">
            <option v-for="run in runs" :key="run.id" :value="run.id">
              {{ branchLabels[run.id] ?? run.id.slice(0, 8) }} ·
              {{ runStatus(run) }}
            </option>
          </select></label
        ><button class="secondary" :disabled="busy" @click="loadRun">
          {{ t.refresh }}
        </button>
        <button class="secondary text-red-700" :disabled="busy || !selected" @click="openDeletion">{{ t.remove }}</button>
      </div>
      <p class="mt-4 text-xs text-amber-800">{{ t.notice }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="!selected" class="mt-5">{{ t.none }}</p>
      <div v-if="info" class="mt-5 flex flex-wrap items-center gap-3">
        <span data-testid="run-status" class="rounded-md bg-slate-100 px-3 py-2 text-sm">{{
          runStatus(info)
        }}</span
        ><button
          class="primary"
          :disabled="busy || !live || terminal || info.status !== 'PAUSED'"
          @click="command('step')"
        >
          {{ t.compute }}</button
        ><button
          class="secondary"
          :disabled="busy || !live || terminal || info.status !== 'PAUSED'"
          @click="command('resume')"
        >
          {{ t.resume }}</button
        ><button
          class="secondary"
          :disabled="busy || !live || info.status !== 'RUNNING'"
          @click="command('pause')"
        >
          {{ t.pause }}</button
        ><button
          class="secondary"
          :disabled="busy || !live || terminal || readOnly"
          @click="command('stop')"
        >
          {{ t.stop }}</button
        ><span class="ml-auto text-xs text-slate-500" role="status">{{
          connection
        }}</span>
      </div>
      <p v-if="info?.activeRuntimeMs !== undefined" data-testid="active-runtime" class="mt-3 text-xs text-slate-500">
        {{ lang === 'zh' ? '累计实际推演耗时' : 'Accumulated active computation time' }}：{{ (info.activeRuntimeMs / 1000).toFixed(2) }} {{ lang === 'zh' ? '秒（不含暂停等待）' : 'seconds (paused waiting excluded)' }}
      </p>
      <div v-if="terminationSummary" data-testid="termination-summary" class="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
        <p>{{ lang === 'zh' ? '结束原因' : 'Termination reason' }}：{{ terminationSummary }}</p>
        <p v-if="info?.terminationReason" class="mt-1 text-xs text-slate-500">{{ info.terminationReason }}</p>
        <p v-if="info?.terminationReason && terminationEvent?.payload.actual !== undefined" class="mt-1 text-xs">
          {{ lang === 'zh' ? '触发值 / 限额' : 'Trigger value / limit' }}：{{ terminationEvent.payload.actual }} / {{ terminationEvent.payload.limit }}{{ info.terminationReason === 'MAX_RUNTIME' ? (lang === 'zh' ? ' 毫秒' : ' ms') : '' }}
        </p>
      </div>
    </div>
    <template v-if="state && info">
      <RunWorkbench v-if="workbench" :metadata="workbench" :requests="requests" :lang="lang" :live="live" :sequence="cursor" @event="showObjectiveEvidence" />
      <KnowledgeWorkbench v-if="workbench?.coverage && live" :key="selected" :run-id="selected" :version="state.version" :lang="lang" :event-sequence="workbench.eventSequence" :coverage-revision="workbench.coverage.revision" @updated="refreshLive?.()" />
      <ObjectiveResult v-if="info.objective && info.id === selected" :objective="info.objective" :max-steps="info.maxSteps"
        :events="shownEvents" :titles="eventDescriptions" :lang="lang" :context="eventContext" @evidence="showObjectiveEvidence" />
      <div class="min-w-0">
        <article class="panel min-w-0" :aria-label="lang === 'zh' ? '关联图' : 'Relationship graph'">
          <div class="flex flex-wrap justify-between gap-3 text-sm">
            <span data-testid="world-version"
              >{{ t.version }}: {{ state.version }}</span
            ><span>{{ t.time }}: {{ state.simulationTime }}</span
            ><span v-if="live">{{ lang === 'zh' ? '实时状态' : 'Live state' }}</span>
            <button v-else class="text-blue-700" @click="loadRun">{{ t.live }}</button>
          </div>
          <p v-if="readOnly && !state.entities.length && !state.relations.length" class="my-5 text-sm text-slate-500">
            {{ lang === 'zh' ? '图谱中暂无对象或关系。' : 'This graph has no objects or relationships.' }}
          </p>
          <Graph
            v-else-if="graphWorld"
            :world="graphWorld"
            :lang="lang"
            :highlight-id="highlight"
            :baseline-ids="baselineIds"
            @select="selectEntity"
            @relation="selectRelation"
          />
          <div class="border-t border-slate-100 pt-4">
            <h3 class="font-semibold">{{ t.object }}</h3>
            <div class="my-2 grid gap-2 sm:grid-cols-2">
              <label>{{ lang === 'zh' ? '选择对象' : 'Select object' }}
                <select :value="selectedEntityId" @change="selectEntity(($event.target as HTMLSelectElement).value)">
                  <option value="">—</option>
                  <option v-for="entity in state.entities" :key="entity.id" :value="entity.id">
                    {{ entity.name }}{{ !baselineIds.includes(entity.id) ? (lang === 'zh' ? ' · 新增对象' : ' · Added object') : '' }}
                  </option>
                </select>
              </label>
              <label>{{ lang === 'zh' ? '选择关系' : 'Select relation' }}
                <select :value="selectedRelationId" @change="selectRelation(($event.target as HTMLSelectElement).value)">
                  <option value="">—</option>
                  <option v-for="edge in state.relations" :key="edge.id" :value="edge.id">{{ edge.id }} · {{ edge.relationType }}</option>
                </select>
              </label>
            </div>
            <EntityDetails v-if="selectedEntity" :entity="selectedEntity" :lang="lang" :catalog="actionCatalog" :live="live" />
            <ObjectProvenance v-if="selectedEntity" :run-id="selected" :object-id="selectedEntity.id" :lang="lang"
              :sequence="live ? undefined : cursor" :refresh="live ? workbench?.eventSequence : undefined" />
            <template v-else-if="selectedRelation">
              <p class="text-sm">{{ selectedRelation.sourceId }} → {{ selectedRelation.targetId }} ·
                {{ selectedRelation.enabled ? (lang === 'zh' ? '已启用' : 'Enabled') : (lang === 'zh' ? '已禁用' : 'Disabled') }}</p>
              <ObjectProvenance :run-id="selected" :object-id="'relation:' + selectedRelation.id" :lang="lang"
                :sequence="live ? undefined : cursor" :refresh="live ? workbench?.eventSequence : undefined" />
            </template>
            <p v-else class="mt-2 text-sm text-slate-500">{{ t.noObject }}</p>
          </div>
        </article>
      </div>
      <HierarchyTrace :tasks="tasks" :events="events" :agents="agents" :cursor="cursor" :lang="lang" :entities="state.entities" :relations="state.relations" :catalog="actionCatalog" :hide-outcome="!!info.objective" @evidence="showObjectiveEvidence" />
      <div class="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <article class="panel min-w-0" :aria-label="t.events">
        <h3 class="mb-4 font-semibold">{{ t.events }}</h3>
        <div class="flex flex-wrap items-center gap-3">
          <button
            class="secondary"
            :disabled="cursor === 0"
            @click="seek(cursor - 1)"
          >
            {{ t.prev }}</button
          ><button class="primary" :disabled="maxSequence === 0" @click="play">
            {{ playing ? t.pauseReplay : t.play }}</button
          ><button
            class="secondary"
            :disabled="cursor >= maxSequence"
            @click="seek(cursor + 1)"
          >
            {{ t.next }}</button
          ><label class="ml-auto"
            >{{ t.speed
            }}<select :aria-label="t.speed" v-model.number="speed">
              <option :value="1">1x</option>
              <option :value="2">2x</option>
              <option :value="4">4x</option>
            </select></label
          >
        </div>
        <label class="mt-4"
          >{{ t.position }}: {{ cursor }} / {{ maxSequence
          }}<input
            type="range"
            min="0"
            :max="maxSequence"
            :value="cursor"
            @input="seek(Number(($event.target as HTMLInputElement).value))"
        /></label>
        <label class="mt-4 block text-sm">{{ lang === 'zh' ? '事件范围' : 'Event scope' }}<select v-model="eventScope"><option value="key">{{ lang === 'zh' ? '关键事件（行动结果、状态变化与运行状态）' : 'Key events (outcomes, changes and lifecycle)' }}</option><option value="all">{{ lang === 'zh' ? '全部事件（含观察、决策和工具查询）' : 'All events (including observations, decisions and queries)' }}</option></select></label>
        <p class="mt-2 text-xs text-slate-500">{{ lang === 'zh' ? '列表筛选不改变回放位置；上一事件、下一事件仍按原始事件顺序浏览。' : 'Filtering does not change the playback position. Previous/next still follow the original event order.' }}</p>
        <div class="mt-4 grid max-h-96 gap-2 overflow-auto" :aria-label="lang === 'zh' ? '事件列表' : 'Event list'">
          <button
            v-for="event in timelineEvents"
            :key="event.sequence"
            class="rounded-lg border px-3 py-3 text-left text-sm"
            :aria-pressed="event.sequence === cursor"
            :class="
              event.sequence === cursor
                ? 'border-blue-600 bg-blue-50'
                : 'border-slate-200'
            "
            @click="seek(event.sequence)"
          >
            <span class="flex flex-wrap items-center gap-2 font-medium"><span>#{{ event.sequence }} {{ eventDescriptions.get(event.sequence)?.title }}</span><span class="text-xs font-normal text-slate-500">{{ lang === 'zh' ? '模拟时间' : 'Simulation time' }} {{ event.simulationTime }} · {{ eventDescriptions.get(event.sequence)?.actor }}</span></span>
            <span class="mt-1 block break-words text-xs text-slate-600">{{ eventDescriptions.get(event.sequence)?.summary }}</span>
          </button>
          <p v-if="!timelineEvents.length" class="text-sm text-slate-500">{{ lang === 'zh' ? '当前筛选下暂无事件。' : 'No events match this filter.' }}</p>
        </div>
        <div v-if="latest" ref="eventDetailsTarget" class="mt-4">
          <EventDetails data-testid="selected-event-details" :event="latest" :context="eventContext" :lang="lang"
            :frozen-rules="workbench?.runId === latest.runId ? workbench?.frozenRules : undefined" />
          <CausalTrace :run-id="selected" :sequence="latest.sequence" :lang="lang" @event="showCausalEvent" />
          <section v-if="inheritedFrame" class="space-y-2 rounded bg-slate-50 p-3 text-sm"
            :aria-label="lang === 'zh' ? '授权祖先快照' : 'Authorized ancestor snapshot'">
            <h4 class="font-semibold">{{ lang === 'zh' ? '授权祖先快照' : 'Authorized ancestor snapshot' }} #{{ inheritedFrame.point.sequence }}</h4>
            <p>T{{ inheritedFrame.state.simulationTime }} · {{ t.version }} {{ inheritedFrame.state.version }}</p>
            <details><summary>{{ lang === 'zh' ? '可见对象和关系' : 'Visible objects and relations' }}</summary>
              <pre class="max-h-60 overflow-auto">{{ JSON.stringify({ entities: inheritedFrame.state.entities, relations: inheritedFrame.state.relations }, null, 2) }}</pre>
            </details>
          </section>
        </div>
      </article>
        <aside class="panel min-w-0 self-start xl:max-h-[780px] xl:overflow-auto" :aria-label="t.agents">
          <h3 class="mb-4 font-semibold">{{ t.agents }}</h3>
          <article
            v-for="agent in agents"
            :key="agent.id"
            class="mb-5 border-b border-slate-100 pb-4"
          >
            <h4 class="font-medium">{{ agentDisplayName(agent, lang) }}</h4>
            <span class="text-xs text-amber-700">{{
              modelModeLabel([...shownEvents]
                .reverse()
                .find(
                  (e) =>
                    e.agentId === agent.id && e.eventType === "AGENT_STARTED",
                )?.payload.modelMode, lang)
            }}</span>
            <p class="my-2 text-xs text-slate-500">{{ agentGoalDescription(agent.goal, lang) }}</p>
            <details v-if="agentDisplayName(agent, lang) !== agent.name || agentGoalDescription(agent.goal, lang) !== agent.goal" class="mb-3 text-xs text-slate-500"><summary class="cursor-pointer">{{ lang === 'zh' ? '原始名称与任务目标' : 'Original name and goal' }}</summary><p class="mt-2 break-words">{{ agent.name }}</p><p class="mt-1 whitespace-pre-wrap break-words">{{ agent.goal }}</p></details>
            <details
              v-for="event in shownEvents
                .filter(
                  (e) =>
                    e.agentId === agent.id &&
                    [
                      'AGENT_OBSERVATION',
                      'AGENT_DECISION',
                      'AGENT_TOOL_CALL',
                      'ACTION_ACCEPTED',
                      'ACTION_REJECTED',
                    ].includes(e.eventType),
                )
                .slice(-5)"
              :key="event.sequence"
              class="my-2"
            >
              <summary
                class="cursor-pointer text-xs"
                :class="
                  event.eventType === 'ACTION_REJECTED'
                    ? 'text-red-700'
                    : 'text-slate-700'
                "
              >
                #{{ event.sequence }} {{ eventDescriptions.get(event.sequence)?.title }}
              </summary>
              <EventDetails class="mt-2" :event="event" :context="eventContext" :lang="lang"
                :frozen-rules="workbench?.runId === event.runId ? workbench?.frozenRules : undefined" />
            </details>
          </article>
        </aside>
      </div>
      <div class="grid gap-5 lg:grid-cols-2">
        <form v-if="!readOnly" class="panel grid gap-4" @submit.prevent="fork">
          <h3 class="font-semibold">{{ t.branch }}</h3>
          <label
            >{{ t.label
            }}<input v-model="label" required maxlength="100" /></label
          ><button class="primary" :disabled="busy">
            {{ t.fork }} #{{ cursor }}
          </button>
        </form>
        <form class="panel grid gap-4" @submit.prevent="compare">
          <label
            >{{ t.other
            }}<select :aria-label="t.other" v-model="other" required>
              <option
                v-for="run in runs.filter((r) => r.id !== selected)"
                :key="run.id"
                :value="run.id"
              >
                {{ branchLabels[run.id] ?? run.id.slice(0, 8) }} ·
                {{ runStatus(run) }}
              </option>
            </select></label
          ><button class="primary" :disabled="busy || !other">
            {{ t.compare }}
          </button>
        </form>
      </div>
      <ObjectActions v-if="info.status === 'PAUSED' && live && actionCatalog?.agents"
        :catalog="actionCatalog" :agents="agents" :lang="lang" :busy="busy" :target-id="selectedEntity?.id" @submit="executeObjectAction" />
      <form
        v-if="info.status === 'PAUSED' && live && !actionCatalog?.agents"
        class="panel grid gap-4"
        @submit.prevent="intervene"
      >
        <h3 class="font-semibold">{{ t.intervention }}</h3>
        <div class="grid gap-4 md:grid-cols-3">
          <label
            >{{ t.actor
            }}<select
              v-model="intervention.agentId"
              :aria-label="t.actor"
              @change="intervention.actionType = allowed[0] ?? ''"
            >
              <option v-for="agent in agents" :key="agent.id" :value="agent.id">
                {{ agentDisplayName(agent, lang) }}
              </option>
            </select></label
          ><label
            >{{ t.action
            }}<select :aria-label="t.action" v-model="intervention.actionType">
              <option v-for="action in allowed" :key="action">
                {{ action }}
              </option>
            </select></label
          ><label
            >{{ t.target }}<input v-model="intervention.targetId"
          /></label>
        </div>
        <label
          >{{ t.params
          }}<textarea
            v-model="intervention.parameters"
            rows="3"
            required
          /></label
        ><button class="secondary justify-self-start" :disabled="busy">
          {{ t.submit }}
        </button>
      </form>
      <Comparison v-if="comparison" :result="comparison" :lang="lang" />
    </template>
  </section>
  <Teleport to="body">
    <div v-if="deletionId !== null" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-5" @click.self="closeDeletion">
      <div ref="dialog" role="dialog" aria-modal="true" aria-labelledby="run-delete-title" aria-describedby="run-delete-description" class="panel w-full max-w-md" @keydown="dialogKeydown">
        <h2 id="run-delete-title" class="text-lg font-semibold">{{ t.confirm }}</h2>
        <p class="mt-3 break-all font-mono text-xs">{{ branchLabels[deletionId] ?? deletionId }}</p>
        <p id="run-delete-description" class="mt-3 text-sm text-slate-600">{{ t.deleteHelp }}</p>
        <p v-if="deletionError" role="alert" class="mt-3">{{ deletionError }}</p>
        <div class="mt-6 flex justify-end gap-3">
          <button class="secondary text-red-700" :disabled="busy" @click="deleteRun">{{ t.confirm }}</button>
          <button ref="cancelButton" class="secondary" :disabled="busy" @click="closeDeletion">{{ t.cancel }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.wb-fork { margin-top: 8px; }
.wb-record :deep(dl) { grid-template-columns: minmax(0, 1fr); }
.wb-fork input { display: block; width: 100%; padding: 4px; color: #e5edf7; background: #19293d; border: 1px solid #506785; }
.wb-status { display: inline-block; padding: 2px 6px; border-radius: 4px; background: #203148; color: #d3e2f5; white-space: nowrap; }
.wb-run { color: #96e7c4; }
.wb-attention { color: #ffd599; }
.wb-error { border: 1px solid #855555; border-radius: 6px; background: #321f29; padding: 6px 10px; overflow-wrap: anywhere; }
.wb-stack { display: grid; gap: 12px; }
.wb-eyebrow { color: #9db0c9; font-size: 12px; margin-bottom: 4px; }
.wb-strong { font-size: 15px; font-weight: 650; }
.wb-muted { color: #a1b2c6; }
.wb-clamp { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden; }
.wb-full { margin-block: 6px; overflow-wrap: anywhere; white-space: pre-line; }
.wb-details { padding: 7px 0; border-top: 1px solid #354b66; }
.wb-details > summary { color: #b8d4fd; cursor: pointer; }
.wb-branches { display: grid; gap: 5px; }
.wb-branches button { text-align: left; overflow-wrap: anywhere; }
.wb-branches li { padding-bottom: 6px; border-bottom: 1px solid #304158; }
.wb-branch-meta, .wb-branch-ids { margin-top: 3px; color: #a1b2c6; font-size: 11px; overflow-wrap: anywhere; }
.wb-canvas-title { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; padding: 8px 10px; background: #131d2b; border-bottom: 1px solid #2d4159; }
.wb-canvas-title h3, .wb-timeline-tools h3 { font-weight: 650; margin-right: 4px; }
.wb-placeholder { flex: 1; display: grid; place-items: center; text-align: center; padding: 12px; color: #a1b2c6; }
.wb-return-live { margin-left: auto; }
.wb-graph-fill { flex: 1; min-height: 0; }
.wb-field { display: grid; gap: 3px; }
.wb-event-link { text-align: left; }
.wb-timeline-tools { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.wb-slider { display: flex; flex: 1; align-items: center; gap: 6px; white-space: nowrap; }
.wb-slider input { min-width: 45px; margin: 0; padding: 0; border: 0; accent-color: #77b2ff; }
.wb-event-coordinate { color: #a7c9f9; font-size: 11px; font-variant-numeric: tabular-nums; }
</style>
