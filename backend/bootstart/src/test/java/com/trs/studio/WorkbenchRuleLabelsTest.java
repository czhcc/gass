package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;

import com.trs.simulation.rule.TriggerRule;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Checks that the workbench exposes run-owned frozen rule labels. @author czhcc-trsdsj\codexsandboxoffline */
class WorkbenchRuleLabelsTest extends ReviewerStage6Scenario {
    @Test
    void labelsFollowFrozenRuleRevisionsAndRemainScopedToTheRun() {
        var world = world();
        var firstRule = request(world, 2, 0, null, List.of());
        var id = publish(world, firstRule);
        var parent = run(world, List.of(id), false);

        var renamed = new TriggerRule(
                null,
                0,
                world.id(),
                "Revised device workflow",
                firstRule.scope(),
                firstRule.scopeId(),
                firstRule.enabled(),
                firstRule.priority(),
                firstRule.trigger(),
                firstRule.conditionExpression(),
                firstRule.actions(),
                firstRule.allowedOrigins(),
                firstRule.grant(),
                firstRule.responseType(),
                firstRule.agentRequest());
        rules.save(world, id, renamed);
        rules.publish(world, id);
        var second = run(world, List.of(id), false);
        var child = history.fork(parent.id(), 1, "Rule label history", "rule-labels");
        var unrelated = run(world, List.of(), false);

        var originalLabels = List.of(Map.of("id", id, "revision", 1, "name", firstRule.name()));
        assertEquals(originalLabels, runs.workbench(parent.id()).get("frozenRules"));
        assertEquals(originalLabels, runs.workbench(child.id()).get("frozenRules"));
        assertEquals(
                List.of(Map.of("id", id, "revision", 2, "name", renamed.name())),
                runs.workbench(second.id()).get("frozenRules"));
        assertEquals(List.of(), runs.workbench(unrelated.id()).get("frozenRules"));
    }
}
