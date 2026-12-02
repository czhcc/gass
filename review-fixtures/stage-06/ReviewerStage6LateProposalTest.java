package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpServer;
import com.trs.simulation.agent.HierarchyHost;
import com.trs.simulation.common.Json;
import com.trs.simulation.model.ModelService;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CancellationException;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

/** Decisive in-process Action gateway witness for an expired lease. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage6LateProposalTest extends ReviewerStage6Scenario {
    @Test
    void oldSdkGatewayReceivesAndRejectsTheLateProposal() throws Exception {
        var waiting = new CountDownLatch(1);
        var replyAllowed = new CountDownLatch(1);
        var calls = new AtomicInteger();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/chat/completions", exchange -> {
            try (exchange) {
                exchange.getRequestBody().readAllBytes();
                int step = calls.getAndIncrement();
                String tool = "operator";
                Map<String, ?> arguments = Map.of("goal", "Repair A", "allowedActions", List.of("RESET"));
                if (step > 0) {
                    waiting.countDown();
                    if (!replyAllowed.await(12, TimeUnit.SECONDS)) {
                        throw new IllegalStateException("Worker response was not released");
                    }
                    tool = "submit_reset";
                    arguments = Map.of(
                            "targetId",
                            "A",
                            "expectedVersion",
                            1,
                            "parameters",
                            Map.of(),
                            "reason",
                            "Independent late response");
                }
                var toolCall = Map.of(
                        "id",
                        "witness-" + step,
                        "type",
                        "function",
                        "function",
                        Map.of("name", tool, "arguments", Json.write(arguments)));
                byte[] body = Json.write(Map.of(
                                "id",
                                "witness",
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
                                        "tool_calls",
                                        "message",
                                        Map.of("role", "assistant", "tool_calls", List.of(toolCall))))))
                        .getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            }
        });
        server.start();
        try (var workers = Executors.newVirtualThreadPerTaskExecutor()) {
            var model = models.save(new ModelService.Input(
                    "Independent late proposal witness",
                    "http://127.0.0.1:" + server.getAddress().getPort() + "/v1",
                    "fixture",
                    null,
                    null,
                    0,
                    1024,
                    12,
                    1));
            var world = world();
            var run = run(
                    world, List.of(publish(world, request(world, 4, 1, null, List.of("RESET")))), false, model.id());
            fail(run);
            runs.step(run.id(), "enqueue");
            var active = workers.submit(() -> runs.step(run.id(), "claim"));
            try {
                assertTrue(waiting.await(9, TimeUnit.SECONDS));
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
                HierarchyHost expiredHost =
                        ReflectionTestUtils.invokeMethod(runs, "hierarchyHost", run.id(), lease, false);
                assertNotNull(expiredHost);
                var start = runs.state(run.id());
                var startReceipts = events(run, "ACTION_ACCEPTED");
                var startRequest = first(run);
                Long oldLease = db.queryForObject(
                        "SELECT lease_sequence FROM simulation_agent_request WHERE run_id=?", Long.class, run.id());
                assertNotNull(oldLease);
                runs.stop(run.id());
                var proposal = decision("RESET", "A");
                var rejection = assertThrows(
                        CancellationException.class, () -> expiredHost.execute(task, agent, proposal, start.version()));
                assertNull(db.queryForObject(
                        "SELECT lease_sequence FROM simulation_agent_request WHERE run_id=?", Long.class, run.id()));
                assertEquals(start, runs.state(run.id()));
                assertEquals(startReceipts, events(run, "ACTION_ACCEPTED"));
                assertEquals(1, startReceipts.size());
                assertEquals("FAIL", startReceipts.getFirst().payload().get("actionType"));
                assertTrue(events(run, "ACTION_TASK_RECEIPT").isEmpty());
                assertEquals("CANCELLED", first(run).get("status"));
                assertEquals(startRequest.get("requestId"), first(run).get("requestId"));
                System.out.println("STAGE6_LATE_PROPOSAL "
                        + Json.write(Map.of(
                                "run",
                                run.id(),
                                "oldLease",
                                oldLease,
                                "beforeRequest",
                                startRequest,
                                "afterRequest",
                                first(run),
                                "actualRejection",
                                rejection.getClass().getName(),
                                "proposal",
                                proposal,
                                "beforeState",
                                start,
                                "afterState",
                                runs.state(run.id()),
                                "beforeReceipts",
                                startReceipts,
                                "afterReceipts",
                                events(run, "ACTION_ACCEPTED"))));
            } finally {
                replyAllowed.countDown();
            }
            active.get(12, TimeUnit.SECONDS);
        } finally {
            server.stop(0);
        }
    }
}
