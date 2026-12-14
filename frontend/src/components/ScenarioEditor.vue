<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api";
import { useWorkspaceStore } from "../stores/workspace";
import {
  editableDraft,
  freePosition,
  validPositions,
  starterDraft,
  validCode,
  type ParameterSchema,
  type Draft,
  type LayoutNode,
} from "../scenario";
import type { Lang, Run } from "../types";
import MapCanvas from "./MapCanvas.vue";
import FlowCanvas from "./FlowCanvas.vue";
import Graph from "./Graph.vue";
const props = defineProps<{ lang: Lang }>();
const tr = (a: string, b: string) => (props.lang === "zh" ? a : b);
const steps = computed(() =>
  props.lang === "zh"
    ? [
        "基础数据",
        "对象 Action",
        "事件与规则",
        "智能体",
        "推演目标",
        "可视化配置",
        "确认并创建",
      ]
    : [
        "Initial data",
        "Actions",
        "Events & rules",
        "Agents",
        "Objective",
        "Visualization",
        "Confirm",
      ],
);
const route = useRoute(),
  router = useRouter(),
  workspace = useWorkspaceStore();
const step = ref(0),
  draft = ref<Draft>(),
  original = ref<Draft>(),
  selected = ref(""),
  ruleIndex = ref(0),
  agentIndex = ref(0),
  actionIndex = ref(0);
const error = ref(""),
  notice = ref(""),
  busy = ref(false),
  field = ref(""),
  fieldType = ref("STRING"),
  source = ref("template"),
  advanced = ref(""),
  confirmed = ref(false),
  preview = ref(false);
const eventValue = ref(""),
  trialActor = ref(""),
  trialParams = ref("{}");
const visibleWorld = computed(() => {
  const w = draft.value?.world;
  if (!w) return;
  const ids = new Set(
    draft.value?.agents.find((a) => a.runtime?.role === "MASTER")
      ?.visibleEntityIds,
  );
  return {
    ...w,
    entities: w.entities.filter((e) => ids.has(e.id)),
    relations: w.relations.filter(
      (r) => ids.has(r.sourceId) && ids.has(r.targetId),
    ),
  };
});
const objectType = ref(""),
  relationType = ref(""),
  parameter = ref(""),
  parameterType = ref("string");
const schema = computed(
  () => action.value?.parametersSchema as ParameterSchema | undefined,
);
const initialActions = computed(() => {
  const d = draft.value;
  const target = d?.world.entities.find((e) => e.id === d.initial.targetId);
  return (
    d?.world.ontology.types.find((t) => t.type === target?.type)?.actions ?? []
  );
});
function canReplace() {
  return (
    !draft.value ||
    JSON.stringify(original.value) === JSON.stringify(draft.value) ||
    window.confirm(
      tr("将丢弃当前草稿的未保存修改，是否继续？", "Discard unsaved changes?"),
    )
  );
}
function start() {
  if (!canReplace()) return;
  load(starterDraft(props.lang));
  source.value = "new";
}
function addType(kind: "entity" | "relation") {
  const d = draft.value!;
  const input = kind === "entity" ? objectType : relationType;
  const code = input.value.trim();
  if (
    !validCode(code) ||
    [...d.world.entityTypes, ...d.world.relationTypes].includes(code)
  ) {
    error.value = tr("类型编码无效或重复", "Invalid or duplicate type code");
    return;
  }
  if (kind === "entity") {
    d.world.entityTypes.push(code);
    d.world.ontology.types.push({
      type: code,
      targetKind: "ENTITY",
      properties: [],
      actions: [],
    });
    createObject(code);
  } else d.world.relationTypes.push(code);
  input.value = "";
}
function switchType(event: Event) {
  const select = event.target as HTMLSelectElement;
  const e = entity.value!;
  if (
    Object.keys(e.properties).length &&
    !window.confirm(
      tr(
        "切换类型会清空当前属性与字段绑定，请重新核对初始事件和规则。继续？",
        "Switching clears fields and bindings. Review the initial event and rules. Continue?",
      ),
    )
  ) {
    select.value = e.type;
    return;
  }
  e.properties = {};
  e.type = select.value;
  if (binding.value)
    Object.assign(binding.value, {
      stateField: "",
      labelField: "",
      unitField: "",
      colors: {},
    });
  actionIndex.value = 0;
}
function removeRelation(id: string) {
  const d = draft.value!;
  d.world.relations = d.world.relations.filter((r) => r.id !== id);
  d.layout.edges = d.layout.edges.filter((r) => r.id !== id);
  if(d.layout.geo)d.layout.geo.routes=d.layout.geo.routes.filter(x=>x!==id);
}
function removeObject() {
  const d = draft.value!,
    id = selected.value;
  if (d.world.entities.length <= 1 || id === d.initial.targetId) {
    error.value = tr(
      "至少保留一个对象。删除初始事件目标前，请先在事件与规则中更换目标。",
      "Keep one object and reassign the initial target before deleting it.",
    );
    return;
  }
  const omit = (ids: string[]) => ids.filter((x) => x !== id);
  d.world.entities = d.world.entities.filter((x) => x.id !== id);
  for (const r of d.world.relations)
    if (r.sourceId === id || r.targetId === id) removeRelation(r.id);
  for (const a of d.agents) a.visibleEntityIds = omit(a.visibleEntityIds!);
  for (const r of d.rules) {
    r.grant.visibleEntityIds = omit(r.grant.visibleEntityIds);
    if (r.agentRequest) r.agentRequest.scopeIds = omit(r.agentRequest.scopeIds);
  }
  d.evaluation.subjectIds = omit(d.evaluation.subjectIds);
  if(d.layout.geo)for(const [key,value] of Object.entries(d.layout.geo.sites))if(key===id||value===id)delete d.layout.geo.sites[key];
  d.layout.nodes = d.layout.nodes.filter((x) => x.id !== id);
  if (!d.layout.nodes.length) d.layout.defaultCanvas = "graph";
  pick(d.world.entities[0].id);
  notice.value = tr(
    "已同步移除关联关系、授权、评价范围和布局引用，请核对表达式并校验配置。",
    "Removed links, grants, evaluation and layout references. Review expressions and validate.",
  );
}
function addParameter() {
  const s = schema.value!,
    code = parameter.value.trim();
  if (
    !validCode(code) ||
    code.length > 50 ||
    code in s.properties ||
    Object.keys(s.properties).length >= 10
  ) {
    error.value = tr(
      "参数编码无效、重复或超过 10 项",
      "Invalid name, duplicate or more than 10 parameters",
    );
    return;
  }
  s.properties[code] = { type: parameterType.value };
  s.required ??= [];
  parameter.value = "";
}
function removeParameter(k: string) {
  const s = schema.value!;
  delete s.properties[k];
  s.required = s.required?.filter((x) => x !== k) ?? [];
  delete action.value!.program!.parameterOptions[k];
  notice.value = tr(
    "请核对条件、效果和事件中的参数引用。",
    "Review parameter references in conditions, effects and events.",
  );
}
function addRule() {
  const d = draft.value!,
    a = action.value?.actionType ?? "";
  d.rules.push({
    name: tr("新规则", "New rule") + " " + (d.rules.length + 1),
    scope: "WORLD",
    priority: 1,
    enabled: false,
    trigger: {
      eventType: "PROPERTY_CHANGED",
      objectType: entity.value!.type,
      property: type.value?.properties[0]?.code ?? "",
    },
    conditionExpression: "true",
    grant: {
      visibleEntityIds: [selected.value],
      allowedActions: a ? [a] : [],
      targetTypes: [entity.value!.type],
    },
    actions: [
      {
        actionType: a,
        targetType: entity.value!.type,
        targetExpression: "[event.objectId]",
        delayExpression: "1",
        parameterExpressions: {},
      },
    ],
  });
  ruleIndex.value = d.rules.length - 1;
}
function addRole() {
  const d = draft.value!,
    id = "role_" + newId().slice(0, 8);
  const name = tr("新角色", "New role");
  d.agents.push({
    id,
    name,
    goal: d.evaluation.objective,
    modelId: "local",
    maxDecisions: 3,
    visibleEntityIds: [],
    allowedActions: [],
    runtime: { toolName: id, description: name, role: "ACTION", tools: [] },
  });
  agentIndex.value = d.agents.length - 1;
}
function addMetric() {
  const e = draft.value!.evaluation;
  e.definitions.push({
    id: "metric_" + newId().slice(0, 8),
    revision: 0,
    name: tr("新指标", "New metric") + " " + (e.definitions.length + 1),
    entityType: entity.value!.type,
    aggregate: "COUNT",
    observation: "SNAPSHOT",
    filterField: "",
    filterValue: "",
    direction: "MAX",
    unit: "objects",
    scale: 0,
    missingPolicy: "UNKNOWN",
  });
}
function removeMetric(id: string) {
  const e = draft.value!.evaluation;
  e.definitions = e.definitions.filter((m) => m.id !== id);
  e.criteria = e.criteria.filter((c) => c.metricId !== id);
}
function setParams(target: Record<string, unknown>, event: Event) {
  const input = event.target as HTMLInputElement;
  try {
    const obj = JSON.parse(input.value);
    if (
      !obj ||
      typeof obj !== "object" ||
      Array.isArray(obj) ||
      Object.keys(obj).some((k) => !validCode(k))
    )
      throw Error();
    for (const k of Object.keys(target)) delete target[k];
    Object.assign(target, obj);
    error.value = "";
  } catch {
    input.value = JSON.stringify(target);
    error.value = tr(
      "参数必须是 JSON 对象，已恢复原值",
      "Expected a JSON object. Previous parameters restored.",
    );
  }
}

function addRelation() {
  const d = draft.value;
  if (!d) return;
  const edge = {
    id: newId(),
    sourceId: selected.value,
    targetId:
      d.world.entities.find((e) => e.id !== selected.value)?.id ??
      selected.value,
    relationType: d.world.relationTypes[0],
    enabled: true,
    evidence: "FACT",
    properties: {},
  };
  d.world.relations.push(edge);
}
function copyRule() {
  if (!rule.value || !draft.value) return;
  const copy = JSON.parse(JSON.stringify(rule.value));
  copy.name += " · " + tr("副本", "Copy");
  draft.value.rules.push(copy);
  ruleIndex.value = draft.value.rules.length - 1;
}
function rulePreview() {
  return perform(async () => {
    const plans = await api<unknown[]>("/setups/rule-preview", "POST", {
      draft: draft.value,
      index: ruleIndex.value,
      event: { objectId: selected.value, newValue: eventValue.value },
    });
    notice.value = plans.length
      ? JSON.stringify(plans)
      : tr("当前事件没有匹配目标", "No matching targets");
  });
}
function propose() {
  return perform(async () => {
    const plan = await api<{
      issues: string[];
      origin: string;
      schemes: string[];
      subjects: { name: string }[];
      tick?: number;
      observations: { kind: string; expectedState?: string }[];
    }>("/setups/objective", "POST", draft.value);
    notice.value = plan.issues.length
      ? tr("需补充或手工确认评价条件", "Review evaluation conditions") +
        " · " +
        plan.issues.join(" / ")
      : [
          plan.origin === "CONFIGURED"
            ? tr(
                "根据已配置方案及指标建议，请核对",
                "Suggested from configured schemes and metrics. Please review.",
              )
            : "",
          plan.schemes?.join(" · "),
          plan.subjects.map((x) => x.name).join(" · "),
          plan.tick != null ? "T" + plan.tick : "",
          plan.observations.map((m) => m.expectedState || m.kind).join(" · "),
        ]
          .filter(Boolean)
          .join(" / ");
  });
}
const entity = computed(() =>
  draft.value?.world.entities.find((e) => e.id === selected.value),
);
const type = computed(() =>
  draft.value?.world.ontology.types.find((t) => t.type === entity.value?.type),
);
const action = computed(() => type.value?.actions[actionIndex.value]);
const rule = computed(() => draft.value?.rules[ruleIndex.value]);
const agent = computed(() => draft.value?.agents[agentIndex.value]);
const binding = computed(() =>
  draft.value?.layout.nodes.find((n) => n.id === selected.value),
);
const actions = computed(
  () =>
    draft.value?.world.ontology.types.flatMap((t) =>
      t.actions.map((a) => a.actionType),
    ) ?? [],
);
const changes = computed(
  () =>
    draft.value?.world.entities.flatMap((e) =>
      Object.entries(e.properties).flatMap(([k, v]) => {
        const before = original.value?.world.entities.find((i) => i.id === e.id)
          ?.properties[k];
        return JSON.stringify(before) === JSON.stringify(v)
          ? []
          : [e.name + " · " + k + "  " + (before ?? "—") + " → " + v];
      }),
    ) ?? [],
);
const newId = () => crypto.randomUUID();
let key = crypto.randomUUID();
watch(
  draft,
  () => {
    key = crypto.randomUUID();
    notice.value = "";
    error.value = "";
    confirmed.value = false;
  },
  { deep: true, flush: "sync" },
);
watch(selected, () => (actionIndex.value = 0));
function pick(id: string) {
  selected.value = id;
}
function load(data: Draft) {
  if (!editableDraft(data))
    throw Error(
      tr(
        "无效或不安全的配置，请检查草稿结构",
        "Invalid or unsafe configuration",
      ),
    );
  trialParams.value = "{}";
  eventValue.value = "";
  preview.value = false;
  field.value = objectType.value = relationType.value = parameter.value = "";
  trialActor.value = data.actor;
  original.value = JSON.parse(JSON.stringify(data));
  draft.value = data;
  selected.value = data.world.entities[0].id;
  step.value = ruleIndex.value = agentIndex.value = actionIndex.value = 0;
}
async function perform(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  error.value = notice.value = "";
  try {
    await fn();
  } catch (e) {
    error.value = String(e);
    if (step.value === 6 || fn === preflight) step.value = issueStep(error.value);
  } finally {
    busy.value = false;
  }
}
function reset(key="") {
  if (!canReplace()) return;
  return perform(async () => {
    load(await api<Draft>("/setups/template"+key));
    source.value = "template";
  });
}
onMounted(() => {
  const copy = route.query.copy;
  if (typeof copy === "string") {
    source.value = copy;
    void perform(async () =>
      load(await api<Draft>("/setups/" + encodeURIComponent(copy) + "/copy")),
    );
  } else void reset();
});
function addField() {
  const code = field.value.trim();
  if (
    !type.value ||
    !entity.value ||
    !/^[a-zA-Z][a-zA-Z0-9_]{0,62}$/.test(code) ||
    ["constructor", "prototype", "__proto__"].includes(code) ||
    type.value.properties.some((p) => p.code === code)
  ) {
    error.value = tr("属性编码无效或重复", "Invalid or duplicate property");
    return;
  }
  type.value.properties.push({
    code,
    dataType: fieldType.value,
    mutable: true,
    required: false,
  });
  entity.value.properties[code] =
    fieldType.value === "STRING"
      ? ""
      : fieldType.value === "BOOLEAN"
        ? false
        : 0;
  field.value = "";
}
function createObject(code: string) {
  const d = draft.value;
  if (!d || !type.value) return;
  const id = "item_" + crypto.randomUUID().slice(0, 8);
  d.world.entities.push({
    id,
    name: id,
    type: code,
    properties: {},
  });
  d.agents
    .find((a) => a.runtime?.role === "MASTER")
    ?.visibleEntityIds?.push(id);
  pick(id);
}
function addAction() {
  if (!type.value) return;
  const code = "ACTION_" + crypto.randomUUID().slice(0, 6).toUpperCase();
  type.value.actions.push({
    actionType: code,
    nameZh: code,
    nameEn: code,
    description: code,
    preconditions: [],
    effect: "CUSTOM",
    parametersSchema: {
      type: "object",
      properties: {},
      required: [],
      additionalProperties: false,
    },
    program: {
      version: 1,
      conditions: [],
      operations: [
        {
          op: "SET_PROPERTY",
          arguments: {
            object: "target.id",
            property: "'" + type.value.properties[0]?.code + "'",
            value: "''",
          },
        },
      ],
      parameterOptions: {},
    },
  });
  actionIndex.value = type.value.actions.length - 1;
}
function trial() {
  return perform(async () => {
    const d = draft.value;
    if (!d || !action.value) return;
    const result = await api<{
      accepted: boolean;
      message: string;
      state: Draft["world"];
    }>("/setups/trial", "POST", {
      draft: d,
      actor: trialActor.value,
      decision: {
        ...d.initial,
        actionType: action.value.actionType,
        targetId: selected.value,
        parameters: JSON.parse(trialParams.value),
      },
    });
    const values = result.state.entities.find(
      (e) => e.id === selected.value,
    )?.properties;
    notice.value = result.accepted
      ? tr("试算通过 · ", "Preview accepted · ") + JSON.stringify(values)
      : tr("试算拒绝 · ", "Preview rejected · ") + result.message;
  });
}
const stateKey = ref("");
function addColor() {
  const name = stateKey.value.trim();
  if (
    !binding.value ||
    !name ||
    name in binding.value.colors ||
    Object.keys(binding.value.colors).length >= 64
  ) {
    error.value = tr(
      "请填写不重复的状态值，最多 64 项",
      "Enter a unique state, up to 64 values.",
    );
    return;
  }
  binding.value.colors[name] = "#2563eb";
  stateKey.value = "";
}
function unbind() {
  const d = draft.value!;
  d.layout.nodes = d.layout.nodes.filter((n) => n.id !== selected.value);
  const ids = new Set(
    d.world.relations
      .filter((r) => [r.sourceId, r.targetId].includes(selected.value))
      .map((r) => r.id),
  );
  d.layout.edges = d.layout.edges.filter((e) => !ids.has(e.id));
  if (!d.layout.nodes.length) d.layout.defaultCanvas = "graph";
}
// 创建事务分配修订 ID，提交前仅比较已载入的基准与待发布定义。
function revisionDelta(before: unknown, after: object) {
  if (!before) return tr("新增", "New");
  const fields = Object.keys(after).filter(k =>
    JSON.stringify(Reflect.get(before as object, k)) !== JSON.stringify(Reflect.get(after, k)));
  return fields.length ? tr("已修改", "Modified") + " · " + fields.join(", ") : tr("定义未变", "Unchanged");
}
function actionDelta(owner: string, a: Draft["world"]["ontology"]["types"][number]["actions"][number]) {
  return revisionDelta(original.value?.world.ontology.types.find(t => t.type === owner)
    ?.actions.find(x => x.actionType === a.actionType), a);
}
function issueStep(message: string) {
  if (/layout|node|edge|geometry|flow.only|canvas|color|图元|画布/i.test(message)) return 5;
  if (/initial|trigger|delay|rule|规则|事件/i.test(message)) return 2;
  if (/agent|model|role|master|grant|authoriz|visibility|permission|智能体|授权/i.test(message)) return 3;
  if (/tick|evaluation|contract|criterion|criteria|scheme|metric|objective|observation|subject|评价|指标/i.test(message)) return 4;
  if (/action|precondition|parameter|effect|program|动作/i.test(message)) return 1;
  if (/ontology|property|world|entity|relation|type|对象|本体|属性/i.test(message)) return 0;
  return step.value;
}
function locateIssue() {
  if (!draft.value) return true;
  if (!validPositions(draft.value.layout.nodes)) {
    step.value = 5;
    return true;
  }
  if (
    !initialActions.value.some(
      (a) => a.actionType === draft.value?.initial.actionType,
    )
  ) {
    step.value = 2;
    error.value = tr(
      "请为初始事件选择目标对象已绑定的动作。",
      "Choose an initial action bound to the target.",
    );
    return true;
  }
  return false;
}
function validate() {
  if (locateIssue()) return;
  return perform(preflight);
}
async function preflight() {
    await api("/setups/validate", "POST", draft.value);
    notice.value = tr(
      "校验通过，未写入运行。",
      "Validated without persisting a run.",
    );
}
function create() {
  if (locateIssue()) return;
  return perform(async () => {
    const run = await api<Run>("/setups", "POST", draft.value, {
      "Idempotency-Key": key,
    });
    await workspace.reload();
    await router.push({ path: "/workbench", query: { run: run.id } });
  });
}
function bind() {
  const d = draft.value;
  if (!d || binding.value) return;
  const pos = freePosition(d.layout.nodes);
  if (!pos) {
    error.value = tr(
      "没有足够空位，请调整已有图元位置",
      "No free space. Reposition existing nodes.",
    );
    return;
  }
  const n: LayoutNode = {
    id: selected.value,
    ...pos,
    stateField: type.value?.properties[0]?.code ?? "",
    colors: {},
  };
  d.layout.nodes.push(n);
}
function apply() {
  try {
    const data = JSON.parse(advanced.value);
    load(data);
    advanced.value = "";
  } catch (e) {
    error.value = String(e);
  }
}
function download() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(draft.value, null, 2)], {
      type: "application/json",
    }),
  );
  a.download = "scenario.json";
  a.click();
  URL.revokeObjectURL(a.href);
}
function importDraft(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (file && canReplace())
    void perform(async () => {
      if (file.size > 500000) throw Error("500 KB");
      load(JSON.parse(await file.text()));
      source.value = file.name;
    });
}
</script>
<template>
  <section class="setup">
    <header>
      <div>
        <h2>{{ tr("推演配置", "Simulation setup") }}</h2>
        <small>{{
          tr("独立草稿 · 尚未运行", "Isolated draft · not running")
        }}</small>
      </div>
      <div class="row">
        <button class="secondary" :disabled="busy" @click="start">
          {{ tr("新建通用场景", "New scenario") }}
        </button>
        <button class="secondary" :disabled="busy" @click="reset()">
          {{ tr("使用设备故障模板", "Use continuity template") }}
        </button>
        <button class="secondary" :disabled="busy" @click="reset('/dispatch')">{{tr('跨区域调配 V3.0','Regional dispatch V3.0')}}</button>
        <label class="secondary file"
          >{{ tr("导入草稿", "Import draft")
          }}<input type="file" accept=".json" @change="importDraft"
        /></label>
        <button class="secondary" :disabled="!draft" @click="download">
          {{ tr("导出草稿", "Export draft") }}
        </button>
      </div>
    </header>
    <p role="alert" v-if="error" class="failure">{{ error }}</p>
    <fieldset v-if="draft" :disabled="busy">
      <nav>
        <button
          v-for="(name, i) in steps"
          :key="name"
          :aria-current="step === i ? 'step' : undefined"
          @click="
            step = i;
            notice = '';
            error = '';
          "
        >
          {{ i + 1 }} · {{ name }}
        </button>
      </nav>
      <div class="row meta">
        <input
          v-model="draft.world.name"
          :aria-label="tr('场景名称', 'Scenario name')"
        /><small
          >{{ draft.world.entities.length }} {{ tr("对象", "objects") }} ·
          {{ draft.world.relations.length }} {{ tr("关系", "links") }} ·
          {{ draft.rules.length }} {{ tr("规则", "rules") }}</small
        >
        <label v-if="[0, 1, 2, 5].includes(step)"
          >{{ tr("当前对象", "Current object")
          }}<select v-model="selected">
            <option v-for="e in draft.world.entities" :key="e.id" :value="e.id">
              {{ e.name }}
            </option>
          </select></label
        >
      </div>
      <div v-if="step === 0" class="split">
        <article>
          <h3>{{ tr("初始世界图谱", "Initial world") }}</h3>
          <Graph
            class="preview"
            :world="draft.world"
            :lang="lang"
            :highlight-id="selected"
            @select="pick"
          />
          <details>
            <summary>{{ tr("对象及关系", "Objects and relations") }}</summary>
            <button class="secondary" @click="createObject(entity!.type)">
              ＋ {{ tr("同类型对象", "Object of this type") }}
            </button>
            <button class="secondary" @click="removeObject">
              {{ tr("删除对象", "Delete object") }}
            </button>
            <small>{{
              tr(
                "删除时同步移除关联关系、授权及图元。",
                "Deletion also removes incident links, access and layout bindings.",
              )
            }}</small>
            <div class="row">
              <label
                >{{ tr("新对象类型", "New object type")
                }}<input v-model="objectType" /></label
              ><button class="secondary" @click="addType('entity')">
                {{ tr("新增类型并创建对象", "Create type and object") }}
              </button>
            </div>
            <div class="row">
              <label
                >{{ tr("新关系类型", "New relation type")
                }}<input v-model="relationType" /></label
              ><button class="secondary" @click="addType('relation')">
                {{ tr("新增关系类型", "Add relation type") }}
              </button>
            </div>
            <div class="row" v-for="r in draft.world.relations" :key="r.id">
              <input type="checkbox" v-model="r.enabled" :aria-label="r.id" />
              <select v-model="r.sourceId" aria-label="Source">
                <option v-for="e in draft.world.entities" :value="e.id">
                  {{ e.name }}
                </option>
              </select>
              <select v-model="r.relationType" aria-label="Relation">
                <option v-for="t in draft.world.relationTypes">{{ t }}</option>
              </select>
              <select v-model="r.targetId" aria-label="Target">
                <option v-for="e in draft.world.entities" :value="e.id">
                  {{ e.name }}
                </option>
              </select>
              <button class="secondary" @click="removeRelation(r.id)">
                {{ tr("删除关系", "Delete relation") }}
              </button>
            </div>
            <button
              class="secondary"
              :disabled="!draft.world.relationTypes.length"
              @click="addRelation"
            >
              ＋ {{ tr("关系", "Relation") }}
            </button>
          </details>
        </article>
        <article v-if="entity && type">
          <h3>{{ entity.name }} · {{ type.type }}</h3>
          <label
            >{{ tr("对象名称", "Object name") }}<input v-model="entity.name"
          /></label>
          <label
            >{{ tr("对象类型", "Object type")
            }}<select :value="entity.type" @change="switchType">
              <option v-for="t in draft.world.ontology.types">
                {{ t.type }}
              </option>
            </select></label
          >
          <div v-for="p in type.properties" :key="p.code">
            <label
              >{{ p.code }} <small>{{ p.dataType }}</small>
              <input
                v-if="p.dataType === 'BOOLEAN'"
                v-model="entity.properties[p.code]"
                type="checkbox" />
              <input
                v-else-if="['NUMBER', 'INTEGER'].includes(p.dataType)"
                :value="entity.properties[p.code]"
                type="number"
                :aria-label="p.code"
                @input="
                  ($event.target as HTMLInputElement).value === ''
                    ? delete entity.properties[p.code]
                    : (entity.properties[p.code] = (
                        $event.target as HTMLInputElement
                      ).valueAsNumber)
                " />
              <input
                v-else
                v-model="entity.properties[p.code]"
                :aria-label="p.code"
            /></label>
            <details>
              <summary>
                {{ tr("本体约束与引用", "Constraints and references") }}
              </summary>
              <select v-model="p.dataType" aria-label="Type">
                <option v-for="v in ['STRING', 'INTEGER', 'NUMBER', 'BOOLEAN']">
                  {{ v }}
                </option>
              </select>
              <label
                ><input type="checkbox" v-model="p.required" />{{
                  tr("必填", "Required")
                }}</label
              >
              <label
                ><input type="checkbox" v-model="p.mutable" />{{
                  tr("可变", "Mutable")
                }}</label
              >
              <label>CEL<input v-model="p.constraintExpression" /></label>
              <small
                v-if="
                  draft.layout.nodes.some((n) =>
                    [n.stateField, n.unitField, n.labelField].includes(p.code),
                  )
                "
                >{{ tr("布局引用", "Layout binding") }} ·
              </small>
              <small>{{
                [
                  ...draft.world.ontology.types.flatMap((t) => t.actions),
                  ...draft.rules,
                  ...draft.evaluation.definitions,
                ]
                  .filter((x) => JSON.stringify(x).includes(p.code))
                  .map((x) => ("actionType" in x ? x.actionType : x.name))
                  .join(" · ")
              }}</small>
            </details>
          </div>
          <div class="row">
            <input
              v-model="field"
              :placeholder="tr('新属性编码', 'New property code')"
              aria-label="Property code"
            /><select v-model="fieldType" aria-label="Data type">
              <option v-for="v in ['STRING', 'INTEGER', 'NUMBER', 'BOOLEAN']">
                {{ v }}
              </option></select
            ><button class="secondary" @click="addField">
              ＋ {{ tr("属性", "Field") }}
            </button>
          </div>
        </article>
      </div>
      <div v-else-if="step === 1" class="split narrow">
        <article>
          <h3>{{ type?.type }} · Action</h3>
          <button
            v-for="(a, i) in type?.actions"
            :aria-pressed="i === actionIndex"
            @click="actionIndex = i"
          >
            {{ lang === "zh" ? a.nameZh : a.nameEn }}</button><button
            @click="addAction"
          >
            ＋ Action
          </button>
        </article>
        <article v-if="action?.program">
          <h3>{{ action.actionType }}</h3>
          <label
            >{{ tr("动作名称", "Action name")
            }}<input v-if="lang === 'zh'" v-model="action.nameZh" /><input
              v-else
              v-model="action.nameEn"
          /></label>
          <label>{{ tr("动作说明", "Action description") }}<textarea v-model="action.description" /></label>
          <small v-if="type">{{ tr("修订草稿", "Draft revision") }} · {{ actionDelta(type.type, action) }}</small>
          <details v-if="schema">
            <summary>{{ tr("参数定义", "Parameters") }}</summary>
            <div v-for="(p, k) in schema.properties" :key="k">
              <div class="row">
                <strong>{{ k }} · {{ p.type }}</strong
                ><label
                  ><input
                    type="checkbox"
                    :checked="schema.required?.includes(k)"
                    @change="
                      schema.required = ($event.target as HTMLInputElement)
                        .checked
                        ? [...(schema.required ?? []), k]
                        : schema.required?.filter((x) => x !== k)
                    "
                  />{{ tr("必填", "Required") }} {{ k }}</label
                >
                <button class="secondary" @click="removeParameter(k)">
                  {{ tr("删除参数", "Delete parameter") }}
                </button>
              </div>
              <label
                >{{ tr("参数说明", "Description")
                }}<input v-model="p.description"
              /></label>
            </div>
            <div class="row">
              <label
                >{{ tr("参数编码", "Parameter code")
                }}<input v-model="parameter"
              /></label>
              <label
                >{{ tr("参数类型", "Parameter type")
                }}<select v-model="parameterType">
                  <option
                    v-for="t in ['string', 'boolean', 'integer', 'number']"
                  >
                    {{ t }}
                  </option>
                </select></label
              >
              <button class="secondary" @click="addParameter">
                {{ tr("新增参数", "Add parameter") }}
              </button>
            </div>
          </details>
          <label v-for="c in action.program.conditions"
            >{{ tr("执行条件", "Condition") }} · CEL<textarea
              v-model="c.expression" /><input
              :value="lang === 'zh' ? c.messageZh : c.messageEn"
              @input="
                c.messageZh = c.messageEn =
                  ($event.target as HTMLInputElement).value
              "
              :aria-label="tr('拒绝原因', 'Rejection reason')"
          /></label>
          <button
            class="secondary"
            @click="
              action.program.conditions.push({
                expression: 'true',
                messageEn: 'Condition failed',
                messageZh: '条件不满足',
              })
            "
          >
            ＋ {{ tr("条件", "Condition") }}
          </button>
          <div v-for="op in action.program.operations">
            <h3>{{ op.op }}</h3>
            <label v-for="(_, k) in op.arguments"
              >{{ k }}<input v-model="op.arguments[k]"
            /></label>
          </div>
          <label
            >{{ tr("试算身份", "Preview role")
            }}<select v-model="trialActor">
              <option v-for="a in draft.agents" :value="a.id">
                {{ a.name }}
              </option>
            </select></label
          >
          <label
            >{{ tr("试算参数", "Preview parameters")
            }}<input v-model="trialParams" /></label
          ><button class="primary" @click="trial">
            {{ tr("独立试算", "Dry run") }}
          </button>
        </article>
      </div>
      <div v-else-if="step === 2" class="split narrow">
        <article>
          <h3>T0 · {{ tr("初始事件", "Initial event") }}</h3>
          <label
            >{{ tr("目标", "Target")
            }}<select v-model="draft.initial.targetId">
              <option v-for="e in draft.world.entities" :value="e.id">
                {{ e.name }}
              </option>
            </select></label
          >
          <label
            >Action<select v-model="draft.initial.actionType">
              <option v-for="a in initialActions" :value="a.actionType">
                {{ a.actionType }}
              </option>
            </select></label
          >
          <label
            >{{ tr("初始执行人", "Initial actor")
            }}<select v-model="draft.actor">
              <option
                v-for="a in draft.agents.filter(
                  (a) => a.runtime?.role === 'MANUAL',
                )"
                :value="a.id"
              >
                {{ a.name }}
              </option>
            </select></label
          >
          <label
            >{{ tr("初始事件参数", "Initial parameters") }} · JSON<input
              :value="JSON.stringify(draft.initial.parameters)"
              @change="setParams(draft.initial.parameters, $event)"
          /></label>
          <label
            >{{ tr("事件原因", "Reason")
            }}<input v-model="draft.initial.reason"
          /></label>
          <button
            class="secondary"
            :disabled="draft.rules.length >= 16"
            @click="addRule"
          >
            {{ tr("新增规则", "Add rule") }}
          </button>
          <button
            v-for="(r, i) in draft.rules"
            :aria-pressed="ruleIndex === i"
            @click="ruleIndex = i"
          >
            {{ r.name }}</button><button class="secondary" @click="copyRule">
            {{ tr("复制为新规则", "Duplicate rule") }}
          </button>
        </article>
        <article v-if="rule">
          <label
            >{{ tr("规则名称", "Rule name")
            }}<input v-model="rule.name" /></label
          ><label
            ><input type="checkbox" v-model="rule.enabled" />{{
              tr("启用", "Enabled")
            }}</label
          >
          <button
            class="secondary"
            @click="
              draft.rules.splice(ruleIndex, 1);
              ruleIndex = 0;
            "
          >
            {{ tr("删除规则", "Delete rule") }}
          </button>
          <label
            >{{ tr("优先级", "Priority")
            }}<input type="number" v-model.number="rule.priority"
          /></label>
          <label
            >{{ tr("授权目标类型", "Allowed target types")
            }}<select multiple v-model="rule.grant.targetTypes">
              <option v-for="t in draft.world.entityTypes">{{ t }}</option>
            </select></label
          >
          <label
            >{{ tr("授权动作", "Allowed actions")
            }}<select multiple v-model="rule.grant.allowedActions">
              <option v-for="a in actions">{{ a }}</option>
            </select></label
          >
          <label
            >{{ tr("触发对象类型", "Trigger type")
            }}<select v-model="rule.trigger.objectType">
              <option v-for="t in draft.world.entityTypes">{{ t }}</option>
            </select></label
          >
          <label
            >{{ tr("属性", "Property")
            }}<input v-model="rule.trigger.property" /></label
          ><label
            >{{ tr("触发条件", "Trigger condition")
            }}<textarea v-model="rule.conditionExpression" />
          </label>
          <div v-for="a in rule.actions">
            <label
              >{{ tr("目标类型", "Target type")
              }}<select v-model="a.targetType">
                <option v-for="t in draft.world.entityTypes">{{ t }}</option>
              </select></label
            >
            <label v-if="a.parameterExpressions"
              >{{ tr("动作参数表达式", "Parameter expressions") }} · JSON<input
                :value="JSON.stringify(a.parameterExpressions)"
                @change="setParams(a.parameterExpressions, $event)"
            /></label>
            <label
              >Action<select v-model="a.actionType">
                <option v-for="v in actions">{{ v }}</option>
              </select></label
            ><label
              >{{ tr("目标选择", "Targets")
              }}<textarea v-model="a.targetExpression" /></label
            ><label
              >{{ tr("延迟（刻）", "Delay (ticks)")
              }}<input v-model="a.delayExpression"
            /></label>
          </div>
          <template v-if="rule.agentRequest"
            ><label
              >{{ tr("研判请求", "Reasoning request")
              }}<textarea v-model="rule.agentRequest.objective" /></label
            ><label
              >{{ tr("请求延迟", "Request delay")
              }}<input
                type="number"
                v-model.number="rule.agentRequest.delayTicks" /></label
          ></template>
          <label
            >{{ tr("规则可见对象", "Rule visibility")
            }}<select multiple v-model="rule.grant.visibleEntityIds">
              <option v-for="e in draft.world.entities" :value="e.id">
                {{ e.name }}
              </option>
            </select></label
          ><label
            >{{ tr("试算事件新值", "Preview event value")
            }}<input v-model="eventValue" /></label
          ><button class="secondary" @click="rulePreview">
            {{ tr("试算规则", "Preview rule") }}
          </button>
        </article>
      </div>
      <div v-else-if="step === 3" class="split narrow">
        <article>
          <fieldset v-if="draft.search?.policy">
            <legend>{{ tr("运行决策", "Run decisions") }}</legend>
            <label>{{tr("决策模式","Decision mode")}}
              <select v-model="draft.search.policy.mode" @change="draft.evaluation.mode = draft.search.policy.mode === 'MANUAL' ? 'COMPARE' : 'EVOLUTION'">
                <option value="AUTO">{{tr("智能体自主决策","Autonomous agents")}}</option>
                <option value="MANUAL">{{tr("人工干预","Manual intervention")}}</option>
                <option value="OBSERVE">{{tr("自然演化","Observe only")}}</option>
              </select>
            </label>
            <template v-if="draft.search.policy.mode==='AUTO'">
              <label>{{tr("决策目标","Decision priority")}}
                <select v-model="draft.search.policy.priority">
                  <option value="TOTAL">{{tr("综合损失最低","Lowest total loss")}}</option>
                  <option value="TIME">{{tr("恢复最快","Fastest recovery")}}</option>
                  <option value="PRICE">{{tr("直接费用最低","Lowest direct cost")}}</option>
                </select>
              </label>
              <p>{{draft.search.rateObject}} · {{draft.search.policy.field}} = {{draft.search.policy.trigger}} {{tr("时，按上述目标选择可行候选并执行一次。按实际状态核验","triggers a single feasible choice. Verify against")}} {{draft.search.policy.success}}。</p>
              <p>{{tr("本地确定性模型按所选目标排序。推演目标文本用于评价说明。","The local model uses this ranking. Objective text describes evaluation.")}}</p>
            </template>
            <p v-else>{{draft.search.policy.mode==='MANUAL'?tr("停机后可创建分支并手动执行行动。","Create branches and act manually."):tr("仅运行初始事件及规则，不接受干预。","Initial event and rules only.")}}</p>
          </fieldset>
          <h3>{{ tr("执行角色", "Roles") }}</h3>
          <button
            class="secondary"
            :disabled="draft.agents.length >= 20"
            @click="addRole"
          >
            {{ tr("新增角色", "Add role") }}
          </button>
          <button
            v-for="(a, i) in draft.agents"
            :aria-pressed="agentIndex === i"
            @click="agentIndex = i"
          >
            {{ a.name }} · {{ a.runtime?.role }}
          </button>
        </article>
        <article v-if="agent?.runtime">
          <label
            >{{ tr("角色名称", "Role name") }}<input v-model="agent.name"
          /></label>
          <label
            >{{ tr("角色类型", "Role type")
            }}<select v-model="agent.runtime.role">
              <option v-for="r in ['MASTER', 'QUERY', 'ACTION', 'MANUAL']">
                {{ r }}
              </option>
            </select></label
          >
          <label
            >{{ tr("工具名称", "Tool name")
            }}<input v-model="agent.runtime.toolName"
          /></label>
          <label
            >{{ tr("职责说明", "Description")
            }}<input v-model="agent.runtime.description"
          /></label>
          <button
            class="secondary"
            :disabled="
              agent.id === draft.actor || agent.runtime.role === 'MASTER'
            "
            @click="
              draft.agents.splice(agentIndex, 1);
              agentIndex = 0;
            "
          >
            {{ tr("删除角色", "Delete role") }}
          </button>
          <label
            >{{ tr("本地模型", "Local model")
            }}<select v-model="agent.modelId">
              <option value="local">
                {{ tr("确定性模拟", "Deterministic simulation") }}
              </option>
              <option
                v-for="m in workspace.models.filter(
                  (m) => m.baseUrl === 'mock://local',
                )"
                :value="m.id"
              >
                {{ m.name }}
              </option>
            </select></label
          >
          <label
            >{{ tr("任务描述", "Role task") }}<textarea v-model="agent.goal" />
          </label>
          <label
            >{{ tr("决策上限", "Decision limit")
            }}<input type="number" v-model.number="agent.maxDecisions"
          /></label>
          <h3>{{ tr("可见对象", "Visible objects") }}</h3>
          <div class="row">
            <label v-for="e in draft.world.entities"
              ><input
                type="checkbox"
                :value="e.id"
                v-model="agent.visibleEntityIds"
              />{{ e.name }}</label
            >
          </div>
          <h3>Action</h3>
          <div class="row">
            <label v-for="a in actions"
              ><input
                type="checkbox"
                :value="a"
                v-model="agent.allowedActions"
              />{{ a }}</label
            >
          </div>
          <label
            >{{
              tr(
                "工具或委派（逗号分隔）",
                "Tools or delegates (comma-separated)",
              )
            }}<input
              :value="agent.runtime.tools.join(',')"
              @change="
                agent.runtime.tools = ($event.target as HTMLInputElement).value
                  .split(',')
                  .map((s) => s.trim())
                  .filter(Boolean)
              "
          /></label>
        </article>
      </div>
      <div v-else-if="step === 4" class="split">
        <article>
          <h3>{{ tr("自然语言业务问题", "Business question") }}</h3>
          <label
            >{{ tr("推演目标", "Objective")
            }}<textarea v-model="draft.evaluation.objective" /></label
          ><button class="secondary" @click="propose">
            {{ tr("解析目标草案", "Interpret objective") }}
          </button>
          <label
            >{{ tr("评价模式", "Evaluation mode")
            }}<select v-model="draft.evaluation.mode">
              <option value="COMPARE">{{ tr("方案比较", "Compare") }}</option>
              <option value="EVOLUTION">
                {{ tr("演化推演", "Evolution") }}
              </option>
              <option value="ANALYSIS">{{ tr("研判分析", "Analysis") }}</option>
            </select></label
          >
          <label
            >{{ tr("范围选择", "Scope selection")
            }}<select
              v-model="draft.evaluation.scope"
              @change="draft.evaluation.subjectIds = []"
            >
              <option value="SELECTED_OBJECTS">
                {{ tr("指定对象", "Selected objects") }}
              </option>
              <option value="AUTHORIZED_TYPES">
                {{ tr("授权类型", "Authorized types") }}
              </option>
            </select></label
          >
          <div v-if="draft.evaluation.mode === 'COMPARE'">
            <label v-for="(_, i) in draft.evaluation.schemes"
              >{{ tr("方案", "Scheme") }} {{ i + 1
              }}<input v-model="draft.evaluation.schemes[i]" />
              <button
                class="secondary"
                @click="draft.evaluation.schemes.splice(i, 1)"
              >
                {{ tr("删除方案", "Remove scheme") }}
              </button></label
            >
            <button
              class="secondary"
              :disabled="draft.evaluation.schemes.length >= 8"
              @click="draft.evaluation.schemes.push('')"
            >
              {{ tr("新增方案", "Add scheme") }}
            </button>
          </div>
          <label
            >{{ tr("观察时点", "Observation tick")
            }}<input
              type="number"
              min="1"
              v-model.number="draft.evaluation.tick"
          /></label>
          <label
            >{{ tr("评价范围", "Scope")
            }}<select
              multiple
              :disabled="draft.evaluation.scope !== 'SELECTED_OBJECTS'"
              v-model="draft.evaluation.subjectIds"
            >
              <option v-for="e in draft.world.entities" :value="e.id">
                {{ e.name }}
              </option>
            </select></label
          >
        </article>
        <article>
          <h3>{{ tr("评价契约", "Evaluation contract") }}</h3>
          <div
            v-for="(m, i) in draft.evaluation.definitions"
            :key="m.id"
            class="metric"
          >
            <strong>{{ m.name }} · {{ m.observation }}</strong>
            <div class="row">
              <label
                >{{ tr("指标名称", "Metric name") }}<input v-model="m.name"
              /></label>
              <label
                >{{ tr("统计类型", "Subject type")
                }}<select v-model="m.entityType">
                  <option v-for="t in draft.world.entityTypes">{{ t }}</option>
                </select></label
              >
              <label>{{ tr("单位", "Unit") }}<input v-model="m.unit" /></label>
            </div>
            <div class="row">
              <label
                >{{ tr("观察方式", "Observation")
                }}<select v-model="m.observation">
                  <option
                    v-for="v in ['SNAPSHOT', 'EVER', 'FINAL', 'DURATION']"
                  >
                    {{ v }}
                  </option>
                </select></label
              >
              <label
                >{{ tr("聚合方式", "Aggregate")
                }}<select v-model="m.aggregate">
                  <option v-for="v in ['COUNT', 'SUM', 'AVG', 'MAX', 'RATIO', 'DERIVED']">
                    {{ v }}
                  </option>
                </select></label
              >
              <label
                >{{ tr("评价方向", "Direction")
                }}<select v-model="m.direction">
                  <option v-for="v in ['MAX', 'MIN', 'OBSERVE', 'TARGET']">
                    {{ v }}
                  </option>
                </select></label
              >
            </div>
            <small v-if="m.observation !== 'SNAPSHOT'">{{
              tr(
                "时序指标需使用 COUNT 并填写筛选字段和值。",
                "Temporal metrics require COUNT and a filter.",
              )
            }}</small>
            <div class="row">
              <label
                >{{ tr("筛选字段", "Filter field")
                }}<input
                  v-model="m.filterField"
                  :list="'fields-' + i"
                  aria-label="Field"
              /></label>
              <label
                >{{ tr("筛选值", "Filter value")
                }}<input v-model="m.filterValue" aria-label="Value"
              /></label>
            </div>
            <datalist :id="'fields-' + i">
              <option
                v-for="p in draft.world.ontology.types.find(
                  (t) => t.type === m.entityType,
                )?.properties"
                :value="p.code"
              />
            </datalist>
            <small v-if="m.aggregate==='DERIVED'">引用前序未分组指标。ADD / SUB 用于同单位加减，HOURLY 依次填写单对象分钟数和小时费率的指标 ID，以空格分隔。</small>
            <div v-if="m.aggregate !== 'COUNT' || m.expression" class="row">
              <label
                >{{ tr("数值字段", "Numeric field")
                }}<input v-model="m.field" :list="'fields-' + i"
              /></label>
              <label
                >{{ tr("或数值表达式", "Or numeric expression")
                }}<input v-model="m.expression"
              /></label>
              <label v-if="m.aggregate === 'RATIO'"
                >{{ tr("分母字段", "Denominator")
                }}<input v-model="m.denominatorField" :list="'fields-' + i"
              /></label>
            </div>
            <details>
              <summary>
                {{
                  tr(
                    "分组、精度与缺失处理",
                    "Grouping, precision and missing data",
                  )
                }}
              </summary>
              <label
                >{{ tr("分组字段", "Group by")
                }}<input v-model="m.groupBy" :list="'fields-' + i"
              /></label>
              <label
                >{{ tr("小数位数", "Decimal places")
                }}<input
                  type="number"
                  min="0"
                  max="12"
                  v-model.number="m.scale"
              /></label>
              <label
                >{{ tr("缺失处理", "Missing values")
                }}<select v-model="m.missingPolicy">
                  <option>UNKNOWN</option>
                  <option>SKIP_WITH_COVERAGE</option>
                </select></label
              >
            </details>
            <button class="secondary" @click="removeMetric(m.id)">
              {{ tr("删除指标和关联条件", "Remove metric and its criteria") }}
            </button>
          </div>
          <button
            class="secondary"
            :disabled="draft.evaluation.definitions.length >= 20"
            @click="addMetric"
          >
            {{ tr("新增指标", "Add metric") }}
          </button>
          <h3>{{ tr("判定条件（全部满足）", "Criteria (all must hold)") }}</h3>
          <div v-for="(c, i) in draft.evaluation.criteria" class="row">
            <label
              >{{ tr("指标", "Metric")
              }}<select v-model="c.metricId">
                <option v-for="m in draft.evaluation.definitions" :value="m.id">
                  {{ m.name }}
                </option>
              </select></label
            >
            <label>{{ tr("分组", "Group") }}<input v-model="c.group" /></label>
            <label
              >{{ tr("比较运算符", "Comparator")
              }}<select v-model="c.operator">
                <option value="GE">≥</option>
                <option value="EQ">=</option>
                <option value="LE">≤</option>
              </select></label
            >
            <label
              >{{ tr("阈值", "Threshold")
              }}<input inputmode="decimal" v-model="c.threshold"
            /></label>
            <button
              class="secondary"
              @click="draft.evaluation.criteria.splice(i, 1)"
            >
              {{ tr("删除条件", "Delete criterion") }}
            </button>
          </div>
          <button
            class="secondary"
            :disabled="!draft.evaluation.definitions.length"
            @click="
              draft.evaluation.criteria.push({
                metricId: draft.evaluation.definitions.at(-1)!.id,
                operator: 'GE',
                threshold: '1',
              })
            "
          >
            {{ tr("新增判定条件", "Add criterion") }}
          </button>
        </article>
      </div>
      <div v-else-if="step === 5" class="split narrow">
        <article>
          <label
            >{{ tr("默认画布", "Default canvas")
            }}<select v-model="draft.layout.defaultCanvas">
              <option v-if="draft.layout.geo" value="map">{{tr("地理地图","Map")}}</option><option v-if="draft.layout.nodes.length" value="flow">
                {{ tr("流程布局图", "Process layout") }}
              </option>
              <option value="graph">{{ tr("关联图", "Graph") }}</option>
            </select></label
          >
          <label
            ><input type="checkbox" v-model="draft.layout.singleCanvas" />{{
              tr(
                "运行时仅使用默认画布",
                "Use only the default canvas during runs",
              )
            }}</label
          >
          <label
            >{{ tr("布局版本", "Layout version")
            }}<input
              type="number"
              min="1"
              v-model.number="draft.layout.version"
          /></label>
          <p
            v-if="!validPositions(draft.layout.nodes)"
            role="alert"
            class="failure"
          >
            {{
              tr(
                "图元越界或重叠。X 为 90–750，Y 为 55–425，横向至少间隔 172 或纵向至少间隔 96。",
                "Out of bounds or overlap. Use X 90–750 and Y 55–425, with horizontal spacing ≥172 or vertical spacing ≥96.",
              )
            }}
          </p>
          <template v-if="binding"
            ><div class="row">
              <label>X<input type="number" v-model.number="binding.x" /></label
              ><label
                >Y<input type="number" v-model.number="binding.y"
              /></label>
            </div>
            <label
              v-for="k in ['stateField', 'labelField', 'unitField'] as const"
              >{{ k
              }}<select v-model="binding[k]">
                <option value="">—</option>
                <option v-for="p in type?.properties">{{ p.code }}</option>
              </select></label
            >
            <div class="row">
              <label v-for="(_, key) in binding.colors"
                >{{ key
                }}<input type="color" v-model="binding.colors[key]" /><button
                  class="secondary"
                  @click.prevent="delete binding.colors[key]"
                >
                  {{ tr("移除", "Remove") }}
                </button></label
              >
            </div>
            <div class="row">
              <label
                >{{ tr("状态值", "State value")
                }}<input v-model="stateKey" /></label
              ><button class="secondary" @click="addColor">
                {{ tr("新增颜色", "Add color") }}
              </button>
            </div>
            <button class="secondary" @click="unbind">
              {{ tr("解除图元绑定", "Unbind node") }}
            </button></template
          >
          <button v-else class="secondary" @click="bind">
            {{ tr("绑定图元", "Bind node") }}
          </button>
          <label
            v-for="r in draft.world.relations.filter(
              (r) => !draft?.layout.edges.some((e) => e.id === r.id),
            )"
            ><button
              @click="draft.layout.edges.push({ id: r.id, reverse: false })"
            >
              ＋ {{ r.id }}
            </button></label
          >
          <label v-for="(edge, i) in draft.layout.edges"
            >{{ edge.id }} <input type="checkbox" v-model="edge.reverse" />{{
              tr("反向显示", "Reverse display")
            }}<button
              class="secondary"
              @click.prevent="draft.layout.edges.splice(i, 1)"
            >
              {{ tr("解除连线绑定", "Unbind edge") }}
            </button></label
          >
        </article>
        <article>
          <fieldset v-if="draft.layout.geo"><legend>WGS84 · grid-v1</legend>
<label>经度字段<input v-model="draft.layout.geo.lon"></label><label>纬度字段<input v-model="draft.layout.geo.lat"></label>
<label>坐标除数<input type="number" min="1" v-model.number="draft.layout.geo.scale"></label>
<label v-if="selected">定位 {{selected}}<select v-model="draft.layout.geo.sites[selected]"><option v-for="e in draft.world.entities" :value="e.id">{{e.name}}</option></select></label>
<button v-if="selected" @click="delete draft.layout.geo.sites[selected]">移除定位</button>
<details><summary>模拟连线</summary><label v-for="r in draft.world.relations"><input type="checkbox" v-model="draft.layout.geo.routes" :value="r.id">{{r.id}} · {{r.sourceId}} → {{r.targetId}}</label></details>
<button @click="draft.layout.geo=null;draft.layout.defaultCanvas='graph'">移除地图</button></fieldset>
<button v-else @click="draft.layout.geo={base:'grid-v1',lon:'',lat:'',scale:1,sites:{},routes:[]}">添加地图</button>
<h3>{{ tr("授权数据预览", "Authorized preview") }}</h3>
          <button class="secondary" @click="preview = !preview">
            {{ tr("切换预览", "Switch preview") }}
          </button>
          <div v-if="visibleWorld" class="preview">
            <MapCanvas v-if="draft.layout.defaultCanvas==='map'&&!preview" :layout="draft.layout" :state="visibleWorld" :lang="lang" :selected="selected" @select="pick"/>
            <FlowCanvas
              v-else-if="(draft.layout.defaultCanvas === 'flow') !== preview"
              :layout="draft.layout"
              :state="visibleWorld"
              :lang="lang"
              :selected="selected"
              @select="pick"
            /><Graph
              v-else
              :world="visibleWorld"
              :lang="lang"
              :highlight-id="selected"
              @select="pick"
            />
          </div>
        </article>
      </div>
      <article v-else>
        <h3>{{ draft.world.name }} · T0 → T{{ draft.evaluation.tick }}</h3>
        <p>
          {{ draft.evaluation.objective }} · {{ draft.evaluation.mode }} ·
          {{ draft.evaluation.schemes.join(" / ") }}
        </p>
        <p>
          {{
            tr("时间单位为逻辑刻，观察时点", "Logical ticks, observation at")
          }}
          T{{ draft.evaluation.tick }} · {{ draft.evaluation.scope }}
          {{ draft.evaluation.subjectIds.join(", ") }}
        </p>
        <p v-for="m in draft.evaluation.definitions">
          {{ m.name }} · {{ m.entityType }} · {{ m.observation }} ·
          {{ m.aggregate }} {{ m.field }} {{m.expression}} {{ m.filterField }}
          {{ m.filterValue }} · {{ m.unit }}
          <span
            v-for="c in draft.evaluation.criteria.filter(
              (c) => c.metricId === m.id,
            )"
          >
            · {{ c.group }} {{ c.operator }} {{ c.threshold }}</span
          >
        </p>
        <p>
          {{ tr("本体版本", "Ontology version") }}
          {{ draft.world.ontology.version }} ·
          {{
            tr(
              "创建时发布并冻结动作、规则和评价修订",
              "Action, rule and evaluation revisions freeze on creation",
            )
          }}
        </p>
        <p>
          T0 · {{ draft.initial.targetId }} → {{ draft.initial.actionType }} ·
          {{ draft.actor }}
        </p>
        <h4>{{ tr("待发布修订（创建后在工作台查看修订 ID）", "Pending revisions · IDs available after creation") }}</h4>
        <template v-for="t in draft.world.ontology.types" :key="t.type">
          <p v-for="a in t.actions" :key="a.actionType">{{ t.type }} · {{ a.actionType }} · {{ actionDelta(t.type, a) }}</p>
        </template>
        <p v-for="(r,i) in draft.rules" :key="i">R{{ i + 1 }} · {{ r.name }} · {{ revisionDelta(original?.rules[i], r) }}</p>
        <p>{{ tr("评价配置", "Evaluation") }} · {{ revisionDelta(original?.evaluation, draft.evaluation) }}</p>
        <p>{{ tr("图元绑定", "Layout bindings") }} · {{ draft.layout.nodes.map(n => n.id + " → " + n.stateField).join(" / ") }}</p>
        <p>
          {{
            draft.rules
              .map(
                (r) => r.name + " +" + (r.actions[0]?.delayExpression ?? "—"),
              )
              .join(" · ")
          }}
        </p>
        <p>
          {{
            draft.agents
              .map(
                (a) =>
                  a.name +
                  " / " +
                  a.modelId +
                  " · " +
                  (a.visibleEntityIds ?? []).join(",") +
                  " · " +
                  a.allowedActions.join(","),
              )
              .join(" ｜ ")
          }}
        </p>
        <p>
          {{ draft.layout.defaultCanvas }} · v{{ draft.layout.version }} ·
          {{ draft.layout.nodes.length }} / {{ draft.layout.edges.length }}
        </p>
        <label
          ><input v-model="confirmed" type="checkbox" />{{
            tr(
              "确认上述目标、权限及配置，创建独立版本",
              "Confirm objective, permissions and revisions",
            )
          }}</label
        >
      </article>
      <p v-for="change in changes" class="change">{{ change }}</p>
      <p v-if="notice" role="status" class="notice">{{ notice }}</p>
      <footer>
        <button :disabled="step === 0" class="secondary" @click="step--">
          {{ tr("上一步", "Back") }}</button><button
          class="secondary"
          @click="validate"
        >
          {{ tr("校验配置", "Validate") }}</button
        ><button v-if="step < 6" class="primary" @click="step++">
          {{ tr("下一步", "Next") }} · {{ steps[step + 1] }}</button
        ><button v-else class="primary" :disabled="!confirmed" @click="create">
          {{
            tr(
              "创建暂停运行并打开工作台",
              "Create paused run and open workbench",
            )
          }}
        </button>
      </footer>
      <details @toggle="advanced = JSON.stringify(draft, null, 2)">
        <summary>
          {{
            tr(
              "高级配置 · 本体、Action、规则及布局 JSON",
              "Advanced configuration JSON",
            )
          }}
        </summary>
        <textarea class="code" v-model="advanced" aria-label="JSON" /><button
          class="secondary"
          @click="apply"
        >
          {{ tr("应用到草稿", "Apply to draft") }}
        </button>
      </details>
    </fieldset>
  </section>
</template>
<style scoped>
.setup {
  color: #1e334e;
  font-size: 14px;
  max-width: 1500px;
  margin: auto;
}
header,
footer,
.meta,
nav,
.row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
header,
.meta {
  justify-content: space-between;
}
h2 {
  font-size: 24px;
  font-weight: 700;
}
h3 {
  font-size: 16px;
  font-weight: 650;
  margin-bottom: 12px;
}
small,
summary {
  font-size: 12px;
  color: #58718e;
}
nav,
article,
footer,
.meta {
  background: white;
  border: 1px solid #dce5f0;
  border-radius: 12px;
  padding: 14px;
  margin: 14px 0;
}
nav {
  padding: 5px;
  gap: 4px;
}
nav button {
  flex: 1;
  white-space: nowrap;
}
button {
  cursor: pointer;
  padding: 9px 12px;
  border-radius: 7px;
  font-weight: 550;
}
button:disabled {
  opacity: 0.5;
  cursor: default;
}
button[aria-current],
button[aria-pressed="true"] {
  background: #eaf2ff;
  color: #185ccc;
}
.split {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(310px, 1fr);
  gap: 16px;
}
.split.narrow {
  grid-template-columns: minmax(255px, 1fr) minmax(0, 2.5fr);
}
article {
  min-width: 0;
  margin: 0;
  padding: 20px;
  overflow-wrap: anywhere;
}
article > button[aria-pressed] {
  display: block;
  width: 100%;
  text-align: left;
  margin: 6px 0;
}
label {
  display: block;
  font-weight: 500;
  margin: 8px 0;
}
input:not([type="checkbox"]),
select,
textarea {
  display: block;
  width: 100%;
  border: 1px solid #ccd7e7;
  border-radius: 6px;
  padding: 7px;
  margin: 4px 0;
  background: #fff;
  font-size: 14px;
}
input[type="checkbox"] {
  margin-right: 6px;
}
input[type="color"] {
  max-width: 72px;
}
textarea {
  min-height: 84px;
}
.row > * {
  flex: 1;
  min-width: 86px;
}
.row button,
.file {
  white-space: nowrap;
  flex: auto;
}
.meta > input {
  max-width: 400px !important;
  font-weight: 650;
}
.file {
  cursor: pointer;
}
.file input {
  display: none !important;
}
.preview {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  height: auto;
  min-height: 300px;
}
footer {
  justify-content: flex-end;
}
footer button:first-child {
  margin-right: auto;
}
.change,
.notice,
.failure {
  padding: 12px;
  background: #e4efff;
  border-radius: 8px;
  margin-top: 10px;
  overflow-wrap: anywhere;
}
.failure {
  color: #a62220;
  background: #fff0ef;
}
summary {
  cursor: pointer;
  padding: 5px 0;
}
.code {
  font: 13px monospace;
  height: 400px;
}
.metric {
  border-top: 1px solid #dce5f0;
  padding: 14px 0;
}
article > p {
  padding: 12px 0;
  border-bottom: 1px solid #e4e8ef;
}
@media (max-width: 1000px) {
  .split,
  .split.narrow {
    grid-template-columns: 1fr;
  }
}
</style>
