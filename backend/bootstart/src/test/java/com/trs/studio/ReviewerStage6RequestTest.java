package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.ActionCondition;
import com.trs.simulation.SimulationTypes.ActionDefinition;
import com.trs.simulation.SimulationTypes.ActionOperation;
import com.trs.simulation.SimulationTypes.ActionProgram;
import com.trs.simulation.SimulationTypes.AgentDefinition;
import com.trs.simulation.SimulationTypes.AgentRuntime;
import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.GoalCondition;
import com.trs.simulation.SimulationTypes.MockActionRule;
import com.trs.simulation.SimulationTypes.Ontology;
import com.trs.simulation.SimulationTypes.Run;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.ScheduledInput;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.SimulationTypes.TypeDefinition;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.model.ModelService;
import com.trs.simulation.rule.TriggerRule;
import com.trs.simulation.rule.TriggerRule.AgentRequest;
import com.trs.simulation.rule.TriggerRule.Grant;
import com.trs.simulation.rule.TriggerRule.Trigger;
import com.trs.simulation.rule.TriggerRule.TriggerAction;
import com.trs.simulation.rule.TriggerRuleCatalog;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.world.WorldService;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;

/** Independent fixed-input comparisons for the Stage 6A request path. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage6RequestTest extends ReviewerStage6Scenario {

    @Test
    void checks_g_10_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 5, 2, null, List.of()))), false);
        fail(run);
        runs.step(run.id(), "match");
        var enqueued = one(run, "REASONING_REQUEST_ENQUEUED");
        var fork = history.fork(run.id(), enqueued.sequence(), "before claim", "fork");
        assertEquals(0, history.stateAt(fork.id(), 1).simulationTime());
        assertEquals(0, calls(fork));
        var parentState = runs.state(run.id());
        runs.step(fork.id(), "settle inherited delivery");
        assertEquals(0, runs.state(fork.id()).simulationTime());
        assertEquals(0, calls(fork));
        assertEquals(1, runs.reasoningRequests(fork.id()).size());
        runs.step(fork.id(), "claim");
        assertEquals(2, runs.state(fork.id()).simulationTime());
        assertEquals(parentState, runs.state(run.id()));
        assertEquals(
                enqueued.payload().get("requestId"),
                one(fork, "REASONING_REQUEST_CLAIMED").payload().get("requestId"));
    }

    @Test
    void checks_s6_01_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 5, 2, null, List.of("RESET")))), true);
        fail(run);
        runs.step(run.id(), "match");
        assertEquals("PENDING", first(run).get("status"));
        assertEquals(0, calls(run));
        assertTrue(runs.tasks(run.id()).isEmpty());
        runs.step(run.id(), "claim");
        var claim = one(run, "REASONING_REQUEST_CLAIMED");
        var tasks = runs.tasks(run.id());
        var master =
                tasks.stream().filter(t -> t.parentTaskId() == null).findFirst().orElseThrow();
        assertEquals("master", master.agentId());
        assertEquals(List.of("A"), master.request().scopeIds());
        assertTrue(tasks.stream()
                .anyMatch(t -> master.taskId().equals(t.parentTaskId()) && "operator".equals(t.agentId())));
        assertTrue(events(run, "MODEL_REQUESTED").stream().allMatch(event -> event.sequence() > claim.sequence()));
        assertTrue(calls(run) > 0);
        assertEquals("COMPLETED", first(run).get("status"));
        assertEquals(2, runs.state(run.id()).version());
        assertEquals("READY", status(run, "A"));
    }

    @Test
    void checks_s6_02_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 2, 2, 5L, List.of()))), false);
        fail(run);
        runs.step(run.id(), "match");
        runs.intervene(run.id(), "fail", "operator", decision("FAIL", "A"), 0);
        runs.step(run.id(), "match");
        assertEquals(1, events(run, "REASONING_REQUEST_ENQUEUED").size());
        assertEquals(0, calls(run));
        runs.stop(run.id());
        assertEquals("CANCELLED", first(run).get("status"));
        assertThrows(IllegalStateException.class, () -> runs.step(run.id(), "new command after cancel"));
        assertEquals(1, runs.state(run.id()).version());
        assertEquals(0, calls(run));
    }

    @Test
    void checks_s6_03_observed() throws Exception {
        staleVersion();
        ReviewerStage6ApprovalScenario.checkStaleWorker(this);
    }

    @Test
    void checks_s6_12_observed() {
        var world = world();
        var valid = request(world, 2, 0, null, List.of());
        var published = publish(world, valid);
        var original = run(world, List.of(published), false);
        assertEquals(1, runs.frozenRules(original.id()).getFirst().revision());
        assertEquals(
                0, runs.frozenRules(original.id()).getFirst().agentRequest().delayTicks());
        rules.save(world, published, request(world, 4, 3, null, List.of()));
        rules.publish(world, published);
        var updated = run(world, List.of(published), false);
        assertEquals(2, runs.frozenRules(updated.id()).getFirst().revision());
        assertEquals(3, runs.frozenRules(updated.id()).getFirst().agentRequest().delayTicks());
        assertEquals(1, runs.frozenRules(original.id()).getFirst().revision());
        assertEquals(
                1,
                runs.frozenRules(history.fork(original.id(), 1, "frozen revision", "fork")
                                .id())
                        .getFirst()
                        .revision());
        assertThrows(
                IllegalArgumentException.class,
                () -> rules.save(world, null, request(world, -1001, 0, null, List.of())));
        assertThrows(
                IllegalArgumentException.class, () -> rules.save(world, null, request(world, 1, -1, null, List.of())));
        var wrongMaster = new AgentRequest("reader", "Inspect", List.of("A"), List.of(), 0L, null, null, Map.of());
        String badId = publish(world, response(world, 1, wrongMaster, List.of("A"), List.of()));
        assertThrows(IllegalArgumentException.class, () -> run(world, List.of(badId), false));
        var outside = new AgentRequest("master", "Inspect", List.of("B"), List.of("RESET"), 0L, null, null, Map.of());
        assertThrows(
                IllegalArgumentException.class,
                () -> rules.save(world, null, response(world, 1, outside, List.of("A"), List.of())));
    }

    @Test
    void checks_s6_13_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 3, 1, null, List.of()))), false);
        fail(run);
        runs.step(run.id(), "match");
        assertEquals("PENDING", first(run).get("status"));
        var cause = one(run, "WORLD_STATE_CHANGED");
        assertEquals(
                cause.sequence(),
                ((Number) ((Map<?, ?>) one(run, "REASONING_REQUEST_ENQUEUED")
                                        .payload()
                                        .get("causeEventRef"))
                                .get("sequence"))
                        .longValue());
        runs.step(run.id(), "claim");
        var claim = one(run, "REASONING_REQUEST_CLAIMED");
        var completed = one(run, "REASONING_REQUEST_COMPLETED");
        assertEquals(claim.payload().get("requestId"), completed.payload().get("requestId"));
        assertEquals(1, claim.simulationTime());
        assertEquals(claim.simulationTime(), completed.simulationTime());
        assertEquals("COMPLETED", first(run).get("status"));
        assertFalse(runs.tasks(run.id()).isEmpty());
        assertTrue(events(run, "OBJECTIVE_COMPLETED").isEmpty());
    }

    @Test
    void checks_s6_14_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 3, 2, 5L, List.of()))), false);
        holdOpen(run);
        fail(run);
        runs.step(run.id(), "match1");
        Object initial = first(run).get("requestId");
        transition(run, "reset1", "RESET", 1);
        transition(run, "failure2", "FAIL", 2);
        runs.step(run.id(), "match2");
        assertEquals(initial, first(run).get("requestId"));
        assertEquals(2, ((List<?>) first(run).get("sources")).size());
        assertEquals(1, runs.reasoningRequests(run.id()).size());
        runs.step(run.id(), "claim1");
        assertEquals("COMPLETED", first(run).get("status"));
        transition(run, "reset2", "RESET", 3);
        transition(run, "failure3", "FAIL", 4);
        runs.step(run.id(), "match3");
        assertEquals(2, runs.reasoningRequests(run.id()).size());
        assertNotEquals(initial, runs.reasoningRequests(run.id()).get(1).get("requestId"));
        assertEquals(1, events(run, "REASONING_REQUEST_MERGED").size());

        var windows = run(world, List.of(publish(world, request(world, 3, 4, 2L, List.of()))), false);
        runs.inject(windows.id(), "tick boundary", new ScheduledInput("USER_NOTE", "A", 2L, Map.of(), 0));
        fail(windows);
        runs.step(windows.id(), "match");
        runs.step(windows.id(), "tick2");
        transition(windows, "reset", "RESET", 1);
        transition(windows, "another failure", "FAIL", 2);
        runs.step(windows.id(), "next window");
        assertEquals(
                List.of(4L, 6L),
                runs.reasoningRequests(windows.id()).stream()
                        .map(row -> ((Number) row.get("dueSimulationTime")).longValue())
                        .toList());
        assertTrue(events(windows, "REASONING_REQUEST_MERGED").isEmpty());
        assertTrue(events(windows, "REASONING_REQUEST_CLAIMED").isEmpty());
    }

    @Test
    void checks_s6_15_observed() {
        var world = world();
        var low = publish(world, request(world, 1, 1, null, List.of()));
        var high = publish(world, request(world, 90, 1, null, List.of()));
        var auto = publish(world, automatic(world, 1));
        for (int repetition = 0; repetition < 2; repetition++) {
            var run = run(world, List.of(low, auto, high), false);
            fail(run);
            runs.step(run.id(), "match");
            runs.step(run.id(), "first");
            runs.step(run.id(), "second");
            assertEquals(
                    List.of(high, low),
                    runs.reasoningRequests(run.id()).stream()
                            .map(row -> row.get("ruleId"))
                            .toList());
            var claims = events(run, "REASONING_REQUEST_CLAIMED");
            assertEquals(
                    List.of(1L, 1L), claims.stream().map(Event::simulationTime).toList());
            assertEquals(
                    List.of(2L, 2L),
                    claims.stream()
                            .map(e -> ((Number) e.payload().get("inputVersion")).longValue())
                            .toList());
            assertEquals("READY", status(run, "A"));
        }
    }

    @Test
    void checks_s6_16_observed() {
        var world = world();
        var pure = run(world, List.of(publish(world, automatic(world, 1))), false);
        fail(pure);
        runs.step(pure.id(), "match");
        runs.step(pure.id(), "action");
        assertEquals(2, runs.state(pure.id()).version());
        assertEquals("READY", status(pure, "A"));
        assertTrue(events(pure, "REASONING_REQUEST_ENQUEUED").isEmpty());
        history.stateAt(pure.id(), one(pure, "RULE_ACTION_PROCESSED").sequence());
        assertEquals(0, calls(pure));
        var requested = run(world, List.of(publish(world, request(world, 1, 1, null, List.of()))), false);
        fail(requested);
        runs.step(requested.id(), "match");
        assertEquals(0, calls(requested));
        runs.step(requested.id(), "claim");
        assertTrue(calls(requested) > 0);
    }

    @Test
    void checks_s6_17_observed() {
        readOnlyClaim();
    }

    @Test
    void checks_s6_18_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 3, 1, null, List.of()))), false);
        fail(run);
        createFault("simulation_agent_request", "1=1", run);
        try {
            assertThrows(DataAccessException.class, () -> runs.step(run.id(), "match"));
            assertTrue(runs.reasoningRequests(run.id()).isEmpty());
            assertEquals(1, runs.state(run.id()).version());
        } finally {
            clearFault();
        }
        runs.step(run.id(), "match");
        Object requestId = first(run).get("requestId");
        createFault("simulation_task", "1=1", run);
        try {
            assertThrows(DataAccessException.class, () -> runs.step(run.id(), "claim"));
            assertEquals(0, calls(run));
            assertEquals(requestId, first(run).get("requestId"));
        } finally {
            clearFault();
        }
        runs.recover();
        runs.step(run.id(), "claim");
        assertEquals(
                List.of(requestId, requestId),
                events(run, "REASONING_REQUEST_CLAIMED").stream()
                        .map(event -> event.payload().get("requestId"))
                        .toList());
        assertEquals(1, runs.state(run.id()).simulationTime());
        assertEquals(1, runs.state(run.id()).version());
    }

    @Test
    void checks_s6_19_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 2, 1, null, List.of("RESET")))), true);
        fail(run);
        runs.step(run.id(), "match");
        createFault("simulation_event", "NEW.event_type='MASTER_TASK_COMPLETED'", run);
        try {
            assertThrows(DataAccessException.class, () -> runs.step(run.id(), "reason"));
            assertEquals(2, runs.state(run.id()).version());
        } finally {
            clearFault();
        }
        runs.recover();
        runs.step(run.id(), "reason");
        assertEquals(2, runs.state(run.id()).version());
        assertEquals(
                1,
                events(run, "ACTION_ACCEPTED").stream()
                        .filter(event -> "RESET".equals(event.payload().get("actionType")))
                        .count());
        assertEquals("COMPLETED", first(run).get("status"));
    }

    @Test
    void checks_s6_20_observed() throws Exception {
        ReviewerStage6ApprovalScenario.verify(this);
    }

    @Test
    void checks_s6_21_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 1, 2, null, List.of()))), false);
        fail(run);
        var before = history.fork(run.id(), one(run, "WORLD_STATE_CHANGED").sequence(), "before", "before");
        runs.step(run.id(), "match");
        var pending =
                history.fork(run.id(), one(run, "REASONING_REQUEST_ENQUEUED").sequence(), "pending", "pending");
        runs.step(run.id(), "claim");
        assertTrue(runs.reasoningRequests(before.id()).isEmpty());
        assertEquals("PENDING", first(pending).get("status"));
        assertEquals(0, ((Number) first(pending).get("attempts")).intValue());
        assertEquals(0, calls(before));
        assertEquals(0, calls(pending));
        assertEquals("COMPLETED", first(run).get("status"));
    }

    @Test
    void checks_s6_22_observed() {
        reasoningBudget();
        committedActionBudget();
    }

    @Test
    void checks_s6_23_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 1, 2, null, List.of()))), false);
        holdOpen(run);
        fail(run);
        runs.step(run.id(), "match");
        runs.step(run.id(), "claim");
        assertEquals("COMPLETED", first(run).get("status"));
        assertEquals("PAUSED", runs.get(run.id()).status());
        assertTrue(events(run, "OBJECTIVE_COMPLETED").isEmpty());
        assertTrue(events(run, "RUN_COMPLETED").isEmpty());
        runs.step(run.id(), "future");
        assertEquals("COMPLETED", runs.get(run.id()).status());
        assertEquals("NOT_MET", one(run, "RUN_COMPLETED").payload().get("objectiveStatus"));
    }
}

/** Synthetic device and query/action roles with an independently fixed initial graph. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(
        classes = StudioApplication.class,
        properties = {
            "spring.datasource.url=jdbc:sqlite::memory:",
            "spring.datasource.hikari.maximum-pool-size=1",
            "studio.simulation.reasoning.max-requests=2"
        })
@org.springframework.context.annotation.Import(ReviewerStage6ApprovalScenario.Source.class)
abstract class ReviewerStage6Scenario {
    @Autowired
    WorldService worlds;

    @Autowired
    TriggerRuleCatalog rules;

    @Autowired
    RunService runs;

    @Autowired
    HistoryService history;

    @Autowired
    ModelService models;

    @Autowired
    JdbcTemplate db;

    @Autowired
    com.trs.simulation.runtime.KnowledgeExpansionService approvals;

    World world() {
        return worlds.create(new World(
                null,
                "Reviewer device",
                "information",
                List.of("DEVICE"),
                List.of(),
                List.of(
                        new Entity("A", "DEVICE", "A", Map.of("status", "READY")),
                        new Entity("B", "DEVICE", "B", Map.of("status", "READY"))),
                List.of(),
                0,
                new Ontology(
                        3,
                        List.of(new TypeDefinition(
                                "ENTITY",
                                "DEVICE",
                                List.of(action("FAIL", "READY", "FAILED"), action("RESET", "FAILED", "READY")))))));
    }

    private ActionDefinition action(String name, String before, String after) {
        return new ActionDefinition(
                name,
                name,
                name,
                name,
                Map.of("type", "object", "properties", Map.of(), "required", List.of(), "additionalProperties", false),
                List.of(),
                "CUSTOM",
                new ActionProgram(
                        1,
                        List.of(new ActionCondition(
                                "target.properties.status == '" + before + "'", "Wrong state", "Wrong state")),
                        List.of(new ActionOperation(
                                "SET_PROPERTY",
                                Map.of("object", "target.id", "property", "'status'", "value", "'" + after + "'"))),
                        Map.of()));
    }

    TriggerRule request(World world, int priority, long delay, Long window, List<String> actions) {
        var request = new AgentRequest(
                "master",
                "Inspect only device A",
                List.of("A"),
                actions,
                delay,
                window == null ? null : "device",
                window,
                Map.of());
        return response(world, priority, request, List.of("A"), actions);
    }

    TriggerRule response(World world, int score, AgentRequest request, List<String> scope, List<String> actions) {
        return new TriggerRule(
                null,
                0,
                world.id(),
                "device request",
                "WORLD",
                null,
                true,
                score,
                trigger(),
                "event.newValue == 'FAILED'",
                List.of(),
                null,
                new Grant(scope, List.of(), actions),
                "REQUEST_AGENT",
                request);
    }

    TriggerRule automatic(World world, int delay) {
        return new TriggerRule(
                null,
                0,
                world.id(),
                "legacy action",
                "WORLD",
                null,
                true,
                0,
                trigger(),
                "event.newValue == 'FAILED'",
                List.of(new TriggerAction("RESET", "DEVICE", "'A'", Map.of(), Integer.toString(delay))),
                null,
                new Grant(List.of("A"), List.of("DEVICE"), List.of("RESET")));
    }

    private Trigger trigger() {
        return new Trigger("PROPERTY_CHANGED", "DEVICE", "status");
    }

    String publish(World world, TriggerRule rule) {
        return rules.publish(world, rules.save(world, null, rule).id()).id();
    }

    Run run(World world, List<String> ids, boolean shouldReset) {
        return run(world, ids, shouldReset, models.mock().id());
    }

    Run run(World world, List<String> ids, boolean shouldReset, String model) {
        var scenario = new Scenario(
                null,
                "Reviewer " + UUID.randomUUID(),
                world.id(),
                List.of(
                        role("master", model, "MASTER", List.of(), List.of("operator", "reader")),
                        role("operator", model, "ACTION", List.of("FAIL", "RESET"), List.of("graph_metrics")),
                        role("reader", model, "QUERY", List.of(), List.of("graph_subgraph"))),
                20,
                1000,
                new TeamConfig(
                        "master",
                        5,
                        4,
                        shouldReset ? List.of(new MockActionRule("RESET", null, "true")) : List.of(),
                        List.of(new GoalCondition("never", "Never", "Never", "false"))),
                null,
                new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 35),
                null,
                ids);
        return runs.create(worlds.scenario(scenario).id());
    }

    AgentDefinition role(String id, String model, String kind, List<String> actions, List<String> tools) {
        return new AgentDefinition(
                id,
                id,
                "Inspect authorized objects",
                model,
                actions,
                List.of("A", "B"),
                20,
                new AgentRuntime(kind, id, id, tools));
    }

    void fail(Run run) {
        transition(run, "fail", "FAIL", 0);
    }

    void transition(Run run, String key, String action, long version) {
        runs.intervene(run.id(), key, "operator", decision(action, "A"), version);
    }

    Decision decision(String action, String target) {
        return new Decision(action, target, Map.of(), "independent synthetic fixture", "ENTITY");
    }

    List<Event> events(Run run, String type) {
        return runs.events(run.id(), 0).stream()
                .filter(row -> type.equals(row.eventType()))
                .toList();
    }

    Event one(Run run, String type) {
        var events = events(run, type);
        assertEquals(1, events.size(), type);
        return events.getFirst();
    }

    long calls(Run run) {
        return ((Number) runs.usage(run.id()).get("requests")).longValue();
    }

    Map<String, Object> first(Run run) {
        assertFalse(runs.reasoningRequests(run.id()).isEmpty());
        return runs.reasoningRequests(run.id()).getFirst();
    }

    Object status(Run run, String id) {
        return runs.state(run.id()).entities().stream()
                .filter(row -> id.equals(row.id()))
                .findFirst()
                .orElseThrow()
                .properties()
                .get("status");
    }

    void holdOpen(Run run) {
        runs.inject(run.id(), "unrelated-later", new ScheduledInput("USER_NOTE", "A", 12L, Map.of(), 0));
    }

    void createFault(String table, String predicate, Run run) {
        db.execute("CREATE TRIGGER reviewer_stage6_fault BEFORE INSERT ON " + table
                + " WHEN NEW.run_id='" + run.id() + "' AND " + predicate
                + " BEGIN SELECT RAISE(ABORT,'reviewer checkpoint'); END");
    }

    void clearFault() {
        db.execute("DROP TRIGGER reviewer_stage6_fault");
    }

    void staleVersion() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 1, 1, null, List.of()))), false);
        fail(run);
        assertThrows(IllegalStateException.class, () -> transition(run, "stale", "RESET", 0));
        assertEquals(1, runs.state(run.id()).version());
        assertEquals("FAILED", status(run, "A"));
        runs.step(run.id(), "match");
        runs.step(run.id(), "claim");
        assertEquals(
                1L, ((Number) one(run, "REASONING_REQUEST_CLAIMED").payload().get("inputVersion")).longValue());
    }

    void readOnlyClaim() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 1, 1, null, List.of()))), true);
        fail(run);
        runs.step(run.id(), "match");
        runs.step(run.id(), "claim");
        assertEquals(1, runs.state(run.id()).version());
        assertEquals("FAILED", status(run, "A"));
        assertEquals("READY", status(run, "B"));
        assertEquals(1, events(run, "ACTION_ACCEPTED").size());
        assertTrue(runs.tasks(run.id()).stream().noneMatch(task -> "operator".equals(task.agentId())));
        assertEquals(List.of("A"), one(run, "GRAPH_QUERY_RESULT").payload().get("scopeIds"));
    }

    void reasoningBudget() {
        var world = world();
        var ids = List.of(
                publish(world, request(world, 1, 1, null, List.of())),
                publish(world, request(world, 2, 1, null, List.of())),
                publish(world, request(world, 3, 1, null, List.of())));
        var run = run(world, ids, false);
        fail(run);
        runs.step(run.id(), "limit reached");
        assertEquals("MAX_REASONING_REQUESTS", runs.get(run.id()).terminationReason());
        assertEquals("PENDING", runs.scheduling(run.id()).get("queueState"));
        assertEquals(0, calls(run));
        assertTrue(runs.tasks(run.id()).isEmpty());
        assertTrue(events(run, "OBJECTIVE_COMPLETED").isEmpty());
    }

    void committedActionBudget() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 3, 1, null, List.of()))), false);
        for (int version = 0; version < 40; version++) {
            transition(run, "valid-" + version, version % 2 == 0 ? "FAIL" : "RESET", version);
        }
        transition(run, "over limit", "FAIL", 40);
        assertEquals(40, runs.state(run.id()).version());
        assertEquals(40, events(run, "ACTION_ACCEPTED").size());
        assertEquals(
                "MAX_COMMITTED_ACTIONS", one(run, "ACTION_REJECTED").payload().get("code"));
        runs.step(run.id(), "preserve unfinished work");
        assertEquals("MAX_COMMITTED_ACTIONS", runs.get(run.id()).terminationReason());
        assertEquals("PENDING", runs.scheduling(run.id()).get("queueState"));
        assertEquals(0, calls(run));
    }
}
