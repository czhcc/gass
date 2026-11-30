package com.trs.studio;
import com.trs.simulation.SimulationTypes.Decision;
import java.util.Map;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

/** Checks strict time pause/resume with a decision that has not been durably applied. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage3PauseTest extends ReviewerStage3Support {
    @Test void pausePreventsLateWriteAndResumeContinuesTheUndoneWork() throws Exception {
        var id=run(true,20,null,null);
        schedule(id,"one-note",2,0);
        var entered=new CountDownLatch(1);
        var release=new CountDownLatch(1);
        var calls=new AtomicInteger();
        when(decisions.decide(any(),any())).thenAnswer(call -> {
            if(calls.incrementAndGet()==1){
                entered.countDown();
                assertTrue(release.await(10,TimeUnit.SECONDS));
            }
            return new Decision("MARK_REVIEWED","document_f",Map.of(),"complete original work");
        });
        try(var threads=Executors.newVirtualThreadPerTaskExecutor()){
            var first=threads.submit(()->runs.step(id,"before-pause"));
            try {
                assertTrue(entered.await(10,TimeUnit.SECONDS));
                assertEquals(2,runs.state(id).simulationTime());
                assertEquals("PAUSED",runs.pause(id).status());
            } finally {
                release.countDown();
            }
            assertEquals(0,first.get(10,TimeUnit.SECONDS).version());
        }
        assertEquals(0,runs.state(id).version());
        assertEquals("RUNNING",runs.resume(id).status());
        long deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(5);
        while ("RUNNING".equals(runs.get(id).status()) && System.nanoTime()<deadline) {
            TimeUnit.MILLISECONDS.sleep(20);
        }
        var after=runs.state(id);
        assertEquals(2,after.simulationTime());
        assertEquals(1,after.version(),"resume should apply the unfinished note, recorded calls="+calls.get());
        assertEquals(1,events(id,"SIMULATION_EVENT_CREATED").size());
        assertEquals(1,events(id,"WORLD_STATE_CHANGED").size());
    }
}
