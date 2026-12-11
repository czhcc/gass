package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.ActionCapability;
import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract.Proof;
import com.trs.simulation.evaluation.EvaluationContract;
import com.trs.simulation.evaluation.EvaluationContract.Criterion;
import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import com.trs.simulation.evidence.ObjectiveEvidence.CompletionCheck;
import com.trs.simulation.evidence.ObjectiveProof;
import com.trs.simulation.history.HistoryService;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/** Turns a verified candidate into an explicitly confirmed intervention on a separate branch. @author czhcc-trsdsj\czhcc */
@Service
public class SchemeValidationService {
    private static final Set<String> READY = Set.of("'ACTIVE'", "'AVAILABLE'", "'READY'", "'RUNNING'", "'UP'");

    /** An actual manual capability with its business name and editable parameter schema. @author czhcc-trsdsj\czhcc */
    public record Choice(String agentId, ActionCapability capability) {}

    /** Candidate confirmation input bound to the evidence and current run version. @author czhcc-trsdsj\czhcc */
    public record Confirmation(
            long evidenceSequence,
            long version,
            String candidate,
            String agentId,
            String actionType,
            Map<String, Object> parameters,
            long tick,
            String restoredState) {
        /** Uses an immutable input for idempotent retries. @author czhcc-trsdsj\czhcc */
        public Confirmation {
            if (parameters == null) parameters = Map.of();
        }
    }

    /** A read-only proposal based on current availability and actual authorization. @author czhcc-trsdsj\czhcc */
    public record Proposal(
            long evidenceSequence,
            long cut,
            long version,
            long currentTick,
            String objective,
            String candidate,
            String candidateName,
            List<String> dependentNames,
            List<Choice> choices) {}

    /** Identifies one persisted comparison pair and the actual intervention state. @author czhcc-trsdsj\czhcc */
    public record Pair(String control, String scheme, long cut, boolean interventionAccepted) {}

    private record Context(Proposal proposal, Scenario scene, List<String> dependents) {}

    private final JdbcTemplate db;
    private final TransactionTemplate tx;
    private final HistoryService history;
    private final RunService runs;
    private final RunStateRepository store;
    private final BusinessEvaluationService evaluations;
    private final GraphEvidenceReader evidence;

    /** Uses the existing history, authorization, evidence and action interfaces. @author czhcc-trsdsj\czhcc */
    public SchemeValidationService(
            JdbcTemplate db,
            TransactionTemplate tx,
            HistoryService history,
            RunService runs,
            BusinessEvaluationService evaluations) {
        this.db = db;
        this.tx = tx;
        this.history = history;
        this.runs = runs;
        this.evaluations = evaluations;
        this.store = new RunStateRepository(db);
        this.evidence = new GraphEvidenceReader(db, store);
    }

    /** Lists authorized interventions without applying an Action or creating a branch. @author czhcc-trsdsj\czhcc */
    public Proposal preview(String id, long sequence, String candidate) {
        synchronized (runs) {
            return context(id, sequence, candidate).proposal();
        }
    }

    /** Atomically records the explicit confirmation, common cut, and arbiter-processed intervention. @author czhcc-trsdsj\czhcc */
    public Pair confirm(String id, String key, Confirmation input) {
        if (key == null || key.isBlank() || key.length() > 100 || input == null) {
            throw new IllegalArgumentException("An idempotency key and confirmation are required");
        }
        synchronized (runs) {
            return tx.execute(status -> {
                String request = Json.write(input);
                var existing = db.queryForList("""
                        SELECT request_json,control_id,scheme_id FROM simulation_scheme_validation
                        WHERE parent_id=? AND command_id=?
                        """, id, key);
                if (!existing.isEmpty()) {
                    var prior = existing.getFirst();
                    if (!request.equals(prior.get("request_json")))
                        throw new IllegalStateException("Confirmation key in use");
                    return pair((String) prior.get("control_id"), (String) prior.get("scheme_id"));
                }
                var current = context(id, input.evidenceSequence(), input.candidate());
                var proposal = current.proposal();
                if (input.version() != proposal.version()
                        || input.tick() <= proposal.currentTick()
                        || input.tick() > 1_000_000_000L
                        || input.tick() - proposal.currentTick() > 1000
                        || input.restoredState() == null
                        || !input.restoredState().matches("[A-Z][A-Z0-9_]{0,39}")) {
                    throw new IllegalArgumentException(
                            "Check the current version, evaluation tick and expected status");
                }
                var selected = proposal.choices().stream()
                        .filter(c -> c.agentId().equals(input.agentId())
                                && c.capability().action().actionType().equals(input.actionType()))
                        .findFirst()
                        .orElseThrow(() -> new IllegalStateException("Intervention is no longer authorized"));
                var contract = contract(id, current, input);
                var evaluation = evaluations.preview(current.scene(), contract);
                if (!evaluation.issues().isEmpty()) throw new IllegalArgumentException("Invalid scheme evaluation");
                String command = UUID.nameUUIDFromBytes((id + ":" + key).getBytes(StandardCharsets.UTF_8))
                        .toString();
                String control = history.fork(id, proposal.cut(), "不干预 / Control", command + "-control")
                        .id();
                String label = selected.capability().action().nameZh() + " · " + proposal.candidateName();
                String scheme = history.fork(
                                id,
                                proposal.cut(),
                                label.substring(0, Math.min(100, label.length())),
                                command + "-scheme")
                        .id();
                configure(control, contract);
                configure(scheme, contract);
                runs.intervene(
                        scheme,
                        "scheme-confirmed-" + command,
                        input.agentId(),
                        new Decision(
                                input.actionType(),
                                input.candidate(),
                                input.parameters(),
                                "User-confirmed simulation scheme",
                                "ENTITY"),
                        input.version());
                db.update(
                        "INSERT INTO simulation_scheme_validation VALUES (?,?,?,?,?)",
                        id,
                        key,
                        request,
                        control,
                        scheme);
                return pair(control, scheme);
            });
        }
    }

    private Pair pair(String control, String scheme) {
        long cut =
                db.queryForObject("SELECT parent_sequence FROM simulation_branch WHERE run_id=?", Long.class, control);
        boolean accepted = store.events(scheme, 0).stream()
                .anyMatch(event -> "ACTION_ACCEPTED".equals(event.eventType())
                        && event.payload().get("commandId") instanceof String command
                        && command.startsWith("scheme-confirmed-"));
        return new Pair(control, scheme, cut, accepted);
    }

    private Context context(String id, long sequence, String candidate) {
        var proof = store.objectiveContext(id);
        var run = runs.get(id);
        var scene = store.scopedScenario(id);
        if (!"COMPLETED".equals(run.status()) || proof.contract().proof() != Proof.REPLACEMENT_OPTIONS) {
            throw new IllegalArgumentException("Select a completed replacement investigation");
        }
        var journal = store.events(id, 0);
        if (ObjectiveProof.assess(proof, journal, Set.of(sequence)).check() != CompletionCheck.SUPPORTED)
            throw new IllegalStateException("Replacement evidence is stale or insufficient");
        var view = evidence.read(id, id, sequence, run.version());
        var result = (Map<?, ?>) view.result().get("replacementAnalysis");
        if (!"OBSERVED_FAILURE".equals(result.get("incident")))
            throw new IllegalStateException("This investigation has no actual simulated failure to validate");
        if (!(result.get("candidates") instanceof List<?> candidates)
                || candidates.stream()
                        .noneMatch(item -> item instanceof Map<?, ?> row
                                && java.util.Objects.equals(row.get("id"), candidate)
                                && "AVAILABLE".equals(row.get("availability"))))
            throw new IllegalStateException("Candidate is unavailable");
        var objects = view.snapshot().entities().stream().collect(Collectors.toMap(e -> e.id(), e -> e));
        var dependents = ((List<?>) result.get("dependents"))
                .stream().map(Object::toString).toList();
        if (dependents.isEmpty()) throw new IllegalStateException("An affected business object is required");
        var roles = scene.agents().stream()
                .filter(a -> a.runtime() != null && "MANUAL".equals(a.runtime().role()))
                .map(a -> a.id())
                .collect(Collectors.toSet());
        var choices = runs.actionCapabilities(id).agents().stream()
                .filter(a -> roles.contains(a.agentId()) && !a.ended())
                .flatMap(a -> a.capabilities().stream()
                        .filter(c -> c.available()
                                && "ENTITY".equals(c.targetKind())
                                && c.targetId().equals(candidate)
                                && activation(c))
                        .map(c -> new Choice(a.agentId(), c)))
                .toList();
        var proposal = new Proposal(
                sequence,
                store.eventCount(id),
                run.version(),
                proof.current().simulationTime(),
                scene.objective(),
                candidate,
                objects.get(candidate).name(),
                dependents.stream().map(oid -> objects.get(oid).name()).toList(),
                choices);
        return new Context(proposal, scene, dependents);
    }

    private static boolean activation(ActionCapability capability) {
        var program = capability.action().program();
        return program != null
                && program.operations().stream()
                        .anyMatch(operation -> "SET_PROPERTY".equals(operation.op())
                                && "target.id".equals(operation.arguments().get("object"))
                                && "'status'".equals(operation.arguments().get("property"))
                                && READY.contains(operation.arguments().get("value")));
    }

    private EvaluationContract contract(String id, Context context, Confirmation input) {
        var selected = Set.copyOf(context.dependents());
        var groups = store.state(id).entities().stream()
                .filter(e -> selected.contains(e.id()))
                .collect(Collectors.groupingBy(e -> e.type(), java.util.TreeMap::new, Collectors.toList()));
        var definitions = new ArrayList<Definition>();
        var criteria = new ArrayList<Criterion>();
        for (var group : groups.entrySet()) {
            String type = group.getKey();
            String restored = "restored-" + definitions.size();
            var states = group.getValue().stream()
                    .map(e -> e.properties().get("status"))
                    .distinct()
                    .toList();
            if (states.size() != 1
                    || !(states.getFirst() instanceof String affected)
                    || affected.equals(input.restoredState())) {
                throw new IllegalArgumentException(
                        "An actual common affected state distinct from the expected state is required");
            }
            definitions.add(metric(restored, "Restored objects", type, "FINAL", input.restoredState(), "MAX"));
            definitions.add(
                    metric("ever-" + definitions.size(), "Ever in affected state", type, "EVER", affected, "OBSERVE"));
            definitions.add(metric(
                    "remaining-" + definitions.size(), "Still in affected state", type, "FINAL", affected, "OBSERVE"));
            criteria.add(new Criterion(
                    restored, null, "GE", BigDecimal.valueOf(group.getValue().size())));
        }
        return new EvaluationContract(
                1,
                context.scene().objective(),
                "COMPARE",
                "SELECTED_OBJECTS",
                context.dependents(),
                List.of("Control", "Discovered intervention"),
                input.tick(),
                definitions,
                criteria,
                "Authorized simulation only. A replacement does not repair the failed source.");
    }

    private static Definition metric(
            String id, String name, String type, String observation, String state, String direction) {
        return new Definition(
                id,
                1,
                name,
                type,
                "COUNT",
                observation,
                null,
                null,
                null,
                "objects",
                "status",
                state,
                "UNKNOWN",
                0,
                null,
                direction);
    }

    private void configure(String child, EvaluationContract contract) {
        var source = store.storedScenario(child);
        var policy = new EvaluationPolicy("TEXT_ONLY", null, null, contract.tick(), null, true, "HORIZON");
        var scenario = new Scenario(
                source.id(),
                source.name(),
                source.worldId(),
                source.agents(),
                source.maxSteps(),
                source.maxEvents(),
                source.team(),
                null,
                source.scheduling(),
                policy,
                source.ruleIds(),
                source.expansionPolicy());
        db.update(
                "UPDATE simulation_run SET scenario_json=?,business_evaluation_json=? WHERE id=?",
                Json.write(scenario),
                Json.write(contract),
                child);
    }
}
