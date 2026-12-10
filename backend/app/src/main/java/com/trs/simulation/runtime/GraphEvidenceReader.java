package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.Relation;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.graph.GraphEvidenceView;
import com.trs.simulation.graph.GraphEvidenceView.CausalLink;
import com.trs.simulation.graph.GraphEvidenceView.Metric;
import com.trs.simulation.graph.GraphEvidenceView.Path;
import com.trs.simulation.graph.GraphEvidenceView.Resolution;
import com.trs.simulation.graph.GraphEvidenceView.Step;
import com.trs.simulation.graph.GraphEvidenceView.Type;
import com.trs.simulation.graph.KnowledgeCoverage;
import com.trs.simulation.state.VisibilityPolicy;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Objects;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.JdbcTemplate;

/** Read-only projection of stored graph evidence using the existing causal and task authorization boundaries. @author czhcc-trsdsj\czhcc */
final class GraphEvidenceReader {
    private final RunStateRepository store;
    private final CausalTraceReader causal;

    GraphEvidenceReader(JdbcTemplate db, RunStateRepository store) {
        this.store = store;
        causal = new CausalTraceReader(db, store);
    }

    GraphEvidenceView read(String runId, String origin, long sequence, Long expectedVersion) {
        var scope = causal.authorizedScope(runId);
        var event = causal.authorizedEvent(runId, origin, sequence, scope);
        var raw = store.stateAtEvent(event);
        require(expectedVersion == null || expectedVersion == raw.version());
        var current = store.state(runId);
        boolean historical = !origin.equals(runId)
                || raw.version() != current.version()
                || current.simulationTime() != event.simulationTime();
        var projection = new Projection(runId, event, historical);
        if ("GRAPH_QUERY_RESULT".equals(event.eventType())) {
            projection.result = fields(event.payload().get("result"));
            projection.arguments = fields(event.payload().get("effectiveArguments"));
            require(number(projection.result.get("version")) == raw.version());
            var recorded = Set.copyOf(strings(event.payload().get("scopeIds")));
            var role = store.scopedScenario(runId).agents().stream()
                    .filter(agent -> agent.id().equals(event.agentId()))
                    .findFirst()
                    .orElseThrow(GraphEvidenceReader::unavailable);
            // Current branch grants may narrow a historic result, never augment its original task scope.
            require(scope.containsAll(recorded)
                    && VisibilityPolicy.readableIds(role, current).containsAll(recorded));
            var hidden = VisibilityPolicy.hiddenIds(raw, recorded);
            require(VisibilityPolicy.referencesVisible(projection.result, hidden)
                    && VisibilityPolicy.referencesVisible(projection.arguments, hidden));
            require(KnowledgeCoverage.current(store.knowledgeCoverageAt(origin, sequence), origin, projection.result));
            if (origin.equals(runId)) {
                require(KnowledgeCoverage.current(store.knowledgeCoverage(runId), origin, projection.result));
            }
            projection.snapshot = VisibilityPolicy.project(raw, recorded);
            require(recorded.equals(
                    projection.snapshot.entities().stream().map(Entity::id).collect(Collectors.toSet())));
            projection.scopeIds = recorded;
            projection.query(event.payload().get("tool"));
        } else {
            projection.snapshot = VisibilityPolicy.project(raw, scope);
            projection.scopeIds =
                    projection.snapshot.entities().stream().map(Entity::id).collect(Collectors.toSet());
            if (Set.of("WORLD_STATE_CHANGED", "WORLD_EXPANDED").contains(event.eventType())) {
                var previous = event.sequence() > 1
                        ? store.eventOrNull(new RuleWork.EventRef(origin, event.sequence() - 1))
                        : null;
                require(previous != null);
                projection.change(VisibilityPolicy.project(store.stateAtEvent(previous), scope));
            } else {
                projection.trace(causal.read(runId, origin, sequence, 2, 20));
            }
        }
        return projection.view();
    }

    private static Map<String, Object> fields(Object value) {
        var result = new LinkedHashMap<String, Object>();
        if (value instanceof Map<?, ?> map) {
            map.forEach((key, item) -> {
                require(key instanceof String);
                result.put((String) key, item);
            });
        }
        return result;
    }

    private static double number(Object value) {
        require(value instanceof Number && Double.isFinite(((Number) value).doubleValue()));
        return ((Number) value).doubleValue();
    }

    private static List<?> items(Object value) {
        require(value instanceof List<?>);
        return (List<?>) value;
    }

    private static List<String> strings(Object value) {
        return items(value).stream()
                .map(item -> {
                    require(item instanceof String);
                    return (String) item;
                })
                .toList();
    }

    private static void require(boolean valid) {
        if (!valid) throw unavailable();
    }

    private static NoSuchElementException unavailable() {
        return new NoSuchElementException("Graph evidence unavailable");
    }

    /** Accumulates only fields attributable to the selected persisted event. @author czhcc-trsdsj\czhcc */
    private static final class Projection {
        private final String runId;
        private final Event event;
        private final boolean historical;
        private State snapshot;
        private Set<String> scopeIds;
        private Map<String, Object> arguments = Map.of();
        private Map<String, Object> result = Map.of();
        private Type type;
        private final Set<String> nodes = new LinkedHashSet<>();
        private final Set<String> edges = new LinkedHashSet<>();
        private final Set<String> limits = new LinkedHashSet<>();
        private List<Path> paths = List.of();
        private List<Metric> metrics = List.of();
        private List<CausalLink> causalLinks = List.of();

        Projection(String runId, Event event, boolean historical) {
            this.runId = runId;
            this.event = event;
            this.historical = historical;
        }

        void query(Object tool) {
            type = switch (String.valueOf(tool)) {
                case "graph_path" -> result.containsKey("pathRanking") ? Type.PATH_RANKING : Type.PATH;
                case "graph_metrics" -> Type.NODE_RANKING;
                case "graph_subgraph", "graph_neighbors", "graph_get_entity", "graph_replacement_options" ->
                    Type.SUBGRAPH;
                default -> throw unavailable();
            };
            if (arguments.isEmpty()) limits.add("ARGUMENTS_UNAVAILABLE");
            if (Boolean.TRUE.equals(result.get("truncated"))) limits.add("RESULT_TRUNCATED");
            if (!Objects.equals(result.get("externalCoverage"), "COMPLETE")) limits.add("EXTERNAL_COVERAGE_UNPROVEN");
            switch (type) {
                case PATH_RANKING -> rankedPaths();
                case PATH -> {
                    var ids = strings(result.get("path"));
                    if (!ids.isEmpty()) paths = List.of(path(ids, null, arguments));
                }
                case NODE_RANKING -> rankedNodes();
                case SUBGRAPH -> subgraph();
                default -> throw unavailable();
            }
        }

        private void rankedPaths() {
            var ranking = fields(result.get("pathRanking"));
            require("DISTINCT_OBJECT_COUNT".equals(ranking.get("metric"))
                    && ranking.get("rankByType") instanceof String);
            for (var key : List.of("from", "to", "rankByType", "maxDepth")) {
                if (arguments.containsKey(key)) require(Objects.equals(arguments.get(key), ranking.get(key)));
            }
            var returned = items(ranking.get("paths"));
            double ties = number(ranking.get("tieCount"));
            double maximum = number(ranking.get("maxCount"));
            require(ties >= returned.size() && maximum >= 0);
            if (ties > returned.size() || Boolean.TRUE.equals(ranking.get("tiesTruncated")))
                limits.add("TIES_TRUNCATED");
            if (!Boolean.TRUE.equals(ranking.get("complete"))) limits.add("SEARCH_INCOMPLETE");
            paths = returned.stream()
                    .map(ids -> path(strings(ids), (String) ranking.get("rankByType"), ranking))
                    .toList();
            require(paths.stream().allMatch(item -> item.countedNodeIds().size() == maximum));
        }

        private Path path(List<String> ids, String countedType, Map<String, Object> binding) {
            require(!ids.isEmpty() && scopeIds.containsAll(ids) && new HashSet<>(ids).size() == ids.size());
            require(!binding.containsKey("from") || ids.getFirst().equals(binding.get("from")));
            require(!binding.containsKey("to")
                    || "".equals(binding.get("to"))
                    || ids.getLast().equals(binding.get("to")));
            var byId = index(snapshot.entities(), Entity::id);
            var counted = countedType == null
                    ? List.<String>of()
                    : ids.stream()
                            .filter(id -> countedType.equals(byId.get(id).type()))
                            .toList();
            nodes.addAll(ids);
            var steps = new ArrayList<Step>();
            for (int i = 1; i < ids.size(); i++) {
                String from = ids.get(i - 1), to = ids.get(i);
                var candidates = snapshot.relations().stream()
                        .filter(edge -> edge.enabled()
                                && edge.sourceId().equals(from)
                                && edge.targetId().equals(to))
                        .map(Relation::id)
                        .sorted()
                        .toList();
                var resolution = switch (candidates.size()) {
                    case 0 -> Resolution.UNAVAILABLE;
                    case 1 -> Resolution.EXACT;
                    default -> Resolution.AMBIGUOUS;
                };
                if (resolution == Resolution.EXACT) edges.add(candidates.getFirst());
                else limits.add(resolution == Resolution.AMBIGUOUS ? "AMBIGUOUS_RELATION" : "RELATION_UNAVAILABLE");
                steps.add(new Step(from, to, candidates, resolution));
            }
            return new Path(ids, List.copyOf(steps), counted);
        }

        private void rankedNodes() {
            var raw = fields(result.get("metrics"));
            var degree = fields(raw.get("degree"));
            var betweenness = fields(raw.get("betweenness"));
            var bridge = Set.copyOf(strings(raw.get("bridgeCandidates")));
            require(degree.keySet().equals(betweenness.keySet())
                    && scopeIds.containsAll(degree.keySet())
                    && degree.keySet().containsAll(bridge));
            metrics = degree.keySet().stream()
                    .sorted()
                    .map(id -> new Metric(id, number(degree.get(id)), number(betweenness.get(id)), bridge.contains(id)))
                    .toList();
            nodes.addAll(degree.keySet());
            limits.add("INFERRED_METRICS");
        }

        private void subgraph() {
            var actualEdges = index(snapshot.relations(), Relation::id);
            for (Object vertex : items(result.get("entities"))) {
                var id = fields(vertex).get("id");
                require(id instanceof String && scopeIds.contains(id));
                nodes.add((String) id);
            }
            for (Object relation : items(result.get("relations"))) {
                var fields = fields(relation);
                var resolved = actualEdges.get(fields.get("id"));
                require(resolved != null
                        && resolved.sourceId().equals(fields.get("sourceId"))
                        && resolved.targetId().equals(fields.get("targetId")));
                if (nodes.contains(resolved.sourceId()) && nodes.contains(resolved.targetId()))
                    edges.add(resolved.id());
                else limits.add("PAGED_RELATION_ENDPOINT");
            }
        }

        void change(State previous) {
            type = Type.STATE_CHANGE;
            result = eventFields(
                    "version", "inputVersion", "outputVersion", "actionOrigin", "stateDiff", "changed", "evidence");
            var oldNodes = index(previous.entities(), Entity::id);
            var oldEdges = index(previous.relations(), Relation::id);
            var newNodes = index(snapshot.entities(), Entity::id);
            var newEdges = index(snapshot.relations(), Relation::id);
            newNodes.forEach((id, node) -> {
                if (!node.equals(oldNodes.get(id))) nodes.add(id);
            });
            newEdges.forEach((id, edge) -> {
                if (!edge.equals(oldEdges.get(id))) {
                    edges.add(id);
                    nodes.add(edge.sourceId());
                    nodes.add(edge.targetId());
                }
            });
            if (!newNodes.keySet().containsAll(oldNodes.keySet())
                    || !newEdges.keySet().containsAll(oldEdges.keySet())) {
                limits.add("REMOVED_FROM_SNAPSHOT");
            }
        }

        void trace(RunService.CausalTrace trace) {
            type = Type.CAUSAL_CHAIN;
            result = eventFields(
                    "actionOrigin", "relatedIds", "targetId", "affectedRelationIds", "inputVersion", "outputVersion");
            var related = new HashSet<>();
            if (result.get("targetId") instanceof String id) related.add(id);
            for (String key : List.of("relatedIds", "affectedRelationIds")) {
                if (result.get(key) instanceof List<?> ids) related.addAll(ids);
            }
            snapshot.entities().stream()
                    .map(Entity::id)
                    .filter(related::contains)
                    .forEach(nodes::add);
            snapshot.relations().stream()
                    .filter(edge -> related.contains(edge.id()))
                    .forEach(edge -> {
                        edges.add(edge.id());
                        nodes.add(edge.sourceId());
                        nodes.add(edge.targetId());
                    });
            causalLinks = trace.nodes().stream()
                    .map(node -> new CausalLink(
                            node.event().runId(),
                            node.event().sequence(),
                            node.via() == null ? null : node.via().runId(),
                            node.via() == null ? null : node.via().sequence(),
                            node.edge(),
                            node.eventType(),
                            node.simulationTime()))
                    .toList();
            if (trace.restricted()) limits.add("CAUSAL_RESTRICTED");
            if (trace.truncated()) limits.add("CAUSAL_TRUNCATED");
        }

        private Map<String, Object> eventFields(String... keys) {
            var selected = new LinkedHashMap<String, Object>();
            selected.put("eventType", event.eventType());
            for (String key : keys) {
                if (event.payload().containsKey(key))
                    selected.put(key, event.payload().get(key));
            }
            return selected;
        }

        GraphEvidenceView view() {
            return new GraphEvidenceView(
                    type,
                    runId,
                    event.runId(),
                    event.sequence(),
                    event.simulationTime(),
                    snapshot.version(),
                    historical,
                    "AUTHORIZED_RUN_GRAPH",
                    scopeIds,
                    snapshot,
                    List.copyOf(nodes),
                    List.copyOf(edges),
                    paths,
                    metrics,
                    causalLinks,
                    Set.copyOf(limits),
                    arguments,
                    result);
        }

        private static <T> Map<String, T> index(Collection<T> values, Function<T, String> identity) {
            return values.stream().collect(Collectors.toMap(identity, Function.identity()));
        }
    }
}
