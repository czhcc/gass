import type { Layout } from "./scenario";
type Frame = {
  entities: { id: string }[];
  relations: { id: string; sourceId: string; targetId: string }[];
};
export type TemporaryLayout = Omit<Layout, "edges"> & {
  edges: (Frame["relations"][number] & { reverse: boolean })[];
};

// 仅在操作员显式选择时映射当前授权帧。之后导入的对象需要重新选择。
export function mapFrame(frame: Frame, field: string): TemporaryLayout {
  const count = frame.entities.length;
  if (count < 1 || count > 12) throw new RangeError("Select 1–12 objects");
  const columns = Math.ceil(Math.sqrt(count * 1.25));
  const rows = Math.ceil(count / columns);
  const ids = new Set(frame.entities.map((e) => e.id));
  return {
    defaultCanvas: "graph",
    version: 1,
    nodes: frame.entities.map(({ id }, i) => ({
      id,
      x: Math.round((((i % columns) + 0.5) * 840) / columns),
      y: Math.round(((Math.floor(i / columns) + 0.5) * 480) / rows),
      stateField: field,
      colors: {},
    })),
    edges: frame.relations
      .filter((r) => ids.has(r.sourceId) && ids.has(r.targetId))
      .map(({ id, sourceId, targetId }) => ({
        id,
        sourceId,
        targetId,
        reverse: false,
      })),
  };
}
export function retainVisible(
  layout: TemporaryLayout,
  scope: string[],
): TemporaryLayout {
  const ids = new Set(scope);
  return {
    ...layout,
    ...(layout.geo
      ? {
          geo: {
            ...layout.geo,
            sites: Object.fromEntries(
              Object.entries(layout.geo.sites).filter(
                ([k, v]) => ids.has(k) && ids.has(v),
              ),
            ),
            routes: layout.edges
              .filter((e) => ids.has(e.sourceId) && ids.has(e.targetId))
              .map((e) => e.id),
          },
        }
      : {}),
    nodes: layout.nodes.filter((n) => ids.has(n.id)),
    edges: layout.edges.filter(
      (e) => ids.has(e.sourceId) && ids.has(e.targetId),
    ),
  };
}
