package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.evaluation.EvaluationMetrics.Value;
import com.trs.simulation.graph.GraphEvidenceView;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.rule.TriggerRule;
import com.trs.simulation.runtime.BusinessEvaluationService.Reference;
import com.trs.simulation.runtime.SchemeComparisonService.Cut;
import com.trs.simulation.state.StateDiff;
import com.trs.simulation.state.VisibilityPolicy;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Pattern;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Projects an authorized business report directly from the durable journal and existing evaluation. @author czhcc-trsdsj\czhcc */
@Service
public class BusinessReportService {
    private static final int JOURNAL_LIMIT = 2000;
    private static final int FACT_LIMIT = 100;

    /** Exact origin of a report fact, including the graph version at the cited event. @author czhcc-trsdsj\czhcc */
    public record Point(String runId, long sequence, long tick, long version) {}

    /** Name and attributes from the authorized observation. @author czhcc-trsdsj\czhcc */
    public record ObjectView(String id, String name, String type, Map<String, Object> properties) {}

    /** A structural dependency, distinct from an event cause. @author czhcc-trsdsj\czhcc */
    public record Link(String id, String from, String to, String type, boolean enabled) {}

    /** Recorded candidate availability at the query coordinate. @author czhcc-trsdsj\czhcc */
    public record Candidate(String id, String name, String state) {}

    /** Structured replacement discovery with no simulated effect claim. @author czhcc-trsdsj\czhcc */
    public record Discovery(
            String finding,
            String incident,
            ObjectView subject,
            List<ObjectView> dependents,
            List<Candidate> candidates) {}

    /** Ranked or direct paths from the verified graph evidence projection. @author czhcc-trsdsj\czhcc */
    public record Paths(Long maximum, Long ties, String countedType, List<List<ObjectView>> rows) {}

    /** One permitted state difference from two persisted snapshots. @author czhcc-trsdsj\czhcc */
    public record Change(String object, String name, String operation, String field, Object before, Object after) {}

    /** Business text labels and persisted Action identity; decision prose is not reused. @author czhcc-trsdsj\czhcc */
    public record Action(String code, String nameZh, String nameEn, String origin, String result) {}

    /** A factual milestone with independent causal and receipt references. @author czhcc-trsdsj\czhcc */
    public record Fact(
            String kind,
            Point point,
            Point cause,
            Point receipt,
            List<ObjectView> objects,
            List<Change> changes,
            Action action,
            String rule,
            Discovery discovery,
            Paths paths,
            Set<String> limits) {}

    /** Reuses the authoritative observation without reinterpreting legacy verdicts. @author czhcc-trsdsj\czhcc */
    public record Evaluation(
            String status,
            String legacy,
            String termination,
            Long revision,
            Map<String, Long> metricRevisions,
            Point observation,
            List<Value> values,
            List<Reference> references,
            Integer pendingWork) {}

    /** Safe objective contract metadata, without mutable bindings or generated text. @author czhcc-trsdsj\czhcc */
    public record Goal(String digest, int schemaVersion, String scope, String resolution, String proof) {}

    /** A verified status contrast backed by the intervention's actual effect event. @author czhcc-trsdsj\czhcc */
    public record ObservedStatus(String name, String control, String intervention, Point evidence) {}

    /** Evidence-backed results at the compared observation points. @author czhcc-trsdsj\czhcc */
    public record FollowupActual(
            Action action,
            String target,
            Point receipt,
            List<ObservedStatus> effects,
            List<ObjectView> remaining,
            List<SchemeComparisonService.Measure> metrics) {}

    /** Later controlled observations, deliberately distinct from the investigation report point. @author czhcc-trsdsj\czhcc */
    public record Followup(
            String control,
            String scheme,
            String comparability,
            List<String> reasons,
            String controlCriteria,
            String schemeCriteria,
            Point controlPoint,
            Point schemePoint,
            long controlThrough,
            long schemeThrough,
            FollowupActual actual) {}

    /** A single read model for both business and underlying evidence navigation. @author czhcc-trsdsj\czhcc */
    public record Report(
            Point point,
            Point baseline,
            Cut cut,
            String objective,
            Goal goal,
            String runtimeStatus,
            List<ObjectView> initial,
            List<Link> links,
            List<Fact> facts,
            Evaluation evaluation,
            List<ObjectView> remaining,
            List<Followup> followups,
            Set<String> limits,
            Integer moneyScale) {}

    private record Scope(String run, long through, Set<String> visible, Map<String, Long> ancestry) {}

    private static final Set<String> STATES_NEED_ATTENTION =
            Set.of("FAULT", "FAULTED", "FAILURE", "FAILED", "DOWN", "STOPPED", "UNAVAILABLE", "IMPACTED", "AFFECTED");
    private static final Set<String> RISK_FIELDS = Set.of("risk", "riskFlag", "riskFlags");
    private static final Set<String> FACT_TYPES = Set.of(
            "ACTION_PROPOSED",
            "ACTION_ACCEPTED",
            "ACTION_REJECTED",
            "WORLD_STATE_CHANGED",
            "WORLD_EXPANDED",
            "RULE_ACTION_SCHEDULED",
            "GRAPH_QUERY_RESULT",
            "KNOWLEDGE_APPROVAL_REQUESTED",
            "KNOWLEDGE_APPROVAL_REJECTED",
            "KNOWLEDGE_APPROVAL_EXPIRED",
            "SIMULATION_EVENT_CREATED",
            "SIMULATION_EVENT_DELIVERED",
            "SIMULATION_EVENT_HANDLED",
            "DOMAIN_EVENT_PROCESSED");

    private final JdbcTemplate db;
    private final HistoryService history;
    private final BusinessEvaluationService evaluations;
    private final SchemeComparisonService comparisons;
    private final RunStateRepository store;
    private final CausalTraceReader causal;
    private final GraphEvidenceReader evidence;

    /** Uses the same history and graph evidence boundaries as the workbench. @author czhcc-trsdsj\czhcc */
    public BusinessReportService(
            JdbcTemplate db,
            HistoryService history,
            BusinessEvaluationService evaluations,
            SchemeComparisonService comparisons) {
        this.db = db;
        this.history = history;
        this.evaluations = evaluations;
        this.comparisons = comparisons;
        store = new RunStateRepository(db);
        causal = new CausalTraceReader(db, store);
        evidence = new GraphEvidenceReader(db, store);
    }

    /** Reads an exact historical point, or the current committed tail when no sequence is supplied. @author czhcc-trsdsj\czhcc */
    @Transactional(readOnly = true)
    public Report read(String run, Long sequence, Long version) {
        var head = store.state(run);
        long tail = store.eventCount(run);
        long through = sequence == null ? tail : sequence;
        var initialState = history.stateAt(run, 0);
        var selectedEvent = through == 0 ? null : store.eventOrNull(new RuleWork.EventRef(run, through));
        if (through < 0 || through > tail || through != 0 && selectedEvent == null)
            throw new NoSuchElementException("Report observation unavailable");
        var observed = selectedEvent == null ? initialState : store.stateAtEvent(selectedEvent);
        if (version != null && version != observed.version())
            throw new NoSuchElementException("Report graph version mismatch");
        var historic = store.scopedScenario(run, through);
        var scope = new Scope(
                run, through, authorizedAt(historic, observed, causal.authorizedScope(run)), ancestors(run, through));
        var initial = VisibilityPolicy.project(initialState, scope.visible());
        var state = VisibilityPolicy.project(observed, scope.visible());
        var limits = new TreeSet<>(Set.of("AUTHORIZED_SIMULATION", "REAL_WORLD_CALIBRATION_NOT_ESTABLISHED"));
        var facts = facts(scope, limits);
        var result = evaluations.read(run, through, version);
        var assessment = evaluation(scope, result, sequence != null);
        var contract = historic.evaluationPolicy() == null
                ? null
                : historic.evaluationPolicy().objectiveContract();
        String objective = historic.objective() != null
                ? historic.objective()
                : result.contract() == null ? null : result.contract().objective();
        if (!safeText(objective, head, scope.visible())) objective = null;
        if (initial.entities().size() > 24 || initial.relations().size() > 24) limits.add("INITIAL_DISPLAY_LIMIT");
        var unresolved = remaining(state);
        if (unresolved.size() > 24) limits.add("REMAINING_DISPLAY_LIMIT");
        String runtime = sequence != null
                ? "HISTORICAL"
                : db.queryForObject("SELECT status FROM simulation_run WHERE id=?", String.class, run);
        return new Report(
                point(observed, through),
                point(initialState, 0),
                branch(run),
                objective,
                goal(contract, objective),
                runtime,
                initial.entities().stream()
                        .limit(24)
                        .map(BusinessReportService::object)
                        .toList(),
                initial.relations().stream()
                        .limit(24)
                        .map(r -> new Link(r.id(), r.sourceId(), r.targetId(), r.relationType(), r.enabled()))
                        .toList(),
                facts,
                assessment,
                unresolved.stream().limit(24).toList(),
                sequence == null ? followups(run, scope.visible()) : List.of(),
                Set.copyOf(limits),
                // The bank Action protocol settles amounts in exact hundredths, independent of display locale.
                "bank".equals(store.frozenWorld(run).domainCode()) ? 2 : null);
    }

    private static List<ObjectView> remaining(State state) {
        return state.entities().stream()
                .filter(entity -> {
                    var fields = entity.properties();
                    return STATES_NEED_ATTENTION.contains(Objects.toString(fields.get("status"), ""))
                            || RISK_FIELDS.stream().map(fields::get).anyMatch(BusinessReportService::hasRisk);
                })
                .map(BusinessReportService::object)
                .toList();
    }

    private static Set<String> authorizedAt(
            com.trs.simulation.SimulationTypes.Scenario scenario, State state, Set<String> currentScope) {
        if (currentScope == null || scenario.team() == null) return Set.of();
        var root = scenario.agents().stream()
                .filter(a -> a.id().equals(scenario.team().rootAgentId()))
                .findFirst()
                .orElse(null);
        if (root == null) return Set.of();
        var grants = new TreeSet<>(VisibilityPolicy.readableIds(root, state));
        grants.retainAll(currentScope);
        return Set.copyOf(grants);
    }

    private List<Fact> facts(Scope scope, Set<String> limits) {
        if (scope.through() > JOURNAL_LIMIT) limits.add("JOURNAL_EXCERPT");
        var journal = store.events(scope.run(), Math.max(0, scope.through() - JOURNAL_LIMIT));
        var world = store.frozenWorld(scope.run());
        var rules = db.queryForObject(
                "SELECT trigger_rules_json FROM simulation_run WHERE id=?", String.class, scope.run());
        var labels = new HashMap<String, String>();
        if (rules != null)
            for (var rule : Json.read(rules, TriggerRule[].class))
                labels.put(rule.id() + ":" + rule.revision(), rule.name());
        var receipts = new HashMap<String, Object>();
        db.query(
                "SELECT action_run_id,receipt_json FROM simulation_action_receipt WHERE run_id=?",
                row -> {
                    receipts.put(row.getString(1), Json.read(row.getString(2), Map.class));
                },
                scope.run());
        var accepted = new HashMap<String, Point>();
        var facts = new ArrayList<Fact>();
        for (var event : journal) {
            if (event.sequence() > scope.through()) break;
            if (!FACT_TYPES.contains(event.eventType()) || !visible(scope, event.runId(), event.sequence())) continue;
            var fact = project(scope, event, world, labels, receipts, accepted);
            if (fact != null) facts.add(fact);
        }
        if (facts.size() > FACT_LIMIT) {
            limits.add("JOURNAL_EXCERPT");
            facts = new ArrayList<>(facts.subList(facts.size() - FACT_LIMIT, facts.size()));
        }
        return List.copyOf(facts);
    }

    private Fact project(
            Scope scope,
            Event e,
            World world,
            Map<String, String> rules,
            Map<String, Object> receipts,
            Map<String, Point> accepted) {
        var payload = e.payload();
        var state = store.stateAtEvent(e);
        var at = point(state, e.sequence());
        var visible = VisibilityPolicy.project(state, scope.visible());
        var byId = objects(visible);
        var origin = fields(payload.get("causeEventRef"));
        var source = reference(scope, text(origin.get("runId")), number(origin.get("sequence")));
        var rule = rules.get(text(payload.get("ruleId")) + ":" + number(payload.get("ruleRevision")));
        var actionId = text(payload.get("actionRunId"));
        var receipt = fields(receipts.get(actionId));
        var related = list(payload.get("relatedIds")).stream()
                .map(byId::get)
                .filter(Objects::nonNull)
                .toList();
        var kind = e.eventType();
        if ("GRAPH_QUERY_RESULT".equals(kind)) return query(scope, e, at);
        if (kind.equals("WORLD_STATE_CHANGED") || kind.equals("WORLD_EXPANDED")) {
            var earlier = store.eventOrNull(new RuleWork.EventRef(e.runId(), e.sequence() - 1));
            if (earlier == null) return null;
            var before = VisibilityPolicy.project(store.stateAtEvent(earlier), scope.visible());
            var olderNames = objects(before);
            var changes = StateDiff.between(before, visible).stream()
                    .flatMap(delta -> delta.fields().stream()
                            .filter(field -> businessField(field.code()))
                            .map(field -> {
                                var object = byId.getOrDefault(delta.id(), olderNames.get(delta.id()));
                                String name = object != null
                                        ? object.name()
                                        : relationName(delta.id(), before, visible, olderNames, byId);
                                return new Change(
                                        delta.id(),
                                        name,
                                        delta.operation(),
                                        field.code(),
                                        field.before(),
                                        field.after());
                            }))
                    .toList();
            Point receiptPoint =
                    Boolean.TRUE.equals(receipt.get("accepted")) && number(receipt.get("outputVersion")) == at.version()
                            ? accepted.get(actionId)
                            : null;
            if (changes.isEmpty()) return null;
            return new Fact(
                    kind.equals("WORLD_EXPANDED") ? "KNOWLEDGE_IMPORTED" : "STATE_CHANGE",
                    at,
                    source,
                    receiptPoint,
                    related,
                    changes,
                    null,
                    rule,
                    null,
                    null,
                    Set.of());
        }
        if (kind.startsWith("ACTION_")) {
            var proposed = fields(payload.get("action"));
            String code = text(kind.equals("ACTION_PROPOSED") ? proposed.get("actionType") : payload.get("actionType"));
            String target = text(kind.equals("ACTION_PROPOSED") ? proposed.get("targetId") : payload.get("targetId"));
            var subject = byId.get(target);
            var edge = visible.relations().stream()
                    .filter(relation -> relation.id().equals(target))
                    .findFirst();
            if (subject == null && edge.isEmpty()) return null;
            if (!kind.equals("ACTION_PROPOSED")) {
                if (!Objects.equals(receipt.get("accepted"), kind.equals("ACTION_ACCEPTED"))) return null;
                if (kind.equals("ACTION_ACCEPTED")) accepted.put(actionId, at);
            }
            var type = subject == null ? edge.orElseThrow().relationType() : subject.type();
            var named = world.ontology() == null
                    ? null
                    : world.ontology().types().stream()
                            .filter(t -> type.equals(t.type())
                                    && (subject == null ? "RELATION" : "ENTITY").equals(t.targetKind()))
                            .flatMap(t -> t.actions().stream())
                            .filter(a -> code.equals(a.actionType()))
                            .findFirst()
                            .orElse(null);
            var action = new Action(
                    code,
                    named == null ? null : named.nameZh(),
                    named == null ? null : named.nameEn(),
                    text(payload.get("actionOrigin")),
                    text(receipt.get("code")));
            var targets = subject == null
                    ? List.of(
                            byId.get(edge.orElseThrow().sourceId()),
                            byId.get(edge.orElseThrow().targetId()))
                    : List.of(subject);
            return new Fact(kind, at, source, null, targets, List.of(), action, rule, null, null, Set.of());
        }
        return new Fact(kind, at, source, null, related, List.of(), null, rule, null, null, Set.of());
    }

    private Fact query(Scope scope, Event event, Point point) {
        try {
            var view = evidence.read(scope.run(), event.runId(), event.sequence(), point.version());
            if (!scope.visible().containsAll(view.scopeIds())) return null;
            var objects = objects(view.snapshot());
            var replacement = fields(view.result().get("replacementAnalysis"));
            Discovery found = null;
            Paths paths = null;
            if (!replacement.isEmpty()) {
                var candidates = list(replacement.get("candidates")).stream()
                        .map(BusinessReportService::fields)
                        .filter(row -> objects.containsKey(text(row.get("id"))))
                        .map(row -> {
                            var object = objects.get(text(row.get("id")));
                            return new Candidate(object.id(), object.name(), text(row.get("availability")));
                        })
                        .toList();
                found = new Discovery(
                        text(replacement.get("finding")),
                        text(replacement.get("incident")),
                        objects.get(text(replacement.get("subjectId"))),
                        list(replacement.get("dependents")).stream()
                                .map(objects::get)
                                .filter(Objects::nonNull)
                                .toList(),
                        candidates);
            } else if (view.type() == GraphEvidenceView.Type.PATH
                    || view.type() == GraphEvidenceView.Type.PATH_RANKING) {
                var rank = fields(view.result().get("pathRanking"));
                paths = new Paths(
                        metricNumber(rank.get("maxCount")),
                        metricNumber(rank.get("tieCount")),
                        text(rank.get("rankByType")),
                        view.paths().stream()
                                .map(path -> path.nodeIds().stream()
                                        .map(objects::get)
                                        .toList())
                                .toList());
            }
            return new Fact(
                    found != null ? "CANDIDATE" : paths != null ? "PATHS" : "GRAPH_OBSERVATION",
                    point,
                    null,
                    null,
                    view.entityIds().stream()
                            .map(objects::get)
                            .filter(Objects::nonNull)
                            .limit(24)
                            .toList(),
                    List.of(),
                    null,
                    null,
                    found,
                    paths,
                    view.limits());
        } catch (NoSuchElementException unavailable) {
            return null;
        }
    }

    private Evaluation evaluation(Scope scope, BusinessEvaluationService.Result result, boolean historical) {
        var at = new Point(scope.run(), result.sequence(), result.tick(), result.version());
        boolean metricVisible =
                result.references().stream().allMatch(ref -> visible(scope, ref.runId(), ref.sequence()));
        String status = metricVisible ? result.status() : "EVIDENCE_INSUFFICIENT";
        var contract = result.contract();
        if (contract != null && "OBSERVED_FOR_COMPARISON".equals(status)) {
            status = BusinessEvaluationService.engineStatus(contract, result.values());
        }
        var revisions = new LinkedHashMap<String, Long>();
        if (metricVisible && contract != null) contract.definitions().forEach(d -> revisions.put(d.id(), d.revision()));
        return new Evaluation(
                status,
                result.legacyOutcome(),
                historical ? null : result.terminationReason(),
                contract == null || !metricVisible ? null : contract.revision(),
                Map.copyOf(revisions),
                at,
                metricVisible ? result.values() : List.of(),
                metricVisible ? result.references() : List.of(),
                historical || !metricVisible ? null : result.pendingWork());
    }

    private List<Followup> followups(String parent, Set<String> scope) {
        var pairs = db.queryForList("""
                SELECT control_id,scheme_id FROM simulation_scheme_validation s
                JOIN simulation_run c ON c.id=s.control_id JOIN simulation_run i ON i.id=s.scheme_id
                WHERE parent_id=? AND c.status='COMPLETED' AND i.status='COMPLETED' ORDER BY s.rowid DESC LIMIT 4
                """, parent);
        for (var pair : pairs) {
            String control = (String) pair.get("control_id"), scheme = (String) pair.get("scheme_id");
            if (!scope.equals(causal.authorizedScope(control)) || !scope.equals(causal.authorizedScope(scheme)))
                continue;
            var items =
                    comparisons.compare(control, List.of(scheme), null, null).schemes();
            var a = items.getFirst();
            var b = items.getLast();
            return List.of(new Followup(
                    control,
                    scheme,
                    b.comparability(),
                    b.reasons(),
                    a.criteria(),
                    b.criteria(),
                    evaluationPoint(a),
                    evaluationPoint(b),
                    store.eventCount(control),
                    store.eventCount(scheme),
                    followupActual(a, b, scope)));
        }
        return List.of();
    }

    private FollowupActual followupActual(
            SchemeComparisonService.Scheme control, SchemeComparisonService.Scheme scheme, Set<String> currentScope) {
        if (!"COMPARABLE".equals(scheme.comparability())
                || !"CRITERIA_MET".equals(scheme.criteria())
                || !"CRITERIA_NOT_MET".equals(control.criteria())) return null;
        var comparison = scheme.evaluation().contract();
        if (comparison == null || comparison.subjectIds().isEmpty()) return null;
        var controlState = history.stateAt(control.runId(), control.evaluation().sequence());
        var schemeState = history.stateAt(scheme.runId(), scheme.evaluation().sequence());
        var controlScope = authorizedAt(
                store.scopedScenario(control.runId(), control.evaluation().sequence()), controlState, currentScope);
        var schemeScope = authorizedAt(
                store.scopedScenario(scheme.runId(), scheme.evaluation().sequence()), schemeState, currentScope);
        var left = objects(VisibilityPolicy.project(controlState, controlScope));
        var authorized = VisibilityPolicy.project(schemeState, schemeScope);
        var right = objects(authorized);
        var scope = new Scope(
                scheme.runId(),
                scheme.evaluation().sequence(),
                schemeScope,
                ancestors(scheme.runId(), scheme.evaluation().sequence()));
        var journal = facts(scope, new TreeSet<>());
        var intervention = journal.stream()
                .filter(f -> "ACTION_ACCEPTED".equals(f.kind())
                        && f.action() != null
                        && "USER_INTERVENTION".equals(f.action().origin())
                        && f.objects().size() == 1)
                .filter(f -> text(store.event(new RuleWork.EventRef(
                                        f.point().runId(), f.point().sequence()))
                                .payload()
                                .get("commandId"))
                        .startsWith("scheme-confirmed-"))
                .findFirst()
                .orElse(null);
        if (intervention == null) return null;
        var byPoint = new HashMap<Point, Fact>();
        journal.forEach(fact -> byPoint.put(fact.point(), fact));
        var effects = new ArrayList<ObservedStatus>();
        for (String id : comparison.subjectIds()) {
            if (!left.containsKey(id) || !right.containsKey(id)) continue;
            var l = left.get(id);
            var r = right.get(id);
            if (!(l.properties().get("status") instanceof String before)
                    || !(r.properties().get("status") instanceof String after)
                    || before.equals(after)) continue;
            journal.reversed().stream()
                    .filter(f -> "STATE_CHANGE".equals(f.kind())
                            && f.changes().stream()
                                    .anyMatch(c -> id.equals(c.object())
                                            && "properties.status".equals(c.field())
                                            && after.equals(c.after())))
                    .findFirst()
                    .filter(f -> linkedTo(f, intervention.point(), byPoint))
                    .ifPresent(f -> effects.add(new ObservedStatus(r.name(), before, after, f.point())));
        }
        return effects.isEmpty()
                ? null
                : new FollowupActual(
                        intervention.action(),
                        intervention.objects().getFirst().name(),
                        intervention.point(),
                        List.copyOf(effects),
                        remaining(authorized).stream().limit(24).toList(),
                        scheme.measures());
    }

    private static boolean linkedTo(Fact effect, Point intervention, Map<Point, Fact> byPoint) {
        var step = effect;
        while (step != null) {
            if (intervention.equals(step.receipt())) return true;
            var upstream = step.cause();
            if (upstream == null
                    || !upstream.runId().equals(step.point().runId())
                    || upstream.sequence() >= step.point().sequence()) return false;
            step = byPoint.get(upstream);
        }
        return false;
    }

    private static Point evaluationPoint(SchemeComparisonService.Scheme scheme) {
        var at = scheme.evaluation();
        return new Point(scheme.runId(), at.sequence(), at.tick(), at.version());
    }

    private Map<String, Long> ancestors(String run, long through) {
        var byRun = new LinkedHashMap<String, Long>();
        byRun.put(run, through);
        var cut = branch(run);
        while (cut != null && byRun.size() < 32 && !byRun.containsKey(cut.parent())) {
            byRun.put(cut.parent(), cut.sequence());
            cut = branch(cut.parent());
        }
        return byRun;
    }

    private Cut branch(String run) {
        return db.query("""
                SELECT parent_run_id,parent_sequence FROM simulation_branch WHERE run_id=?
                """, (row, index) -> new Cut(row.getString(1), row.getLong(2)), run).stream()
                .findFirst()
                .orElse(null);
    }

    private Point reference(Scope scope, String origin, long sequence) {
        if (!visible(scope, origin, sequence)) return null;
        return point(store.stateAtEvent(store.event(new RuleWork.EventRef(origin, sequence))), sequence);
    }

    private boolean visible(Scope scope, String origin, long sequence) {
        if (sequence == 0) return scope.ancestry().containsKey(origin);
        if (sequence < 0 || sequence > scope.ancestry().getOrDefault(origin, -1L)) return false;
        try {
            causal.authorizedEvent(scope.run(), origin, sequence, scope.visible());
            return true;
        } catch (NoSuchElementException unavailable) {
            return false;
        }
    }

    private static String relationName(
            String id, State before, State after, Map<String, ObjectView> older, Map<String, ObjectView> newer) {
        var relation = java.util.stream.Stream.concat(after.relations().stream(), before.relations().stream())
                .filter(r -> r.id().equals(id))
                .findFirst()
                .orElseThrow();
        var from = newer.getOrDefault(relation.sourceId(), older.get(relation.sourceId()));
        var to = newer.getOrDefault(relation.targetId(), older.get(relation.targetId()));
        return from.name() + " → " + to.name();
    }

    private static boolean businessField(String field) {
        return switch (field) {
            case "properties.simulationEvidence", "name", "type", "sourceId", "targetId", "evidence", "source" -> false;
            default -> true;
        };
    }

    private static boolean hasRisk(Object value) {
        return Boolean.TRUE.equals(value)
                || value instanceof List<?> values && !values.isEmpty()
                || value instanceof String s
                        && !s.isBlank()
                        && !Set.of("NONE", "FALSE", "UNKNOWN").contains(s);
    }

    private static boolean safeText(String objective, State state, Set<String> scope) {
        if (objective == null) return true;
        return state.entities().stream()
                .filter(e -> !scope.contains(e.id()))
                .noneMatch(e -> containsName(objective, e.id()) || containsName(objective, e.name()));
    }

    private static boolean containsName(String text, String name) {
        return name != null
                && !name.isBlank()
                && Pattern.compile("(?<![A-Za-z0-9_])" + Pattern.quote(name) + "(?![A-Za-z0-9_])")
                        .matcher(text)
                        .find();
    }

    private static Goal goal(ObjectiveContract contract, String objective) {
        return contract == null || objective == null
                ? null
                : new Goal(
                        contract.objectiveSha256(),
                        contract.schemaVersion(),
                        contract.scope().name(),
                        contract.resolution().name(),
                        contract.proof().name());
    }

    private static Point point(State state, long sequence) {
        return new Point(state.runId(), sequence, state.simulationTime(), state.version());
    }

    private static Map<String, ObjectView> objects(State state) {
        var result = new LinkedHashMap<String, ObjectView>();
        state.entities().forEach(entity -> result.put(entity.id(), object(entity)));
        return result;
    }

    private static ObjectView object(com.trs.simulation.SimulationTypes.Entity entity) {
        var properties = new LinkedHashMap<>(entity.properties());
        properties.remove("simulationEvidence");
        return new ObjectView(entity.id(), entity.name(), entity.type(), properties);
    }

    private static Map<?, ?> fields(Object value) {
        return value instanceof Map<?, ?> map ? map : Map.of();
    }

    private static List<?> list(Object value) {
        return value instanceof List<?> list ? list : List.of();
    }

    private static String text(Object value) {
        return value instanceof String s ? s : "";
    }

    private static long number(Object value) {
        return value instanceof Number n ? n.longValue() : -1;
    }

    private static Long metricNumber(Object value) {
        return value instanceof Number n ? n.longValue() : null;
    }
}
