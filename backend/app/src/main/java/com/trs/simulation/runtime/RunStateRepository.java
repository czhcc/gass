package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.evidence.ObjectiveProof;
import com.trs.simulation.graph.KnowledgeCoverage;
import com.trs.simulation.objective.ObjectiveContractResolver;
import com.trs.simulation.state.VisibilityPolicy;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;

/** Reads frozen run data and maintains the durable event log. @author czhcc-trsdsj\codexsandboxoffline */
final class RunStateRepository {
    private final JdbcTemplate db;
    private final Map<String, ObjectiveContract> legacyObjectives =
            java.util.Collections.synchronizedMap(new LinkedHashMap<>(64, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<String, ObjectiveContract> eldest) {
                    return size() > 128;
                }
            });

    RunStateRepository(JdbcTemplate db) {
        this.db = db;
    }

    State state(String id) {
        return Json.read(one("SELECT state_json FROM simulation_run WHERE id=?", id), State.class);
    }

    State replay(String id, long version) {
        return Json.read(
                one("SELECT state_json FROM simulation_snapshot WHERE run_id=? AND version=?", id, version),
                State.class);
    }

    State stateAtEvent(Event event) {
        String id = event.runId();
        var versions = db.queryForList("""
                SELECT JSON_EXTRACT(payload_json,'$.version') FROM simulation_event
                WHERE run_id=? AND sequence_no<=? AND event_type IN ('WORLD_STATE_CHANGED','WORLD_EXPANDED')
                ORDER BY sequence_no DESC LIMIT 1
                """, Long.class, id, event.sequence());
        var snapshot = versions.isEmpty()
                ? Json.read(
                        one("SELECT state_json FROM simulation_snapshot WHERE run_id=? ORDER BY version LIMIT 1", id),
                        State.class)
                : replay(id, versions.getFirst());
        return new State(id, event.simulationTime(), snapshot.version(), snapshot.entities(), snapshot.relations());
    }

    List<Event> events(String id, long after) {
        state(id);
        return db.query(
                "SELECT * FROM simulation_event WHERE run_id=? AND sequence_no>? ORDER BY sequence_no LIMIT" + " 2000",
                (r, n) -> new Event(
                        id,
                        r.getLong("sequence_no"),
                        r.getString("event_type"),
                        r.getLong("simulation_time"),
                        r.getString("agent_id"),
                        Json.read(r.getString("payload_json"), Map.class)),
                id,
                after);
    }

    List<Event> fieldHistory(String id) {
        return fieldHistory(id, null);
    }

    List<Event> fieldHistory(String id, Long sequence) {
        // A branch's baseline was taken at its recorded parent sequence, which remains immutable.
        return db.query(
                """
                WITH RECURSIVE lineage(run_id,depth,through_sequence) AS (
                    SELECT ?,0,?
                    UNION ALL
                    SELECT b.parent_run_id,l.depth+1,b.parent_sequence
                    FROM simulation_branch b JOIN lineage l ON b.run_id=l.run_id
                )
                SELECT e.* FROM lineage l JOIN simulation_event e ON e.run_id=l.run_id
                WHERE (l.through_sequence IS NULL OR e.sequence_no<=l.through_sequence)
                  AND e.event_type IN ('WORLD_EXPANDED','WORLD_STATE_CHANGED')
                ORDER BY l.depth DESC,e.sequence_no
                """,
                (row, index) -> new Event(
                        row.getString("run_id"),
                        row.getLong("sequence_no"),
                        row.getString("event_type"),
                        row.getLong("simulation_time"),
                        row.getString("agent_id"),
                        Json.read(row.getString("payload_json"), Map.class)),
                id,
                sequence);
    }

    Event event(RuleWork.EventRef ref) {
        var event = eventOrNull(ref);
        if (event == null) throw new IllegalStateException("Rule source event is missing");
        return event;
    }

    Event eventOrNull(RuleWork.EventRef ref) {
        return db
                .query(
                        """
                SELECT simulation_time,event_type,agent_id,payload_json FROM simulation_event
                WHERE run_id=? AND sequence_no=?
                """,
                        (row, index) -> new Event(
                                ref.runId(),
                                ref.sequence(),
                                row.getString("event_type"),
                                row.getLong("simulation_time"),
                                row.getString("agent_id"),
                                Json.read(row.getString("payload_json"), Map.class)),
                        ref.runId(),
                        ref.sequence())
                .stream()
                .findFirst()
                .orElse(null);
    }

    ObjectiveProof.Context objectiveContext(String id) {
        var scene = scopedScenario(id);
        var current = state(id);
        var root = scene.team() == null
                ? null
                : scene.agents().stream()
                        .filter(role -> scene.team().rootAgentId().equals(role.id()))
                        .findFirst()
                        .orElse(null);
        return new ObjectiveProof.Context(
                scene,
                initialState(id),
                current,
                root == null ? Set.of() : VisibilityPolicy.readableIds(root, current),
                root == null ? null : root.id(),
                knowledgeCoverage(id));
    }

    State initialState(String id) {
        var world = frozenWorld(id);
        return new State(id, 0, 0, world.entities(), world.relations());
    }

    World frozenWorld(String id) {
        return Json.read(one("SELECT world_json FROM simulation_run WHERE id=?", id), World.class);
    }

    Scenario scenario(String id) {
        var scene = storedScenario(id);
        var policy = scene.evaluationPolicy();
        if (scene.objective() == null
                || policy == null
                || "CONDITIONS".equals(policy.mode())
                || policy.objectiveContract() != null) {
            return scene;
        }
        var contract = legacyObjectives.get(id);
        if (contract == null) {
            contract = ObjectiveContractResolver.resolve(scene, frozenWorld(id).entities());
            legacyObjectives.put(id, contract);
        }
        return ObjectiveContractResolver.attach(scene, contract);
    }

    Scenario storedScenario(String id) {
        return Json.read(one("SELECT scenario_json FROM simulation_run WHERE id=?", id), Scenario.class);
    }

    Scenario scopedScenario(String id) {
        return scopedScenario(id, null);
    }

    Scenario scopedScenario(String id, Long throughSequence) {
        var scene = scenario(id);
        if (scene.expansionPolicy() == null) {
            return scene;
        }
        var readers = new HashMap<String, Set<String>>();
        var actionRoles = new HashMap<String, Set<String>>();
        for (var receipt : db.query(
                "SELECT receipt_json FROM simulation_knowledge_import WHERE run_id=? AND event_sequence<=?",
                (row, index) -> Json.read(row.getString(1), KnowledgeExpansionService.Receipt.class),
                id,
                throughSequence == null ? Long.MAX_VALUE : throughSequence)) {
            receipt.readers()
                    .forEach((role, objects) -> readers.computeIfAbsent(role, key -> new HashSet<>())
                            .addAll(objects));
            receipt.actionRoles()
                    .forEach((role, objects) -> actionRoles
                            .computeIfAbsent(role, key -> new HashSet<>())
                            .addAll(objects));
        }
        db.queryForList(
                        "SELECT role_id,object_id FROM simulation_knowledge_revocation WHERE run_id=? AND event_sequence<=?",
                        id,
                        throughSequence == null ? Long.MAX_VALUE : throughSequence)
                .forEach(row -> {
                    var role = row.get("role_id");
                    var object = row.get("object_id");
                    if (readers.containsKey(role)) {
                        readers.get(role).remove(object);
                    }
                    if (actionRoles.containsKey(role)) {
                        actionRoles.get(role).remove(object);
                    }
                });
        if (readers.isEmpty()) {
            return scene;
        }
        var roles = scene.agents().stream()
                .map(role -> VisibilityPolicy.grantRunAccess(
                        role, readers.getOrDefault(role.id(), Set.of()), actionRoles.getOrDefault(role.id(), Set.of())))
                .toList();
        return new Scenario(
                scene.id(),
                scene.name(),
                scene.worldId(),
                roles,
                scene.maxSteps(),
                scene.maxEvents(),
                scene.team(),
                scene.objective(),
                scene.scheduling(),
                scene.evaluationPolicy(),
                scene.ruleIds(),
                scene.expansionPolicy());
    }

    Set<String> importedEntities(String runId, Map<String, List<String>> identities) {
        var objects = new java.util.TreeSet<String>();
        identities.forEach((source, externalIds) -> db.queryForList("""
                SELECT identities_json FROM simulation_knowledge_import
                WHERE run_id=? AND provider_code=? ORDER BY import_order DESC LIMIT 1
                """, String.class, runId, source)
                .forEach(document -> {
                    var imported = Json.read(document, com.trs.simulation.knowledge.SubgraphImport.Identities.class);
                    externalIds.stream()
                            .map(imported.entities()::get)
                            .filter(java.util.Objects::nonNull)
                            .forEach(objects::add);
                }));
        return Set.copyOf(objects);
    }

    static final long KNOWLEDGE_CANDIDATE_TTL_MILLIS =
            java.time.Duration.ofMinutes(5).toMillis();

    boolean pendingKnowledgeReview(String id) {
        var revision = knowledgeCoverage(id);
        if (revision == null) {
            return false;
        }
        return db.queryForObject(
                        """
                SELECT COUNT(*) FROM simulation_knowledge_candidate
                WHERE run_id=? AND task_id IS NOT NULL AND import_requested=1
                AND response_json IS NOT NULL AND created_at>?
                AND state_version=JSON_EXTRACT((SELECT state_json FROM simulation_run WHERE id=?),'$.version')
                AND coverage_revision=?
                """,
                        Long.class,
                        id,
                        System.currentTimeMillis() - KNOWLEDGE_CANDIDATE_TTL_MILLIS,
                        id,
                        revision.revision())
                > 0;
    }

    KnowledgeCoverage knowledgeCoverage(String id) {
        if (scenario(id).expansionPolicy() == null) {
            return null;
        }
        return new KnowledgeCoverage(id, db.queryForObject("""
                SELECT COALESCE(MAX(sequence_no),0) FROM simulation_event
                WHERE run_id=? AND event_type IN ('WORLD_EXPANDED','EXTERNAL_GRANT_REVOKED')
                """, Long.class, id));
    }

    KnowledgeCoverage knowledgeCoverageAt(String id, long sequence) {
        if (storedScenario(id).expansionPolicy() == null) return null;
        var revision = db.queryForObject("""
                SELECT COALESCE(MAX(sequence_no),0) FROM simulation_event
                WHERE run_id=? AND sequence_no<=? AND event_type IN ('WORLD_EXPANDED','EXTERNAL_GRANT_REVOKED')
                """, Long.class, id, sequence);
        return new KnowledgeCoverage(id, revision);
    }

    void saveGraph(State current, State next) {
        if (current.version() == next.version()) {
            return;
        }
        int updated = db.update(
                "UPDATE simulation_run SET state_json=? WHERE id=? AND JSON_EXTRACT(state_json,'$.version')=?",
                Json.write(next),
                current.runId(),
                current.version());
        if (updated != 1) {
            throw new IllegalStateException("World version conflict");
        }
        db.update("INSERT INTO simulation_snapshot VALUES (?,?,?)", current.runId(), next.version(), Json.write(next));
    }

    long businessChangeCount(String id) {
        return state(id).version()
                - db.queryForObject("SELECT MIN(version) FROM simulation_snapshot WHERE run_id=?", Long.class, id)
                - db.queryForObject("""
                        SELECT COUNT(*) FROM simulation_event
                        WHERE run_id=? AND event_type='WORLD_EXPANDED' AND JSON_EXTRACT(payload_json,'$.changed')=1
                        """, Long.class, id);
    }

    int eventCount(String id) {
        return db.queryForObject("SELECT COUNT(*) FROM simulation_event WHERE run_id=?", Integer.class, id);
    }

    void append(String id, String type, long time, String agent, Map<String, Object> payload) {
        db.update(
                "INSERT INTO simulation_event VALUES (?,(SELECT COALESCE(MAX(sequence_no),0)+1 FROM"
                        + " simulation_event WHERE run_id=?),?,?,?,?)",
                id,
                id,
                type,
                time,
                agent,
                Json.write(payload));
    }

    private String one(String sql, Object... args) {
        return db.query(sql, (r, n) -> r.getString(1), args).stream()
                .findFirst()
                .orElseThrow(() -> new NoSuchElementException("Run/checkpoint not found"));
    }

    int decisionCount(String id, String agent) {
        return db.queryForObject(
                "SELECT COUNT(*) FROM simulation_event WHERE run_id=? AND agent_id=? AND"
                        + " event_type='AGENT_STARTED'",
                Integer.class,
                id,
                agent);
    }

    boolean hasEnded(String id, String agent) {
        return db.queryForObject(
                        "SELECT COUNT(*) FROM simulation_event WHERE run_id=? AND agent_id=? AND"
                                + " event_type='ACTION_ACCEPTED' AND"
                                + " JSON_EXTRACT(payload_json,'$.actionType')='END'",
                        Integer.class,
                        id,
                        agent)
                > 0;
    }

    Map<String, Object> usage(String id) {
        var rows = db.queryForList("SELECT requests,reserved_tokens FROM simulation_usage WHERE run_id=?", id);
        return rows.isEmpty() ? Map.of("requests", 0, "reserved_tokens", 0) : rows.getFirst();
    }
}
