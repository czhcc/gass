package com.trs.simulation.agent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.trs.simulation.SimulationTypes.AgentDefinition;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.TaskRecord;
import com.trs.simulation.SimulationTypes.TaskRequest;
import com.trs.simulation.contract.FrozenExpansion;
import com.trs.simulation.evidence.ObjectiveEvidence;
import com.trs.simulation.evidence.ObjectiveProof;
import com.trs.simulation.graph.KnowledgeCoverage;
import io.agentscope.core.tool.ToolCallParam;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;

/** Exercises completion audit and final publication with the same scope proof. @author czhcc-trsdsj\codexsandboxoffline */
class ScopedCompletionTest {
    private static final String CLAIM = "We found the global optimum and nothing in the provider records can beat it.";
    private static final Entity SUBJECT = new Entity("document_f", "DOCUMENT", "Document F", Map.of());
    private static final Entity BRANCH = new Entity("branch", "PERSON", "Branch", Map.of());
    private static final Entity LEAF = new Entity("leaf", "PERSON", "Leaf", Map.of());
    private static final Set<String> VISIBLE = Set.of(SUBJECT.id(), BRANCH.id(), LEAF.id());
    private static final State CURRENT = new State("run", 0, 2, List.of(SUBJECT, BRANCH, LEAF), List.of());
    private static final KnowledgeCoverage COVERAGE = new KnowledgeCoverage("run", 8);
    private static final AgentDefinition MASTER =
            new AgentDefinition("master", "Master", "Goal", "mock", List.of(), List.of(SUBJECT.id()), 5);
    private static final TaskRecord TASK = new TaskRecord(
            "run",
            "task",
            null,
            MASTER.id(),
            1,
            "RUNNING",
            2,
            2,
            new TaskRequest("Goal", List.of(), List.of(), null),
            Map.of(),
            1,
            null);

    @Test
    void singleEndpointCannotCompleteAllEndpointsButCorrectedQueryCan() {
        var scene = scene("Rank all paths from document_f within the authorized run graph", null);
        var narrow = ranking(Map.of("to", BRANCH.id()));
        var full = ranking(Map.of());
        var host = host(scene, List.of(narrow));
        var tool = new CompleteObjective(host, TASK);
        tool.callAsync(request()).block();
        assertFalse(tool.completed());
        verify(host, never()).record(eq(ObjectiveEvidence.COMPLETION_EVENT), any(), any());
        verify(host).record(eq(ObjectiveEvidence.COMPLETION_DEFERRED), eq(MASTER.id()), any());
        when(host.history()).thenReturn(List.of(full));
        tool.callAsync(request()).block();
        assertTrue(tool.completed());
        verify(host).record(eq(ObjectiveEvidence.COMPLETION_EVENT), eq(MASTER.id()), any());

        var context = new ObjectiveProof.Context(scene, CURRENT, CURRENT, VISIBLE, MASTER.id(), COVERAGE);
        var oldCompletion = new Event(
                "run",
                8,
                ObjectiveEvidence.COMPLETION_EVENT,
                0,
                MASTER.id(),
                Map.of("version", 2, "coverageRevision", 8, "evidenceSequences", List.of(7)));
        assertFalse(ObjectiveProof.recorded(context, List.of(narrow, oldCompletion), oldCompletion)
                        .check()
                == ObjectiveEvidence.CompletionCheck.SUPPORTED);
        assertTrue(ObjectiveReviewService.boundedFinalAnswer(context, List.of(narrow), List.of(7L))
                .evidenceSequences()
                .isEmpty());
    }

    @Test
    void endpointStartMetricAndSearchLimitsAreIndependentlyChecked() {
        var scene = scene("Rank paths from document_f to branch within the authorized run graph", null);
        assertTrue(supports(scene, ranking(Map.of("to", BRANCH.id()))));
        assertFalse(supports(scene, ranking(Map.of("to", LEAF.id()))));
        assertFalse(supports(scene, ranking(Map.of())));
        assertFalse(supports(scene, ranking(Map.of("from", LEAF.id(), "to", BRANCH.id()))));
        assertFalse(supports(scene, ranking(Map.of("to", BRANCH.id(), "rankByType", ""))));
        assertFalse(supports(scene, ranking(Map.of("to", BRANCH.id(), "maxDepth", 1), false, false)));
        assertFalse(supports(scene, ranking(Map.of("to", BRANCH.id()), true, true)));
        assertTrue(supports(scene, ranking(Map.of("to", BRANCH.id(), "maxDepth", 1))));
    }

    @Test
    void explicitPersonRankingRequiresTheSameType() {
        var scene = scene("Rank people from document_f within the authorized run graph", null);
        assertTrue(supports(scene, ranking(Map.of("rankByType", "PERSON"))));
        assertFalse(supports(scene, ranking(Map.of("rankByType", "DOCUMENT"))));
    }

    @Test
    void unrelatedObservationAndMissingFixedStartCannotProveRanking() {
        var related = ranking(Map.of("to", BRANCH.id()));
        assertFalse(supports(scene("Rank paths to branch within the authorized run graph", null), related));
        var view = new Event(
                "run",
                7,
                "GRAPH_QUERY_RESULT",
                0,
                "worker",
                Map.of(
                        "tool",
                        "graph_get_entity",
                        "scopeIds",
                        List.copyOf(VISIBLE),
                        "arguments",
                        Map.of("entityId", SUBJECT.id()),
                        "result",
                        Map.of("version", 2, "coverageRevision", 8, "entities", List.of(SUBJECT))));
        assertFalse(supports(scene("Rank paths from document_f within the authorized run graph", null), view));
    }

    @Test
    void boundedRankingRequiresExactDepthAndAnUnexhaustedSearch() {
        var scene = scene(
                "Rank paths from document_f by count of PERSON within the authorized run graph at most 2 hops", null);
        assertFalse(supports(scene, ranking(Map.of("maxDepth", 1))));
        assertFalse(supports(scene, ranking(Map.of("maxDepth", 3))));
        var bounded = ranking(Map.of("maxDepth", 2), false, false);
        assertFalse(supports(scene, bounded));
        assertTrue(supports(scene, rankingWithSearchState(bounded, true, false)));
        assertFalse(supports(scene, rankingWithSearchState(bounded, true, true)));
    }

    private Event rankingWithSearchState(Event event, boolean depthLimited, boolean exhausted) {
        var payload = new HashMap<>(event.payload());
        var result = new HashMap<Object, Object>((Map<?, ?>) payload.get("result"));
        var metadata = new HashMap<Object, Object>((Map<?, ?>) result.get("pathRanking"));
        metadata.put("depthLimited", depthLimited);
        metadata.put("searchBudgetExhausted", exhausted);
        result.put("pathRanking", metadata);
        payload.put("result", result);
        return new Event(
                event.runId(), event.sequence(), event.eventType(), event.simulationTime(), event.agentId(), payload);
    }

    private boolean supports(Scenario scene, Event evidence) {
        var context = new ObjectiveProof.Context(scene, CURRENT, CURRENT, VISIBLE, MASTER.id(), COVERAGE);
        return ObjectiveProof.assess(context, List.of(evidence), Set.of(evidence.sequence()))
                        .check()
                == ObjectiveEvidence.CompletionCheck.SUPPORTED;
    }

    @Test
    void timedUnboundedRequestDoesNotWriteCompletedEvent() {
        var scene = scene("At tick 0, rank every archived record by proximity", null);
        var host = host(scene, List.of(ranking()));
        var tool = new CompleteObjective(host, TASK);
        tool.callAsync(request()).block();
        assertFalse(tool.completed());
        verify(host, never()).record(eq(ObjectiveEvidence.COMPLETION_EVENT), any(), any());
        verify(host).record(eq(ObjectiveEvidence.COMPLETION_DEFERRED), eq(MASTER.id()), any());
    }

    @ParameterizedTest
    @ValueSource(
            strings = {
                "Produce a ranking of paths restricted to the current authorized run graph.",
                "只对当前授权运行图谱中的路径进行排名。",
                "At tick 0, rank paths within the current authorized run graph.",
                "Within the authorized simulation graph, order the paths."
            })
    void equivalentBoundedRankingsUseTheSameProof(String objective) {
        var host = host(scene(objective, null), List.of(ranking()));
        var tool = new CompleteObjective(host, TASK);
        tool.callAsync(request()).block();
        assertTrue(tool.completed());
    }

    @ParameterizedTest
    @ValueSource(
            strings = {
                "At tick 0, find the closest person across every record held by the registered data provider, including records absent from this snapshot.",
                "Rank paths within the current authorized run graph and add all records from the registry.",
                "仅在当前授权运行图谱中排名，然后比较数据源中尚未导入的记录。"
            })
    void declaredLocalScopeDoesNotOverrideTheOriginalComparisonDomain(String objective) {
        var host = host(scene(objective, "RUN_GRAPH"), List.of(ranking()));
        var tool = new CompleteObjective(host, TASK);
        tool.callAsync(request()).block();
        assertFalse(tool.completed());
        verify(host, never()).record(eq(ObjectiveEvidence.COMPLETION_EVENT), any(), any());
        verify(host).record(eq(ObjectiveEvidence.COMPLETION_DEFERRED), eq(MASTER.id()), any());
    }

    @Test
    void boundStartAndObservationTickMustMatchTheCitedQuery() {
        var wrongTime = host(
                scene("At tick 4, rank paths from document_f within the authorized run graph", "RUN_GRAPH"),
                List.of(ranking(Map.of("from", SUBJECT.id()))));
        var tool = new CompleteObjective(wrongTime, TASK);
        tool.callAsync(request()).block();
        assertFalse(tool.completed());
    }

    @Test
    void frozenBindingRequiresTheMatchingStartAndRejectsFutureCitations() {
        var scene = scene("At tick 0, rank paths from document_f within the authorized run graph", null);
        var context = new ObjectiveProof.Context(scene, CURRENT, CURRENT, VISIBLE, MASTER.id(), COVERAGE);
        var wrong = ranking(Map.of("from", "somewhere-else"));
        var correct = ranking(Map.of("from", SUBJECT.id()));
        assertEquals(
                ObjectiveEvidence.CompletionCheck.EVIDENCE_UNAVAILABLE,
                ObjectiveProof.assess(context, List.of(wrong), Set.of(wrong.sequence()))
                        .check());
        assertEquals(
                ObjectiveEvidence.CompletionCheck.SUPPORTED,
                ObjectiveProof.assess(context, List.of(correct), Set.of(correct.sequence()))
                        .check());
        var record = new Event(
                "run",
                6,
                ObjectiveEvidence.COMPLETION_EVENT,
                0,
                MASTER.id(),
                Map.of(
                        "version",
                        2,
                        "coverageRevision",
                        8,
                        "objectiveContractSha256",
                        context.fingerprint(),
                        "evidenceSequences",
                        List.of(correct.sequence())));
        assertEquals(
                ObjectiveEvidence.CompletionCheck.EVIDENCE_UNAVAILABLE,
                ObjectiveProof.recorded(context, List.of(record, correct), record)
                        .check());
    }

    @Test
    void boundedRankingPublishesServerScopeInCompletionAndFinalReport() {
        var scene = scene("Rank paths in the current local run", "RUN_GRAPH");
        var history = List.of(ranking());
        var host = host(scene, history);
        var tool = new CompleteObjective(host, TASK);
        tool.callAsync(request()).block();
        assertTrue(tool.completed());
        var captor = ArgumentCaptor.forClass(Map.class);
        verify(host).record(eq(ObjectiveEvidence.COMPLETION_EVENT), eq(MASTER.id()), captor.capture());
        assertFalse(captor.getValue().get("summary").toString().contains(CLAIM));
        var context = new ObjectiveProof.Context(scene, CURRENT, CURRENT, VISIBLE, MASTER.id(), COVERAGE);
        var finalReview = ObjectiveReviewService.boundedFinalAnswer(context, history, List.of(7L));
        assertTrue(finalReview.conclusion().contains("当前授权运行图谱"));
        assertTrue(finalReview.conclusion().contains("最高计数为 1"));
        assertTrue(finalReview.limitations().contains("外部全量数据未验证"));
        assertFalse(finalReview.conclusion().contains(CLAIM));
    }

    @Test
    void implicitSingleObjectObservationRequiresAuthorizedPointEvidence() {
        var scene = scene("Reassess the document if it changes and wait until tick 9", null);
        var unsupported = host(scene, List.of(ranking()));
        var wrong = new CompleteObjective(unsupported, TASK);
        wrong.callAsync(request()).block();
        assertFalse(wrong.completed());
        verify(unsupported, never()).record(eq(ObjectiveEvidence.COMPLETION_EVENT), any(), any());

        var read = new Event(
                "run",
                7,
                "GRAPH_QUERY_RESULT",
                0,
                "worker",
                Map.of(
                        "tool",
                        "graph_get_entity",
                        "arguments",
                        Map.of("entityId", SUBJECT.id()),
                        "scopeIds",
                        List.of(SUBJECT.id()),
                        "result",
                        Map.of("version", 2, "coverageRevision", 8, "entities", List.of(SUBJECT))));
        var supportedHost = host(scene, List.of(read));
        var supported = new CompleteObjective(supportedHost, TASK);
        supported.callAsync(request()).block();
        assertTrue(supported.completed());
        var captured = ArgumentCaptor.forClass(Map.class);
        verify(supportedHost).record(eq(ObjectiveEvidence.COMPLETION_EVENT), eq(MASTER.id()), captured.capture());
        assertTrue(captured.getValue().get("summary").toString().contains(SUBJECT.id()));
    }

    private Event ranking() {
        return ranking(Map.of());
    }

    private Event ranking(Map<String, Object> arguments) {
        return ranking(arguments, true, false);
    }

    private Event ranking(Map<String, Object> overrides, boolean complete, boolean tiesTruncated) {
        var arguments = new HashMap<String, Object>(Map.of("from", SUBJECT.id(), "rankByType", "PERSON"));
        arguments.putAll(overrides);
        var metadata = new HashMap<String, Object>(Map.of("to", "", "maxDepth", 64));
        metadata.putAll(arguments);
        metadata.putAll(Map.of(
                "complete",
                complete,
                "tiesTruncated",
                tiesTruncated,
                "maxCount",
                1,
                "paths",
                List.of(List.of(SUBJECT.id(), BRANCH.id()))));
        return new Event(
                "run",
                7,
                "GRAPH_QUERY_RESULT",
                0,
                "worker",
                Map.of(
                        "tool",
                        "graph_path",
                        "arguments",
                        arguments,
                        "scopeIds",
                        List.copyOf(VISIBLE),
                        "result",
                        Map.of(
                                "version",
                                2,
                                "coverageRevision",
                                8,
                                "externalCoverage",
                                "UNKNOWN",
                                "offset",
                                0,
                                "limit",
                                50,
                                "pathRanking",
                                metadata)));
    }

    private ToolCallParam request() {
        var call = mock(ToolCallParam.class);
        when(call.getInput()).thenReturn(Map.of("summary", CLAIM, "evidenceSequences", List.of(7)));
        return call;
    }

    private HierarchyHost host(Scenario scene, List<Event> history) {
        var host = mock(HierarchyHost.class);
        when(host.scenario()).thenReturn(scene);
        when(host.state()).thenReturn(CURRENT);
        when(host.initial()).thenReturn(CURRENT);
        when(host.knowledgeCoverage()).thenReturn(COVERAGE);
        when(host.visibleIds(MASTER)).thenReturn(VISIBLE);
        when(host.history()).thenReturn(history);
        return host;
    }

    private Scenario scene(String goal, String scope) {
        return new Scenario(
                null,
                "Fixture",
                "world",
                List.of(MASTER),
                5,
                100,
                null,
                goal,
                null,
                new EvaluationPolicy("TEXT_ONLY", 1, 0L, null, null, false, "OBJECTIVE", scope),
                null,
                new FrozenExpansion(Set.of(), Map.of(), 1, 0, 1, 0, 1));
    }
}
