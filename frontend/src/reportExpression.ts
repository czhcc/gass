import type { Lang } from "./types";

export type ReportPoint = { runId: string; sequence: number; tick: number; version: number };
type FieldChange = { object: string; name: string; operation: string; field: string; before: unknown; after: unknown };
export type RecordedChange = { kind: string; point: ReportPoint; cause?: ReportPoint; receipt?: ReportPoint;
  rule?: string; changes: FieldChange[] };

export const pointKey = (point: ReportPoint) => JSON.stringify([point.runId, point.sequence, point.tick, point.version]);
export const observationLink = (point: Pick<ReportPoint, "runId" | "sequence">) =>
  "#/workbench?run=" + encodeURIComponent(point.runId) + "&event=" + point.sequence;

function integer(input: unknown): bigint | undefined {
  if (typeof input === "number" && Number.isSafeInteger(input)) return BigInt(input);
  if (typeof input === "string" && /^-?\d+(?:\.0+)?$/.test(input)) return BigInt(input.split(".")[0]!);
}

export function formatMinor(input: unknown, currency: string, scale: number | undefined, lang: Lang): string | undefined {
  const value = integer(input);
  if (value == null || scale == null || !Number.isInteger(scale) || scale < 0 || scale > 6 || !/^[A-Z]{3}$/.test(currency)) return;
  const power = 10n ** BigInt(scale);
  const magnitude = value < 0n ? -value : value;
  const whole = new Intl.NumberFormat(lang === "zh" ? "zh-CN" : "en", { maximumFractionDigits: 0 }).format(magnitude / power);
  const fraction = scale ? "." + String(magnitude % power).padStart(scale, "0") : "";
  return currency + " " + (value < 0n ? "−" : "") + whole + fraction;
}

export function recordedTransfers(fact: RecordedChange) {
  if (fact.kind !== "STATE_CHANGE" || !fact.receipt) return [];
  const created = fact.changes.filter(row => row.operation === "CREATED" && row.field === "properties.amountMinor");
  const field = (id: string, name: string) => fact.changes.find(row => row.object === id && row.field === "properties." + name);
  const delta = (row: FieldChange) => {
    const earlier = integer(row.before), later = integer(row.after);
    return earlier != null && later != null ? later - earlier : undefined;
  };
  return created.flatMap(row => {
    const currency = field(row.object, "currency")?.after;
    const sourceId = field(row.object, "sourceId")?.after;
    const targetId = field(row.object, "targetId")?.after;
    const amount = integer(row.after);
    if (typeof currency !== "string" || typeof sourceId !== "string" || typeof targetId !== "string"
        || sourceId === targetId || amount == null || amount <= 0n) return [];
    const debit = field(sourceId, "balanceMinor"), credit = field(targetId, "balanceMinor");
    if (!debit || !credit) return [];
    return [{ id: row.object, source: debit.name, target: credit.name, amount: amount.toString(), currency,
      balanced: delta(debit) === -amount && delta(credit) === amount }];
  });
}

export function lastRuleImpact(facts: RecordedChange[], field: string, expected: unknown) {
  const indexed = new Map(facts.map(fact => [pointKey(fact.point), fact]));
  const change = (fact: RecordedChange) => {
    const fields = fact.changes.filter(row => row.field === "properties." + field && row.after === expected);
    return fields.length === 1 ? fields[0] : undefined;
  };
  for (const effect of [...facts].reverse()) {
    if (effect.kind !== "STATE_CHANGE" || !effect.rule || !effect.receipt || !effect.cause) continue;
    const source = indexed.get(pointKey(effect.cause));
    const from = source && change(source), to = change(effect);
    if (source?.kind === "STATE_CHANGE" && from && to && from.object !== to.object) {
      return { from: from.name, to: to.name, cause: source.point, effect: effect.point };
    }
  }
}
