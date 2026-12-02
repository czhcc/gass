package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.common.Json;
import com.trs.simulation.contract.ObjectiveContract;
import com.trs.simulation.evaluation.ObjectiveDraftService;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;

/** Browser workbench backing-contract tests using durable run data. @author czhcc-trsdsj\codexsandboxoffline */
class Stage6WorkbenchTest extends ReviewerStage6Scenario {
    @Autowired
    ObjectiveDraftService drafts;

    @Test
    void causalTraceUsesOnlyRealCoordinatesAndNeverTraversesBeyondAFork() {
        var world = world();
        var parent = run(world, List.of(), false);
        long start = runs.events(parent.id(), 0).getLast().sequence();
        long source = start + 1;
        insert(
                parent.id(),
                source,
                "ACTION_ACCEPTED",
                Map.of("actionRunId", "test-receipt", "relatedIds", List.of("A")));
        insert(
                parent.id(),
                source + 1,
                "WORLD_STATE_CHANGED",
                Map.of("actionRunId", "test-receipt", "relatedIds", List.of("A"), "version", 0));
        insert(parent.id(), source + 2, "USER_NOTE", Map.of("relatedIds", List.of("A")));
        var trace = runs.causality(parent.id(), source, 2, 10);
        assertEquals(
                List.of(source),
                trace.nodes().stream()
                        .filter(node -> node.edge().equals("ROOT"))
                        .map(node -> node.event().sequence())
                        .toList());
        assertTrue(trace.nodes().stream().anyMatch(node -> node.event().sequence() == source + 1));
        assertFalse(trace.nodes().stream().anyMatch(node -> node.event().sequence() == source + 2));
        var child = history.fork(parent.id(), source + 1, "causal checkpoint", "causal-test");
        long childEvent = runs.events(child.id(), 0).getLast().sequence() + 1;
        insert(
                child.id(),
                childEvent,
                "REASONING_REQUEST_ENQUEUED",
                Map.of("causeEventRef", Map.of("runId", parent.id(), "sequence", source + 2)));
        var denied = runs.causality(child.id(), childEvent, 2, 10);
        assertTrue(denied.restricted());
        assertEquals(1, denied.nodes().size());
        assertEquals(child.id(), denied.nodes().getFirst().event().runId());
        assertThrows(IllegalArgumentException.class, () -> runs.causalSnapshot(child.id(), parent.id(), source + 2));
        assertEquals(
                parent.id(),
                runs.causalSnapshot(child.id(), parent.id(), source).runId());
        var firstPage = runs.causalPage(parent.id(), source, 1, 1, 0);
        assertEquals(source, firstPage.nodes().getFirst().event().sequence());
        assertEquals(1, firstPage.nextOffset());
        assertEquals(
                source + 1,
                runs.causalPage(parent.id(), source, 1, 1, 1)
                        .nodes()
                        .getFirst()
                        .event()
                        .sequence());
    }

    @Test
    void workbenchIsReadOnlyAndReportsTheRealRunCoordinates() {
        var world = world();
        var run = run(world, List.of(), false);
        var before = runs.events(run.id(), 0);
        var metadata = runs.workbench(run.id());
        assertEquals(before.getLast().sequence(), ((Number) metadata.get("eventSequence")).longValue());
        assertEquals(runs.state(run.id()).version(), metadata.get("stateVersion"));
        assertEquals(0L, ((Number) metadata.get("pendingReasoning")).longValue());
        assertEquals(before, runs.events(run.id(), 0));
    }

    @Test
    void serverPreviewDetectsDeclaredScopeConflictAndOldRunsKeepTheFrozenContract() {
        var world = world();
        var objective = "At tick 0, rank paths within the current authorized run graph.";
        assertEquals(
                ObjectiveContract.Resolution.CONFLICT,
                drafts.preview(world.id(), objective, "EXTERNAL_GRAPH").resolution());
        assertEquals(
                ObjectiveContract.Resolution.UNDETERMINED,
                drafts.preview(world.id(), "Rank all paths.", null).resolution());
        String model = models.mock().id();
        var agents = List.of(
                role("master", model, "MASTER", List.of(), List.of("reader")),
                role("reader", model, "QUERY", List.of(), List.of("graph_subgraph")));
        var team = new TeamConfig("master", 5, 4, List.of(), List.of());
        var scheduling = new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 35);
        var evaluation = new EvaluationPolicy("TEXT_ONLY", null, null, null, null, null, null, "RUN_GRAPH");
        var scenario = worlds.scenario(new Scenario(
                null,
                "Frozen objective",
                world.id(),
                agents,
                8,
                100,
                team,
                objective,
                scheduling,
                evaluation,
                List.of()));
        var run = runs.create(scenario.id());
        var frozen = (EvaluationPolicy) runs.workbench(run.id()).get("evaluationPolicy");
        assertEquals(
                ObjectiveContract.Resolution.RESOLVED,
                frozen.objectiveContract().resolution());
        worlds.scenario(new Scenario(
                scenario.id(),
                "Edited objective",
                world.id(),
                agents,
                8,
                100,
                team,
                "At tick 1, rank paths within the current authorized run graph.",
                scheduling,
                evaluation,
                List.of()));
        var edited = (EvaluationPolicy)
                runs.workbench(runs.create(scenario.id()).id()).get("evaluationPolicy");
        assertFalse(frozen.objectiveContract()
                .objectiveSha256()
                .equals(edited.objectiveContract().objectiveSha256()));
        assertEquals(frozen, runs.workbench(run.id()).get("evaluationPolicy"));
    }

    private void insert(String run, long sequence, String type, Map<String, Object> payload) {
        db.update(
                "INSERT INTO simulation_event VALUES (?,?,?,?,?,?)", run, sequence, type, 0, null, Json.write(payload));
    }
}
