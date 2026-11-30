package com.trs.studio;

import com.trs.simulation.knowledge.KnowledgeGraphProvider.*;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Independent structured read, receipt binding, quotas and unlocked I/O. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5ProviderTest extends ReviewerStage5Support {
    @Test void fixedReadDoesNotChangeGraphAndDescribesIncompleteAndEmptyScopes(){
        var run=create();
        var before=runs.state(run);
        var suggestion=knowledge.query(run,OWNER,SOURCE,FIXED);
        assertEquals(List.of("A","C"),suggestion.batch().entities().stream().map(e->e.externalId()).toList());
        assertEquals("PARTIAL",suggestion.batch().coverage().completeness());
        assertTrue(suggestion.batch().coverage().truncated());
        assertTrue(suggestion.batch().coverage().hasMore());
        var noData=query(run,"empty");
        assertEquals("COMPLETE",noData.batch().coverage().completeness());
        assertTrue(noData.batch().entities().isEmpty());
        assertEquals("UNKNOWN",query(run,"unknown").batch().coverage().completeness());
        assertEquals(before,runs.state(run));
        assertEquals(0,runs.get(run).step());
        assertTrue(events(run,"WORLD_EXPANDED").isEmpty());
        assertEquals(3,events(run,"EXTERNAL_GRAPH_QUERY").size());
        assertEquals(0,count("SELECT COUNT(*) FROM simulation_knowledge_import WHERE run_id=?",run));
        trace("same graph before and after three scoped reads",events(run,"EXTERNAL_GRAPH_QUERY"));
    }
    @Test void candidateIsBoundToRunOwnerAndExpiry(){
        var run=create();
        var receipt=query(run,"A");
        var fork=history.fork(run,runs.events(run,0).getLast().sequence(),"isolated stub","fork").id();
        assertThrows(IllegalArgumentException.class,()->knowledge.commit(fork,OWNER,receipt.id()));
        assertThrows(IllegalArgumentException.class,()->knowledge.commit(run,"other",receipt.id()));
        db.update("UPDATE simulation_knowledge_candidate SET created_at=0 WHERE run_id=? AND candidate_id=?",run,receipt.id());
        assertThrows(IllegalStateException.class,()->knowledge.commit(run,OWNER,receipt.id()));
        assertEquals(0,runs.state(run).version());
        assertEquals(0,runs.state(fork).version());
    }
    @Test void reservesBoundedCallsAndRefusesExcessiveResult(){
        var run=create(bank(),2,10);
        var calls=provider.calls.get();
        assertThrows(IllegalArgumentException.class,()->knowledge.query(run,OWNER,SOURCE,new Query(Operation.EXPAND,"A",3,6)));
        assertEquals(calls,provider.calls.get());
        assertThrows(IllegalStateException.class,()->knowledge.query(run,OWNER,SOURCE,new Query(Operation.SEARCH,"excess",0,1)));
        query(run,"empty");
        assertThrows(IllegalStateException.class,()->query(run,"A"));
        assertEquals(calls+2,provider.calls.get());
        assertEquals(0,runs.state(run).version());
    }
    @Test void otherWriteCompletesWhileExternalIoWaitsAndInvalidatesResult() throws Exception {
        var run=create();
        var old=runs.state(run);
        provider.entered=new CountDownLatch(1);
        provider.proceed=new CountDownLatch(1);
        try(var workers=Executors.newVirtualThreadPerTaskExecutor()){
            var waiting=workers.submit(()->query(run,"blocked"));
            try {
                assertTrue(provider.entered.await(5,TimeUnit.SECONDS));
                var change=workers.submit(()->transfer(run,"writer","account_a","account_b","20.00","concurrent-write"));
                assertEquals(1,change.get(5,TimeUnit.SECONDS).version());
            } finally {provider.proceed.countDown();}
            assertThrows(ExecutionException.class,()->waiting.get(5,TimeUnit.SECONDS));
        }
        assertEquals(old.simulationTime(),runs.state(run).simulationTime());
        assertEquals(8000,balance(run,"account_a"));
        assertEquals(1,runs.state(run).version());
        assertThrows(IllegalStateException.class,()->query(run,"offline"));
        assertEquals(0,count("SELECT COUNT(*) FROM simulation_knowledge_import WHERE run_id=?",run));
        trace("independent write during external I/O",events(run,"EXTERNAL_GRAPH_QUERY"));
    }
}

