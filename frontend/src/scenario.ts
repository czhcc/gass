import type {
  Agent,
  Entity,
  Relation,
  World,
  ActionDefinition,
  Lang,
} from "./types";
export type Canvas = "graph" | "flow" | "map";
export type Geography = {
  base: string;
  lon: string;
  lat: string;
  scale: number;
  sites: Record<string, string>;
  routes: string[];
};
export type LayoutNode = {
  id: string;
  x: number;
  y: number;
  stateField: string;
  labelField?: string;
  unitField?: string;
  colors: Record<string, string>;
};
export type Layout = {
  geo?: Geography | null;
  defaultCanvas: Canvas;
  singleCanvas?: boolean | null;
  version: number;
  nodes: LayoutNode[];
  edges: { id: string; reverse: boolean }[];
};
export interface RendererProps {
  state: { entities: Entity[]; relations: Relation[] };
  layout: Pick<Layout, "nodes" | "edges">;
  lang: Lang;
  selected?: string;
  zoom?: number;
}
export interface Summary {
  decisionMode?: string;
  name: string;
  objective: string;
  tick: number;
  layout: Layout;
  revisions: Record<string, string>;
}
export type Field = {
  code: string;
  dataType: string;
  required: boolean;
  mutable: boolean;
  constraintExpression?: string;
};
export type TypeDef = {
  type: string;
  targetKind: string;
  properties: Field[];
  actions: ActionDefinition[];
};
export type Draft = {
  search?: {policy?: {mode:string;priority:string;field:string;trigger:string;success:string};rateObject:string};
  world: Omit<World, "ontology"> & {
    ontology: { version: number; types: TypeDef[] };
  };
  agents: Agent[];
  actor: string;
  initial: {
    actionType: string;
    targetId: string;
    targetKind: string;
    reason: string;
    parameters: Record<string, unknown>;
  };
  rules: {
    name: string;
    enabled: boolean;
    priority: number;
    scope?: string;
    trigger: { eventType: string; property: string; objectType: string };
    conditionExpression: string;
    grant: {
      visibleEntityIds: string[];
      allowedActions: string[];
      targetTypes: string[];
    };
    actions: {
      actionType: string;
      targetType: string;
      targetExpression: string;
      delayExpression: string;
      parameterExpressions?: Record<string, string>;
    }[];
    responseType?: string;
    agentRequest?: {
      objective: string;
      delayTicks: number;
      scopeIds: string[];
      allowedActions: string[];
    };
  }[];
  evaluation: {
    revision?: number;
    objective: string;
    schemes: string[];
    mode: string;
    scope: string;
    limits?: string;
    tick: number;
    subjectIds: string[];
    definitions: {
      revision?: number;
      id: string;
      name: string;
      filterField: string;
      filterValue: string;
      entityType: string;
      observation: string;
      aggregate: string;
      direction: string;
      unit: string;
      scale: number;
      missingPolicy: string;
      field?: string;
      denominatorField?: string;
      groupBy?: string;
      expression?: string;
    }[];
    criteria: {
      metricId: string;
      operator: string;
      threshold: number | string;
      group?: string;
    }[];
  };
  layout: Layout;
};

export function availableCanvases(
  layout: Pick<Layout, "defaultCanvas" | "singleCanvas" | "geo"> & {
    nodes: unknown[];
  },
): Canvas[] {
  if (layout.geo?.base === "grid-v1")
    return layout.singleCanvas
      ? [layout.defaultCanvas]
      : layout.nodes.length
        ? ["map", "flow", "graph"]
        : ["map", "graph"];
  if (!layout.nodes.length) return ["graph"];
  return layout.singleCanvas ? [layout.defaultCanvas] : ["flow", "graph"];
}

export type ParameterSchema = {
  properties: Record<string, { type: string; description?: string }>;
  required?: string[];
};

const record = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === "object" && !Array.isArray(v);
const string = (v: unknown) => typeof v === "string";
const strings = (v: unknown) => Array.isArray(v) && v.every(string);
const list = <T>(v: T[], check: (item: T) => boolean) =>
  Array.isArray(v) && v.every((item) => record(item) && check(item));
const safeKey = (key: string) =>
  !["__proto__", "constructor", "prototype", "toString", "valueOf"].includes(
    key,
  );
export const validCode = (key: string) =>
  safeKey(key) && /^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(key);

function editableAction(a: ActionDefinition) {
  const schema = a.parametersSchema as ParameterSchema;
  const p = a.program;
  return (
    string(a.actionType) &&
    schema &&
    record(schema.properties) &&
    Object.entries(schema.properties).every(
      ([key, v]) => validCode(key) && record(v) && string(v.type),
    ) &&
    (schema.required === undefined || strings(schema.required)) &&
    !!p &&
    record(p.parameterOptions) &&
    list(p.conditions, (c) => string(c.expression)) &&
    list(
      p.operations,
      (op) =>
        string(op.op) &&
        record(op.arguments) &&
        Object.values(op.arguments).every(string),
    )
  );
}

function fits(nodes: LayoutNode[], x: number, y: number, self?: LayoutNode) {
  return nodes.every(
    (n) => n === self || Math.abs(n.x - x) >= 172 || Math.abs(n.y - y) >= 96,
  );
}

export function freePosition(nodes: LayoutNode[]) {
  // Free space begins at a canvas boundary or just past another rectangle.
  const xs = [90, ...nodes.map((n) => n.x + 172).filter((x) => x <= 750)];
  const ys = [55, ...nodes.map((n) => n.y + 96).filter((y) => y <= 425)];
  for (const y of ys)
    for (const x of xs) if (fits(nodes, x, y)) return { x, y };
}

export function validPositions(nodes: LayoutNode[]) {
  return nodes.every(
    (n) =>
      Number.isInteger(n.x) &&
      n.x >= 90 &&
      n.x <= 750 &&
      Number.isInteger(n.y) &&
      n.y >= 55 &&
      n.y <= 425 &&
      fits(nodes, n.x, n.y, n),
  );
}

// Only accept shapes the editor can render. Business constraints remain server-side.
export function editableDraft(d: Draft): boolean {
  if (
    !record(d) ||
    !record(d.world) ||
    !record(d.layout) ||
    !record(d.initial) ||
    !record(d.evaluation)
  )
    return false;
  const { world: w, layout: l, evaluation: e } = d;
  const ids = new Set<string>();
  const unique = (id: string) =>
    string(id) &&
    /^[A-Za-z0-9_-]{1,100}$/.test(id) &&
    safeKey(id) &&
    !ids.has(id) &&
    !!ids.add(id);
  if (
    !strings(w.entityTypes) ||
    !strings(w.relationTypes) ||
    !w.ontology?.types?.length ||
    !list(
      w.ontology.types,
      (t) =>
        string(t.type) &&
        list(
          t.properties,
          (p) => string(p.code) && safeKey(p.code) && string(p.dataType),
        ) &&
        list(t.actions, editableAction),
    ) ||
    !w.entities?.length ||
    !list(
      w.entities,
      (x) =>
        unique(x.id) &&
        string(x.name) &&
        w.ontology.types.some((t) => t.type === x.type) &&
        record(x.properties),
    ) ||
    !list(
      w.relations,
      (r) =>
        ids.has(r.sourceId) &&
        ids.has(r.targetId) &&
        unique(r.id) &&
        string(r.relationType) &&
        record((r as Relation & { properties: unknown }).properties),
    )
  )
    return false;
  return (
    record(d.initial.parameters) &&
    string(d.initial.actionType) &&
    string(d.initial.targetId) &&
    list(
      d.agents,
      (a) =>
        string(a.id) &&
        strings(a.allowedActions) &&
        strings(a.visibleEntityIds) &&
        strings(a.runtime?.tools),
    ) &&
    list(
      d.rules,
      (r) =>
        string(r.name) &&
        record(r.trigger) &&
        strings(r.grant?.visibleEntityIds) &&
        strings(r.grant?.allowedActions) &&
        strings(r.grant?.targetTypes) &&
        (!r.agentRequest ||
          (strings(r.agentRequest.scopeIds) &&
            strings(r.agentRequest.allowedActions))) &&
        list(
          r.actions,
          (a) =>
            string(a.actionType) &&
            (!a.parameterExpressions || record(a.parameterExpressions)),
        ),
    ) &&
    strings(e.subjectIds) &&
    strings(e.schemes) &&
    list(
      e.definitions,
      (m) => string(m.id) && string(m.name) && string(m.entityType),
    ) &&
    list(e.criteria, (c) => string(c.metricId) && string(c.operator)) &&
    (!l.geo ||
      (record(l.geo) && record(l.geo.sites) && strings(l.geo.routes))) &&
    ["map", "graph", "flow"].includes(l.defaultCanvas) &&
    Object.keys(l).every((k) =>
      [
        "geo",
        "defaultCanvas",
        "singleCanvas",
        "version",
        "nodes",
        "edges",
      ].includes(k),
    ) &&
    list(
      l.nodes,
      (n) =>
        string(n.id) &&
        Object.keys(n).every((k) =>
          [
            "id",
            "x",
            "y",
            "stateField",
            "unitField",
            "labelField",
            "colors",
          ].includes(k),
        ) &&
        [n.stateField, n.unitField, n.labelField].every(
          (v) => v == null || string(v),
        ) &&
        record(n.colors) &&
        Object.values(n.colors).every(
          (v) => string(v) && /^#[0-9a-f]{6}$/i.test(v),
        ),
    ) &&
    l.nodes.length <= 200 &&
    validPositions(l.nodes) &&
    list(
      l.edges,
      (x) =>
        string(x.id) &&
        Object.keys(x).every((k) => k === "id" || k === "reverse"),
    )
  );
}

export function starterDraft(lang: Lang): Draft {
  const zh = lang === "zh";
  const goal = zh ? "检查对象是否已完成" : "Check whether the item is complete";
  const role = (
    id: string,
    kind: "MASTER" | "MANUAL" | "QUERY",
    tools: string[],
  ): Agent => ({
    id,
    name: id,
    goal,
    modelId: "local",
    maxDecisions: 3,
    visibleEntityIds: ["item"],
    allowedActions: kind === "MANUAL" ? ["COMPLETE"] : [],
    runtime: { role: kind, tools, description: goal, toolName: id },
  });
  return {
    world: {
      id: "",
      version: 0,
      name: zh ? "新场景" : "New scenario",
      domainCode: "information",
      entityTypes: ["ITEM"],
      relationTypes: ["RELATED"],
      relations: [],
      entities: [
        {
          id: "item",
          type: "ITEM",
          name: zh ? "对象 1" : "Item 1",
          properties: { state: "OPEN" },
        },
      ],
      ontology: {
        version: 3,
        types: [
          {
            type: "ITEM",
            targetKind: "ENTITY",
            properties: [
              {
                code: "state",
                dataType: "STRING",
                required: true,
                mutable: true,
              },
            ],
            actions: [
              {
                actionType: "COMPLETE",
                nameZh: "完成",
                nameEn: "Complete",
                description: goal,
                effect: "CUSTOM",
                preconditions: [],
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
                        property: "'state'",
                        value: "'DONE'",
                      },
                    },
                  ],
                  parameterOptions: {},
                },
              },
            ],
          },
        ],
      },
    },
    agents: [
      role("coordinator", "MASTER", ["reader"]),
      role("reader", "QUERY", ["graph_get_entity"]),
      role("operator", "MANUAL", []),
    ],
    actor: "operator",
    initial: {
      targetKind: "ENTITY",
      targetId: "item",
      actionType: "COMPLETE",
      parameters: {},
      reason: goal,
    },
    rules: [],
    evaluation: {
      objective: goal,
      mode: "EVOLUTION",
      revision: 0,
      scope: "SELECTED_OBJECTS",
      subjectIds: ["item"],
      schemes: [],
      tick: 1,
      definitions: [
        {
          id: "done",
          revision: 0,
          name: zh ? "已完成数量" : "Completed items",
          entityType: "ITEM",
          filterField: "state",
          filterValue: "DONE",
          observation: "SNAPSHOT",
          aggregate: "COUNT",
          unit: "objects",
          missingPolicy: "UNKNOWN",
          scale: 0,
          direction: "MAX",
        },
      ],
      criteria: [{ metricId: "done", operator: "GE", threshold: "1" }],
    },
    layout: { defaultCanvas: "graph", nodes: [], edges: [], version: 1 },
  };
}
