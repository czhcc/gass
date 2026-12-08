package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.evaluation.EvaluationContract;
import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import com.trs.simulation.runtime.BusinessEvaluationService;
import java.math.BigDecimal;
import java.util.List;
import java.util.NoSuchElementException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;

/** Verifies publication, authorized observations and persisted action attribution in GASS. @author czhcc-trsdsj\czhcc */
class Stage7EvaluationIntegrationTest extends ReviewerStage6Scenario {
    @Autowired
    BusinessEvaluationService evaluations;

    @Test
    void freezesRevisionsInNewRunsAndForksWithoutTouchingLegacyRuns() {
        var world = world();
        var legacy = run(world, List.of(), false);
        var type = world.entities().stream()
                .filter(e -> e.id().equals("A"))
                .findFirst()
                .orElseThrow()
                .type();
        var scenario = legacy.scenarioId();
        assertEquals("NOT_CONFIGURED", evaluations.read(legacy.id(), null, null).status());
        assertFalse(evaluations
                .preview(scenario, contract(0, type, "Clarify the other object", "outside", 0))
                .issues()
                .isEmpty());
        assertThrows(
                IllegalArgumentException.class,
                () -> evaluations.confirm(scenario, contract(0, type, "Clarify the other object", "outside", 0)));
        var updated = evaluations
                .confirm(scenario, contract(0, type, "Did the device go down?", "A", 0))
                .contract();
        assertEquals(1, updated.revision());
        assertEquals("MAX", updated.definitions().getFirst().direction());
        var first = runs.create(scenario, updated.revision());
        assertTrue(evaluations
                .read(first.id(), null, 0L)
                .values()
                .getFirst()
                .value()
                .equals(BigDecimal.ZERO));
        fail(first);
        var point = runs.events(first.id(), 0).getLast().sequence();
        var after = evaluations.read(first.id(), point, 1L);
        assertEquals(1, after.values().getFirst().value().intValueExact());
        assertEquals(1, after.values().getFirst().actionDelta().intValueExact());
        assertTrue(after.references().stream().anyMatch(ref -> "ACTION".equals(ref.kind())));
        assertThrows(NoSuchElementException.class, () -> evaluations.read(first.id(), point, 0L));
        var second = evaluations.confirm(scenario, contract(1, type, "Observe after the next clock tick", "A", 1));
        assertThrows(IllegalStateException.class, () -> runs.create(scenario, 1L));
        assertEquals(2, second.contract().definitions().getFirst().revision());
        var fork = history.fork(first.id(), point, "business cut", "business-test-fork");
        assertEquals(1, evaluations.read(fork.id(), null, 1L).contract().revision());
        var newer = runs.create(scenario, 2L);
        assertEquals("NOT_REACHED", evaluations.read(newer.id(), null, 0L).status());
        int count = runs.events(first.id(), 0).size();
        assertEquals(
                0,
                evaluations.read(first.id(), 1L, 0L).values().getFirst().value().intValueExact());
        assertEquals(count, runs.events(first.id(), 0).size());
        assertEquals("NOT_CONFIGURED", evaluations.read(legacy.id(), null, null).status());
    }

    private EvaluationContract contract(long revision, String type, String text, String subject, long tick) {
        return new EvaluationContract(
                revision,
                text,
                "EVOLUTION",
                "SELECTED_OBJECTS",
                List.of(subject),
                List.of(),
                tick,
                List.of(new Definition(
                        "down",
                        0,
                        "Unavailable device",
                        type,
                        "COUNT",
                        "SNAPSHOT",
                        null,
                        null,
                        null,
                        "objects",
                        "status",
                        "FAILED",
                        "UNKNOWN",
                        0,
                        null,
                        "MAX")),
                List.of(new EvaluationContract.Criterion("down", null, "GE", BigDecimal.ONE)),
                "Synthetic simulation");
    }
}
