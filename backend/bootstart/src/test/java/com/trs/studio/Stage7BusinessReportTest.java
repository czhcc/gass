package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.runtime.BusinessReportService;
import java.util.List;
import java.util.NoSuchElementException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;

/** Checks report facts against frozen history and committed receipts. @author czhcc-trsdsj\czhcc */
class Stage7BusinessReportTest extends ReviewerStage6Scenario {
    @Autowired
    BusinessReportService reports;

    @Test
    void separatesCommittedEffectsFromActionsAndKeepsTheHistoricalReportReadOnly() {
        var run = run(world(), List.of(), false);
        var initial = reports.read(run.id(), 1L, null);
        fail(run);
        var journal = runs.events(run.id(), 0);
        var current = reports.read(run.id(), null, 1L);
        var accepted = current.facts().stream()
                .filter(f -> "ACTION_ACCEPTED".equals(f.kind()))
                .findFirst()
                .orElseThrow();
        var effect = current.facts().stream()
                .filter(f -> "STATE_CHANGE".equals(f.kind()))
                .findFirst()
                .orElseThrow();
        assertEquals(accepted.point(), effect.receipt());
        assertEquals("A", accepted.objects().getFirst().id());
        assertEquals(1, effect.point().version());
        assertTrue(effect.changes().stream().anyMatch(c -> "FAILED".equals(c.after())));
        assertTrue(initial.facts().isEmpty());
        assertEquals(initial, reports.read(run.id(), 1L, null));
        assertEquals(journal, runs.events(run.id(), 0));
        assertThrows(NoSuchElementException.class, () -> reports.read(run.id(), 1L, 1L));
    }

    @Test
    void forkReportNeverFillsItsPastWithAParentFutureAction() {
        var run = run(world(), List.of(), false);
        long cut = runs.events(run.id(), 0).getLast().sequence();
        var child = history.fork(run.id(), cut, "Quiet alternative", "report-child");
        fail(run);
        var report = reports.read(child.id(), null, null);
        assertEquals(cut, report.cut().sequence());
        assertEquals(run.id(), report.cut().parent());
        assertFalse(report.facts().stream().anyMatch(f -> "ACTION_ACCEPTED".equals(f.kind())));
        assertTrue(report.followups().isEmpty());
        assertEquals("NOT_CONFIGURED", report.evaluation().status());
    }
}
