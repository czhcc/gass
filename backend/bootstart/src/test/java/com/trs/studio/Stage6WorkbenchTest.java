package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.ScheduledInput;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.SimulationTypes.World;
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
    void emptyGraphIsPersistedForReadOnlyInspectionWithoutChangingOtherRuns() {
        var other = run(world(), List.of(), false);
        var otherState = runs.state(other.id());
        var otherEvents = runs.events(other.id(), 0);
        var scenario = worlds.scenario(
                new Scenario(null, "Empty inspection", emptyWorld().id(), List.of(), 3, 30, null));

        var run = runs.create(scenario.id());
        var second = runs.create(scenario.id());
        assertFalse(run.id().equals(second.id()));
        assertEquals("READ_ONLY", runs.get(run.id()).status());
        assertEquals(
                "READ_ONLY",
                runs.list().stream()
                        .filter(row -> row.id().equals(run.id()))
                        .findFirst()
                        .orElseThrow()
                        .status());
        var expected = new State(run.id(), 0, 0, List.of(), List.of());
        assertEquals(expected, runs.state(run.id()));
        assertEquals(expected, runs.replay(run.id(), 0));
        assertEquals(expected, history.stateAt(run.id(), 0));
        var initial = runs.events(run.id(), 0);
        assertEquals(1, initial.size());
        assertEquals("RUN_STARTED", initial.getFirst().eventType());
        assertEquals(expected, history.stateAt(run.id(), initial.getFirst().sequence()));
        assertEquals(0L, ((Number) runs.workbench(run.id()).get("pendingReasoning")).longValue());
        assertTrue(runs.tasks(run.id()).isEmpty());
        assertTrue(runs.frozenRules(run.id()).isEmpty());

        assertThrows(IllegalStateException.class, () -> runs.step(run.id(), "step"));
        assertThrows(IllegalStateException.class, () -> runs.resume(run.id()));
        assertThrows(IllegalStateException.class, () -> runs.pause(run.id()));
        assertThrows(IllegalStateException.class, () -> runs.stop(run.id()));
        assertThrows(
                IllegalStateException.class,
                () -> runs.inject(run.id(), "inject", new ScheduledInput("USER_NOTE", "missing", 0, Map.of())));
        assertThrows(
                IllegalStateException.class,
                () -> runs.intervene(
                        run.id(), "action", "missing", new Decision("FINISH", "missing", Map.of(), "test"), 0));
        assertThrows(IllegalStateException.class, () -> history.fork(run.id(), 0, "no branch", "fork"));
        assertEquals(expected, runs.state(run.id()));
        assertEquals(initial, runs.events(run.id(), 0));
        for (String table : List.of(
                "simulation_command",
                "simulation_scheduled_event",
                "simulation_action_receipt",
                "simulation_knowledge_candidate",
                "simulation_agent_request")) {
            assertEquals(
                    0, db.queryForObject("SELECT COUNT(*) FROM " + table + " WHERE run_id=?", Integer.class, run.id()));
        }
        assertEquals(otherState, runs.state(other.id()));
        assertEquals(otherEvents, runs.events(other.id(), 0));
    }

    @Test
    void agentlessScenariosRequireAnActuallyEmptyAndInactiveWorld() {
        assertThrows(
                IllegalArgumentException.class,
                () -> worlds.scenario(new Scenario(null, "Missing agents", world().id(), List.of(), 3, 30, null)));
        var empty = emptyWorld();
        assertThrows(
                IllegalArgumentException.class,
                () -> worlds.scenario(new Scenario(
                        null,
                        "Scheduled empty graph",
                        empty.id(),
                        List.of(),
                        3,
                        30,
                        null,
                        null,
                        new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 35),
                        null,
                        List.of())));
    }

    private World emptyWorld() {
        return worlds.create(
                new World(null, "Empty graph", "information", List.of("PERSON"), List.of(), List.of(), List.of(), 0));
    }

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
