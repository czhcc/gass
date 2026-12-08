export type MetricDefinition = {
  id: string;
  revision: number;
  name: string;
  entityType: string;
  aggregate: string;
  observation: string;
  field?: string;
  denominatorField?: string;
  groupBy?: string;
  unit: string;
  filterField?: string;
  filterValue?: string;
  missingPolicy: string;
  scale: number;
  expression?: string;
  direction?: string;
};

export type EvaluationContract = {
  revision: number;
  objective: string;
  mode: string;
  scope: string;
  subjectIds: string[];
  schemes: string[];
  tick: number | null;
  definitions: MetricDefinition[];
  criteria: { metricId: string; group?: string; operator: string; threshold: string | number | null }[];
  limits: string;
};

export type BusinessSubject = { id: string; name: string; type: string; fields: string[] };
export type EvaluationDraft = {
  contract: EvaluationContract;
  subjects: BusinessSubject[];
  fields: Record<string, string[]>;
  issues: string[];
};

export type EvaluationReference = { runId: string; sequence: number; tick: number; version: number; kind: string };
export type EvaluationResult = {
  status: string;
  contract?: EvaluationContract;
  subjects: BusinessSubject[];
  tick: number;
  sequence: number;
  version: number;
  coverageRevision: number;
  legacyOutcome: string;
  terminationReason?: string;
  pendingWork?: number | null;
  values: {
    metricId: string; name: string; group?: string; unit: string; status: string; value?: string | number | null;
    eligible?: number; observed?: number; missing: number; importDelta?: string | number | null; actionDelta?: string | number | null;
  }[];
  references?: EvaluationReference[];
};
