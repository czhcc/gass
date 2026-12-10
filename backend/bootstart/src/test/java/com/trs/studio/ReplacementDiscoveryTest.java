package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.AgentDefinition;
import com.trs.simulation.SimulationTypes.AgentRuntime;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.Relation;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.evidence.ObjectiveEvidence.CompletionCheck;
import com.trs.simulation.evidence.ObjectiveProof;
import com.trs.simulation.graph.KnowledgeCoverage;
import com.trs.simulation.graph.RunGraphReadService;
import com.trs.simulation.objective.ObjectiveContractResolver;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

/** Verifies explicit relationships, state, scope and proof against persisted graph data. @author czhcc-trsdsj\czhcc */
class ReplacementDiscoveryTest {
    private static final String TOOL = "graph_replacement_options";
    private final RunGraphReadService graph = new RunGraphReadService();
    private final KnowledgeCoverage coverage = new KnowledgeCoverage("r", 0);
    private final State state = new State(
            "r",
            1,
            3,
            List.of(
                    node("service", "DOWN"),
                    node("workflow", "STOPPED"),
                    node("alternate-19", "STANDBY"),
                    node("unavailable-21", "DOWN"),
                    node("same-kind", "STANDBY"),
                    node("pending", "UNKNOWN")),
            List.of(
                    edge("dependency", "workflow", "service", "DEPENDS_ON", true),
                    edge("valid", "alternate-19", "service", "SUBSTITUTES_FOR", true),
                    edge("reversed", "service", "same-kind", "SUBSTITUTES_FOR", true),
                    edge("disabled", "same-kind", "service", "SUBSTITUTES_FOR", false),
                    edge("broken", "unavailable-21", "service", "SUBSTITUTES_FOR", true),
                    edge("pending-edge", "pending", "service", "SUBSTITUTES_FOR", true)));

    @Test
    void replacementUsesExplicitDirectionAndObservedReadiness() {
        var result = read(visible(), TOOL, Map.of("entityId", "service"));
        var facts = (Map<?, ?>) result.result().get("replacementAnalysis");
        assertEquals("OBSERVED_FAILURE", facts.get("incident"));
        assertEquals(List.of("workflow"), facts.get("dependents"));
        var candidates = (List<?>) facts.get("candidates");
        assertEquals(
                List.of(
                        Map.of("id", "alternate-19", "availability", "AVAILABLE"),
                        Map.of("id", "pending", "availability", "UNVERIFIED"),
                        Map.of("id", "unavailable-21", "availability", "UNAVAILABLE")),
                candidates);
        assertEquals("SUPPORTED_CANDIDATES", facts.get("finding"));
        assertEquals("UNKNOWN", result.result().get("externalCoverage"));
    }

    @Test
    void authoritativeProofRejectsGenericQueriesTruncationAndNarrowAuthority() {
        assertEquals(
                CompletionCheck.EVIDENCE_UNAVAILABLE,
                assess(read(visible(), "graph_neighbors", Map.of("entityId", "service")), "graph_neighbors"));
        assertEquals(
                CompletionCheck.SEARCH_INCOMPLETE,
                assess(read(visible(), TOOL, Map.of("entityId", "service", "limit", 1)), TOOL));
        assertThrows(
                IllegalArgumentException.class, () -> read(Set.of("workflow"), TOOL, Map.of("entityId", "service")));
        var narrow = read(Set.of("service", "workflow"), TOOL, Map.of("entityId", "service"));
        assertEquals("NO_CANDIDATES", ((Map<?, ?>) narrow.result().get("replacementAnalysis")).get("finding"));
        assertFalse(assess(narrow, TOOL) == CompletionCheck.SUPPORTED);
        assertEquals(CompletionCheck.SUPPORTED, assess(read(visible(), TOOL, Map.of("entityId", "service")), TOOL));
    }

    @Test
    void anAuthorizedEmptySearchAndUnverifiedReadinessAreDifferentOutcomes() {
        var empty = read(Set.of("service", "workflow", "same-kind"), TOOL, Map.of("entityId", "service"));
        assertEquals("NO_CANDIDATES", ((Map<?, ?>) empty.result().get("replacementAnalysis")).get("finding"));
        var pending = read(Set.of("service", "pending"), TOOL, Map.of("entityId", "service"));
        assertEquals("CANDIDATES_NEED_CHECK", ((Map<?, ?>) pending.result().get("replacementAnalysis")).get("finding"));
        var failed = read(Set.of("service", "unavailable-21"), TOOL, Map.of("entityId", "service"));
        assertEquals(
                "NO_AVAILABLE_CANDIDATES", ((Map<?, ?>) failed.result().get("replacementAnalysis")).get("finding"));
        assertTrue(failed.scopeIds().contains("unavailable-21"));
    }

    private RunGraphReadService.GraphRead read(Set<String> ids, String tool, Map<String, Object> args) {
        var reader = new AgentDefinition(
                "reader",
                "Reader",
                "Find links",
                "local",
                List.of(),
                List.copyOf(ids),
                4,
                new AgentRuntime("QUERY", "research", "Read graph", List.of(tool)));
        return graph.read(reader, state, tool, args, coverage);
    }

    private CompletionCheck assess(RunGraphReadService.GraphRead read, String tool) {
        var proof = ObjectiveContractResolver.replacementDiscovery("Find other options after failure", "service");
        var context = new ObjectiveProof.Context(null, state, state, visible(), "master", coverage, proof);
        var event = new Event(
                "r",
                7,
                "GRAPH_QUERY_RESULT",
                1,
                "reader",
                Map.of(
                        "tool",
                        tool,
                        "scopeIds",
                        read.scopeIds(),
                        "effectiveArguments",
                        read.effectiveArguments(),
                        "result",
                        read.result()));
        return ObjectiveProof.assess(context, List.of(event), Set.of(7L)).check();
    }

    private Set<String> visible() {
        return Set.copyOf(state.entities().stream().map(Entity::id).toList());
    }

    private static Entity node(String id, String status) {
        return new Entity(id, "RESOURCE", id, Map.of("status", status));
    }

    private static Relation edge(String id, String from, String to, String type, boolean enabled) {
        return new Relation(id, from, to, type, Map.of(), enabled, "SIMULATED", null);
    }
}
