package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import org.junit.jupiter.api.Test;

/** Independent permission boundaries for rule-triggered task execution. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage6AuthorityTest extends ReviewerStage6Scenario {
    @Test
    void checks_g_09_observed() {
        var world = world();
        var run = run(world, List.of(publish(world, request(world, 2, 1, null, List.of()))), true);
        fail(run);
        runs.step(run.id(), "match");
        runs.step(run.id(), "reason");
        var readers = runs.tasks(run.id()).stream()
                .filter(task -> "reader".equals(task.agentId()))
                .toList();
        assertEquals(1, readers.size());
        assertFalse(readers.getFirst().result().containsKey("receipt"));
        assertTrue(runs.tasks(run.id()).stream().noneMatch(task -> "operator".equals(task.agentId())));
        assertEquals(1, events(run, "ACTION_ACCEPTED").size());
        assertEquals("READY", status(run, "B"));
    }

    @Test
    void checks_s6_03_observed() throws Exception {
        staleVersion();
        ReviewerStage6ApprovalScenario.checkStaleWorker(this);
    }

    @Test
    void checks_s6_17_observed() {
        readOnlyClaim();
        var world = world();
        var bad = new com.trs.simulation.rule.TriggerRule.AgentRequest(
                "master",
                "Attempt authority expansion",
                List.of("A"),
                List.of("RESET"),
                1L,
                null,
                null,
                java.util.Map.of("unconfigured", List.of("external")));
        var expression = response(world, 1, bad, List.of("A"), List.of("RESET"));
        var rule = publish(world, expression);
        assertThrows(IllegalArgumentException.class, () -> run(world, List.of(rule), true));
    }

    @Test
    void checks_s6_22_observed() {
        reasoningBudget();
        committedActionBudget();
    }
}
