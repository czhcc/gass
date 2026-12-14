<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api";
import { useWorkspaceStore } from "../stores/workspace";
import type { Draft, LayoutNode } from "../scenario";
import type { Lang, Run } from "../types";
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
function addRelation() {
  const d = draft.value;
  if (!d) return;
  const edge = {
    id: newId(),
    sourceId: selected.value,
    targetId: d.world.entities[0].id,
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
      subjects: { name: string }[];
      tick?: number;
      observations: { kind: string; expectedState?: string }[];
    }>("/setups/objective", "POST", draft.value);
    notice.value = plan.issues.length
      ? tr("需补充或手工确认评价条件", "Review evaluation conditions") +
        " · " +
        plan.issues.join(" / ")
      : [
          plan.subjects.map((x) => x.name).join(" · "),
          plan.tick != null ? "T" + plan.tick : "",
          plan.observations.map((m) => m.expectedState || m.kind).join(" · "),
        ].join(" / ");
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
  if (
    !data?.world?.entities?.length ||
    !data.layout ||
    !data.evaluation ||
    !data.agents ||
    !data.rules
  )
    throw new Error(tr("草稿结构不完整", "Incomplete draft"));
  if (
    !data.world.ontology?.types?.length ||
    !data.world.ontology.types.every(
      (t) => Array.isArray(t.properties) && Array.isArray(t.actions),
    ) ||
    !data.layout.nodes?.every(
      (n) =>
        n.colors &&
        Object.values(n.colors).every((c) => /^#[0-9a-f]{6}$/i.test(c)),
    ) ||
    !data.layout.edges ||
    !["flow", "graph"].includes(data.layout.defaultCanvas) ||
    Object.keys(data.layout).some(
      (k) =>
        ![
          "defaultCanvas",
          "singleCanvas",
          "version",
          "nodes",
          "edges",
        ].includes(k),
    )
  )
    throw Error(tr("无效或不安全的配置", "Invalid or unsafe configuration"));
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
  } finally {
    busy.value = false;
  }
}
function reset() {
  return perform(async () => {
    load(await api<Draft>("/setups/template"));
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
function addObject() {
  const d = draft.value;
  if (!d || !type.value) return;
  const id = "item_" + crypto.randomUUID().slice(0, 8);
  d.world.entities.push({
    id,
    name: id,
    type: type.value.type,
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
function validate() {
  return perform(async () => {
    await api("/setups/validate", "POST", draft.value);
    notice.value = tr(
      "校验通过，未写入运行。",
      "Validated without persisting a run.",
    );
  });
}
function create() {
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
  const n: LayoutNode = {
    id: selected.value,
    x: 700,
    y: 340,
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
  if (file)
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
        <button class="secondary" :disabled="busy" @click="reset">
          {{ tr("使用设备故障模板", "Use continuity template") }}
        </button>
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
            <button class="secondary" @click="addObject">
              ＋ {{ tr("同类型对象", "Object of this type") }}
            </button>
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
            </div>
            <button class="secondary" @click="addRelation">
              ＋ {{ tr("关系", "Relation") }}
            </button>
          </details>
        </article>
        <article v-if="entity && type">
          <h3>{{ entity.name }} · {{ type.type }}</h3>
          <label
            >{{ tr("对象名称", "Object name") }}<input v-model="entity.name"
          /></label>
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
              <label>CEL<input v-model="p.constraintExpression" /></label>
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
          <label v-for="c in action.program.conditions"
            >{{ tr("执行条件", "Condition") }} · CEL<textarea
              v-model="c.expression" /><input
              v-model="c.messageEn"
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
              <option v-for="a in actions">{{ a }}</option>
            </select></label
          >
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
          <h3>{{ tr("执行角色", "Roles") }}</h3>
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
          <label v-for="(_, i) in draft.evaluation.schemes"
            >{{ tr("方案", "Scheme") }} {{ i + 1
            }}<input v-model="draft.evaluation.schemes[i]"
          /></label>
          <label
            >{{ tr("观察时点", "Observation tick")
            }}<input
              type="number"
              min="1"
              v-model.number="draft.evaluation.tick"
          /></label>
          <label
            >{{ tr("评价范围", "Scope")
            }}<select multiple v-model="draft.evaluation.subjectIds">
              <option v-for="e in draft.world.entities" :value="e.id">
                {{ e.name }}
              </option>
            </select></label
          >
        </article>
        <article>
          <h3>{{ tr("评价契约", "Evaluation contract") }}</h3>
          <div v-for="m in draft.evaluation.definitions">
            <strong>{{ m.name }} · {{ m.observation }}</strong>
            <div class="row">
              <input v-model="m.filterField" aria-label="Field" /><input
                v-model="m.filterValue"
                aria-label="Value"
              />
            </div>
          </div>
          <label v-for="c in draft.evaluation.criteria"
            >{{ c.metricId }} · {{ c.operator
            }}<input type="number" v-model.number="c.threshold"
          /></label>
        </article>
      </div>
      <div v-else-if="step === 5" class="split narrow">
        <article>
          <label
            >{{ tr("默认画布", "Default canvas")
            }}<select v-model="draft.layout.defaultCanvas">
              <option value="flow">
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
                >{{ key }}<input type="color" v-model="binding.colors[key]"
              /></label></div
          ></template>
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
          <label v-for="edge in draft.layout.edges"
            >{{ edge.id }} <input type="checkbox" v-model="edge.reverse" />{{
              tr("反向显示", "Reverse display")
            }}</label
          >
        </article>
        <article>
          <h3>{{ tr("授权数据预览", "Authorized preview") }}</h3>
          <button class="secondary" @click="preview = !preview">
            {{ tr("切换预览", "Switch preview") }}
          </button>
          <div v-if="visibleWorld" class="preview">
            <FlowCanvas
              v-if="(draft.layout.defaultCanvas === 'flow') !== preview"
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
        <p>{{ draft.evaluation.objective }}</p>
        <p>
          T0 · {{ draft.initial.targetId }} → {{ draft.initial.actionType }} ·
          {{ draft.actor }}
        </p>
        <p>{{ actions.join(" · ") }}</p>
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
  height: 440px;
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
