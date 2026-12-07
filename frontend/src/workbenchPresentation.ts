import type { Difference, Lang } from "./types";

const states: Record<string, [string, string, string]> = {
  UP: ["normal", "正常", "Up"],
  NORMAL: ["normal", "正常", "Normal"],
  HEALTHY: ["normal", "健康", "Healthy"],
  RUNNING: ["normal", "运行中", "Running"],
  DOWN: ["fault", "故障", "Down"],
  FAULT: ["fault", "故障", "Fault"],
  FAILED: ["fault", "故障", "Failed"],
  STOPPED: ["stopped", "停止", "Stopped"],
  AFFECTED: ["affected", "受影响", "Affected"],
  DEGRADED: ["affected", "降级", "Degraded"],
  ACTIVE: ["active", "已激活", "Active"],
  ACTIVATED: ["active", "已激活", "Activated"],
  STANDBY: ["neutral", "待命", "Standby"],
  UNKNOWN: ["neutral", "未知", "Unknown"],
};

export const stateColors: Record<string, string> = {
  normal: "#6de1ae", fault: "#ff8e98", stopped: "#baa6f2",
  affected: "#ffbe73", active: "#70d6f9", neutral: "#a8b5c7",
};

export function businessState(properties: Record<string, unknown>, lang: Lang) {
  const raw = properties.status;
  if (typeof raw !== "string" || !raw.trim()) return;
  const key = raw.trim().toUpperCase();
  if (!Object.hasOwn(states, key)) return { tone: "neutral", label: raw.trim() };
  const [tone, zh, en] = states[key];
  return { tone, label: lang === "zh" ? zh : en };
}

function record(value: unknown): Record<string, unknown> {
  return value != null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

function same(left: unknown, right: unknown): boolean {
  if (Object.is(left, right)) return true;
  if (Array.isArray(left) && Array.isArray(right))
    return left.length === right.length && left.every((item, index) => same(item, right[index]));
  if (!left || !right || typeof left !== "object" || typeof right !== "object" || Array.isArray(left) || Array.isArray(right))
    return false;
  const a = record(left), b = record(right);
  return Object.keys(a).length === Object.keys(b).length
    && Object.keys(a).every(key => Object.hasOwn(b, key) && same(a[key], b[key]));
}

export function comparisonFields(item: Difference) {
  const a = record(item.before), b = record(item.after);
  function diff(left: Record<string, unknown>, right: Record<string, unknown>, property: boolean) {
    const keys = [...new Set([...Object.keys(left), ...Object.keys(right)])]
      .filter(key => property || (key !== "properties" && key !== "id"))
      .sort((x, y) => Number(y === "status") - Number(x === "status") || x.localeCompare(y));
    return keys.filter(key => !same(left[key], right[key])).map(field => ({
      field, property, left: left[field], right: right[field],
    }));
  }
  return [...diff(record(a.properties), record(b.properties), true), ...diff(a, b, false)];
}
