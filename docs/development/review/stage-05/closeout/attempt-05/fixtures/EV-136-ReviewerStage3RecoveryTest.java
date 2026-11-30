package com.trs.studio;
import com.trs.simulation.SimulationTypes.Decision;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessException;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

/** Independent durability and historical queue assertions. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage3RecoveryTest extends ReviewerStage3Support {
    @Test void recoversDeliveryTransactionAndForksCorrectClockAndPendingQueue() {
        var id=run(true,8,null,null);
        schedule(id,"early",4,0);
        long forkAt=runs.events(id,0).getLast().sequence();
        schedule(id,"later",75,0);
        jdbc.execute("CREATE TRIGGER review_delivery_fault BEFORE INSERT ON simulation_event "+
                     "WHEN NEW.event_type='SIMULATION_EVENT_CREATED' BEGIN SELECT RAISE(ABORT,'review delivery'); END");
        try {
            assertThrows(DataAccessException.class,()->runs.step(id,"retry-delivery"));
        } finally {
            jdbc.execute("DROP TRIGGER review_delivery_fault");
        }
        assertEquals(0,runs.state(id).simulationTime());
        assertTrue(events(id,"SIMULATION_EVENT_CREATED").isEmpty());
        runs.recover();
        assertEquals(4,runs.step(id,"retry-delivery").simulationTime());
        assertEquals(1,events(id,"SIMULATION_EVENT_CREATED").size());
        var first=runs.events(id,0).getLast().sequence();
        assertEquals(0,history.stateAt(id,forkAt).simulationTime());
        assertEquals(4,history.stateAt(id,first).simulationTime());
        assertEquals(history.stateAt(id,forkAt).version(),history.stateAt(id,first).version());
        var child=history.fork(id,forkAt,"before later input","review-child");
        assertEquals(4,runs.step(child.id(),"branch").simulationTime());
        assertEquals(List.of("early"),events(child.id(),"SIMULATION_EVENT_CREATED").stream()
                .map(e->e.payload().get("scheduledEventId")).toList());
        assertEquals(4,runs.state(id).simulationTime());
    }

    @Test void replaysInterruptedReasoningWhenDeliveryAndStepKeyHaveAlreadyCommitted() {
        var id=run(true,8,null,null);
        schedule(id,"review-note",2,0);
        when(decisions.decide(any(),any())).thenReturn(new Decision("MARK_REVIEWED","document_f",Map.of(),"apply note"));
        jdbc.execute("CREATE TRIGGER review_begin_fault BEFORE INSERT ON simulation_event "+
            "WHEN NEW.event_type='REASONING_ROUND_STARTED' BEGIN SELECT RAISE(ABORT,'review after delivery'); END");
        try {
            assertThrows(DataAccessException.class,()->runs.step(id,"recover-same-key"));
        } finally {
            jdbc.execute("DROP TRIGGER review_begin_fault");
        }
        assertEquals(2,runs.state(id).simulationTime());
        assertEquals(1,events(id,"SIMULATION_EVENT_CREATED").size());
        assertEquals(0,runs.state(id).version());
        runs.recover();
        var retried=runs.step(id,"recover-same-key");
        assertEquals(1,retried.version(),"recovery must finish the interrupted reasoning exactly once");
        assertEquals(1,events(id,"WORLD_STATE_CHANGED").size());
        assertEquals(1,events(id,"SIMULATION_EVENT_CREATED").size());
    }
}
