package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.state.VisibilityPolicy;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;

/** Bounded read-only traversal of persisted simulation links. @author czhcc-trsdsj\codexsandboxoffline */
final class CausalTraceReader {
    private static final String CAUSE = "CAUSE";
    private static final String EFFECT = "EFFECT";
    private final JdbcTemplate db;
    private final RunStateRepository store;

    CausalTraceReader(JdbcTemplate db, RunStateRepository store) {
        this.db = db;
        this.store = store;
    }

    private record Hop(RunService.EventCoordinate event, RunService.EventCoordinate via, String edge, int depth) {}

    RunService.CausalTrace read(String runId, long sequence, int depth, int limit) {
        return read(runId, runId, sequence, depth, limit);
    }

    RunService.CausalTrace read(String runId, String origin, long sequence, int depth, int limit) {
        if (sequence < 1 || depth < 0 || depth > 5 || limit < 1 || limit > 50) {
            throw new IllegalArgumentException("Causal trace requires a valid sequence, depth 0–5 and limit 1–50");
        }
        var readable = authorizedScope(runId);
        var lineage = lineage(runId);
        var visited = new HashSet<RunService.EventCoordinate>();
        var nodes = new ArrayList<RunService.CausalNode>();
        var queue = new ArrayDeque<Hop>();
        queue.add(new Hop(new RunService.EventCoordinate(origin, sequence), null, "ROOT", 0));
        boolean restricted = false;
        boolean truncated = false;
        int inspected = 0;
        while (!queue.isEmpty()) {
            var hop = queue.remove();
            if (!visited.add(hop.event())) continue;
            if (++inspected > limit * 4) {
                restricted = true;
                break;
            }
            var event = resolve(hop.event(), lineage);
            if (event == null || readable == null || !visible(event, readable)) {
                restricted = true;
                continue;
            }
            if (nodes.size() == limit) {
                truncated = true;
                break;
            }
            nodes.add(node(event, hop));
            var causes = causes(event, limit + 1);
            var effects = effects(event, runId, lineage.get(event.runId()), limit + 1);
            if (hop.depth() >= depth) {
                for (var neighbor : java.util.stream.Stream.concat(causes.stream(), effects.stream())
                        .distinct()
                        .toList()) {
                    if (visited.contains(neighbor)) continue;
                    var candidate = resolve(neighbor, lineage);
                    if (candidate != null && visible(candidate, readable)) truncated = true;
                    else restricted = true;
                }
                continue;
            }
            for (var cause : causes) {
                if (!cause.runId().equals(event.runId()) || cause.sequence() < event.sequence()) {
                    queue.add(new Hop(cause, hop.event(), CAUSE, hop.depth() + 1));
                }
            }
            for (var effect : effects) {
                queue.add(new Hop(effect, hop.event(), EFFECT, hop.depth() + 1));
            }
        }
        return new RunService.CausalTrace(List.copyOf(nodes), truncated, restricted, null);
    }

    State snapshot(String runId, String ancestor, long sequence) {
        var event = resolve(new RunService.EventCoordinate(ancestor, sequence), lineage(runId));
        var scope = authorizedScope(runId);
        if (event == null || scope == null || !visible(event, scope)) {
            throw new IllegalArgumentException("Causal snapshot is unavailable in this run history");
        }
        return VisibilityPolicy.project(store.stateAtEvent(event), scope);
    }

    Event authorizedEvent(String runId, String origin, long sequence, Set<String> scope) {
        var event = resolve(new RunService.EventCoordinate(origin, sequence), lineage(runId));
        if (event == null || scope == null || !visible(event, scope)) {
            throw new NoSuchElementException("Graph evidence unavailable");
        }
        return event;
    }

    Set<String> authorizedScope(String runId) {
        var scene = store.scopedScenario(runId);
        var role = scene.team() == null
                ? null
                : scene.agents().stream()
                        .filter(agent -> scene.team().rootAgentId().equals(agent.id()))
                        .findFirst()
                        .orElse(null);
        return role == null ? null : VisibilityPolicy.readableIds(role, store.state(runId));
    }

    private Map<String, Long> lineage(String id) {
        var limits = new LinkedHashMap<String, Long>();
        db.query(
                """
                WITH RECURSIVE lineage(run_id,through_sequence,depth) AS (
                    SELECT ?,?,0
                    UNION ALL
                    SELECT b.parent_run_id,b.parent_sequence,l.depth+1
                    FROM simulation_branch b JOIN lineage l ON b.run_id=l.run_id WHERE l.depth<32
                )
                SELECT run_id,through_sequence FROM lineage
                """,
                row -> {
                    limits.put(row.getString(1), row.getLong(2));
                },
                id,
                store.eventCount(id));
        return limits;
    }

    private Event resolve(RunService.EventCoordinate point, Map<String, Long> lineage) {
        if (point.sequence() <= 0 || point.sequence() > lineage.getOrDefault(point.runId(), 0L)) return null;
        return store.eventOrNull(new RuleWork.EventRef(point.runId(), point.sequence()));
    }

    private boolean visible(Event event, Set<String> readable) {
        var protectedIds = new HashSet<String>();
        collectHidden(store.stateAtEvent(event), readable, protectedIds);
        collectHidden(store.initialState(event.runId()), readable, protectedIds);
        var fields = new LinkedHashMap<>(event.payload());
        // Whole snapshots contain unrelated state. Never project those snapshots from this endpoint.
        fields.remove("before");
        fields.remove("after");
        return VisibilityPolicy.referencesVisible(fields, protectedIds);
    }

    private static void collectHidden(State state, Set<String> readable, Set<String> hidden) {
        state.entities().stream()
                .filter(entity -> !readable.contains(entity.id()))
                .forEach(entity -> hidden.add(entity.id()));
        state.relations().stream()
                .filter(relation -> !readable.contains(relation.sourceId()) || !readable.contains(relation.targetId()))
                .forEach(relation -> hidden.add(relation.id()));
    }

    private static RunService.CausalNode node(Event event, Hop hop) {
        var metadata = new LinkedHashMap<String, Object>();
        for (var key : List.of(
                "ruleId",
                "ruleRevision",
                "requestId",
                "taskId",
                "actionRunId",
                "actionOrigin",
                "inputVersion",
                "outputVersion",
                "relatedIds",
                "stateDiff",
                "receiptId")) {
            if (event.payload().containsKey(key))
                metadata.put(key, event.payload().get(key));
        }
        return new RunService.CausalNode(
                hop.event(), hop.via(), hop.edge(), event.eventType(), event.simulationTime(), metadata);
    }

    private List<RunService.EventCoordinate> causes(Event event, int limit) {
        var causes = new ArrayList<RunService.EventCoordinate>();
        if (event.payload().get("causeEventRef") instanceof Map<?, ?> ref
                && ref.get("runId") instanceof String id
                && ref.get("sequence") instanceof Number sequence) {
            causes.add(new RunService.EventCoordinate(id, sequence.longValue()));
        }
        if (event.payload().get("actionRunId") instanceof String action) {
            causes.addAll(db.query("""
                    SELECT run_id,sequence_no FROM simulation_event
                    WHERE run_id=? AND sequence_no<? AND event_type='ACTION_ACCEPTED'
                    AND JSON_EXTRACT(payload_json,'$.actionRunId')=? ORDER BY sequence_no DESC LIMIT 1
                    """, CausalTraceReader::coordinate, event.runId(), event.sequence(), action));
        }
        if (event.payload().get("requestId") instanceof String request) {
            causes.addAll(
                    db.query("""
                    SELECT source_run_id,source_sequence FROM simulation_agent_request_source
                    WHERE run_id=? AND request_id=? AND recorded_sequence<=?
                    ORDER BY recorded_sequence LIMIT ?
                    """, CausalTraceReader::coordinate, event.runId(), request, event.sequence(), limit));
        }
        if (event.payload().get("taskId") instanceof String task) {
            causes.addAll(db.query("""
                    SELECT run_id,created_sequence FROM simulation_task
                    WHERE run_id=? AND task_id=? AND created_sequence<?
                    """, CausalTraceReader::coordinate, event.runId(), task, event.sequence()));
        }
        return causes;
    }

    private List<RunService.EventCoordinate> effects(Event event, String queryRun, long through, int limit) {
        return db.query(
                """
                SELECT run_id,sequence_no FROM simulation_event
                WHERE ((run_id=? AND sequence_no>? AND sequence_no<=?) OR (run_id=? AND run_id<>?))
                AND ((JSON_EXTRACT(payload_json,'$.causeEventRef.runId')=?
                   AND JSON_EXTRACT(payload_json,'$.causeEventRef.sequence')=?)
                   OR (run_id=? AND JSON_EXTRACT(payload_json,'$.actionRunId')=?)
                   OR (run_id=? AND JSON_EXTRACT(payload_json,'$.requestId')=?)
                   OR (run_id=? AND JSON_EXTRACT(payload_json,'$.taskId')=?))
                ORDER BY run_id,sequence_no LIMIT ?
                """,
                CausalTraceReader::coordinate,
                event.runId(),
                event.sequence(),
                through,
                queryRun,
                event.runId(),
                event.runId(),
                event.sequence(),
                event.runId(),
                "ACTION_ACCEPTED".equals(event.eventType()) ? event.payload().get("actionRunId") : null,
                event.runId(),
                "REASONING_REQUEST_ENQUEUED".equals(event.eventType())
                        ? event.payload().get("requestId")
                        : null,
                event.runId(),
                event.eventType().endsWith("_STARTED") || "SUBTASK_DISPATCHED".equals(event.eventType())
                        ? event.payload().get("taskId")
                        : null,
                limit);
    }

    private static RunService.EventCoordinate coordinate(java.sql.ResultSet row, int index)
            throws java.sql.SQLException {
        return new RunService.EventCoordinate(row.getString(1), row.getLong(2));
    }
}
