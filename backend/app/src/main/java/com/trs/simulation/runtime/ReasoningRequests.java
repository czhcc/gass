package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.TaskRequest;
import com.trs.simulation.common.Json;
import com.trs.simulation.rule.TriggerRule.AgentRequest;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;
import org.springframework.jdbc.core.JdbcTemplate;

/** Persists rule-triggered work independently of delivery and model session lifetime. @author czhcc-trsdsj\codexsandboxoffline */
final class ReasoningRequests {
    private final JdbcTemplate db;
    private final RunStateRepository store;

    ReasoningRequests(JdbcTemplate db, RunStateRepository store) {
        this.db = db;
        this.store = store;
    }

    /** Separate limits, frozen only for runs with an agent response rule. @author czhcc-trsdsj\codexsandboxoffline */
    record Limits(
            int requests,
            int retries,
            int modelCalls,
            int tokensPerCall,
            long reservedTokens,
            int activeSeconds,
            int delegations,
            int actionsPerRun,
            int actionsPerRequest,
            int mcpCalls,
            int mcpTimeoutMillis,
            int mcpMaxBytes,
            int mcpMaxEntities,
            int mcpMaxRelations) {}

    Limits limits(String id) {
        String encoded =
                db.queryForObject("SELECT reasoning_limits_json FROM simulation_run WHERE id=?", String.class, id);
        return encoded == null ? null : Json.read(encoded, Limits.class);
    }

    int accepted(String id) {
        return db.queryForObject("SELECT COUNT(*) FROM simulation_agent_request WHERE run_id=?", Integer.class, id);
    }

    int actionCount(String id, int round) {
        return db.queryForObject("""
                SELECT COUNT(*) FROM simulation_reasoning_action
                WHERE run_id=? AND round=? AND JSON_EXTRACT(receipt_json,'$.accepted')=1
                """, Integer.class, id, round);
    }

    int actionCount(String id) {
        return db.queryForObject("""
                SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND JSON_EXTRACT(receipt_json,'$.accepted')=1
                """, Integer.class, id);
    }

    boolean actionBudgetReached(String id) {
        var limits = limits(id);
        return limits != null && actionCount(id) >= limits.actionsPerRun();
    }

    int failures(String id, int round) {
        return db.queryForObject(
                "SELECT failures FROM simulation_agent_request WHERE run_id=? AND round=?", Integer.class, id, round);
    }

    void failedAttempt(String id, Request request, String diagnostic) {
        store.append(
                id,
                "REASONING_REQUEST_ATTEMPT_FAILED",
                store.state(id).simulationTime(),
                request.spec().targetAgentId(),
                Map.of("requestId", request.id(), "round", request.round(), "diagnosticCode", diagnostic));
        db.update(
                "UPDATE simulation_agent_request SET failures=failures+1 WHERE run_id=? AND round=?",
                id,
                request.round());
    }

    boolean succeeded(String id, Request request) {
        return db.queryForObject("""
                SELECT COUNT(*) FROM simulation_task task JOIN simulation_agent_request work
                    ON work.run_id=task.run_id AND work.round=task.round
                WHERE work.run_id=? AND work.round=? AND task.parent_task_id IS NULL AND task.status='SUCCEEDED'
                    AND task.completed_sequence>work.resume_after_sequence
                """, Integer.class, id, request.round()) > 0;
    }

    /** A claimed request retains its frozen goal and permission ceiling. @author czhcc-trsdsj\codexsandboxoffline */
    record Request(String id, AgentRequest spec, int round, long lease, long inputVersion, Long coverageRevision) {
        TaskRequest task() {
            return new TaskRequest(spec.objective(), spec.scopeIds(), spec.allowedActions(), null);
        }
    }

    /** Shared identity for capacity, merge and admission. @author czhcc-trsdsj\codexsandboxoffline */
    private record Admission(String spec, String key, Long window, String merged, boolean duplicate) {}

    private Admission admission(String id, long due, RuleWork.Cause cause, AgentRequest input) {
        var normalized = new AgentRequest(
                input.targetAgentId(),
                input.objective(),
                input.scopeIds().stream().sorted().toList(),
                input.allowedActions().stream().sorted().toList(),
                input.delayTicks(),
                input.mergeKey(),
                input.mergeWindowTicks(),
                input.externalIds().entrySet().stream()
                        .collect(java.util.stream.Collectors.toMap(
                                Map.Entry::getKey,
                                entry -> entry.getValue().stream().sorted().toList(),
                                (first, second) -> first,
                                java.util.TreeMap::new)));
        String spec = Json.write(normalized);
        String key = key(cause, spec, due);
        if (db.queryForObject("""
                SELECT COUNT(*) FROM simulation_agent_request_source WHERE run_id=? AND source_key=?
                """, Integer.class, id, key) > 0) {
            return new Admission(spec, key, null, null, true);
        }
        Long window = input.mergeWindowTicks() == null ? null : due / input.mergeWindowTicks();
        String merged = window == null
                ? null
                : db.queryForList("""
                SELECT request_id FROM simulation_agent_request
                WHERE run_id=? AND rule_id=? AND rule_revision=? AND request_json=? AND merge_window=?
                    AND status='PENDING' AND claimed_sequence IS NULL
                ORDER BY enqueue_order LIMIT 1
                """, String.class, id, cause.ruleId(), cause.ruleRevision(), spec, window).stream()
                        .findFirst()
                        .orElse(null);
        return new Admission(spec, key, window, merged, false);
    }

    boolean addsRequest(String id, long due, RuleWork.Cause cause, AgentRequest input) {
        var candidate = admission(id, due, cause, input);
        return !candidate.duplicate() && candidate.merged() == null;
    }

    void enqueue(String id, long due, int priority, RuleWork.Cause cause, AgentRequest input) {
        var candidate = admission(id, due, cause, input);
        if (candidate.duplicate()) return;
        String requestId = candidate.merged() == null ? candidate.key() : candidate.merged();
        var ref = cause.causeEventRef();
        store.append(
                id,
                candidate.merged() == null ? "REASONING_REQUEST_ENQUEUED" : "REASONING_REQUEST_MERGED",
                store.state(id).simulationTime(),
                input.targetAgentId(),
                Map.of(
                        "requestId",
                        requestId,
                        "causeEventRef",
                        ref,
                        "correlationId",
                        cause.correlationId(),
                        "ruleId",
                        cause.ruleId(),
                        "ruleRevision",
                        cause.ruleRevision(),
                        "dueSimulationTime",
                        due,
                        "priority",
                        priority));
        long sequence = store.eventCount(id);
        if (candidate.merged() == null) {
            db.update(
                    """
                    INSERT INTO simulation_agent_request
                        (run_id,request_id,rule_id,rule_revision,request_json,merge_window,due_time,priority,
                         created_sequence,enqueue_order)
                    VALUES (?,?,?,?,?,?,?,?,?,(SELECT COALESCE(MAX(enqueue_order),0)+1
                        FROM simulation_agent_request WHERE run_id=?))
                    """,
                    id,
                    candidate.key(),
                    cause.ruleId(),
                    cause.ruleRevision(),
                    candidate.spec(),
                    candidate.window(),
                    due,
                    priority,
                    sequence,
                    id);
        }
        db.update("""
                INSERT INTO simulation_agent_request_source
                    (run_id,request_id,source_key,source_run_id,source_sequence,recorded_sequence) VALUES (?,?,?,?,?,?)
                """, id, requestId, candidate.key(), ref.runId(), ref.sequence(), sequence);
    }

    Long nextDue(String id) {
        return db.queryForObject("""
                SELECT MIN(due_time) FROM simulation_agent_request
                WHERE run_id=? AND status IN ('PENDING','RUNNING','WAITING_INPUT')
                """, Long.class, id);
    }

    long unfinished(String id) {
        return db.queryForObject("""
                SELECT COUNT(*) FROM simulation_agent_request
                WHERE run_id=? AND status IN ('PENDING','RUNNING','WAITING_INPUT')
                """, Long.class, id);
    }

    boolean assign(String id, long time, int round) {
        var due = db.queryForList("""
                SELECT request_id FROM simulation_agent_request WHERE run_id=? AND due_time<=? AND status='PENDING'
                ORDER BY due_time,priority DESC,enqueue_order,request_id LIMIT 1
                """, String.class, id, time);
        if (due.isEmpty()) return false;
        db.update(
                "UPDATE simulation_agent_request SET round=?,status='RUNNING' WHERE run_id=? AND request_id=?",
                round,
                id,
                due.getFirst());
        return true;
    }

    Request begin(String id, int round) {
        var row = request(id, round);
        if (row == null) return null;
        long version = store.state(id).version();
        Long coverage = coverageRevision(id);
        var data = new java.util.LinkedHashMap<String, Object>(
                Map.of("requestId", row.id(), "round", round, "inputVersion", version));
        if (coverage != null) data.put("coverageRevision", coverage);
        store.append(
                id,
                "REASONING_REQUEST_CLAIMED",
                store.state(id).simulationTime(),
                row.spec().targetAgentId(),
                data);
        long lease = store.eventCount(id);
        db.update("""
                UPDATE simulation_agent_request SET status='RUNNING',claimed_sequence=COALESCE(claimed_sequence,?),
                    lease_sequence=?, input_version=?, coverage_revision=?, attempts=attempts+1
                WHERE run_id=? AND round=?
                """, lease, lease, version, coverage, id, round);
        return new Request(row.id(), row.spec(), round, lease, version, coverage);
    }

    Request request(String id, int round) {
        return db
                .query(
                        """
                SELECT request_id,request_json,COALESCE(lease_sequence,0),COALESCE(input_version,0),coverage_revision
                FROM simulation_agent_request WHERE run_id=? AND round=? AND status IN ('RUNNING','WAITING_INPUT')
                """,
                        (row, n) -> new Request(
                                row.getString(1),
                                Json.read(row.getString(2), AgentRequest.class),
                                round,
                                row.getLong(3),
                                row.getLong(4),
                                row.getObject(5) == null ? null : row.getLong(5)),
                        id,
                        round)
                .stream()
                .findFirst()
                .orElse(null);
    }

    boolean owns(String id, Request lease) {
        var current = request(id, lease.round());
        return current != null
                && current.lease() == lease.lease()
                && Objects.equals(lease.coverageRevision(), coverageRevision(id));
    }

    Set<String> scope(String id, Request request) {
        var scope = new TreeSet<>(request.spec().scopeIds());
        request.spec()
                .externalIds()
                .forEach((provider, ids) -> db.queryForList("""
                SELECT identities_json FROM simulation_knowledge_import
                WHERE run_id=? AND provider_code=? ORDER BY import_order DESC LIMIT 1
                """, String.class, id, provider)
                        .forEach(document -> {
                            var identities =
                                    Json.read(document, com.trs.simulation.knowledge.SubgraphImport.Identities.class);
                            ids.stream()
                                    .map(identities.entities()::get)
                                    .filter(Objects::nonNull)
                                    .forEach(scope::add);
                        }));
        return scope;
    }

    void invalidateLease(String id) {
        db.update(
                "UPDATE simulation_agent_request SET lease_sequence=NULL WHERE run_id=? AND lease_sequence IS NOT NULL",
                id);
    }

    void waitForInput(String id, int round) {
        var request = request(id, round);
        if (request != null && db.queryForObject("""
                SELECT COUNT(*) FROM simulation_agent_request WHERE run_id=? AND round=? AND status='RUNNING'
                """, Integer.class, id, round) == 1) {
            finish(id, request, "WAITING_INPUT");
        }
    }

    void finish(String id, Request request, String status) {
        if (request == null) return;
        store.append(
                id,
                "REASONING_REQUEST_" + status,
                store.state(id).simulationTime(),
                request.spec().targetAgentId(),
                Map.of(
                        "requestId",
                        request.id(),
                        "round",
                        request.round(),
                        "stateVersion",
                        store.state(id).version()));
        boolean waiting = "WAITING_INPUT".equals(status);
        db.update(
                """
                UPDATE simulation_agent_request SET status=?,completed_sequence=?,lease_sequence=NULL,
                    resume_after_sequence=CASE WHEN ?=1 THEN ? ELSE resume_after_sequence END
                WHERE run_id=? AND round=?
                """,
                status,
                waiting ? null : store.eventCount(id),
                waiting ? 1 : 0,
                store.eventCount(id),
                id,
                request.round());
    }

    void cancel(String id) {
        db.update("""
                UPDATE simulation_agent_request SET status='CANCELLED',completed_sequence=?,lease_sequence=NULL
                WHERE run_id=? AND status IN ('PENDING','RUNNING','WAITING_INPUT')
                """, store.eventCount(id), id);
    }

    List<Map<String, Object>> list(String id, long now) {
        return db
                .query(
                        """
        SELECT request_id,rule_id,rule_revision,due_time,priority,status,round,input_version,coverage_revision,attempts
                FROM simulation_agent_request WHERE run_id=? ORDER BY due_time,priority DESC,enqueue_order
                """,
                        (row, n) -> {
                            var info = new java.util.LinkedHashMap<String, Object>();
                            String requestId = row.getString("request_id");
                            info.put("requestId", requestId);
                            info.put("ruleId", row.getString("rule_id"));
                            info.put("ruleRevision", row.getInt("rule_revision"));
                            info.put("dueSimulationTime", row.getLong("due_time"));
                            info.put("priority", row.getInt("priority"));
                            String status = row.getString("status");
                            info.put(
                                    "status",
                                    "PENDING".equals(status) && row.getLong("due_time") <= now ? "READY" : status);
                            info.put("round", row.getObject("round"));
                            info.put("inputVersion", row.getObject("input_version"));
                            info.put("coverageRevision", row.getObject("coverage_revision"));
                            info.put("attempts", row.getInt("attempts"));
                            return info;
                        },
                        id)
                .stream()
                .map(info -> {
                    info.put(
                            "sources",
                            db.query(
                                    """
                    SELECT source_run_id,source_sequence FROM simulation_agent_request_source
                    WHERE run_id=? AND request_id=? ORDER BY recorded_sequence,source_key
                    """,
                                    (row, n) -> new RuleWork.EventRef(row.getString(1), row.getLong(2)),
                                    id,
                                    info.get("requestId")));
                    info.put(
                            "taskIds",
                            info.get("round") == null
                                    ? List.of()
                                    : db.queryForList("""
                            SELECT task_id FROM simulation_task WHERE run_id=? AND round=? ORDER BY created_sequence
                            """, String.class, id, info.get("round")));
                    return (Map<String, Object>) info;
                })
                .toList();
    }

    private Long coverageRevision(String id) {
        var coverage = store.knowledgeCoverage(id);
        return coverage == null ? null : coverage.revision();
    }

    private static String key(RuleWork.Cause cause, String spec, long due) {
        String identity = Json.write(List.of(cause.causeEventRef(), cause.ruleId(), cause.ruleRevision(), spec, due));
        try {
            return "request:"
                    + HexFormat.of()
                            .formatHex(MessageDigest.getInstance("SHA-256")
                                    .digest(identity.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 unavailable", impossible);
        }
    }
}
