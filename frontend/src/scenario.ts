import type {
  Agent,
  Entity,
  Relation,
  World,
  ActionDefinition,
  Lang,
} from "./types";
export type Canvas = "graph" | "flow";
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
    objective: string;
    schemes: string[];
    tick: number;
    subjectIds: string[];
    definitions: {
      id: string;
      name: string;
      filterField: string;
      filterValue: string;
      entityType: string;
      observation: string;
    }[];
    criteria: { metricId: string; operator: string; threshold: number }[];
  };
  layout: Layout;
};

export function availableCanvases(
  layout: Pick<Layout, "defaultCanvas" | "singleCanvas"> & { nodes: unknown[] },
): Canvas[] {
  if (!layout.nodes.length) return ["graph"];
  return layout.singleCanvas ? [layout.defaultCanvas] : ["flow", "graph"];
}
