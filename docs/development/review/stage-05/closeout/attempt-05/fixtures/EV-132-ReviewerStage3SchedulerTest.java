package com.trs.studio;
import com.trs.simulation.SimulationTypes.Decision;
import org.junit.jupiter.api.Test;
import java.util.*;
import java.util.concurrent.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

/** Exercises exact time, deterministic priority/age and work limits. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage3SchedulerTest extends ReviewerStage3Support {
    @Test void drainsSameTimeAndJumpsWithoutEmptyRounds() throws Exception {
        var id=run(true,20,null,null);
        schedule(id,"start",2,0);
        var keys=new ArrayList<String>();
        for(int n=0;n<15;n++){
            String next="non-lex-"+(23-n);
            keys.add(next);
            schedule(id,next,5,n==7 ? 3 : 0);
        }
        var favored=keys.remove(7);
        keys.addFirst(favored);
        schedule(id,"last",100,0);
        assertEquals(2,runs.step(id,"review-first").simulationTime());
        assertEquals(5,runs.step(id,"review-batch").simulationTime());
        assertEquals(keys,events(id,"SIMULATION_EVENT_CREATED").stream().filter(e->e.simulationTime()==5)
            .map(e->e.payload().get("scheduledEventId")).toList());
        assertTrue(events(id,"SIMULATION_EVENT_CREATED").stream().allMatch(e->
            e.simulationTime()==((Number)e.payload().get("dueTime")).longValue()));
        assertEquals(100,runs.step(id,"review-last").simulationTime());
        assertEquals(List.of(2L,5L,100L),events(id,"SIMULATION_CLOCK_ADVANCED").stream().map(e->e.simulationTime()).toList());
        assertEquals(3,runs.get(id).step());
        assertEquals(0,runs.state(id).version());
    }
    @Test void clockIsUnaffectedByInFlightModelAndStopCancelsItsCommit() throws Exception {
        var id=run(true,20,null,null);
        schedule(id,"current",2,0);
        schedule(id,"future",100,0);
        var entered=new CountDownLatch(1);
        var proceed=new CountDownLatch(1);
        when(decisions.decide(any(),any())).thenAnswer(call->{
            entered.countDown();
            assertTrue(proceed.await(10,TimeUnit.SECONDS));
            return new Decision("MARK_REVIEWED","document_f",Map.of(),"late decision");
        });
        try(var exec=Executors.newVirtualThreadPerTaskExecutor()){
            var pending=exec.submit(()->runs.step(id,"start-blocked"));
            try {
                assertTrue(entered.await(10,TimeUnit.SECONDS));
                assertEquals(2,runs.state(id).simulationTime());
                runs.stop(id);
            } finally {
                proceed.countDown();
            }
            assertEquals(2,pending.get(10,TimeUnit.SECONDS).simulationTime());
        }
        assertEquals(0,runs.state(id).version());
        assertEquals("USER_STOPPED",runs.get(id).terminationReason());
        assertEquals("CANCELLED",jdbc.queryForObject("SELECT work_status FROM simulation_scheduled_event WHERE run_id=? AND event_id='future'",String.class,id));
    }
    @Test void workBudgetStopsAtSameTimeAndLegacyStillUsesRounds() {
        var strict=run(true,1,null,null);
        schedule(strict,"alpha",7,0);
        schedule(strict,"beta",7,0);
        assertEquals(7,runs.step(strict,"budget").simulationTime());
        assertEquals("MAX_WORK_PER_TIME",runs.get(strict).terminationReason());
        assertEquals(1,events(strict,"SIMULATION_EVENT_CREATED").size());
        assertEquals("PENDING",jdbc.queryForObject("SELECT work_status FROM simulation_scheduled_event WHERE run_id=? AND event_id='beta'",String.class,strict));
        var legacy=run(false,1,null,null);
        runs.inject(legacy,"old",new com.trs.simulation.SimulationTypes.ScheduledInput("USER_NOTE","document_f",3,Map.of()));
        assertEquals(1,runs.step(legacy,"legacy-one").simulationTime());
        assertTrue(events(legacy,"SIMULATION_EVENT_CREATED").isEmpty());
    }
}
