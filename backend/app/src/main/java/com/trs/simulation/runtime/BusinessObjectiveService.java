package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.AgentDefinition;
import com.trs.simulation.SimulationTypes.AgentRuntime;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.evaluation.BusinessObjectiveLanguage;
import com.trs.simulation.evaluation.BusinessObjectiveLanguage.Context;
import com.trs.simulation.evaluation.BusinessObjectiveLanguage.Reading;
import com.trs.simulation.evaluation.ObjectiveDraftService;
import com.trs.simulation.graph.ReplacementOptions;
import com.trs.simulation.objective.ObjectiveContractResolver;
import com.trs.simulation.scenario.ScenarioProfiles;
import com.trs.simulation.state.VisibilityPolicy;
import com.trs.simulation.world.WorldService;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Connects the existing scene goal to its independently validated business evaluation. @author czhcc-trsdsj\czhcc */
@Service
public class BusinessObjectiveService {
    /** Editable scenario and optional business clarification. @author czhcc-trsdsj\czhcc */
    public record Request(Scenario scenario, String clarification, String modelId, boolean useLocalModel) {}

    /** Business-safe description of what the confirmed run will observe. @author czhcc-trsdsj\czhcc */
    public record Observation(String kind, String entityType, String field, String expectedState, String groupBy) {}

    /** A named object shown in the business summary. @author czhcc-trsdsj\czhcc */
    public record Subject(String name, String type) {}

    /** A proposal with explicit questions and no claimed run results. @author czhcc-trsdsj\czhcc */
    public record Proposal(
            String mode,
            String origin,
            String kind,
            List<Subject> subjects,
            List<String> schemes,
            List<Observation> observations,
            Long tick,
            List<String> issues,
            String notice,
            boolean proofOnly,
            String modelKind,
            String confirmation) {}

    /** Submits exactly the reviewed inputs, rather than trusting a client-authored contract. @author czhcc-trsdsj\czhcc */
    public record Confirmation(Request request, String modelKind, String confirmation) {}

    private record Prepared(World world, Context context, String clarification, AgentDefinition root) {}

    private record Validated(Reading reading, ObjectiveContract proof, List<String> issues) {
        boolean proofOnly() {
            return proof != null;
        }
    }

    private final WorldService worlds;
    private final BusinessEvaluationService evaluations;
    private final ObjectiveDraftService drafts;
    private final byte[] key = new byte[32];

    /** Reuses scene validation, bounded goal interpretation and versioned evaluation publishing. @author czhcc-trsdsj\czhcc */
    public BusinessObjectiveService(
            WorldService worlds, BusinessEvaluationService evaluations, ObjectiveDraftService drafts) {
        this.worlds = worlds;
        this.evaluations = evaluations;
        this.drafts = drafts;
        new SecureRandom().nextBytes(key);
    }

    /** Generates a draft without creating a scene, granting access, or executing a simulation. @author czhcc-trsdsj\czhcc */
    public Proposal preview(Request input) {
        var scene = input.scenario();
        var prepared = prepare(input);
        String kind = null;
        String notice = null;
        if (input.useLocalModel()) {
            String requestedModel =
                    prepared.root() == null ? null : prepared.root().modelId();
            if (input.modelId() == null || !Objects.equals(requestedModel, input.modelId())) {
                notice = "MODEL_NOT_AVAILABLE";
            } else {
                var result = drafts.businessReading(
                        input.modelId(),
                        Map.of(
                                "objective",
                                scene.objective(),
                                "clarification",
                                prepared.clarification(),
                                "objects",
                                prepared.context().entities().stream()
                                        .limit(80)
                                        .map(e -> Map.of(
                                                "name",
                                                e.name(),
                                                "type",
                                                e.type(),
                                                "fields",
                                                new TreeSet<>(e.properties().keySet()),
                                                "canActivate",
                                                prepared.context()
                                                        .actionTargets()
                                                        .contains(e.id())))
                                        .toList(),
                                "relations",
                                relationships(prepared),
                                "states",
                                prepared.context().states()));
                kind = result.kind();
                notice = result.notice();
            }
        }
        var verified = validate(scene, prepared, kind);
        var reading = verified.reading();
        if (verified.issues().contains("MODEL_INVALID")) notice = "MODEL_INVALID";
        var ids = verified.proofOnly()
                ? List.of(
                        verified.proof().proof() == ObjectiveContract.Proof.REPLACEMENT_OPTIONS
                                ? verified.proof().binding().entityId()
                                : verified.proof().binding().from())
                : reading.contract() == null
                        ? reading.referencedIds()
                        : reading.contract().subjectIds();
        var subjects = prepared.context().entities().stream()
                .filter(e -> ids.contains(e.id()))
                .map(e -> new Subject(e.name(), e.type()))
                .toList();
        var contract = reading.contract();
        var measures = contract != null
                ? contract.definitions().stream()
                        .map(d -> new Observation(
                                d.id().startsWith("balance") ? "BALANCE" : d.filterValue() != null ? "STATE" : "COUNT",
                                d.entityType(),
                                d.field(),
                                d.filterValue(),
                                d.groupBy()))
                        .toList()
                : List.of(new Observation(reading.kind(), null, null, null, null));
        String token = verified.issues().isEmpty() ? signature(scene, prepared, kind, verified) : null;
        String origin = kind != null && notice == null ? "LOCAL_MODEL" : "DETERMINISTIC";
        return new Proposal(
                reading.mode(),
                origin,
                reading.kind(),
                subjects,
                contract == null ? List.of() : contract.schemes(),
                measures,
                contract == null ? null : contract.tick(),
                verified.issues(),
                notice,
                verified.proofOnly(),
                kind,
                token);
    }

    /** Revalidates a reviewed draft and publishes scene and evaluation atomically. @author czhcc-trsdsj\czhcc */
    @Transactional
    public Scenario create(Confirmation confirmation) {
        var request = confirmation.request();
        var prepared = prepare(request);
        var scene = request.scenario();
        var verified = validate(scene, prepared, confirmation.modelKind());
        if (confirmation.confirmation() == null
                || !verified.issues().isEmpty()
                || !MessageDigest.isEqual(
                        confirmation.confirmation().getBytes(StandardCharsets.UTF_8),
                        signature(scene, prepared, confirmation.modelKind(), verified)
                                .getBytes(StandardCharsets.UTF_8))) {
            throw new IllegalArgumentException("BUSINESS_DRAFT_CHANGED");
        }
        var saved = verified.proofOnly()
                ? worlds.scenario(
                        verified.proof().proof() == ObjectiveContract.Proof.REPLACEMENT_OPTIONS
                                ? discoveryScenario(scene, prepared.world())
                                : pathScenario(scene),
                        verified.proof())
                : worlds.scenario(scene);
        if (!verified.proofOnly())
            evaluations.confirm(saved.id(), verified.reading().contract());
        return saved;
    }

    private Prepared prepare(Request input) {
        var scene = input.scenario();
        if (scene == null
                || scene.id() != null
                || scene.objective() == null
                || scene.objective().isBlank()) {
            throw new IllegalArgumentException("BUSINESS_GOAL_REQUIRED");
        }
        ScenarioProfiles.validateObjective(scene.objective());
        String clarification = Objects.toString(input.clarification(), "").strip();
        if (clarification.length() > 1200) throw new IllegalArgumentException("BUSINESS_CLARIFICATION_TOO_LONG");
        var world = worlds.get(scene.worldId());
        var root = scene.team() == null || scene.agents() == null
                ? null
                : scene.agents().stream()
                        .filter(a -> Objects.equals(a.id(), scene.team().rootAgentId()))
                        .findFirst()
                        .orElse(null);
        var initial = new State(world.id(), 0, 0, world.entities(), world.relations());
        var scope = root == null || root.visibleEntityIds() == null
                ? Set.<String>of()
                : VisibilityPolicy.readableIds(root, initial);
        var entities =
                world.entities().stream().filter(e -> scope.contains(e.id())).toList();
        var states = entities.stream()
                .map(e -> e.properties().get("status"))
                .filter(String.class::isInstance)
                .map(String.class::cast)
                .collect(Collectors.toCollection(TreeSet::new));
        var targets = activationTargets(world, scene, initial, scope, states);
        var policy = scene.evaluationPolicy();
        Long tick = policy == null ? null : policy.horizonSimulationTime();
        return new Prepared(world, new Context(entities, states, targets, tick), clarification, root);
    }

    private static Set<String> activationTargets(
            World world, Scenario scene, State initial, Set<String> scope, Set<String> states) {
        var targets = new TreeSet<String>();
        if (world.ontology() == null || world.ontology().types() == null || scene.agents() == null) return targets;
        var writable = scene.agents().stream()
                .filter(agent -> agent.runtime() != null
                        && "ACTION".equals(agent.runtime().role())
                        && agent.allowedActions() != null
                        && agent.visibleEntityIds() != null)
                .map(agent -> Map.entry(
                        agent,
                        VisibilityPolicy.readableIds(agent, initial).stream()
                                .filter(scope::contains)
                                .filter(id -> !agent.readOnlyEntityIds().contains(id))
                                .collect(Collectors.toSet())))
                .toList();
        for (var type : world.ontology().types()) {
            if (!"ENTITY".equals(type.targetKind()) || type.actions() == null) continue;
            for (var action : type.actions()) {
                if (action.program() == null || action.program().operations() == null) continue;
                for (var item : action.program().operations()) {
                    if (!"SET_PROPERTY".equals(item.op())
                            || !"target.id".equals(item.arguments().get("object"))
                            || !"'status'".equals(item.arguments().get("property"))) continue;
                    String value = Objects.toString(item.arguments().get("value"), "");
                    if (!value.matches("'[A-Z_]{2,40}'")) continue;
                    String state = value.substring(1, value.length() - 1);
                    if (world.entities().stream()
                            .anyMatch(e -> scope.contains(e.id()) && type.type().equals(e.type()))) {
                        states.add(state);
                    }
                    if (Set.of("ACTIVE", "RUNNING", "UP", "AVAILABLE").contains(state)) {
                        for (var grant : writable) {
                            if (!grant.getKey().allowedActions().contains(action.actionType())) continue;
                            world.entities().stream()
                                    .filter(e -> type.type().equals(e.type())
                                            && grant.getValue().contains(e.id()))
                                    .map(Entity::id)
                                    .forEach(targets::add);
                        }
                    }
                }
            }
        }
        return targets;
    }

    private static List<Map<String, String>> relationships(Prepared input) {
        Set<String> ids =
                input.context().entities().stream().limit(80).map(Entity::id).collect(Collectors.toSet());
        return input.world().relations().stream()
                .filter(e -> ids.contains(e.sourceId()) && ids.contains(e.targetId()))
                .limit(100)
                .map(e -> Map.of("from", e.sourceId(), "to", e.targetId(), "type", e.relationType()))
                .toList();
    }

    private Validated validate(Scenario scene, Prepared prepared, String modelKind) {
        var reading = BusinessObjectiveLanguage.interpret(
                scene.objective(), prepared.clarification(), prepared.context(), modelKind);
        if (prepared.root() == null || prepared.context().entities().isEmpty()) {
            return new Validated(reading, null, List.of("AUTHORIZED_SCOPE"));
        }
        var original = ObjectiveContractResolver.resolve(
                scene, prepared.context().entities(), prepared.world().entityTypes());
        if (original.scope() == ObjectiveContract.Scope.EXTERNAL_GRAPH
                || original.scope() == ObjectiveContract.Scope.EXTERNAL_RANGE
                || scene.evaluationPolicy() != null
                        && "EXTERNAL_GRAPH".equals(scene.evaluationPolicy().objectiveScope())
                || ObjectiveContractResolver.scopeHint(null, scene.objective(), false)
                        == ObjectiveContract.Scope.EXTERNAL_GRAPH) {
            return new Validated(reading, null, List.of("EXTERNAL_SCOPE_UNSUPPORTED"));
        }
        if ("PATH".equals(reading.kind())) {
            if (scene.team() != null && !scene.team().conditions().isEmpty()) {
                return new Validated(reading, null, List.of("PATH_CONDITIONS"));
            }
            var objects = prepared.context().entities();
            var types = prepared.world().entityTypes();
            var start = BusinessObjectiveLanguage.pathStart(scene.objective(), prepared.clarification(), objects);
            var ranked = start != null && start.matches("[a-zA-Z0-9_]+(?:-[a-zA-Z0-9_]+)*")
                    ? ObjectiveContractResolver.preview(
                            "Rank paths from " + start + " by count of PERSON within the authorized run graph",
                            objects,
                            types,
                            "RUN_GRAPH")
                    : original;
            if (ranked.resolution() == ObjectiveContract.Resolution.RESOLVED
                    && ranked.scope() == ObjectiveContract.Scope.RUN_GRAPH
                    && ranked.proof() == ObjectiveContract.Proof.PATH_RANKING
                    && ranked.binding() != null
                    && ranked.binding().from() != null
                    && ranked.binding().pathRanking() != null) {
                return new Validated(
                        reading, ObjectiveContractResolver.confirmedBusinessPath(scene.objective(), ranked), List.of());
            }
            return new Validated(reading, null, List.of("PATH_BOUNDARY"));
        }
        if ("ALTERNATIVE_DISCOVERY".equals(reading.kind())
                && reading.issues().equals(List.of("DISCOVERY_ONLY"))
                && prepared.world()
                        .relationTypes()
                        .containsAll(Set.of(ReplacementOptions.SUBSTITUTES, ReplacementOptions.DEPENDS))) {
            if (!scene.team().conditions().isEmpty())
                return new Validated(reading, null, List.of("DISCOVERY_CONDITIONS"));
            String target = reading.referencedIds().getFirst();
            if (scene.agents().stream()
                    .noneMatch(role ->
                            discoveryReader(role) && role.visibleEntityIds().contains(target))) {
                return new Validated(reading, null, List.of("DISCOVERY_READER"));
            }
            Long observation = scene.evaluationPolicy() == null
                    ? null
                    : scene.evaluationPolicy().earliestSimulationTime();
            return new Validated(
                    reading,
                    ObjectiveContractResolver.replacementDiscovery(scene.objective(), target, observation),
                    List.of());
        }
        var contract = reading.contract();
        if (contract != null && !evaluations.preview(scene, contract).issues().isEmpty()) {
            return new Validated(reading, null, List.of("UNSUPPORTED_MEASURE"));
        }
        return new Validated(reading, null, reading.issues());
    }

    private static Scenario pathScenario(Scenario scene) {
        var scheduling =
                scene.eventDriven() ? scene.scheduling() : new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 100);
        var policy = scene.evaluationPolicy() == null
                ? new EvaluationPolicy("TEXT_ONLY", null, null, null, null, null, null, "RUN_GRAPH")
                : scene.evaluationPolicy();
        return new Scenario(
                scene.id(),
                scene.name(),
                scene.worldId(),
                scene.agents(),
                scene.maxSteps(),
                scene.maxEvents(),
                scene.team(),
                scene.objective(),
                scheduling,
                policy,
                scene.ruleIds(),
                scene.expansionPolicy());
    }

    private String signature(Scenario scene, Prepared prepared, String kind, Validated verified) {
        var input = List.of(
                scene,
                prepared.world().id(),
                prepared.world().version(),
                prepared.clarification(),
                Objects.toString(kind, ""),
                verified);
        try {
            var mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key, "HmacSHA256"));
            return HexFormat.of().formatHex(mac.doFinal(Json.write(input).getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException failure) {
            throw new IllegalStateException("Business confirmation unavailable", failure);
        }
    }

    private static boolean discoveryReader(AgentDefinition role) {
        return role.runtime() != null
                && "QUERY".equals(role.runtime().role())
                && role.visibleEntityIds() != null
                && role.runtime().tools() != null
                && role.runtime().tools().stream()
                        .anyMatch(Set.of("graph_neighbors", "graph_subgraph", ReplacementOptions.TOOL)::contains);
    }

    private static Scenario discoveryScenario(Scenario scene, World world) {
        var readers = scene.agents().stream()
                .filter(BusinessObjectiveService::discoveryReader)
                .toList();
        var agents = new java.util.ArrayList<AgentDefinition>();
        var declared = world.ontology().types().stream()
                .flatMap(type -> type.actions().stream())
                .map(action -> action.actionType())
                .collect(Collectors.toSet());
        for (var role : scene.agents()) {
            var runtime = role.runtime();
            List<String> actions = List.of();
            if (role.id().equals(scene.team().rootAgentId())) {
                runtime = new AgentRuntime(
                        runtime.role(),
                        runtime.toolName(),
                        runtime.description(),
                        readers.stream().map(AgentDefinition::id).toList());
            } else if (readers.contains(role)) {
                var tools = new java.util.LinkedHashSet<>(runtime.tools());
                tools.add(ReplacementOptions.TOOL);
                runtime =
                        new AgentRuntime(runtime.role(), runtime.toolName(), runtime.description(), List.copyOf(tools));
            } else if (runtime != null && "ACTION".equals(runtime.role())) {
                actions = role.allowedActions().stream()
                        .filter(declared::contains)
                        .toList();
                if (actions.isEmpty()) continue;
                runtime = new AgentRuntime("MANUAL", runtime.toolName(), runtime.description(), List.of());
            } else continue;
            agents.add(new AgentDefinition(
                    role.id(),
                    role.name(),
                    role.goal(),
                    role.modelId(),
                    actions,
                    role.visibleEntityIds(),
                    role.maxDecisions(),
                    runtime,
                    role.taskScopeLimit(),
                    role.readOnlyEntityIds()));
        }
        var team = new TeamConfig(
                scene.team().rootAgentId(),
                scene.team().maxDelegationsPerRound(),
                scene.team().maxActionsPerRound(),
                List.of(),
                List.of());
        var scheduling =
                scene.eventDriven() ? scene.scheduling() : new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 100);
        var policy = new EvaluationPolicy("TEXT_ONLY", null, null, null, null, null, "OBJECTIVE", "RUN_GRAPH");
        return new Scenario(
                scene.id(),
                scene.name(),
                scene.worldId(),
                agents,
                scene.maxSteps(),
                scene.maxEvents(),
                team,
                scene.objective(),
                scheduling,
                policy,
                scene.ruleIds(),
                null);
    }
}
