package com.trs.simulation.evidence;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.contract.ObjectiveContract.Binding;
import com.trs.simulation.contract.ObjectiveContract.Completeness;
import com.trs.simulation.contract.ObjectiveContract.EndpointMode;
import com.trs.simulation.contract.ObjectiveContract.Proof;
import com.trs.simulation.contract.ObjectiveContract.RankingMetric;
import com.trs.simulation.evidence.ObjectiveEvidence.CompletionCheck;
import com.trs.simulation.evidence.ObjectiveEvidence.GoalScope;
import com.trs.simulation.graph.KnowledgeCoverage;
import com.trs.simulation.graph.ReplacementOptions;
import com.trs.simulation.objective.ObjectiveContractResolver;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/** Checks the frozen objective against current, authorized evidence. @author czhcc-trsdsj\codexsandboxoffline */
public final class ObjectiveProof {
    private ObjectiveProof() {}

    /** A consistent view of the run and exact permissions of its root reviewer. @author czhcc-trsdsj\codexsandboxoffline */
    public record Context(
            Scenario scene,
            State initial,
            State current,
            Set<String> visible,
            String agentId,
            KnowledgeCoverage coverage,
            ObjectiveContract contract) {
        /** Adapts older configurations to the same proof context. @author czhcc-trsdsj\codexsandboxoffline */
        public Context(
                Scenario scene,
                State initial,
                State current,
                Set<String> visible,
                String agentId,
                KnowledgeCoverage coverage) {
            this(
                    scene,
                    initial,
                    current,
                    visible,
                    agentId,
                    coverage,
                    ObjectiveContractResolver.fromSnapshot(scene, initial.entities()));
        }

        /** Projects the frozen domain for the existing audit format. @author czhcc-trsdsj\codexsandboxoffline */
        public GoalScope goal() {
            return ObjectiveEvidence.goalScope(contract.scope());
        }

        /** Identifies which frozen requirements were evaluated. @author czhcc-trsdsj\codexsandboxoffline */
        public String fingerprint() {
            return ObjectiveContractResolver.fingerprint(contract);
        }

        /** Returns the completion reason for an unsettled contract. @author czhcc-trsdsj\codexsandboxoffline */
        public CompletionCheck resolutionCheck() {
            return switch (contract.resolution()) {
                case RESOLVED -> CompletionCheck.SUPPORTED;
                case UNDETERMINED -> CompletionCheck.GOAL_SCOPE_UNDETERMINED;
                case CONFLICT -> CompletionCheck.GOAL_SCOPE_CONFLICT;
            };
        }

        boolean wholeRunVisible() {
            return current.entities().stream().allMatch(entity -> visible.contains(entity.id()))
                    && initial.entities().stream().allMatch(entity -> visible.contains(entity.id()));
        }
    }

    /** Outcome of proof checking, with a server-authored description limited to that proof. @author czhcc-trsdsj\codexsandboxoffline */
    public record Assessment(
            CompletionCheck check,
            String summary,
            @JsonInclude(JsonInclude.Include.NON_NULL) String remediation) {
        /** Keeps the successful proof and legacy failure constructors. @author czhcc-trsdsj\codexsandboxoffline */
        public Assessment(CompletionCheck check, String summary) {
            this(check, summary, null);
        }
    }

    /** Revalidates selected persisted events against the frozen requirement without interpreting the proposed answer. @author czhcc-trsdsj\codexsandboxoffline */
    public static Assessment assess(Context context, List<Event> history, Set<Long> references) {
        var resolution = context.resolutionCheck();
        if (resolution != CompletionCheck.SUPPORTED) return rejected(resolution);
        var goal = context.goal();
        var contract = context.contract();
        var selected = history.stream()
                .filter(event ->
                        context.current().runId().equals(event.runId()) && references.contains(event.sequence()))
                .toList();
        if (references.isEmpty() || selected.size() != references.size()) {
            return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
        }
        if (contract.timing() != null
                && contract.timing().observationTick() != null
                && selected.stream()
                        .anyMatch(event ->
                                event.simulationTime() != contract.timing().observationTick())) {
            return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
        }
        if (contract.proof() == Proof.EXTERNAL_POINT) {
            var external = contract.binding();
            if (selected.stream().anyMatch(event -> !externalWitness(context, event, external))) {
                return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
            }
            var sourceVersion = selected.getFirst().payload().get("sourceVersion");
            return new Assessment(
                    CompletionCheck.SUPPORTED,
                    "在来源 " + external.providerCode() + " 的版本 "
                            + bounded(sourceVersion.toString(), 150) + " 中确认记录 "
                            + external.selector() + " 存在。结论仅适用于该记录。");
        }
        for (var event : selected) {
            var check = ObjectiveEvidence.completionCheck(
                    event,
                    context.visible(),
                    context.current().version(),
                    context.wholeRunVisible(),
                    context.coverage(),
                    goal,
                    contract.proof() != Proof.PATH_RANKING);
            if (check != CompletionCheck.SUPPORTED) {
                return rejected(check);
            }
        }
        if (contract.proof() == Proof.PATH_RANKING) return assessRanking(context, selected);
        if (contract.proof() == Proof.REPLACEMENT_OPTIONS) return assessReplacements(context, selected);
        var matching = switch (contract.proof()) {
            case OBJECT_OBSERVATION ->
                selected.stream()
                        .filter(event ->
                                observesSubject(event, contract.binding().entityId()))
                        .toList();
            case LOCAL_RESULT -> selected;
            // The existing provider audit has no authoritative dataset/selector coverage certificate.
            case EXTERNAL_COVERAGE, EXTERNAL_POINT, PATH_RANKING, REPLACEMENT_OPTIONS -> List.<Event>of();
        };
        return matching.isEmpty()
                ? rejected(CompletionCheck.EVIDENCE_UNAVAILABLE)
                : new Assessment(CompletionCheck.SUPPORTED, describeLocal(matching));
    }

    private static Assessment rejected(CompletionCheck check) {
        return new Assessment(check, null);
    }

    private static Assessment assessReplacements(Context context, List<Event> selected) {
        String subject = context.contract().binding().entityId();
        var objects = context.current().entities().stream()
                .filter(entity -> context.visible().contains(entity.id()))
                .toList();
        var edges = ReplacementOptions.edges(context.current().relations(), subject).stream()
                .filter(edge -> context.visible().contains(edge.sourceId()))
                .toList();
        var facts = ReplacementOptions.facts(objects, edges, subject);
        var byId = objects.stream().collect(java.util.stream.Collectors.toMap(Entity::id, entity -> entity));
        if (!byId.containsKey(subject)
                || selected.stream()
                        .noneMatch(event ->
                                ReplacementOptions.TOOL.equals(event.payload().get("tool"))
                                        && subject.equals(queryArguments(event).get("entityId"))
                                        && queryArguments(event).get("offset") instanceof Number offset
                                        && offset.intValue() == 0
                                        && event.payload().get("scopeIds") instanceof List<?> scope
                                        && scope.containsAll(context.visible())
                                        && event.payload().get("result") instanceof Map<?, ?> result
                                        && facts.equals(result.get("replacementAnalysis")))) {
            return new Assessment(
                    CompletionCheck.EVIDENCE_UNAVAILABLE,
                    null,
                    "Query replacement options for the frozen subject in the full authorized run scope.");
        }
        String incident = switch (facts.get("incident").toString()) {
            case "OBSERVED_FAILURE" -> "观察到故障状态";
            case "HYPOTHETICAL" -> "当前未观察到故障，本次为假设性研判";
            default -> "故障状态待核实";
        };
        var dependents = (List<?>) facts.get("dependents");
        var candidates = (List<?>) facts.get("candidates");
        String affected = dependents.stream()
                .limit(8)
                .map(id -> {
                    Entity object = byId.get(id);
                    return bounded(object.name(), 42) + "（" + bounded(ReplacementOptions.status(object), 16) + "）";
                })
                .collect(java.util.stream.Collectors.joining("、"));
        String options = candidates.stream()
                .limit(12)
                .map(item -> {
                    var candidate = (Map<?, ?>) item;
                    String label = switch (candidate.get("availability").toString()) {
                        case "AVAILABLE" -> "当前可用";
                        case "UNAVAILABLE" -> "当前不可用";
                        default -> "可用性待核实";
                    };
                    return bounded(byId.get(candidate.get("id")).name(), 42) + "（" + label + "）";
                })
                .collect(java.util.stream.Collectors.joining("、"));
        var conclusion = bounded(byId.get(subject).name(), 42) + "。"
                + incident + "（" + bounded(facts.get("status").toString(), 16) + "）。"
                + (dependents.isEmpty()
                        ? "授权范围内未发现已记录的直接依赖。"
                        : "直接依赖此对象的业务对象及观测状态为 " + affected + (dependents.size() > 8 ? " 等。" : "。"))
                + (candidates.isEmpty()
                        ? "已查询当前授权图谱，未发现有明确替代关系的候选。"
                        : "依据明确的替代关系发现 " + candidates.size() + " 项候选。" + options
                                + (candidates.size() > 12 ? "；完整结果见查询证据。" : "。"))
                + "候选状态来自当前快照，尚未验证实施后的业务效果。外部图谱覆盖未核实。";
        return new Assessment(CompletionCheck.SUPPORTED, conclusion);
    }

    private static boolean observesSubject(Event event, String subject) {
        return "GRAPH_QUERY_RESULT".equals(event.eventType())
                && "graph_get_entity".equals(event.payload().get("tool"))
                && queryArguments(event).get("entityId") instanceof String entityId
                && subject.equals(entityId)
                && event.payload().get("result") instanceof Map<?, ?> result
                && result.get("entities") instanceof List<?> entities
                && entities.stream()
                        .anyMatch(item -> item instanceof Map<?, ?> entity && subject.equals(entity.get("id"))
                                || item instanceof Entity object && subject.equals(object.id()));
    }

    private static boolean externalWitness(Context context, Event event, Binding target) {
        var data = event.payload();
        return "EXTERNAL_GRAPH_QUERY".equals(event.eventType())
                && context.coverage() != null
                && KnowledgeCoverage.current(context.coverage(), event.runId(), data)
                && target.providerCode().equals(data.get("providerCode"))
                && target.selector().equals(data.get("existenceWitness"))
                && Objects.equals(context.agentId(), data.get("parentAgentId"))
                && data.get("taskId") instanceof String task
                && !task.isBlank()
                && data.get("sourceVersion") instanceof String revision
                && !revision.isBlank()
                && data.get("inputVersion") instanceof Number version
                && version.longValue() == context.current().version()
                && data.get("scopeIds") instanceof List<?> ids
                && ids.stream().allMatch(context.visible()::contains);
    }

    /** Rechecks historical completion against current scope, versions and the original references. @author czhcc-trsdsj\codexsandboxoffline */
    public static Assessment recorded(Context context, List<Event> history, Event event) {
        var data = event.payload();
        if (!ObjectiveEvidence.COMPLETION_EVENT.equals(event.eventType())
                || !context.current().runId().equals(event.runId())
                || !(data.get("version") instanceof Number version)
                || version.longValue() != context.current().version()
                || !KnowledgeCoverage.current(context.coverage(), event.runId(), data)) {
            return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
        }
        var resolution = context.resolutionCheck();
        if (resolution != CompletionCheck.SUPPORTED) return rejected(resolution);
        var certificate = data.get("objectiveContractSha256");
        if (certificate != null
                && (!context.fingerprint().equals(certificate)
                        || !Objects.equals(context.agentId(), event.agentId()))) {
            return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
        }
        if (certificate == null
                && context.coverage() == null
                && context.contract().proof() == Proof.LOCAL_RESULT) {
            // Early records for non-expansion runs predate recorded completion citations.
            return new Assessment(CompletionCheck.SUPPORTED, Objects.toString(data.get("summary"), ""));
        }
        if (!(data.get("evidenceSequences") instanceof List<?> raw)) {
            return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
        }
        var refs = new LinkedHashSet<Long>();
        for (var reference : raw) {
            if (!(reference instanceof Number number)) {
                return rejected(CompletionCheck.EVIDENCE_UNAVAILABLE);
            }
            refs.add(number.longValue());
        }
        return assess(
                context,
                history.stream()
                        .filter(item -> item.sequence() < event.sequence())
                        .toList(),
                refs);
    }

    private static Assessment assessRanking(Context context, List<Event> selected) {
        var failure = new Assessment(
                CompletionCheck.EVIDENCE_UNAVAILABLE, null, "Cite a graph_path ranking for the frozen objective.");
        for (Event event : selected) {
            if (!"GRAPH_QUERY_RESULT".equals(event.eventType())
                    || !"graph_path".equals(event.payload().get("tool"))
                    || !(event.payload().get("result") instanceof Map<?, ?> result)
                    || !(result.get("pathRanking") instanceof Map<?, ?> ranking)) continue;
            var assessment = rankingProof(context, event, result, ranking);
            if (assessment.check() == CompletionCheck.SUPPORTED) return assessment;
            if (failure.check() != CompletionCheck.SEARCH_INCOMPLETE) failure = assessment;
        }
        return failure;
    }

    private static Assessment rankingProof(Context context, Event event, Map<?, ?> result, Map<?, ?> ranking) {
        var binding = context.contract().binding();
        if (binding == null) return rankingMismatch("Bind the ranking query to the frozen objective.");
        var requirement = binding.pathRanking();
        boolean whole = context.contract().completeness() == Completeness.DOMAIN;
        boolean chooseOrigin = requirement == null
                ? binding.from() == null && binding.to() == null && !whole
                : requirement.chooseOrigin();
        var mode = requirement == null
                ? (binding.to() == null ? EndpointMode.ALL_REACHABLE_ENDPOINTS : EndpointMode.FIXED_ENDPOINT)
                : requirement.endpointMode();
        if (whole
                && (!(event.payload().get("scopeIds") instanceof List<?> ids)
                        || !context.visible().equals(Set.copyOf(ids)))) {
            return rankingMismatch("Query the full authorized graph required by the objective.");
        }

        if (!(ranking.get("from") instanceof String from)
                || from.isBlank()
                || !(ranking.get("to") instanceof String to)
                || !(ranking.get("rankByType") instanceof String type)
                || type.isBlank()
                || !(ranking.get("maxDepth") instanceof Number depth)
                || depth.longValue() < 1
                || depth.longValue() > 64
                || !(result.get("offset") instanceof Number offset)
                || offset.longValue() != 0L
                || !(result.get("limit") instanceof Number limit)
                || limit.longValue() < 1
                || limit.longValue() > 100
                || !consistentRankingAudit(event, ranking, result)) {
            return rankingMismatch("Run a new graph_path ranking with auditable execution parameters and offset 0.");
        }
        if (!context.visible().contains(from)
                || (binding.from() == null ? !chooseOrigin : !binding.from().equals(from))) {
            return rankingMismatch(
                    binding.from() == null
                            ? "Bind the start object before completing this objective."
                            : "Run graph_path from the start object fixed in the objective.");
        }
        if (mode == EndpointMode.ALL_REACHABLE_ENDPOINTS && !to.isEmpty()) {
            return rankingMismatch("Omit to in graph_path to rank paths to all reachable endpoints.");
        }
        if (mode == EndpointMode.FIXED_ENDPOINT
                && (!Objects.equals(binding.to(), to) || !context.visible().contains(to))) {
            return rankingMismatch("Run graph_path with to set to the endpoint fixed in the objective.");
        }
        var metric = requirement == null ? RankingMetric.DISTINCT_OBJECT_COUNT : requirement.metric();
        var actualMetric = ranking.get("metric");
        // Legacy ranked results have only one implementation of the distinct-object count metric.
        if (metric != RankingMetric.DISTINCT_OBJECT_COUNT
                || (actualMetric != null || event.payload().containsKey("effectiveArguments"))
                        && !metric.name().equals(actualMetric)) {
            return rankingMismatch("Use graph_path to rank by the distinct count of the requested object type.");
        }
        if (binding.rankByType() != null && !binding.rankByType().equals(type)
                || binding.rankByType() == null && !allowedRankingType(context, type)) {
            return rankingMismatch("Use the required rankByType or a type allowed by the frozen graph.");
        }
        var depthLimit = requirement == null ? null : requirement.maxDepth();
        if (depthLimit != null && depth.longValue() != depthLimit.longValue()) {
            return rankingMismatch("Use the exact maximum hop count fixed in the objective.");
        }
        boolean exhausted = Boolean.TRUE.equals(ranking.get("searchBudgetExhausted"));
        boolean complete = Boolean.TRUE.equals(ranking.get("complete"));
        boolean bounded = depthLimit != null
                && Boolean.TRUE.equals(ranking.get("depthLimited"))
                && Boolean.FALSE.equals(ranking.get("searchBudgetExhausted"));
        if (exhausted || !(complete || bounded) || !Boolean.FALSE.equals(ranking.get("tiesTruncated"))) {
            return new Assessment(
                    CompletionCheck.SEARCH_INCOMPLETE,
                    null,
                    "Expand the search depth where permitted and return all tied optimal paths.");
        }
        return new Assessment(CompletionCheck.SUPPORTED, describeLocal(List.of(event)));
    }

    private static boolean allowedRankingType(Context context, String type) {
        var requirement = context.contract().binding().pathRanking();
        return requirement != null
                ? requirement.allowedTypes().contains(type)
                : context.initial().entities().stream()
                        .anyMatch(entity -> entity.type().equals(type));
    }

    private static boolean consistentRankingAudit(Event event, Map<?, ?> ranking, Map<?, ?> result) {
        boolean legacy = !event.payload().containsKey("effectiveArguments");
        var effective = queryArguments(event);
        for (String key : List.of("from", "to", "rankByType", "maxDepth")) {
            if (!matchesAuditedArgument(ranking.get(key), effective.get(key), legacy)) {
                return false;
            }
        }
        for (String key : List.of("offset", "limit")) {
            if (!matchesAuditedArgument(result.get(key), effective.get(key), legacy)) {
                return false;
            }
        }
        return true;
    }

    private static boolean matchesAuditedArgument(Object result, Object argument, boolean legacy) {
        if (!legacy) return Objects.equals(result, argument);
        // The legacy request repr may use null or an integral decimal for an engine default or integer.
        return argument == null
                || Objects.equals(result, argument)
                || result instanceof Number effective
                        && argument instanceof Number raw
                        && effective.doubleValue() == raw.doubleValue();
    }

    private static Map<?, ?> queryArguments(Event event) {
        var data = event.payload();
        var arguments = data.containsKey("effectiveArguments") ? data.get("effectiveArguments") : data.get("arguments");
        return arguments instanceof Map<?, ?> values ? values : Map.of();
    }

    private static Assessment rankingMismatch(String remediation) {
        return new Assessment(CompletionCheck.EVIDENCE_UNAVAILABLE, null, remediation);
    }

    private static String describeLocal(List<Event> events) {
        for (var event : events) {
            if (!(event.payload().get("result") instanceof Map<?, ?> result)) {
                continue;
            }
            if (result.get("pathRanking") instanceof Map<?, ?> ranking
                    && ranking.get("maxCount") instanceof Number best
                    && ranking.get("paths") instanceof List<?> paths) {
                var sample = Json.write(paths.stream().limit(3).toList());
                var args = event.payload().get("arguments") instanceof Map<?, ?> map ? map : Map.of();
                String origin = args.get("from") instanceof String from ? "从 " + bounded(from, 100) + " 出发，" : "";
                String type = args.get("rankByType") instanceof String rank ? "按 " + bounded(rank, 80) + " 类型，" : "";
                return "在当前授权运行图谱中，" + origin + type + "路径排名的最高计数为 " + best + "，路径示例 " + bounded(sample, 700)
                        + "。外部全量数据未验证。";
            }
            if ("graph_get_entity".equals(event.payload().get("tool"))
                    && event.payload().get("arguments") instanceof Map<?, ?> arguments
                    && arguments.get("entityId") instanceof String subject
                    && observesSubject(event, subject)) {
                return "已观测当前授权运行图谱中的对象 " + bounded(subject, 100) + "。外部全量数据未验证。";
            }
        }
        return "已核实引用记录在当前授权运行范围内的结果。外部全量数据未验证。";
    }

    private static String bounded(String text, int length) {
        return text.substring(0, Math.min(text.length(), length));
    }
}
