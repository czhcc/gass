package com.trs.simulation.runtime;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.trs.simulation.SimulationTypes.AgentDefinition;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.common.Json;
import com.trs.simulation.evaluation.DerivedMetric;
import com.trs.simulation.evaluation.EvaluationContract;
import com.trs.simulation.evaluation.EvaluationMetrics;
import com.trs.simulation.evaluation.EvaluationMetrics.Change;
import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import com.trs.simulation.evaluation.EvaluationMetrics.Frame;
import com.trs.simulation.evaluation.EvaluationMetrics.Value;
import com.trs.simulation.state.VisibilityPolicy;
import com.trs.simulation.world.WorldService;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Versions user-confirmed evaluation inputs and reads deterministic values at persisted run coordinates. @author czhcc-trsdsj\czhcc */
@Service
public class BusinessEvaluationService {
    private static final int EVENT_LIMIT = 50_000;
    private static final int CONTRIBUTION_LIMIT = 10_000;
    private static final ObjectMapper EXACT =
            new ObjectMapper().enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS);

    /** A selectable business object and its declared or observable field names. @author czhcc-trsdsj\czhcc */
    public record Subject(String id, String name, String type, Set<String> fields) {}

    /** Editable draft and the issues that prevent its confirmation. @author czhcc-trsdsj\czhcc */
    public record Draft(
            EvaluationContract contract,
            List<Subject> subjects,
            Map<String, Set<String>> fields,
            List<String> issues) {}

    /** A reference to an observed event, as opposed to an inferred graph connection. @author czhcc-trsdsj\czhcc */
    public record Reference(String runId, long sequence, long tick, long version, String kind) {}

    /** A run-local observation and its evaluation, separate from the legacy engine outcome. @author czhcc-trsdsj\czhcc */
    public record Result(
            String status,
            EvaluationContract contract,
            List<Subject> subjects,
            long tick,
            long version,
            long sequence,
            long coverageRevision,
            String legacyOutcome,
            String terminationReason,
            Integer pendingWork,
            List<Value> values,
            List<Reference> references) {}

    private record Input(Scenario scenario, List<Subject> subjects, Map<String, Set<String>> fields) {}

    private record Snapshot(String runId, long sequence, long tick, long version, String kind) {}

    private record Lineage(String id, long cut) {}

    private record RunInfo(String status, String reason) {}

    private final JdbcTemplate db;
    private final WorldService worlds;
    private final RunStateRepository store;

    /** Uses the existing world service and persisted run tables. @author czhcc-trsdsj\czhcc */
    public BusinessEvaluationService(JdbcTemplate db, WorldService worlds) {
        this.db = db;
        this.worlds = worlds;
        this.store = new RunStateRepository(db);
    }

    /** Loads the last confirmed revision and safe configuration choices. @author czhcc-trsdsj\czhcc */
    public Draft configuration(String scenarioId) {
        var input = input(worlds.scenario(scenarioId));
        var current = latest(scenarioId);
        if (current == null) {
            current = new EvaluationContract(
                    0, input.scenario().objective(), "EVOLUTION", "SELECTED_OBJECTS", null, null, null, null, null, "");
        }
        return preview(input, current);
    }

    /** Resolves bindings without creating a scenario, publishing a metric, or invoking any model. @author czhcc-trsdsj\czhcc */
    public Draft preview(String scenarioId, EvaluationContract contract) {
        return preview(input(worlds.scenario(scenarioId)), contract);
    }

    /** Validates a draft against an unsaved scenario and its authorized world. @author czhcc-trsdsj\czhcc */
    public Draft preview(Scenario scene, EvaluationContract contract) {
        return preview(input(scene), contract);
    }

    /** Publishes a complete revision using optimistic concurrency. @author czhcc-trsdsj\czhcc */
    @Transactional
    public Draft confirm(String scenarioId, EvaluationContract contract) {
        var config = input(worlds.scenario(scenarioId));
        var draft = preview(config, contract);
        if (!draft.issues().isEmpty()) throw new IllegalArgumentException(String.join(" ", draft.issues()));
        var previous = latest(scenarioId);
        long latestRevision = previous == null ? 0 : previous.revision();
        if (contract.revision() != latestRevision) {
            throw new IllegalStateException("The evaluation changed; reload its current revision before confirming");
        }
        long next = latestRevision + 1;
        var definitions =
                contract.definitions().stream().map(d -> revision(d, next)).toList();
        var confirmed = new EvaluationContract(
                next,
                contract.objective(),
                contract.mode(),
                contract.scope(),
                contract.subjectIds(),
                contract.schemes(),
                contract.tick(),
                definitions,
                contract.criteria(),
                contract.limits());
        db.update(
                "INSERT INTO scenario_evaluation(scenario_id,revision,contract_json) VALUES (?,?,?)",
                scenarioId,
                next,
                Json.write(confirmed));
        return new Draft(confirmed, config.subjects(), config.fields(), List.of());
    }

    // Called within the run creation transaction, after the final world and scenario have been chosen.
    void freeze(String runId, Scenario scenario, World world, Long expectedRevision) {
        var contract = latest(scenario.id());
        if (expectedRevision != null && (contract == null || contract.revision() != expectedRevision)) {
            throw new IllegalStateException("The selected evaluation revision is no longer current");
        }
        if (contract == null) return;
        if (!preview(input(scenario, world), contract).issues().isEmpty()) {
            throw new IllegalStateException(
                    "Scenario or authorization changed; review its evaluation before creating a run");
        }
        db.update("UPDATE simulation_run SET business_evaluation_json=? WHERE id=?", Json.write(contract), runId);
    }

    /** Reads a metric observation without state writes, model calls, or external knowledge access. @author czhcc-trsdsj\czhcc */
    @Transactional(readOnly = true)
    public Result read(String id, Long sequence, Long expectedVersion) {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        var run = db.queryForObject(
                "SELECT status,termination_reason FROM simulation_run WHERE id=?",
                (row, index) -> new RunInfo(row.getString(1), row.getString(2)),
                id);
        var state = store.state(id);
        long tail = store.eventCount(id);
        long through = sequence == null ? tail : sequence;
        var requested = position(id, through);
        if (expectedVersion != null && requested.version() != expectedVersion) {
            throw new NoSuchElementException("The evaluation observation does not match this graph version");
        }
        var stored =
                db.queryForObject("SELECT business_evaluation_json FROM simulation_run WHERE id=?", String.class, id);
        if (stored == null)
            return result("NOT_CONFIGURED", null, List.of(), requested, null, List.of(), List.of(), through, tail, run);
        var contract = Json.read(stored, EvaluationContract.class);
        var currentRoot = root(store.scopedScenario(id));
        if (currentRoot == null) return restricted(requested, through, tail, run);
        var currentScope = VisibilityPolicy.readableIds(currentRoot, state);
        if (!currentScope.containsAll(contract.subjectIds())) return restricted(requested, through, tail, run);
        if (requested.tick() < contract.tick()) {
            return result(
                    "NOT_REACHED",
                    contract,
                    subjects(state, contract, currentScope),
                    requested,
                    null,
                    List.of(),
                    List.of(),
                    through,
                    tail,
                    run);
        }
        var observation = observation(id, through, contract.tick());
        if (observation == null || observation.tick() != contract.tick()) {
            return result(
                    "EVIDENCE_INSUFFICIENT",
                    contract,
                    subjects(state, contract, currentScope),
                    requested,
                    null,
                    List.of(),
                    List.of(),
                    through,
                    tail,
                    run);
        }
        // Use the selected frame for evaluation, even when the UI has moved to a later position.
        // 授权覆盖整个选择范围，指标只统计其声明类型。二者必须分开判定。
        var observed = authorizedFrame(observation, contract, currentScope);
        var at = observed.metrics();
        if (!observed.allowed().containsAll(contract.subjectIds())) {
            return restricted(observation, through, tail, run);
        }
        var lineage = lineage(id, observation.sequence());
        if (lineage.size() > 32 || lineage.stream().mapToLong(Lineage::cut).sum() > EVENT_LIMIT) {
            return limited(contract, at, observation, through, tail, run);
        }
        var initial = frame(initial(lineage.getLast().id()), contract, currentScope);
        var history = new ArrayList<Change>();
        var references = new ArrayList<Reference>();
        int contributions = at.entities().size() + initial.entities().size();
        if (contributions > CONTRIBUTION_LIMIT) return limited(contract, at, observation, through, tail, run);
        for (var segment : lineage.reversed()) {
            var changes = changes(segment);
            if (segment.cut() > EVENT_LIMIT || references.size() + changes.size() > EVENT_LIMIT) {
                return limited(contract, at, observation, through, tail, run);
            }
            for (var event : changes) {
                if (System.nanoTime() > deadline) return limited(contract, at, observation, through, tail, run);
                var frame = frame(event, contract, currentScope);
                contributions += frame.entities().size();
                if (contributions > CONTRIBUTION_LIMIT) return limited(contract, at, observation, through, tail, run);
                var previous = history.isEmpty() ? initial : history.getLast().frame();
                if (previous.entities().equals(frame.entities())) continue;
                history.add(new Change(event.kind(), frame));
                references.add(ref(event));
            }
        }
        var values = new ArrayList<Value>();
        for (var definition : contract.definitions()) {
            if (System.nanoTime() > deadline) return limited(contract, at, observation, through, tail, run);
            if ("DERIVED".equals(definition.aggregate())) values.add(DerivedMetric.calculate(definition, values));
            else values.addAll(EvaluationMetrics.evaluate(definition, initial, history, at));
            if (System.nanoTime() > deadline) return limited(contract, at, observation, through, tail, run);
        }
        references.add(ref(observation));
        boolean stillActive = List.of("RUNNING", "PAUSED").contains(run.status());
        String status = engineStatus(contract, values);
        if (requested.tick() == contract.tick() && stillActive && !"EVIDENCE_INSUFFICIENT".equals(status)) {
            status = "PROVISIONAL";
        }
        if ("COMPARE".equals(contract.mode())
                && !"EVIDENCE_INSUFFICIENT".equals(status)
                && !"PROVISIONAL".equals(status)) {
            status = "OBSERVED_FOR_COMPARISON";
        }
        var measuredCoverage = store.knowledgeCoverageAt(id, observation.sequence());
        return result(
                status,
                contract,
                subjects(at),
                observation,
                measuredCoverage == null ? null : measuredCoverage.revision(),
                values,
                references,
                through,
                tail,
                run);
    }

    private Result restricted(Snapshot requested, long through, long tail, RunInfo run) {
        return result(
                "EVIDENCE_INSUFFICIENT", null, List.of(), requested, null, List.of(), List.of(), through, tail, run);
    }

    private Result limited(
            EvaluationContract contract, Frame at, Snapshot observation, long through, long tail, RunInfo run) {
        return result(
                "LIMIT_REACHED", contract, subjects(at), observation, null, List.of(), List.of(), through, tail, run);
    }

    private Result result(
            String status,
            EvaluationContract contract,
            List<Subject> subjects,
            Snapshot at,
            Long coverage,
            List<Value> values,
            List<Reference> refs,
            long through,
            long tail,
            RunInfo run) {
        String legacy = db.query("""
                SELECT JSON_EXTRACT(payload_json,'$.outcome.result') FROM simulation_event
                WHERE run_id=? AND sequence_no<=? AND event_type='SCENARIO_EVALUATED'
                ORDER BY sequence_no DESC LIMIT 1
                """, (row, index) -> row.getString(1), at.runId(), through).stream()
                .filter(Objects::nonNull)
                .findFirst()
                .orElse("NOT_EVALUATED");
        Integer pending = through == tail ? pending(at.runId()) : null;
        return new Result(
                status,
                contract,
                subjects,
                at.tick(),
                at.version(),
                at.sequence(),
                coverage == null ? -1 : coverage,
                legacy,
                through == tail ? run.reason() : null,
                pending,
                List.copyOf(values),
                List.copyOf(refs));
    }

    private int pending(String id) {
        return db.queryForObject("""
                SELECT COUNT(*) FROM simulation_scheduled_event
                WHERE run_id=? AND work_status IN ('PENDING','PROCESSING','AWAITING_ACTION')
                """, Integer.class, id);
    }

    private Draft preview(Input input, EvaluationContract contract) {
        var issues = new ArrayList<String>();
        if (contract.objective() == null
                || contract.objective().isBlank()
                || contract.objective().length() > 2000) {
            issues.add("Enter the original business objective (up to 2000 characters).");
        }
        if (!Set.of("EVOLUTION", "ANALYSIS", "COMPARE").contains(Objects.toString(contract.mode(), ""))) {
            issues.add("Choose the type of business objective.");
        }
        boolean selected = "SELECTED_OBJECTS".equals(contract.scope());
        if (!selected && !"AUTHORIZED_TYPES".equals(contract.scope())
                || selected && contract.subjectIds().isEmpty()
                || !selected && !contract.subjectIds().isEmpty()) {
            issues.add("Choose authorized object types or explicitly select the subjects.");
        }
        var ids = input.subjects().stream().map(Subject::id).collect(Collectors.toSet());
        if (!ids.containsAll(contract.subjectIds())
                || new HashSet<>(contract.subjectIds()).size()
                        != contract.subjectIds().size()) {
            issues.add("One or more subject bindings are invalid or no longer authorized.");
        }
        if (contract.tick() == null || contract.tick() < 0 || contract.tick() > 1_000_000_000L) {
            issues.add("Set a valid logical observation time.");
        }
        if ("COMPARE".equals(contract.mode())
                && (contract.schemes().size() < 2
                        || contract.schemes().size() > 8
                        || contract.schemes().stream().anyMatch(s -> s.isBlank() || s.length() > 120)
                        || new HashSet<>(contract.schemes()).size()
                                != contract.schemes().size())) {
            issues.add("Provide two to eight uniquely named schemes.");
        }
        if (contract.definitions().isEmpty() || contract.definitions().size() > 20) {
            issues.add("Choose between one and twenty metrics.");
        }
        var metricIds = new HashSet<String>();
        for (var definition : contract.definitions()) {
            try {
                EvaluationMetrics.validate(definition);
                DerivedMetric.validate(definition, contract.definitions());
                if (!metricIds.add(definition.id()))
                    throw new IllegalArgumentException("Metric identifiers must be unique.");
                var properties = input.fields().get(definition.entityType());
                boolean hasSubject = !selected
                        || input.subjects().stream()
                                .anyMatch(s -> definition.entityType().equals(s.type())
                                        && contract.subjectIds().contains(s.id()));
                if (!hasSubject || properties == null || !properties.containsAll(fields(definition))) {
                    throw new IllegalArgumentException(
                            "Choose fields and types available to the selected business subjects.");
                }
                if (("balanceMinor".equals(definition.field())
                                || "amountMinor".equals(definition.field())
                                || properties.contains("currency") && !blank(definition.expression()))
                        && (!"currency".equals(definition.groupBy()) || !"MINOR".equals(definition.unit()))) {
                    throw new IllegalArgumentException("Monetary values require currency grouping and minor units.");
                }
            } catch (IllegalArgumentException e) {
                issues.add(e.getMessage());
            }
        }
        if (contract.criteria().isEmpty() && !"ANALYSIS".equals(contract.mode())) {
            issues.add("Set a measurable success criterion, or use analysis without a success claim.");
        }
        for (var condition : contract.criteria()) {
            if (!metricIds.contains(condition.metricId())
                    || condition.threshold() == null
                    || !List.of("EQ", "LE", "GE").contains(Objects.toString(condition.operator(), ""))) {
                issues.add("Every criterion must bind to a valid metric, comparator and threshold.");
            }
        }
        return new Draft(contract, input.subjects(), input.fields(), List.copyOf(issues));
    }

    private static List<String> fields(Definition d) {
        return java.util.stream.Stream.of(d.field(), d.denominatorField(), d.groupBy(), d.filterField())
                .filter(s -> !blank(s))
                .toList();
    }

    private static boolean blank(String s) {
        return s == null || s.isBlank();
    }

    private Input input(Scenario scene) {
        return input(scene, worlds.get(scene.worldId()));
    }

    private Input input(Scenario scene, World world) {
        var agent = root(scene);
        var state = new State(world.id(), 0, 0, world.entities(), world.relations());
        var scope = agent == null ? Set.<String>of() : VisibilityPolicy.readableIds(agent, state);
        var choices = world.entities().stream()
                .filter(e -> scope.contains(e.id()))
                .map(BusinessEvaluationService::subject)
                .toList();
        var properties = new java.util.TreeMap<String, Set<String>>();
        choices.forEach(s ->
                properties.computeIfAbsent(s.type(), key -> new TreeSet<>()).addAll(s.fields()));
        if (world.ontology() != null && world.ontology().types() != null) {
            world.ontology().types().stream()
                    .filter(t -> properties.containsKey(t.type()) && t.properties() != null)
                    .forEach(t -> t.properties()
                            .forEach(field -> properties.get(t.type()).add(field.code())));
        }
        return new Input(scene, choices, properties);
    }

    private EvaluationContract latest(String scenarioId) {
        return db.query("""
                SELECT contract_json FROM scenario_evaluation WHERE scenario_id=? ORDER BY revision DESC LIMIT 1
                """, (row, index) -> Json.read(row.getString(1), EvaluationContract.class), scenarioId).stream()
                .findFirst()
                .orElse(null);
    }

    private static Definition revision(Definition d, long rev) {
        return new Definition(
                d.id(),
                rev,
                d.name(),
                d.entityType(),
                d.aggregate(),
                d.observation(),
                d.field(),
                d.denominatorField(),
                d.groupBy(),
                d.unit(),
                d.filterField(),
                d.filterValue(),
                d.missingPolicy(),
                d.scale(),
                d.expression(),
                d.direction());
    }

    private static AgentDefinition root(Scenario scenario) {
        if (scenario.team() == null) return null;
        return scenario.agents().stream()
                .filter(a -> a.id().equals(scenario.team().rootAgentId()))
                .findFirst()
                .orElse(null);
    }

    private static Subject subject(Entity e) {
        return new Subject(
                e.id(), e.name(), e.type(), new TreeSet<>(e.properties().keySet()));
    }

    private static List<Subject> subjects(Frame frame) {
        return frame.entities().stream().map(BusinessEvaluationService::subject).toList();
    }

    private static List<Subject> subjects(State state, EvaluationContract contract, Set<String> scope) {
        return subjects(new Frame(state.simulationTime(), visible(state, contract, scope)));
    }

    private static List<Entity> visible(State state, EvaluationContract contract, Set<String> scope) {
        var metricTypes =
                contract.definitions().stream().map(Definition::entityType).collect(Collectors.toSet());
        return state.entities().stream()
                .filter(e -> scope.contains(e.id()) && metricTypes.contains(e.type()))
                .filter(e ->
                        contract.subjectIds().isEmpty() || contract.subjectIds().contains(e.id()))
                .toList();
    }

    static String engineStatus(EvaluationContract contract, List<Value> values) {
        if (values.stream()
                .anyMatch(
                        v -> List.of("UNKNOWN", "ERROR", "UNDEFINED", "PARTIAL").contains(v.status())))
            return "EVIDENCE_INSUFFICIENT";
        if (contract.criteria().isEmpty()) return "OBSERVED";
        boolean met = true;
        for (var criterion : contract.criteria()) {
            var matching = values.stream()
                    .filter(v -> v.metricId().equals(criterion.metricId()))
                    .filter(v -> blank(criterion.group()) || v.group().equals(criterion.group()))
                    .toList();
            if (matching.size() != 1 || matching.getFirst().value() == null) return "EVIDENCE_INSUFFICIENT";
            int comparison = matching.getFirst().value().compareTo(criterion.threshold());
            met &= switch (criterion.operator()) {
                case "GE" -> comparison >= 0;
                case "LE" -> comparison <= 0;
                default -> comparison == 0;
            };
        }
        return met ? "CRITERIA_MET" : "CRITERIA_NOT_MET";
    }

    private Reference ref(Snapshot point) {
        return new Reference(point.runId(), point.sequence(), point.tick(), point.version(), point.kind());
    }

    private Snapshot initial(String id) {
        var state = db.queryForObject("""
                SELECT state_json FROM simulation_snapshot WHERE run_id=? ORDER BY version LIMIT 1
                """, String.class, id);
        var parsed = parseState(state);
        return new Snapshot(id, 0, parsed.simulationTime(), parsed.version(), "INITIAL");
    }

    private Snapshot position(String id, long sequence) {
        if (sequence == 0) return initial(id);
        var event = store.eventOrNull(new RuleWork.EventRef(id, sequence));
        if (event == null) throw new NoSuchElementException("Unknown evaluation observation position");
        var state = store.stateAtEvent(event);
        return new Snapshot(id, sequence, event.simulationTime(), state.version(), "OBSERVATION");
    }

    private Snapshot observation(String id, long through, long tick) {
        var matches = db.queryForList("""
                SELECT sequence_no FROM simulation_event WHERE run_id=? AND sequence_no<=? AND simulation_time=?
                ORDER BY sequence_no DESC LIMIT 1
                """, Long.class, id, through, tick);
        if (!matches.isEmpty()) return position(id, matches.getFirst());
        var first = initial(id);
        return first.tick() == tick ? first : null;
    }

    private record AuthorizedFrame(Frame metrics, Set<String> allowed) {}

    private Frame frame(Snapshot coordinate, EvaluationContract contract, Set<String> currentScope) {
        return authorizedFrame(coordinate, contract, currentScope).metrics();
    }

    private AuthorizedFrame authorizedFrame(
            Snapshot coordinate, EvaluationContract contract, Set<String> currentScope) {
        var state = parseState(db.queryForObject("""
                SELECT state_json FROM simulation_snapshot WHERE run_id=? AND version=?
                """, String.class, coordinate.runId(), coordinate.version()));
        var role = root(store.scopedScenario(coordinate.runId(), coordinate.sequence()));
        var allowed = role == null ? Set.<String>of() : new HashSet<>(VisibilityPolicy.readableIds(role, state));
        if (role != null) allowed.retainAll(currentScope);
        return new AuthorizedFrame(new Frame(coordinate.tick(), visible(state, contract, allowed)), allowed);
    }

    private static State parseState(String json) {
        try {
            return EXACT.readValue(json, State.class);
        } catch (java.io.IOException e) {
            throw new IllegalArgumentException("Stored evaluation snapshot is unavailable", e);
        }
    }

    private List<Lineage> lineage(String id, long through) {
        return db.query("""
                WITH RECURSIVE history(run_id,cut,depth) AS (
                    SELECT ?,?,0 UNION ALL
                    SELECT b.parent_run_id,b.parent_sequence,h.depth+1
                    FROM simulation_branch b JOIN history h ON b.run_id=h.run_id WHERE h.depth<32)
                SELECT run_id,cut FROM history ORDER BY depth
                """, (row, index) -> new Lineage(row.getString(1), row.getLong(2)), id, through);
    }

    private List<Snapshot> changes(Lineage segment) {
        return db.query(
                """
                SELECT e.run_id,e.sequence_no,e.simulation_time,JSON_EXTRACT(e.payload_json,'$.version') version,
                CASE WHEN e.event_type='WORLD_EXPANDED' AND EXISTS (
                    SELECT 1 FROM simulation_knowledge_import k WHERE k.run_id=e.run_id AND k.event_sequence=e.sequence_no
                ) THEN 'IMPORT'
                WHEN e.event_type='WORLD_STATE_CHANGED' AND EXISTS (
                    SELECT 1 FROM simulation_action_receipt a WHERE a.run_id=e.run_id
                        AND a.state_version=JSON_EXTRACT(e.payload_json,'$.version')
                        AND a.command_id=JSON_EXTRACT(e.payload_json,'$.commandId')
                        AND a.origin=JSON_EXTRACT(e.payload_json,'$.actionOrigin')
                ) THEN 'ACTION' ELSE 'UNATTRIBUTED' END kind
                FROM simulation_event e WHERE e.run_id=? AND e.sequence_no<=?
                    AND e.event_type IN ('WORLD_STATE_CHANGED','WORLD_EXPANDED')
                    AND JSON_EXTRACT(e.payload_json,'$.version') IS NOT NULL
                ORDER BY e.sequence_no LIMIT 50001
                """,
                (row, index) -> new Snapshot(
                        row.getString(1), row.getLong(2), row.getLong(3), row.getLong(4), row.getString(5)),
                segment.id(),
                segment.cut());
    }
}
