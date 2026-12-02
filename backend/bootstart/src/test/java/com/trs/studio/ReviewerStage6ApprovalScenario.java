package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.GoalCondition;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.common.Json;
import com.trs.simulation.knowledge.ExpansionPolicy;
import com.trs.simulation.knowledge.ExternalSubgraph;
import com.trs.simulation.knowledge.KnowledgeGraphProvider;
import com.trs.simulation.knowledge.KnowledgeGraphProvider.Operation;
import com.trs.simulation.knowledge.KnowledgeGraphProvider.Query;
import com.trs.simulation.knowledge.MockKnowledgeGraphProvider;
import com.trs.simulation.knowledge.OntologyMapping;
import com.trs.simulation.knowledge.SubgraphImport.Identities;
import com.trs.simulation.model.ModelService;
import com.trs.simulation.rule.TriggerRule.AgentRequest;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;

/** Drives the real SDK over loopback and supplies a deterministic read-only candidate. @author czhcc-trsdsj\codexsandboxoffline */
final class ReviewerStage6ApprovalScenario {
    private static final String PROVIDER = "reviewer-stage6-readonly";
    private static final Query QUERY = new Query(Operation.GET_ENTITY, "D", 0, 1);
    private static final Map<String, Object> REPORT =
            Map.of("summary", "Local approval fixture", "findings", List.of(), "nextTasks", List.of());

    private ReviewerStage6ApprovalScenario() {}

    static void verify(ReviewerStage6Scenario fixture) throws Exception {
        verify(fixture, false);
    }

    static void verifyAnsweredWaits(ReviewerStage6Scenario fixture) throws Exception {
        verify(fixture, true);
    }

    private static void verify(ReviewerStage6Scenario fixture, boolean answeredFirst) throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var phase = new AtomicInteger();
        var call = new AtomicInteger();
        var observedRun = new AtomicReference<String>();
        var provingObjective = new AtomicBoolean(answeredFirst);
        server.createContext("/v1/chat/completions", exchange -> {
            try (exchange) {
                Map<?, ?> input = Json.read(
                        new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8), Map.class);
                int current = phase.getAndIncrement();
                if (provingObjective.get()) {
                    switch (current) {
                        case 0 -> reply(exchange, call.incrementAndGet(), "reader", Map.of("goal", "Observe B"));
                        case 1 ->
                            reply(
                                    exchange,
                                    call.incrementAndGet(),
                                    "graph_query",
                                    Map.of("tool", "graph_get_entity", "arguments", Map.of("entityId", "B")));
                        case 2 -> reply(exchange, call.incrementAndGet(), null, Map.of());
                        case 3 -> {
                            var events = fixture.runs.events(observedRun.get(), 0);
                            var query = events.stream()
                                    .filter(event -> "GRAPH_QUERY_RESULT".equals(event.eventType()))
                                    .findFirst()
                                    .orElseThrow();
                            reply(
                                    exchange,
                                    call.incrementAndGet(),
                                    "complete_objective",
                                    Map.of("summary", "Observed B", "evidenceSequences", List.of(query.sequence())));
                        }
                        default ->
                            reply(exchange, call.incrementAndGet(), "generate_response", Map.of("response", REPORT));
                    }
                    return;
                }
                String tool = "generate_response";
                Map<String, ?> arguments = Map.of("response", REPORT);
                if (current == 0) {
                    tool = "reader";
                    arguments = Map.of("goal", "Look up the frozen external point D");
                } else if (current == 1) {
                    tool = "external_graph_query";
                    arguments = Map.of(
                            "provider", PROVIDER, "operation", "GET_ENTITY", "selector", "D", "depth", 0, "limit", 1);
                } else if (current == 2) {
                    String candidate = fixture.runs.events(observedRun.get(), 0).stream()
                            .filter(event -> "EXTERNAL_GRAPH_QUERY".equals(event.eventType()))
                            .map(event -> (String) event.payload().get("candidateId"))
                            .findFirst()
                            .orElseThrow();
                    if (!Json.write(input.get("messages")).contains(candidate)) {
                        throw new IllegalStateException("Provider response was not visible to the delegated worker");
                    }
                    tool = "world_request_import";
                    arguments = Map.of("candidateId", candidate);
                }
                reply(exchange, call.incrementAndGet(), current == 3 ? null : tool, arguments);
            }
        });
        server.start();
        try {
            var model = fixture.models.save(new ModelService.Input(
                    "Reviewer approval protocol",
                    "http://127.0.0.1:" + server.getAddress().getPort() + "/v1",
                    "fixture",
                    null,
                    null,
                    0,
                    1024,
                    8,
                    1));
            var world = fixture.world();
            var request = new AgentRequest(
                    "master",
                    "Assess the external candidate",
                    List.of("A"),
                    List.of(),
                    answeredFirst ? 2L : 1L,
                    null,
                    null,
                    Map.of(PROVIDER, List.of("D")));
            String rule = fixture.publish(world, fixture.response(world, 2, request, List.of("A"), List.of()));
            var source = new ExpansionPolicy.Source(
                    new OntologyMapping(
                            PROVIDER,
                            1,
                            Map.of(
                                    "device",
                                    new OntologyMapping.EntityType(
                                            "DEVICE",
                                            Map.of(
                                                    "availability",
                                                    new OntologyMapping.Field("status", OntologyMapping.Unit.VALUE)))),
                            Map.of()),
                    Identities.empty(),
                    Map.of("D", Set.of("master", "reader")),
                    Map.of(),
                    Map.of("reader", Set.of(QUERY)));
            var scene = fixture.worlds.scenario(new Scenario(
                    null,
                    "Reviewer approval",
                    world.id(),
                    List.of(
                            fixture.role("master", model.id(), "MASTER", List.of(), List.of("operator", "reader")),
                            fixture.role(
                                    "operator",
                                    model.id(),
                                    "ACTION",
                                    List.of("FAIL", "RESET"),
                                    List.of("graph_metrics")),
                            fixture.role(
                                    "reader",
                                    model.id(),
                                    "QUERY",
                                    List.of(),
                                    List.of("graph_subgraph", "graph_get_entity"))),
                    20,
                    400,
                    new TeamConfig(
                            "master",
                            5,
                            4,
                            List.of(),
                            answeredFirst ? List.of() : List.of(new GoalCondition("never", "Never", "Never", "false"))),
                    answeredFirst ? "Observe B in the current authorized run graph." : null,
                    new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 35),
                    answeredFirst
                            ? new EvaluationPolicy("TEXT_ONLY", 1, 1L, null, null, false, "OBJECTIVE", "RUN_GRAPH")
                            : null,
                    List.of(rule),
                    new ExpansionPolicy(Set.of("owner"), Map.of(PROVIDER, source), 5, 2, 5, 10, 10)));
            for (String expected : answeredFirst ? List.of("REJECTED") : List.of("APPROVED", "REJECTED", "EXPIRED")) {
                phase.set(0);
                var run = fixture.runs.create(scene.id());
                observedRun.set(run.id());
                fixture.fail(run);
                fixture.runs.step(run.id(), "match");
                if (answeredFirst) {
                    assertEquals("PENDING", fixture.first(run).get("status"));
                    var proofs = fixture.events(run, "OBJECTIVE_COMPLETION_RECORDED");
                    assertEquals(1, proofs.size(), () -> Json.write(fixture.runs.events(run.id(), 0)));
                    var proof = proofs.getFirst();
                    assertEquals(0, proof.simulationTime());
                    assertTrue(fixture.events(run, "RUN_COMPLETED").isEmpty());
                    provingObjective.set(false);
                    phase.set(0);
                }
                fixture.runs.step(run.id(), "approval");
                assertEquals("WAITING_INPUT", fixture.first(run).get("status"));
                if (answeredFirst)
                    assertTrue(fixture.events(run, "RUN_COMPLETED").isEmpty());
                var requested = fixture.one(run, "KNOWLEDGE_APPROVAL_REQUESTED");
                String candidate = (String) requested.payload().get("candidateId");
                fixture.runs.recover();
                assertEquals("WAITING_INPUT", fixture.first(run).get("status"));
                assertEquals(
                        1, fixture.runs.step(run.id(), "still awaiting owner").version());
                assertThrows(IllegalStateException.class, () -> fixture.runs.resume(run.id()));
                if ("APPROVED".equals(expected)) {
                    fixture.approvals.commit(run.id(), "owner", candidate);
                } else if ("REJECTED".equals(expected)) {
                    fixture.approvals.reject(run.id(), "owner", candidate);
                } else {
                    fixture.db.update(
                            "UPDATE simulation_knowledge_candidate SET created_at=0 WHERE run_id=? AND candidate_id=?",
                            run.id(),
                            candidate);
                }
                fixture.runs.step(run.id(), "approval");
                var resolved = fixture.one(run, "KNOWLEDGE_APPROVAL_RESOLVED");
                assertEquals(expected, resolved.payload().get("decision"));
                assertEquals(candidate, resolved.payload().get("candidateId"));
                assertEquals(requested.simulationTime(), resolved.simulationTime());
                assertEquals(answeredFirst ? 2 : 1, fixture.runs.state(run.id()).simulationTime());
                assertEquals(
                        "APPROVED".equals(expected) ? 2 : 1,
                        fixture.runs.state(run.id()).version());
                assertEquals("COMPLETED", fixture.first(run).get("status"));
                assertTrue(fixture.events(run, "RULE_ACTION_SCHEDULED").isEmpty());
                assertEquals(1, fixture.events(run, "WORLD_STATE_CHANGED").size());
                if (answeredFirst) {
                    var proof = fixture.one(run, "OBJECTIVE_COMPLETION_RECORDED");
                    var completed = fixture.one(run, "RUN_COMPLETED");
                    assertEquals("ANSWERED", completed.payload().get("objectiveStatus"));
                    assertTrue(proof.sequence() < requested.sequence() && resolved.sequence() < completed.sequence());
                    System.out.println("STAGE6_ANSWER_APPROVAL "
                            + Json.write(Map.of(
                                    "run",
                                    run.id(),
                                    "proof",
                                    proof,
                                    "requested",
                                    requested,
                                    "resolved",
                                    resolved,
                                    "completed",
                                    completed)));
                }
            }
        } finally {
            server.stop(0);
        }
    }

    static void checkStaleWorker(ReviewerStage6Scenario fixture) throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var call = new AtomicInteger();
        var staleReply = new AtomicReference<String>();
        server.createContext("/v1/chat/completions", exchange -> {
            try (exchange) {
                String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
                int n = call.getAndIncrement();
                var args = Map.of(
                        "targetId",
                        "A",
                        "expectedVersion",
                        1,
                        "parameters",
                        Map.of(),
                        "reason",
                        "run using the earlier independent query version");
                switch (n) {
                    case 0 -> reply(exchange, n, "reader", Map.of("goal", "Read the current state"));
                    case 1 ->
                        reply(exchange, n, "graph_query", Map.of("tool", "graph_subgraph", "arguments", Map.of()));
                    case 3 ->
                        reply(exchange, n, "operator", Map.of("goal", "Repair A", "allowedActions", List.of("RESET")));
                    case 4 -> reply(exchange, n, "submit_reset", args);
                    case 6 ->
                        reply(
                                exchange,
                                n,
                                "operator",
                                Map.of("goal", "Attempt stale proposal", "allowedActions", List.of("FAIL")));
                    case 7 -> reply(exchange, n, "submit_fail", args);
                    case 8 -> {
                        staleReply.set(body);
                        reply(exchange, n, null, Map.of());
                    }
                    case 2, 5 -> reply(exchange, n, null, Map.of());
                    default -> reply(exchange, n, "generate_response", Map.of("response", REPORT));
                }
            }
        });
        server.start();
        try {
            var model = fixture.models.save(new ModelService.Input(
                    "Reviewer version protocol",
                    "http://127.0.0.1:" + server.getAddress().getPort() + "/v1",
                    "fixture",
                    null,
                    null,
                    0,
                    1024,
                    8,
                    1));
            var world = fixture.world();
            var rule = fixture.request(world, 1, 1, null, List.of("FAIL", "RESET"));
            var run = fixture.run(world, List.of(fixture.publish(world, rule)), false, model.id());
            fixture.fail(run);
            fixture.runs.step(run.id(), "match");
            fixture.runs.step(run.id(), "claim");
            var read = fixture.one(run, "GRAPH_QUERY_RESULT");
            assertEquals(List.of("A"), read.payload().get("scopeIds"));
            var receipt = fixture.one(run, "ACTION_TASK_RECEIPT");
            assertTrue(read.sequence() < receipt.sequence());
            assertEquals(true, receipt.payload().get("accepted"));
            assertEquals("RESET", receipt.payload().get("actionType"));
            String toolFeedback = staleReply.get();
            assertTrue(
                    toolFeedback != null
                            && toolFeedback.contains("expectedVersion")
                            && (toolFeedback.contains("enum")
                                    || toolFeedback.contains("Validation")
                                    || toolFeedback.contains("VERSION_CONFLICT")),
                    () -> toolFeedback);
            assertEquals(2, fixture.runs.state(run.id()).version());
            assertEquals("READY", fixture.status(run, "A"));
            assertEquals("READY", fixture.status(run, "B"));
        } finally {
            server.stop(0);
        }
    }

    private static void reply(HttpExchange exchange, int sequence, String tool, Map<String, ?> arguments)
            throws java.io.IOException {
        var message = tool == null
                ? Map.of("role", "assistant", "content", "Worker finished")
                : Map.of(
                        "role",
                        "assistant",
                        "tool_calls",
                        List.of(Map.of(
                                "id",
                                "review-" + sequence,
                                "type",
                                "function",
                                "function",
                                Map.of("name", tool, "arguments", Json.write(arguments)))));
        byte[] body = Json.write(Map.of(
                        "id",
                        "stage6-loopback",
                        "object",
                        "chat.completion",
                        "model",
                        "fixture",
                        "created",
                        1,
                        "choices",
                        List.of(Map.of(
                                "index",
                                0,
                                "finish_reason",
                                tool == null ? "stop" : "tool_calls",
                                "message",
                                message))))
                .getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(200, body.length);
        exchange.getResponseBody().write(body);
    }

    /** Independent local provider with no external network calls. @author czhcc-trsdsj\codexsandboxoffline */
    @TestConfiguration(proxyBeanMethods = false)
    static class Source {
        @Bean
        KnowledgeGraphProvider reviewerStage6Source() {
            return new MockKnowledgeGraphProvider(
                    PROVIDER,
                    Map.of(
                            QUERY,
                            new ExternalSubgraph(
                                    "reviewer-r1",
                                    "2026-01-01T00:00:00Z",
                                    new ExternalSubgraph.Coverage("point:D", "UNKNOWN", false, false),
                                    List.of(new ExternalSubgraph.ExternalEntity(
                                            "D", "device", "Backup D", Map.of("availability", "READY"))),
                                    List.of())));
        }
    }
}
