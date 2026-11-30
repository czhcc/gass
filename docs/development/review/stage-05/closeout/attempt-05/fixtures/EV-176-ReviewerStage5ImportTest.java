package com.trs.studio;

import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessException;
import static org.junit.jupiter.api.Assertions.*;

/** Independent FILL_MISSING, identity, dual-ledger and rollback replay. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5ImportTest extends ReviewerStage5Support {
    @Test void fixedTransferAndTwoImportsKeepEditedBalanceAndDisabledRelationship(){
        var run=create();
        transfer(run,"writer","account_a","account_b","20.00","local-transfer");
        assertEquals(8000,balance(run,"account_a"));
        assertEquals(2000,balance(run,"account_b"));
        var read=query(run,"A");
        assertEquals(1,read.inputVersion());
        var got=knowledge.commit(run,OWNER,read.id());
        assertEquals(2,got.stateVersion());
        assertEquals(4,got.mappingRevision());
        assertEquals(0,got.simulationTime());
        assertEquals(0,runs.get(run).step());
        assertEquals(8000,balance(run,"account_a"));
        assertEquals(2000,balance(run,"account_b"));
        assertEquals(5000,balance(run,imported(run)));
        assertFalse(runs.state(run).relations().stream().filter(e->e.id().equals("transfer_ab")).findFirst().orElseThrow().enabled());
        assertTrue(got.conflicts().containsAll(List.of("account_a","transfer_ab")));
        assertEquals(got,knowledge.commit(run,OWNER,read.id()));
        var repeated=ingest(run,"A");
        assertFalse(repeated.changed());
        assertEquals(2,runs.state(run).version());
        assertEquals(Map.of("CNY",15000L),runs.evaluate(run).get("currentMinorByCurrency"));
        assertEquals(Map.of("CNY",5000L),runs.evaluate(run).get("importDeltaMinorByCurrency"));
        assertEquals(Map.of("CNY",0L),runs.evaluate(run).get("actionDeltaMinorByCurrency"));
        assertEquals(1,events(run,"WORLD_STATE_CHANGED").size());
        assertEquals(2,events(run,"WORLD_EXPANDED").size());
        trace("8000/2000/5000 and disabled edge preserved",Map.of("first",got,"repeated",repeated,"metrics",runs.evaluate(run)));
    }
    @Test void rejectsInvalidBatchAndRollsBackWhenReceiptCannotCommit(){
        var run=create();
        var before=runs.state(run);
        assertThrows(IllegalStateException.class,()->query(run,"bad-type"));
        assertThrows(IllegalArgumentException.class,()->ingest(run,"bad-number"));
        assertThrows(IllegalArgumentException.class,()->ingest(run,"dangling"));
        var candidate=query(run,"A");
        db.execute("CREATE TRIGGER reviewer_failed_import BEFORE INSERT ON simulation_knowledge_import BEGIN SELECT RAISE(ABORT,'review rollback'); END");
        try {assertThrows(DataAccessException.class,()->knowledge.commit(run,OWNER,candidate.id()));}
        finally {db.execute("DROP TRIGGER reviewer_failed_import");}
        assertEquals(before,runs.state(run));
        assertEquals(1,count("SELECT COUNT(*) FROM simulation_snapshot WHERE run_id=?",run));
        assertEquals(0,count("SELECT COUNT(*) FROM simulation_knowledge_import WHERE run_id=?",run));
        assertTrue(events(run,"WORLD_EXPANDED").isEmpty());
        assertEquals(1,knowledge.commit(run,OWNER,candidate.id()).stateVersion());
    }
    @Test void keepsSeparateProviderIdentitiesAndEnforcesTotalLimit(){
        var run=create();
        ingest(run,"A");
        ingest(run,"other-id");
        knowledge.commit(run,OWNER,knowledge.query(run,OWNER,OTHER,q("reference")).id());
        var matches=runs.state(run).entities().stream().filter(e->e.name().equals("Equal name")).toList();
        assertEquals(3,matches.size());
        assertEquals(3,matches.stream().map(e->e.id()).distinct().count());
        var cap=create(bank(),12,1);
        ingest(cap,"A");
        assertThrows(IllegalStateException.class,()->ingest(cap,"USD"));
        assertEquals(1,runs.state(cap).version());
        trace("separate provider/id identity",matches);
    }
}

