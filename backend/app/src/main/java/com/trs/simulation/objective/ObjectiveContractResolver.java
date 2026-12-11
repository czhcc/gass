package com.trs.simulation.objective;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.contract.ObjectiveContract.Binding;
import com.trs.simulation.contract.ObjectiveContract.Completeness;
import com.trs.simulation.contract.ObjectiveContract.EndpointMode;
import com.trs.simulation.contract.ObjectiveContract.PathRankingRequirement;
import com.trs.simulation.contract.ObjectiveContract.Proof;
import com.trs.simulation.contract.ObjectiveContract.RankingMetric;
import com.trs.simulation.contract.ObjectiveContract.Resolution;
import com.trs.simulation.contract.ObjectiveContract.Scope;
import com.trs.simulation.contract.ObjectiveContract.Timing;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Objects;
import java.util.Set;

/** Resolves bounded objective semantics before a run, without model or provider I/O. @author czhcc-trsdsj\codexsandboxoffline */
public final class ObjectiveContractResolver {
    private static final int VERSION = 1;

    private ObjectiveContractResolver() {}

    /** Returns a frozen contract or resolves a legacy snapshot against its initial objects. @author czhcc-trsdsj\codexsandboxoffline */
    public static ObjectiveContract fromSnapshot(Scenario scene, List<Entity> initial) {
        var policy = scene.evaluationPolicy();
        var frozen = policy == null ? null : policy.objectiveContract();
        if (frozen != null) {
            if (frozen.schemaVersion() == VERSION
                    && frozen.parserVersion() == VERSION
                    && Objects.equals(frozen.objectiveSha256(), objectiveDigest(scene.objective()))) {
                return frozen;
            }
            return contract(
                    scene.objective(),
                    Resolution.CONFLICT,
                    Scope.UNDETERMINED,
                    null,
                    null,
                    null,
                    null,
                    "FROZEN_CONTRACT_MISMATCH");
        }
        return resolve(scene, initial);
    }

    /** Resolves submitted inputs independently of any supplied contract. @author czhcc-trsdsj\codexsandboxoffline */
    public static ObjectiveContract resolve(Scenario scene, List<Entity> initial) {
        return resolve(scene, initial, entityTypes(initial));
    }

    /** Resolves the ranking requirement against the scenario's ontology. @author czhcc-trsdsj\codexsandboxoffline */
    public static ObjectiveContract resolve(Scenario scene, List<Entity> initial, List<String> types) {
        var sources = scene.expansionPolicy() == null
                ? Set.<String>of()
                : scene.expansionPolicy().sources().keySet();
        return resolve(
                scene.objective(), scene.evaluationPolicy(), scene.expansionPolicy() != null, initial, sources, types);
    }

    /** Stores the resolved contract in the existing scenario snapshot. @author czhcc-trsdsj\codexsandboxoffline */
    public static Scenario attach(Scenario scene, ObjectiveContract contract) {
        var policy = scene.evaluationPolicy();
        if (policy == null) return scene;
        return new Scenario(
                scene.id(),
                scene.name(),
                scene.worldId(),
                scene.agents(),
                scene.maxSteps(),
                scene.maxEvents(),
                scene.team(),
                scene.objective(),
                scene.scheduling(),
                policy.withObjectiveContract(contract),
                scene.ruleIds(),
                scene.expansionPolicy());
    }

    /** Attaches the original objective identity to a verified local path binding. @author czhcc-trsdsj\czhcc */
    public static ObjectiveContract confirmedBusinessPath(String objective, ObjectiveContract ranked) {
        if (ranked.resolution() != Resolution.RESOLVED
                || ranked.scope() != Scope.RUN_GRAPH
                || ranked.proof() != Proof.PATH_RANKING
                || ranked.binding() == null
                || ranked.binding().pathRanking() == null
                || ranked.binding().from() == null) {
            throw new IllegalArgumentException("BUSINESS_PATH_UNRESOLVED");
        }
        return contract(
                objective,
                Resolution.RESOLVED,
                ranked.scope(),
                ranked.completeness(),
                ranked.proof(),
                ranked.binding(),
                ranked.timing(),
                "BUSINESS_PATH_CONFIRMED");
    }

    /** Freezes a named investigation within the authorized run graph. @author czhcc-trsdsj\czhcc */
    public static ObjectiveContract replacementDiscovery(String original, String subjectId) {
        return replacementDiscovery(original, subjectId, null);
    }

    /** Binds the inquiry to an explicitly configured observation tick, when supplied. @author czhcc-trsdsj\czhcc */
    public static ObjectiveContract replacementDiscovery(String original, String subjectId, Long observationTick) {
        return contract(
                original,
                Resolution.RESOLVED,
                Scope.RUN_GRAPH,
                Completeness.QUERY,
                Proof.REPLACEMENT_OPTIONS,
                new Binding(subjectId, null, null, null, null, null),
                observationTick == null || observationTick == 0 ? null : new Timing(observationTick, observationTick),
                "BUSINESS_DISCOVERY_CONFIRMED");
    }

    /** Freezes the saved contract and checks that its object bindings remain available. @author czhcc-trsdsj\codexsandboxoffline */
    public static Scenario freeze(Scenario scene, List<Entity> initial) {
        var policy = scene.evaluationPolicy();
        if (policy == null || "CONDITIONS".equals(policy.mode()) || scene.objective() == null) return scene;
        var contract = fromSnapshot(scene, initial);
        if (contract.binding() != null
                && java.util.stream.Stream.of(
                                contract.binding().entityId(),
                                contract.binding().from(),
                                contract.binding().to())
                        .filter(Objects::nonNull)
                        .anyMatch(id -> initial.stream().noneMatch(entity -> id.equals(entity.id())))) {
            contract = unresolved(scene.objective(), contract.timing(), "OBJECT_BINDING_UNRESOLVED");
        }
        return attach(scene, contract);
    }

    /** Previews what the server can establish from an editable draft. @author czhcc-trsdsj\codexsandboxoffline */
    public static ObjectiveContract preview(String objective, List<Entity> initial) {
        return resolve(objective, null, true, initial, Set.of(), entityTypes(initial));
    }

    /** Resolves the draft against configured scope and the selected world's ontology. @author czhcc-trsdsj\codexsandboxoffline */
    public static ObjectiveContract preview(String objective, List<Entity> initial, List<String> types, String scope) {
        var policy = scope == null ? null : new EvaluationPolicy(null, null, null, null, null, null, null, scope);
        return resolve(objective, policy, false, initial, Set.of(), types);
    }

    /** Summarizes the old objectiveScope API without making a completion decision. @author czhcc-trsdsj\codexsandboxoffline */
    public static Scope scopeHint(String declared, String objective, boolean expansionEnabled) {
        var policy = new EvaluationPolicy(null, null, null, null, null, null, null, declared);
        var parsed = ObjectiveLanguage.parse(objective);
        if (declared == null
                && expansionEnabled
                && !parsed.complete()
                && !ObjectiveLanguage.hasExplicitExternalDomain(objective)) {
            return Scope.UNDETERMINED;
        }
        if (parsed.operation() == Proof.OBJECT_OBSERVATION && parsed.complete() && declared == null) {
            return Scope.RUN_GRAPH;
        }
        return resolve(
                        objective,
                        policy,
                        expansionEnabled,
                        List.of(),
                        Set.of(),
                        parsed.rankType() == null ? List.of() : List.of(parsed.rankType()))
                .scope();
    }

    /** Returns the identifier stored with an objective completion event. @author czhcc-trsdsj\codexsandboxoffline */
    public static String fingerprint(ObjectiveContract contract) {
        return digest(Json.write(contract));
    }

    private static ObjectiveContract resolve(
            String objective,
            EvaluationPolicy policy,
            boolean expansion,
            List<Entity> initial,
            Set<String> sources,
            List<String> types) {
        var parsed = ObjectiveLanguage.parse(objective);
        String declared = policy == null ? null : policy.objectiveScope();
        var exact = policy == null ? null : policy.externalExistence();
        var timing = parsed.timing();
        var named = parsed.source() == null
                ? null
                : sources.stream()
                        .filter(code -> code.equals(parsed.source()))
                        .findFirst()
                        .orElse(null);
        String provider = named != null
                ? named
                : sources.size() == 1 && parsed.source() == null
                        ? sources.iterator().next()
                        : null;
        if ((parsed.domain() == Scope.EXTERNAL_GRAPH || parsed.domain() == Scope.EXTERNAL_RANGE)
                        && "RUN_GRAPH".equals(declared)
                || parsed.domain() == Scope.RUN_GRAPH && "EXTERNAL_GRAPH".equals(declared)
                || parsed.operation() == Proof.EXTERNAL_POINT && "RUN_GRAPH".equals(declared)
                || exact != null && parsed.complete() && parsed.operation() != Proof.EXTERNAL_POINT
                || exact != null
                        && parsed.recordId() != null
                        && !exact.externalId().equals(parsed.recordId())
                || exact != null
                        && parsed.source() != null
                        && !exact.providerCode().equals(parsed.source())) {
            return contract(
                    objective, Resolution.CONFLICT, parsed.domain(), null, null, null, timing, "SCOPE_CONFLICT");
        }
        if (policy != null
                && policy.horizonSimulationTime() != null
                && timing != null
                && (after(timing.observationTick(), policy.horizonSimulationTime())
                        || after(timing.notBeforeTick(), policy.horizonSimulationTime()))) {
            return contract(objective, Resolution.CONFLICT, parsed.domain(), null, null, null, timing, "TIME_CONFLICT");
        }
        if (parsed.complete() && parsed.operation() == Proof.EXTERNAL_POINT) {
            if (exact != null) {
                provider = exact.providerCode();
            }
            if (provider != null && (parsed.recordId() != null || exact != null)) {
                String record = exact == null ? parsed.recordId() : exact.externalId();
                return contract(
                        objective,
                        Resolution.RESOLVED,
                        Scope.EXTERNAL_RANGE,
                        Completeness.EXISTS,
                        Proof.EXTERNAL_POINT,
                        new Binding(null, null, null, null, provider, record),
                        timing,
                        null);
            }
        }
        if (parsed.domain() == Scope.EXTERNAL_GRAPH
                || parsed.domain() == Scope.EXTERNAL_RANGE
                || "EXTERNAL_GRAPH".equals(declared)) {
            if (exact != null) {
                return unresolved(objective, timing, "EXTERNAL_POINT_UNRESOLVED");
            }
            var scope = parsed.domain() == Scope.EXTERNAL_RANGE ? Scope.EXTERNAL_RANGE : Scope.EXTERNAL_GRAPH;
            return contract(
                    objective,
                    Resolution.RESOLVED,
                    scope,
                    Completeness.DOMAIN,
                    Proof.EXTERNAL_COVERAGE,
                    new Binding(null, null, null, null, provider, parsed.selector()),
                    timing,
                    null);
        }
        boolean local = parsed.complete()
                && (parsed.domain() == Scope.RUN_GRAPH || parsed.operation() == Proof.OBJECT_OBSERVATION);
        if (!expansion
                && !"RUN_GRAPH".equals(declared)
                && !local
                && !parsed.whole()
                && parsed.operation() != Proof.PATH_RANKING) {
            return contract(
                    objective,
                    Resolution.RESOLVED,
                    Scope.RUN_GRAPH,
                    Completeness.QUERY,
                    Proof.LOCAL_RESULT,
                    null,
                    null,
                    null);
        }
        if (!parsed.complete()
                || parsed.domain() != Scope.RUN_GRAPH
                        && !"RUN_GRAPH".equals(declared)
                        && parsed.operation() != Proof.OBJECT_OBSERVATION) {
            return unresolved(objective, timing, "GOAL_SCOPE_UNDETERMINED");
        }
        String entity = entityId(parsed.recordId(), initial);
        String from = entityId(parsed.from(), initial);
        String to = entityId(parsed.to(), initial);
        if (parsed.recordId() != null && entity == null
                || parsed.from() != null && from == null
                || parsed.to() != null && to == null) {
            return unresolved(objective, timing, "OBJECT_BINDING_UNRESOLVED");
        }
        PathRankingRequirement ranking = null;
        String rankType = parsed.rankType();
        if (parsed.operation() == Proof.PATH_RANKING) {
            var allowed = types.stream().distinct().sorted().toList();
            if (rankType != null) {
                String requested = rankType;
                var matches = allowed.stream()
                        .filter(type -> type.equalsIgnoreCase(requested))
                        .toList();
                if (matches.size() != 1) return unresolved(objective, timing, "RANKING_TYPE_UNRESOLVED");
                rankType = matches.getFirst();
            }
            boolean chooseOrigin = from == null && to == null && !parsed.whole();
            ranking = new PathRankingRequirement(
                    to == null ? EndpointMode.ALL_REACHABLE_ENDPOINTS : EndpointMode.FIXED_ENDPOINT,
                    RankingMetric.DISTINCT_OBJECT_COUNT,
                    chooseOrigin,
                    allowed,
                    parsed.maxDepth());
        }
        return contract(
                objective,
                Resolution.RESOLVED,
                Scope.RUN_GRAPH,
                parsed.whole() ? Completeness.DOMAIN : Completeness.QUERY,
                parsed.operation(),
                new Binding(entity, from, to, rankType, null, null, ranking),
                timing,
                null);
    }

    private static List<String> entityTypes(List<Entity> entities) {
        return entities.stream().map(Entity::type).distinct().toList();
    }

    private static boolean after(Long tick, long horizon) {
        return tick != null && tick > horizon;
    }

    private static String entityId(String subject, List<Entity> initial) {
        if (subject == null) {
            return null;
        }
        var exact =
                initial.stream().filter(entity -> subject.equals(entity.id())).findFirst();
        if (exact.isPresent()) {
            return exact.get().id();
        }
        var matches = initial.stream()
                .filter(e -> subject.equalsIgnoreCase(e.id())
                        || subject.equalsIgnoreCase(e.name())
                        || subject.equalsIgnoreCase(e.type()))
                .toList();
        return matches.size() == 1 ? matches.getFirst().id() : null;
    }

    private static ObjectiveContract unresolved(String objective, Timing timing, String reason) {
        return contract(objective, Resolution.UNDETERMINED, Scope.UNDETERMINED, null, null, null, timing, reason);
    }

    private static ObjectiveContract contract(
            String objective,
            Resolution resolution,
            Scope scope,
            Completeness completeness,
            Proof proof,
            Binding binding,
            Timing timing,
            String reason) {
        return new ObjectiveContract(
                VERSION,
                VERSION,
                objectiveDigest(objective),
                resolution,
                scope,
                completeness,
                proof,
                binding,
                timing,
                reason);
    }

    private static String objectiveDigest(String objective) {
        return digest(objective == null ? "" : objective.strip());
    }

    private static String digest(String value) {
        try {
            return HexFormat.of()
                    .formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 unavailable", e);
        }
    }
}
