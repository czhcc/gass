package com.trs.simulation.evidence;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.contract.ObjectiveContract.Binding;
import com.trs.simulation.contract.ObjectiveContract.Completeness;
import com.trs.simulation.contract.ObjectiveContract.Proof;
import com.trs.simulation.evidence.ObjectiveEvidence.CompletionCheck;
import com.trs.simulation.evidence.ObjectiveEvidence.GoalScope;
import com.trs.simulation.graph.KnowledgeCoverage;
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
    public record Assessment(CompletionCheck check, String summary) {}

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
                    goal);
            if (check != CompletionCheck.SUPPORTED) {
                return rejected(check);
            }
        }
        var matching = switch (contract.proof()) {
            case OBJECT_OBSERVATION ->
                selected.stream()
                        .filter(event ->
                                observesSubject(event, contract.binding().entityId()))
                        .toList();
            case PATH_RANKING ->
                selected.stream()
                        .filter(event -> matchesRanking(context, event))
                        .toList();
            case LOCAL_RESULT -> selected;
            // The existing provider audit has no authoritative dataset/selector coverage certificate.
            case EXTERNAL_COVERAGE, EXTERNAL_POINT -> List.<Event>of();
        };
        return matching.isEmpty()
                ? rejected(CompletionCheck.EVIDENCE_UNAVAILABLE)
                : new Assessment(CompletionCheck.SUPPORTED, describeLocal(matching));
    }

    private static Assessment rejected(CompletionCheck check) {
        return new Assessment(check, null);
    }

    private static boolean observesSubject(Event event, String subject) {
        return "GRAPH_QUERY_RESULT".equals(event.eventType())
                && "graph_get_entity".equals(event.payload().get("tool"))
                && event.payload().get("arguments") instanceof Map<?, ?> arguments
                && subject.equals(arguments.get("entityId"))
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

    private static boolean matchesRanking(Context context, Event event) {
        if (!"GRAPH_QUERY_RESULT".equals(event.eventType())
                || !"graph_path".equals(event.payload().get("tool"))
                || !(event.payload().get("result") instanceof Map<?, ?> result)
                || !(result.get("pathRanking") instanceof Map<?, ?>)) {
            return false;
        }
        var binding = context.contract().binding();
        if (context.contract().completeness() == Completeness.DOMAIN
                && (binding.from() == null
                        || !(event.payload().get("scopeIds") instanceof List<?> ids)
                        || !context.visible().equals(Set.copyOf(ids)))) {
            return false;
        }
        var args = event.payload().get("arguments") instanceof Map<?, ?> parameters ? parameters : Map.of();
        return matchesArgument(binding.from(), args.get("from"))
                && matchesArgument(binding.to(), args.get("to"))
                && matchesArgument(binding.rankByType(), args.get("rankByType"));
    }

    private static boolean matchesArgument(String expected, Object effective) {
        return expected == null || expected.equals(effective);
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
