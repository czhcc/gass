package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.common.Json;
import java.util.List;
import java.util.Map;
import java.util.NoSuchElementException;
import org.junit.jupiter.api.Test;

/** Checks the evidence endpoint against stored event, authorization and snapshot boundaries. @author czhcc-trsdsj\czhcc */
class Stage61GraphEvidenceTest extends ReviewerStage6Scenario {
    @Test
    void usesTheHistoricalAuthorizedSnapshotAndRejectsForeignFutureAndForgedEvidence() {
        var parent = run(world(), List.of(), false);
        long query = record(parent.id(), "GRAPH_QUERY_RESULT", query(Map.of("version", 0, "path", List.of("A"))));
        var child = history.fork(parent.id(), query, "Evidence cut", "evidence-cut");
        long future = record(parent.id(), "GRAPH_QUERY_RESULT", query(Map.of("version", 0, "path", List.of("A"))));
        var other = run(world(), List.of(), false);

        var originalEvents = runs.events(parent.id(), 0);
        var view = runs.graphEvidence(child.id(), parent.id(), query, 0L);
        assertEquals("PATH", view.type().name());
        assertEquals(parent.id(), view.snapshot().runId());
        assertEquals(0, view.stateVersion());
        assertEquals(List.of("A"), view.paths().getFirst().nodeIds());
        assertTrue(view.historical());
        assertEquals(originalEvents, runs.events(parent.id(), 0));
        assertThrows(NoSuchElementException.class, () -> runs.graphEvidence(child.id(), parent.id(), future, null));
        assertThrows(NoSuchElementException.class, () -> runs.graphEvidence(other.id(), parent.id(), query, null));
        assertThrows(NoSuchElementException.class, () -> runs.graphEvidence(parent.id(), parent.id(), query, 12L));
        long forged = record(parent.id(), "GRAPH_QUERY_RESULT", query(Map.of("version", 3, "path", List.of("A"))));
        assertThrows(NoSuchElementException.class, () -> runs.graphEvidence(parent.id(), parent.id(), forged, null));
        long outsideScope =
                record(parent.id(), "GRAPH_QUERY_RESULT", query(Map.of("version", 0, "path", List.of("A", "B"))));
        assertThrows(
                NoSuchElementException.class, () -> runs.graphEvidence(parent.id(), parent.id(), outsideScope, null));
        long hidden =
                record(parent.id(), "GRAPH_QUERY_RESULT", query(Map.of("version", 0, "path", List.of("unrecorded"))));
        assertThrows(NoSuchElementException.class, () -> runs.graphEvidence(parent.id(), parent.id(), hidden, null));
    }

    @Test
    void rendersRecordedStateChangesAndLinksWithoutInventingGraphEdges() {
        var run = run(world(), List.of(), false);
        long original = record(run.id(), "GRAPH_QUERY_RESULT", query(Map.of("version", 0, "path", List.of("A"))));
        fail(run);
        var earlier = runs.graphEvidence(run.id(), run.id(), original, 0L);
        assertTrue(earlier.historical());
        assertEquals(0, earlier.snapshot().version());
        var change = runs.events(run.id(), 0).stream()
                .filter(event -> event.eventType().equals("WORLD_STATE_CHANGED"))
                .findFirst()
                .orElseThrow();
        var changeView = runs.graphEvidence(run.id(), run.id(), change.sequence(), 1L);
        assertEquals("STATE_CHANGE", changeView.type().name());
        assertEquals(List.of("A"), changeView.entityIds());
        assertTrue(changeView.relationIds().isEmpty());
        var accepted = runs.events(run.id(), 0).stream()
                .filter(event -> event.eventType().equals("ACTION_ACCEPTED"))
                .findFirst()
                .orElseThrow();
        var trace = runs.graphEvidence(run.id(), run.id(), accepted.sequence(), null);
        assertEquals("CAUSAL_CHAIN", trace.type().name());
        assertFalse(trace.causalLinks().isEmpty());
        assertTrue(trace.relationIds().isEmpty());
    }

    private Map<String, Object> query(Map<String, Object> result) {
        return Map.of(
                "scopeIds",
                List.of("A"),
                "tool",
                "graph_path",
                "effectiveArguments",
                Map.of("from", "A", "to", "A", "rankByType", ""),
                "result",
                result);
    }

    private long record(String run, String type, Map<String, Object> payload) {
        long next = runs.events(run, 0).getLast().sequence() + 1;
        db.update(
                "INSERT INTO simulation_event (run_id,sequence_no,event_type,simulation_time,agent_id,payload_json) "
                        + "VALUES (?,?,?,0,?,?)",
                run,
                next,
                type,
                "master",
                Json.write(payload));
        return next;
    }
}
