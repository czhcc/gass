package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpServer;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.SimulationTypes.GoalCondition;
import com.trs.simulation.SimulationTypes.Run;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.agent.HierarchyHost;
import com.trs.simulation.common.Json;
import com.trs.simulation.model.ModelService;
import com.trs.simulation.rule.TriggerRule.AgentRequest;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.CancellationException;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.IntFunction;
import java.util.function.LongSupplier;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

/** Independent 6A business controls that do not depend on the gate capture format. @author czhcc-trsdsj\codexsandboxoffline */
class Stage6BusinessBoundaryTest extends ReviewerStage6Scenario {
    @Test
    void repeatedAndMergedAdmissionsKeepTheirSourceKeysAndOnlyOneModelRound() throws Exception {
        try (var protocol = new Loopback(0, ignored -> report())) {
            var world = world();
            String rule = publish(world, request(world, 3, 2, 5L, List.of()));
            var run = scene(world, protocol.register(this), List.of(rule), 20, null, null);
            holdOpen(run);
            fail(run);
            runs.step(run.id(), "first admission");
            var enqueued = one(run, "REASONING_REQUEST_ENQUEUED");
            Object requestId = first(run).get("requestId");
            fail(run);
            runs.step(run.id(), "first admission");
            assertEquals(enqueued, one(run, "REASONING_REQUEST_ENQUEUED"));
            assertEquals(1, admissionSources(run, requestId).size());

            transition(run, "restore", "RESET", 1);
            transition(run, "second source", "FAIL", 2);
            runs.step(run.id(), "merge second source");
            var merged = one(run, "REASONING_REQUEST_MERGED");
            assertEquals(requestId, merged.payload().get("requestId"));
            var expected = List.of(enqueued, merged).stream()
                    .map(event -> (Map<?, ?>) event.payload().get("causeEventRef"))
                    .map(ref ->
                            Map.of("runId", ref.get("runId"), "sequence", ((Number) ref.get("sequence")).longValue()))
                    .toList();
            var sources = admissionSources(run, requestId);
            assertEquals(2, sources.size());
            assertEquals(
                    2,
                    sources.stream()
                            .map(row -> row.get("source_key"))
                            .distinct()
                            .count());
            assertEquals(
                    expected,
                    sources.stream()
                            .map(row ->
                                    Map.of("runId", row.get("source_run_id"), "sequence", row.get("source_sequence")))
                            .toList());
            assertEquals(0, protocol.calls.get());
            var fork = history.fork(run.id(), enqueued.sequence(), "before second source", "source-cut");
            assertEquals(sources.subList(0, 1), admissionSources(fork, requestId));

            runs.step(run.id(), "single merged round");
            assertEquals(1, protocol.calls.get());
            assertEquals(1, calls(run));
            assertEquals(1, runs.tasks(run.id()).size());
            assertEquals(
                    requestId, one(run, "REASONING_REQUEST_COMPLETED").payload().get("requestId"));
            assertEquals(sources, admissionSources(run, requestId));
            assertEquals(0, calls(fork));
            assertTrue(runs.tasks(fork.id()).isEmpty());
            System.out.println("STAGE6_ADMISSION "
                    + Json.write(Map.of(
                            "run",
                            run.id(),
                            "branch",
                            fork.id(),
                            "requestId",
                            requestId,
                            "sources",
                            sources,
                            "enqueue",
                            enqueued,
                            "merge",
                            merged,
                            "modelCalls",
                            protocol.calls.get(),
                            "tasks",
                            runs.tasks(run.id()).size())));
        }
    }

    private List<Map<String, Object>> admissionSources(Run run, Object requestId) {
        var rows = db.queryForList("""
                SELECT source_key,source_run_id,source_sequence FROM simulation_agent_request_source
                WHERE run_id=? AND request_id=? ORDER BY recorded_sequence,source_key
                """, run.id(), requestId);
        return rows.stream()
                .map(row -> Map.of(
                        "source_key",
                        Objects.requireNonNull(row.get("source_key")),
                        "source_run_id",
                        row.get("source_run_id"),
                        "source_sequence",
                        ((Number) row.get("source_sequence")).longValue()))
                .toList();
    }

    @Test
    void objectiveReviewRemainsAvailableWhenTheLastRequestSettlesAtTheHorizon() {
        var world = world();
        String rule = publish(world, request(world, 3, 1, null, List.of()));
        String model = models.mock().id();
        var run = scene(
                world,
                model,
                List.of(rule),
                20,
                "At tick 1, observe the current status of device A.",
                new EvaluationPolicy("CONDITIONS", 1, 1L, 1L, null, true, "HORIZON"));
        fail(run);
        runs.step(run.id(), "enqueue");
        runs.step(run.id(), "settle at horizon");
        assertEquals("COMPLETED", first(run).get("status"));
        assertEquals("COMPLETED", runs.get(run.id()).status());
        assertEquals(1, runs.state(run.id()).simulationTime());
        assertEquals("AVAILABLE", one(run, "OBJECTIVE_REVIEWED").payload().get("status"));
    }

    @Test
    void anAnsweredObjectiveStillWaitsForThePendingOwnerDecision() throws Exception {
        ReviewerStage6ApprovalScenario.verifyAnsweredWaits(this);
    }

    @Test
    void aProvenAnswerDoesNotEndUnfinishedWorkOrSkipTheEvaluationTick() throws Exception {
        var world = world();
        assertAnsweredWaits(world, 3, 1);
        assertAnsweredWaits(world, 1, 3);
    }

    private void assertAnsweredWaits(World world, long due, long earliest) throws Exception {
        String rule = publish(world, request(world, 3, due, null, List.of()));
        var running = new AtomicReference<Run>();
        try (var protocol = new Loopback(0, phase -> switch (phase) {
            case 0 -> tool("reader", Map.of("goal", "Observe A"));
            case 1 -> tool("graph_query", Map.of("tool", "graph_get_entity", "arguments", Map.of("entityId", "A")));
            case 2 -> Map.of();
            case 3 ->
                tool(
                        "complete_objective",
                        Map.of(
                                "summary",
                                "Observed A",
                                "evidenceSequences",
                                List.of(one(running.get(), "GRAPH_QUERY_RESULT").sequence())));
            case 4, 5 -> report();
            default ->
                tool(
                        "generate_response",
                        Map.of(
                                "response",
                                Map.of(
                                        "conclusion",
                                        "Observed A",
                                        "history",
                                        "",
                                        "finalState",
                                        "A is failed",
                                        "limitations",
                                        "",
                                        "evidenceSequences",
                                        List.of(one(running.get(), "GRAPH_QUERY_RESULT")
                                                .sequence()))));
        })) {
            var run = scene(
                    world,
                    protocol.register(this),
                    List.of(rule),
                    20,
                    "Observe A.",
                    new EvaluationPolicy("TEXT_ONLY", 1, earliest, null, null, false, "OBJECTIVE"));
            running.set(run);
            fail(run);
            runs.step(run.id(), "prove original objective");
            var answered = one(run, "OBJECTIVE_COMPLETION_RECORDED");
            assertEquals(0, answered.simulationTime());
            assertEquals(
                    List.of(one(run, "GRAPH_QUERY_RESULT").sequence()),
                    ((List<?>) answered.payload().get("evidenceSequences"))
                            .stream()
                                    .map(reference -> ((Number) reference).longValue())
                                    .toList());
            assertEquals("PENDING", first(run).get("status"));
            assertEquals("PAUSED", runs.get(run.id()).status());
            assertTrue(events(run, "RUN_COMPLETED").isEmpty());

            runs.step(run.id(), "settle scheduled request");
            assertEquals(due, runs.state(run.id()).simulationTime());
            assertEquals("COMPLETED", first(run).get("status"));
            if (earliest > due) {
                assertEquals("PAUSED", runs.get(run.id()).status());
                assertTrue(events(run, "RUN_COMPLETED").isEmpty());
                runs.step(run.id(), "at evaluation tick");
            }
            assertEquals(Math.max(due, earliest), runs.state(run.id()).simulationTime());
            assertEquals("NO_CONDITIONS", runs.outcome(run.id()).result());
            assertEquals("ANSWERED", one(run, "RUN_COMPLETED").payload().get("objectiveStatus"));
            assertEquals(answered, one(run, "OBJECTIVE_COMPLETION_RECORDED"));
        }
    }

    @Test
    void equalPriorityFollowsObservedEnqueueOrderDespiteDifferentModelLatency() throws Exception {
        try (var fast = new Loopback(0, ignored -> report());
                var slow = new Loopback(40, ignored -> report())) {
            var world = world();
            String firstRule = publish(world, request(world, 3, 1, null, List.of()));
            String secondRule = publish(world, request(world, 3, 1, null, List.of()));
            String automatic = publish(world, automatic(world, 1));
            var ids = List.of(secondRule, automatic, firstRule);
            var fastRun = scene(world, fast.register(this), ids, 20, null, null);
            var slowRun = scene(world, slow.register(this), ids, 20, null, null);
            assertEquals(orderedClaims(fastRun), orderedClaims(slowRun));
            assertTrue(fast.calls.get() >= 2);
            assertTrue(slow.calls.get() >= 2);
            System.out.println("STAGE6_SCHEDULING "
                    + Json.write(List.of(
                            schedulingTrace(fastRun, 0, fast.calls.get()),
                            schedulingTrace(slowRun, 40, slow.calls.get()))));
        }
    }

    private Map<String, Object> schedulingTrace(Run run, int modelDelayMs, int calls) {
        return Map.of(
                "runId", run.id(),
                "modelDelayMs", modelDelayMs,
                "modelRequests", calls,
                "enqueue", events(run, "REASONING_REQUEST_ENQUEUED"),
                "claim", events(run, "REASONING_REQUEST_CLAIMED"),
                "rule", one(run, "RULE_ACTION_PROCESSED"));
    }

    private List<String> orderedClaims(Run run) {
        fail(run);
        runs.step(run.id(), "enqueue");
        var admitted = events(run, "REASONING_REQUEST_ENQUEUED");
        assertEquals(2, admitted.size());
        runs.step(run.id(), "first");
        runs.step(run.id(), "second");
        var claimed = events(run, "REASONING_REQUEST_CLAIMED");
        assertEquals(
                admitted.stream().map(e -> e.payload().get("requestId")).toList(),
                claimed.stream().map(e -> e.payload().get("requestId")).toList());
        assertEquals(
                List.of(1L, 1L), claimed.stream().map(Event::simulationTime).toList());
        assertEquals(2, runs.state(run.id()).version());
        assertTrue(one(run, "RULE_ACTION_PROCESSED").sequence()
                < claimed.getFirst().sequence());
        return admitted.stream().map(e -> (String) e.payload().get("ruleId")).toList();
    }

    @Test
    void aLateActionReachingTheServerWithACancelledLeaseCannotCommit() throws Exception {
        var reachedWorker = new CountDownLatch(1);
        var releaseWorker = new CountDownLatch(1);
        try (var protocol = new Loopback(0, phase -> {
                    if (phase == 0) {
                        return tool("operator", Map.of("goal", "Repair A", "allowedActions", List.of("RESET")));
                    }
                    reachedWorker.countDown();
                    try {
                        if (!releaseWorker.await(10, TimeUnit.SECONDS))
                            throw new IllegalStateException("Worker release timeout");
                    } catch (InterruptedException failure) {
                        Thread.currentThread().interrupt();
                        throw new IllegalStateException(failure);
                    }
                    return tool(
                            "submit_reset",
                            Map.of(
                                    "targetId",
                                    "A",
                                    "expectedVersion",
                                    1,
                                    "parameters",
                                    Map.of(),
                                    "reason",
                                    "Reply submitted after stop"));
                });
                var workers = Executors.newVirtualThreadPerTaskExecutor()) {
            var world = world();
            String rule = publish(world, request(world, 4, 1, null, List.of("RESET")));
            var run = scene(world, protocol.register(this), List.of(rule), 20, null, null);
            fail(run);
            runs.step(run.id(), "enqueue");
            var advancing = workers.submit(() -> runs.step(run.id(), "claim"));
            try {
                assertTrue(reachedWorker.await(9, TimeUnit.SECONDS));
                var task = runs.tasks(run.id()).stream()
                        .filter(row -> "operator".equals(row.agentId()))
                        .findFirst()
                        .orElseThrow();
                var agent = runs.agents(run.id()).stream()
                        .filter(row -> "operator".equals(row.id()))
                        .findFirst()
                        .orElseThrow();
                var invocations = (Map<?, ?>) ReflectionTestUtils.getField(runs, "invocations");
                assertNotNull(invocations);
                Object lease = invocations.get(run.id());
                assertNotNull(lease);
                HierarchyHost oldGateway =
                        ReflectionTestUtils.invokeMethod(runs, "hierarchyHost", run.id(), lease, false);
                assertNotNull(oldGateway);
                assertStaleCoverageRejected(lease, oldGateway);
                long sequence = one(run, "REASONING_REQUEST_CLAIMED").sequence();
                var branch = history.fork(run.id(), sequence, "during a live request", "live-fork");
                assertEquals(first(run).get("requestId"), first(branch).get("requestId"));
                assertNull(db.queryForObject(
                        "SELECT lease_sequence FROM simulation_agent_request WHERE run_id=?", Long.class, branch.id()));
                assertTrue(runs.tasks(branch.id()).isEmpty());
                assertEquals(0, calls(branch));

                runs.stop(run.id());
                assertThrows(
                        CancellationException.class, () -> oldGateway.execute(task, agent, decision("RESET", "A"), 1));
                assertEquals("CANCELLED", first(run).get("status"));
                assertEquals("RUNNING", first(branch).get("status"));
                assertEquals(1, events(run, "ACTION_ACCEPTED").size());
                assertEquals(0, events(run, "ACTION_TASK_RECEIPT").size());
                assertEquals("FAILED", status(run, "A"));
            } finally {
                releaseWorker.countDown();
            }
            advancing.get(10, TimeUnit.SECONDS);
            assertEquals(1, runs.state(run.id()).version());
        }
    }

    private void assertStaleCoverageRejected(Object lease, HierarchyHost host) throws Exception {
        // Inject only an old coverage coordinate into the acquired capability. Legitimate run writes
        // stay excluded while the actual worker is waiting for its model reply.
        Object current = ReflectionTestUtils.getField(lease, "request");
        assertNotNull(current);
        var constructor = current.getClass().getDeclaredConstructors()[0];
        constructor.setAccessible(true);
        Object stale = constructor.newInstance(
                ReflectionTestUtils.invokeMethod(current, "id"),
                ReflectionTestUtils.invokeMethod(current, "spec"),
                ReflectionTestUtils.invokeMethod(current, "round"),
                ReflectionTestUtils.invokeMethod(current, "lease"),
                ReflectionTestUtils.invokeMethod(current, "inputVersion"),
                73L);
        ReflectionTestUtils.setField(lease, "request", stale);
        try {
            assertEquals(
                    "Reasoning request lease or knowledge coverage changed",
                    assertThrows(CancellationException.class, host::check).getMessage());
        } finally {
            ReflectionTestUtils.setField(lease, "request", current);
        }
    }

    @Test
    void distinctPersistedModelTimeAndRoundLimitsStopWithoutLosingRequests() {
        var world = world();
        String rule = publish(world, request(world, 4, 1, null, List.of()));
        String model = models.mock().id();
        var calls = scene(world, model, List.of(rule), 20, null, null);
        limit(calls, "modelCalls", 1);
        reachClaim(calls);
        exhaustion(calls, "MODEL_REQUEST_BUDGET", 1);
        var tokens = scene(world, model, List.of(rule), 20, null, null);
        limit(tokens, "reservedTokens", 1024);
        reachClaim(tokens);
        exhaustion(tokens, "TOKEN_BUDGET", 1);
        assertEquals(1024, ((Number) runs.usage(tokens.id()).get("reserved_tokens")).intValue());

        var timed = scene(world, model, List.of(rule), 20, null, null);
        limit(timed, "activeSeconds", 1);
        fail(timed);
        runs.step(timed.id(), "enqueue");
        var clock = new AtomicLong();
        var original = ReflectionTestUtils.getField(runs, "nanoClock");
        ReflectionTestUtils.setField(runs, "nanoClock", (LongSupplier) () -> clock.getAndAdd(1_100_000_000L));
        try {
            runs.step(timed.id(), "expired active time");
            exhaustion(timed, "MAX_RUNTIME", 0);
        } finally {
            ReflectionTestUtils.setField(runs, "nanoClock", original);
        }
        var second = publish(world, request(world, 3, 2, null, List.of()));
        var rounds = scene(world, model, List.of(rule, second), 1, null, null);
        reachClaim(rounds);
        long used = calls(rounds);
        runs.step(rounds.id(), "next tick");
        assertEquals("MAX_STEPS", runs.get(rounds.id()).terminationReason());
        assertEquals("READY", runs.reasoningRequests(rounds.id()).getLast().get("status"));
        assertEquals(used, calls(rounds));
    }

    @Test
    void sameMergeKeyDoesNotCombineDifferentPermissions() {
        var world = world();
        var left = new AgentRequest("master", "Inspect fixture", List.of("A"), List.of(), 1L, "same", 5L, Map.of());
        var right =
                new AgentRequest("master", "Inspect fixture", List.of("B"), List.of("RESET"), 1L, "same", 5L, Map.of());
        var rules = List.of(
                publish(world, response(world, 3, left, List.of("A", "B"), List.of("RESET"))),
                publish(world, response(world, 3, right, List.of("A", "B"), List.of("RESET"))));
        var run = scene(world, models.mock().id(), rules, 20, null, null);
        fail(run);
        runs.step(run.id(), "enqueue independently");
        assertEquals(2, events(run, "REASONING_REQUEST_ENQUEUED").size());
        assertTrue(events(run, "REASONING_REQUEST_MERGED").isEmpty());
        runs.step(run.id(), "left or right");
        runs.step(run.id(), "remaining scope");
        var masters = runs.tasks(run.id()).stream()
                .filter(task -> task.parentTaskId() == null)
                .toList();
        assertEquals(2, masters.size());
        assertEquals(
                Map.of(List.of("A"), List.of(), List.of("B"), List.of("RESET")),
                masters.stream()
                        .collect(java.util.stream.Collectors.toMap(
                                task -> task.request().scopeIds(),
                                task -> task.request().allowedActions())));
        assertEquals(1, runs.state(run.id()).version());
        long completed = events(run, "REASONING_REQUEST_COMPLETED").getLast().sequence();
        var child = history.fork(run.id(), completed, "after final request completion", "completed-fork");
        assertTrue(runs.reasoningRequests(child.id()).isEmpty());
        assertEquals(0, calls(child));
        assertEquals(runs.state(run.id()).entities(), runs.state(child.id()).entities());
    }

    @Test
    void requestLimitsRejectExtraDelegationsAndActionCommitsIndependently() throws Exception {
        try (var delegations = new Loopback(0, phase -> switch (phase) {
                    case 0, 2 -> tool("reader", Map.of("goal", "Read authorized space"));
                    case 1 -> Map.of();
                    default -> report();
                });
                var actions = new Loopback(0, phase -> switch (phase) {
                    case 0 -> tool("operator", Map.of("goal", "Fix A", "allowedActions", List.of("RESET")));
                    case 1 -> action("submit_reset", 1);
                    case 3 -> tool("operator", Map.of("goal", "Check next effect", "allowedActions", List.of("FAIL")));
                    case 4 -> action("submit_fail", 2);
                    case 2, 5 -> Map.of();
                    default -> report();
                })) {
            var world = world();
            var scopeRule = publish(world, request(world, 3, 1, null, List.of()));
            var delegationRun = scene(world, delegations.register(this), List.of(scopeRule), 20, null, null);
            limit(delegationRun, "delegations", 1);
            reachClaim(delegationRun);
            assertEquals(
                    1,
                    runs.tasks(delegationRun.id()).stream()
                            .filter(task -> task.parentTaskId() != null)
                            .count());
            assertTrue(delegations.requests.stream()
                    .anyMatch(input -> input.contains("Reasoning request delegation limit reached")));
            var denied = one(delegationRun, "AGENT_TOOL_CALL");
            assertEquals("MAX_REQUEST_DELEGATIONS", denied.payload().get("reasonCode"));
            assertEquals(first(delegationRun).get("requestId"), denied.payload().get("requestId"));
            assertEquals(1, ((Number) denied.payload().get("remainingRequests")).intValue());
            assertEquals(1, runs.state(delegationRun.id()).version());

            var effectRule = publish(world, request(world, 3, 1, null, List.of("RESET", "FAIL")));
            var actionRun = scene(world, actions.register(this), List.of(effectRule), 20, null, null);
            limit(actionRun, "actionsPerRequest", 1);
            reachClaim(actionRun);
            var receipts = events(actionRun, "ACTION_TASK_RECEIPT");
            assertEquals(2, receipts.size());
            assertEquals(Boolean.TRUE, receipts.getFirst().payload().get("accepted"));
            assertEquals("ROUND_ACTION_LIMIT", receipts.getLast().payload().get("code"));
            assertEquals(2, runs.state(actionRun.id()).version());
        }
    }

    private static Map<String, Object> action(String name, int version) {
        return tool(
                name,
                Map.of(
                        "targetId",
                        "A",
                        "expectedVersion",
                        version,
                        "parameters",
                        Map.of(),
                        "reason",
                        "Independent request budget witness"));
    }

    private void reachClaim(Run run) {
        fail(run);
        runs.step(run.id(), "enqueue");
        runs.step(run.id(), "claim");
    }

    private void limit(Run run, String key, long value) {
        assertEquals(
                1,
                db.update(
                        "UPDATE simulation_run SET reasoning_limits_json=json_set(reasoning_limits_json,?,?) WHERE id=?",
                        "$." + key,
                        value,
                        run.id()));
    }

    private void exhaustion(Run run, String reason, long requested) {
        assertEquals(reason, runs.get(run.id()).terminationReason());
        assertEquals("PENDING", runs.scheduling(run.id()).get("queueState"));
        assertEquals(requested, calls(run));
        assertTrue(events(run, "REASONING_REQUEST_COMPLETED").isEmpty());
        assertEquals(1, runs.state(run.id()).version());
    }

    private Run scene(
            World world, String model, List<String> rules, int rounds, String objective, EvaluationPolicy policy) {
        var scene = new Scenario(
                null,
                "Independent 6A boundary",
                world.id(),
                List.of(
                        role("master", model, "MASTER", List.of(), List.of("operator", "reader")),
                        role("operator", model, "ACTION", List.of("FAIL", "RESET"), List.of("graph_metrics")),
                        role("reader", model, "QUERY", List.of(), List.of("graph_subgraph", "graph_get_entity"))),
                rounds,
                500,
                new TeamConfig(
                        "master",
                        5,
                        4,
                        List.of(),
                        policy != null && "TEXT_ONLY".equals(policy.mode())
                                ? List.of()
                                : List.of(new GoalCondition("never", "Never", "Never", "false"))),
                objective,
                new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 30),
                policy,
                rules);
        return runs.create(worlds.scenario(scene).id());
    }

    private static Map<String, Object> tool(String name, Map<String, ?> arguments) {
        return Map.of("name", name, "arguments", Json.write(arguments));
    }

    private static Map<String, Object> report() {
        return tool(
                "generate_response",
                Map.of(
                        "response",
                        Map.of("summary", "Independent control", "findings", List.of(), "nextTasks", List.of())));
    }

    /** Serves deterministic OpenAI-compatible JSON on loopback for independent timing and lease controls. @author czhcc-trsdsj\codexsandboxoffline */
    private static final class Loopback implements AutoCloseable {
        private final HttpServer server;
        private final AtomicInteger calls = new AtomicInteger();
        private final List<String> requests = new CopyOnWriteArrayList<>();

        Loopback(long latencyMs, IntFunction<Map<String, Object>> script) throws IOException {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            server.createContext("/v1/chat/completions", exchange -> {
                try (exchange) {
                    requests.add(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
                    int number = calls.getAndIncrement();
                    var call = script.apply(number);
                    if (latencyMs > 0) Thread.sleep(latencyMs);
                    var message = call.isEmpty()
                            ? Map.of("role", "assistant", "content", "Worker finished")
                            : Map.of(
                                    "role",
                                    "assistant",
                                    "tool_calls",
                                    List.of(Map.of("id", "call-" + number, "type", "function", "function", call)));
                    var answer = Map.of(
                            "id",
                            "test-" + number,
                            "object",
                            "chat.completion",
                            "created",
                            1,
                            "model",
                            "fixture",
                            "choices",
                            List.of(Map.of(
                                    "index",
                                    0,
                                    "finish_reason",
                                    call.isEmpty() ? "stop" : "tool_calls",
                                    "message",
                                    message)));
                    byte[] bytes = Json.write(answer).getBytes(StandardCharsets.UTF_8);
                    exchange.getResponseHeaders().set("Content-Type", "application/json");
                    exchange.sendResponseHeaders(200, bytes.length);
                    exchange.getResponseBody().write(bytes);
                } catch (InterruptedException failure) {
                    Thread.currentThread().interrupt();
                }
            });
            server.start();
        }

        String register(Stage6BusinessBoundaryTest fixture) {
            return fixture.models
                    .save(new ModelService.Input(
                            "Independent local boundary",
                            "http://127.0.0.1:" + server.getAddress().getPort() + "/v1",
                            "fixture",
                            null,
                            null,
                            0,
                            1024,
                            12,
                            1))
                    .id();
        }

        /** Closes the isolated SDK endpoint. @author czhcc-trsdsj\codexsandboxoffline */
        @Override
        public void close() {
            server.stop(0);
        }
    }
}
