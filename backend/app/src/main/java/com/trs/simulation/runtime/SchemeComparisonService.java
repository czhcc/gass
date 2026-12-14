package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.evaluation.EvaluationContract;
import com.trs.simulation.evaluation.EvaluationMetrics.Value;
import com.trs.simulation.evaluation.SchemeEffects;
import com.trs.simulation.evaluation.SchemeEffects.Delta;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.runtime.BusinessEvaluationService.Reference;
import com.trs.simulation.runtime.BusinessEvaluationService.Result;
import com.trs.simulation.state.VisibilityPolicy;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Compares explicitly selected, persisted simulation schemes without executing or rewriting them. @author czhcc-trsdsj\czhcc */
@Service
public class SchemeComparisonService {
    /** Identifies the actual parent cut of comparable sibling runs. @author czhcc-trsdsj\czhcc */
    public record Cut(String parent, long sequence) {}

    /** The actual effect observation, separate from the legacy CEL verdict. @author czhcc-trsdsj\czhcc */
    public record Scheme(
            String runId,
            String name,
            String runStatus,
            String comparability,
            List<String> reasons,
            Result evaluation,
            String criteria,
            List<Measure> measures,
            List<Reference> receipts,
            Integer rank,
            long authorizationThrough) {}

    /** A single metric bucket and its change from the designated control. @author czhcc-trsdsj\czhcc */
    public record Measure(Value value, Value control, String direction, Delta change) {}

    /** Comparison limited to the user-selected runs and a single optional ranking bucket. @author czhcc-trsdsj\czhcc */
    public record Comparison(
            String control, String objective, Cut cut, Long tick, String metric, String group, List<Scheme> schemes) {}

    private record Observation(
            String id,
            String name,
            Cut cut,
            String status,
            Result evaluation,
            State initial,
            List<Object> frozen,
            List<Object> knowledge,
            Set<String> scope,
            List<Event> events) {}

    private final JdbcTemplate db;
    private final HistoryService history;
    private final BusinessEvaluationService evaluations;
    private final RunStateRepository store;

    /** Uses existing history, persisted authorizations and deterministic evaluation. @author czhcc-trsdsj\czhcc */
    public SchemeComparisonService(JdbcTemplate db, HistoryService history, BusinessEvaluationService evaluations) {
        this.db = db;
        this.history = history;
        this.evaluations = evaluations;
        this.store = new RunStateRepository(db);
    }

    /** Evaluates a bounded set of actual runs against their persisted business observation point. @author czhcc-trsdsj\czhcc */
    @Transactional(readOnly = true)
    public Comparison compare(String control, List<String> schemes, String metric, String group) {
        if (control == null
                || schemes == null
                || schemes.isEmpty()
                || schemes.size() > 8
                || schemes.contains(control)
                || new LinkedHashSet<>(schemes).size() != schemes.size()) {
            throw new IllegalArgumentException("Select a control and one to eight distinct schemes");
        }
        var baseline = observe(control);
        var observations = new ArrayList<Observation>();
        observations.add(baseline);
        schemes.forEach(id -> observations.add(observe(id)));
        var results = new ArrayList<Scheme>();
        var ranking = new HashMap<String, BigDecimal>();
        var contract = baseline.evaluation().contract();
        boolean constrained =
                contract != null && contract.definitions().stream().anyMatch(d -> "DERIVED".equals(d.aggregate()));
        String rankingDirection = direction(contract, metric);
        for (var sample : observations) {
            var reasons = new ArrayList<String>();
            boolean same = sameInputs(baseline, sample, reasons);
            String criteria = criteria(sample.evaluation());
            if (!terminal(baseline) || !terminal(sample)) reasons.add("RUN_NOT_COMPLETED");
            if (faulty(sample) || faulty(baseline)) reasons.add("EXECUTION_FAILED_OR_UNCONTROLLED");
            if (!"OBSERVED_FOR_COMPARISON".equals(sample.evaluation().status())
                    || !"OBSERVED_FOR_COMPARISON".equals(baseline.evaluation().status()))
                reasons.add("OBSERVATION_INSUFFICIENT");
            var measures = new ArrayList<Measure>();
            if (sample.evaluation().values().isEmpty()
                    || baseline.evaluation().values().isEmpty()
                    || sample.evaluation().values().stream().anyMatch(v -> !SchemeEffects.usable(v))
                    || baseline.evaluation().values().stream().anyMatch(v -> !SchemeEffects.usable(v))) {
                reasons.add("METRIC_PARTIAL_OR_UNKNOWN");
            }
            String classification = !same ? "NOT_COMPARABLE" : reasons.isEmpty() ? "COMPARABLE" : "LIMITED";
            for (var value : sample.evaluation().values()) {
                var reference = bucket(baseline.evaluation(), value.metricId(), value.group());
                String goal = direction(sample.evaluation().contract(), value.metricId());
                var delta = "COMPARABLE".equals(classification)
                        ? SchemeEffects.delta(reference, value, goal)
                        : new Delta(null, null, null);
                measures.add(new Measure(value, reference, goal, delta));
            }
            if ("COMPARABLE".equals(classification)) {
                var value = bucket(sample.evaluation(), metric, group);
                if (SchemeEffects.usable(value) && SchemeEffects.usable(bucket(baseline.evaluation(), metric, group))) {
                    if (!constrained || "CRITERIA_MET".equals(criteria)) ranking.put(sample.id(), value.value());
                }
            }
            results.add(new Scheme(
                    sample.id(),
                    sample.name(),
                    sample.status(),
                    classification,
                    List.copyOf(reasons),
                    sample.evaluation(),
                    criteria,
                    List.copyOf(measures),
                    actionRefs(sample),
                    null,
                    store.eventCount(sample.id())));
        }
        var ranks = ranking.size() > (constrained ? 0 : 1)
                ? SchemeEffects.rank(ranking, rankingDirection)
                : Map.<String, Integer>of();
        var ordered = results.stream()
                .map(s -> new Scheme(
                        s.runId(),
                        s.name(),
                        s.runStatus(),
                        s.comparability(),
                        s.reasons(),
                        s.evaluation(),
                        s.criteria(),
                        s.measures(),
                        s.receipts(),
                        ranks.get(s.runId()),
                        s.authorizationThrough()))
                .toList();
        return new Comparison(
                control,
                contract == null ? null : contract.objective(),
                baseline.cut(),
                contract == null ? null : contract.tick(),
                metric,
                group,
                ordered);
    }

    private Observation observe(String id) {
        var evaluation = evaluations.read(id, null, null);
        var ancestry = db.query(
                """
                SELECT parent_run_id,parent_sequence,label FROM simulation_branch WHERE run_id=?
                """, (row, index) -> new Object[] {new Cut(row.getString(1), row.getLong(2)), row.getString(3)}, id);
        Cut cut = ancestry.isEmpty() ? null : (Cut) ancestry.getFirst()[0];
        String name = ancestry.isEmpty() ? id : (String) ancestry.getFirst()[1];
        var run = db.queryForMap("""
                SELECT status,world_json,scenario_json,trigger_rules_json,reasoning_limits_json
                FROM simulation_run WHERE id=?
                """, id);
        var frozen = java.util.Arrays.<Object>asList(
                run.get("world_json"),
                run.get("scenario_json"),
                run.get("trigger_rules_json"),
                run.get("reasoning_limits_json"));
        long through = evaluation.sequence();
        var journal = store.events(id, 0);
        var at = history.stateAt(id, through);
        var roles = store.scopedScenario(id, through);
        var currentRoles = store.scopedScenario(id);
        var current = store.state(id);
        var readable = new java.util.TreeSet<String>();
        var currentScope = new java.util.HashSet<String>();
        if (roles.team() != null) {
            roles.agents().stream()
                    .filter(a -> a.id().equals(roles.team().rootAgentId()))
                    .findFirst()
                    .ifPresent(root -> readable.addAll(VisibilityPolicy.readableIds(root, at)));
            currentRoles.agents().stream()
                    .filter(a -> a.id().equals(roles.team().rootAgentId()))
                    .findFirst()
                    .ifPresent(root -> currentScope.addAll(VisibilityPolicy.readableIds(root, current)));
        }
        readable.retainAll(currentScope);
        var imports = db.queryForList("""
                SELECT provider_code,candidate_id,identities_json,receipt_json
                FROM simulation_knowledge_import WHERE run_id=? AND event_sequence<=? ORDER BY import_order
                """, id, through);
        var revocations = db.queryForList("""
                SELECT role_id,object_id FROM simulation_knowledge_revocation WHERE run_id=? AND event_sequence<=?
                ORDER BY role_id,object_id
                """, id, through);
        return new Observation(
                id,
                name,
                cut,
                (String) run.get("status"),
                evaluation,
                history.stateAt(id, 0),
                frozen,
                List.of(imports, revocations),
                Set.copyOf(readable),
                journal);
    }

    private static boolean sameInputs(Observation baseline, Observation sample, List<String> reasons) {
        if (baseline.cut() == null
                || !baseline.cut().equals(sample.cut())
                || baseline.initial().simulationTime() != sample.initial().simulationTime()
                || baseline.initial().version() != sample.initial().version()
                || !baseline.initial().entities().equals(sample.initial().entities())
                || !baseline.initial().relations().equals(sample.initial().relations()))
            reasons.add("DIFFERENT_PARENT_CUT");
        if (!baseline.frozen().equals(sample.frozen())) reasons.add("DIFFERENT_FROZEN_CONFIGURATION");
        if (!Objects.equals(
                baseline.evaluation().contract(), sample.evaluation().contract()))
            reasons.add("DIFFERENT_EVALUATION_CONTRACT");
        if (baseline.evaluation().tick() != sample.evaluation().tick()) reasons.add("DIFFERENT_OBSERVATION_TIME");
        if (baseline.evaluation().coverageRevision() != sample.evaluation().coverageRevision()
                || !baseline.knowledge().equals(sample.knowledge())) reasons.add("DIFFERENT_KNOWLEDGE");
        if (!baseline.scope().equals(sample.scope())) reasons.add("DIFFERENT_AUTHORITY");
        if (!externalInputs(baseline).equals(externalInputs(sample))) reasons.add("DIFFERENT_EXTERNAL_INPUTS");
        return reasons.isEmpty();
    }

    private static List<List<Object>> externalInputs(Observation sample) {
        return sample.events().stream()
                .filter(event -> event.sequence() <= sample.evaluation().sequence()
                        && "SIMULATION_EVENT_CREATED".equals(event.eventType()))
                .map(event -> java.util.Arrays.<Object>asList(event.simulationTime(), event.payload()))
                .toList();
    }

    private static boolean terminal(Observation sample) {
        return "COMPLETED".equals(sample.status());
    }

    private static boolean faulty(Observation sample) {
        return sample.events().stream()
                .anyMatch(e -> e.sequence() <= sample.evaluation().sequence()
                        && Set.of("ACTION_REJECTED", "MODEL_REQUESTED", "EXTERNAL_GRAPH_QUERY")
                                .contains(e.eventType()));
    }

    private static List<Reference> actionRefs(Observation sample) {
        return sample.events().stream()
                .filter(e -> e.sequence() <= sample.evaluation().sequence()
                        && Set.of("ACTION_ACCEPTED", "ACTION_REJECTED").contains(e.eventType())
                        && e.payload().get("relatedIds") instanceof List<?> ids
                        && !ids.isEmpty()
                        && sample.scope().containsAll(ids))
                .limit(30)
                .map(e -> new Reference(
                        e.runId(),
                        e.sequence(),
                        e.simulationTime(),
                        e.payload().get("outputVersion") instanceof Number n
                                ? n.longValue()
                                : sample.evaluation().version(),
                        e.eventType()))
                .toList();
    }

    private static String criteria(Result evaluation) {
        return evaluation.contract() == null || evaluation.values().isEmpty()
                ? "EVIDENCE_INSUFFICIENT"
                : BusinessEvaluationService.engineStatus(evaluation.contract(), evaluation.values());
    }

    private static String direction(EvaluationContract contract, String metric) {
        if (contract == null || metric == null) return "OBSERVE";
        return contract.definitions().stream()
                .filter(d -> metric.equals(d.id()))
                .map(d -> d.direction())
                .findFirst()
                .orElse("OBSERVE");
    }

    private static Value bucket(Result result, String metric, String group) {
        return result.values().stream()
                .filter(v -> Objects.equals(metric, v.metricId())
                        && Objects.toString(group, "").equals(Objects.toString(v.group(), "")))
                .findFirst()
                .orElse(null);
    }
}
