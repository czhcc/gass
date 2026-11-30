package com.trs.studio;

import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.evidence.ObjectiveEvidence;
import com.trs.simulation.graph.KnowledgeCoverage;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Provenance, revision scoping, and currency accounting from independent fixed inputs. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5EvidenceTest extends ReviewerStage5Support {
    @Test void cachedGraphResultAndCitationExpireOnNoOpCoverageRevision(){
        var run=create();
        var first=ingest(run,"A");
        var id=imported(run);
        var args=Map.<String,Object>of("entityId",id);
        var v0=new KnowledgeCoverage(run,first.eventSequence());
        var role=reader(run,"writer");
        var old=graph.read(role,runs.state(run),"graph_get_entity",args,v0);
        assertFalse(old.reused());
        assertTrue(graph.read(role,runs.state(run),"graph_get_entity",args,v0).reused());
        assertEquals("UNKNOWN",old.result().get("externalCoverage"));
        var retry=ingest(run,"A");
        assertEquals(first.stateVersion(),retry.stateVersion());
        var v1=new KnowledgeCoverage(run,retry.eventSequence());
        var updated=graph.read(role,runs.state(run),"graph_get_entity",args,v1);
        assertFalse(updated.reused());
        var event=new Event(run,100,"GRAPH_QUERY_RESULT",0,"writer",Map.of("result",old.result(),"scopeIds",old.scopeIds()));
        assertTrue(ObjectiveEvidence.usableForCompletion(event,Set.copyOf(old.scopeIds()),1,false,v0));
        assertFalse(ObjectiveEvidence.usableForCompletion(event,Set.copyOf(old.scopeIds()),1,false,v1));
        var fork=history.fork(run,retry.eventSequence(),"same balances","same-base").id();
        assertTrue(history.compare(run,fork).comparableDataBaseline());
        var before=retry.eventSequence()-1;
        var other=history.fork(run,before,"other dataset","other-base").id();
        assertFalse(history.compare(run,other).comparableDataBaseline());
        trace("cached first revision and fresh second revision",Map.of("old",old,"updated",updated));
    }

    @Test void keepsCurrenciesSeparateAndProvenanceAuditable(){
        var run=create();
        ingest(run,"A");
        var id=imported(run);
        var usd=ingest(run,"USD");
        assertEquals(Map.of("USD",1200L),usd.importedBalanceMinor());
        transfer(run,"writer",id,"account_a","1.00","trade");
        var metrics=runs.evaluate(run);
        assertEquals(Map.of("CNY",15000L,"USD",1200L),metrics.get("currentMinorByCurrency"));
        assertEquals(Map.of("CNY",5000L,"USD",1200L),metrics.get("importDeltaMinorByCurrency"));
        assertEquals(Map.of("CNY",0L,"USD",0L),metrics.get("actionDeltaMinorByCurrency"));
        assertFalse(metrics.containsKey("totalMinor"));
        var proof=knowledge.provenance(run,OWNER,id);
        assertTrue(proof.stream().anyMatch(p->p.origin().equals("EXTERNAL") && "version-42".equals(p.sourceVersion()) &&
            FRESH.equals(p.fetchedAt()) && "C".equals(p.externalId())));
        assertTrue(proof.stream().anyMatch(p->p.origin().equals("SIMULATED") && p.fields().contains("properties.balanceMinor")));
        trace("mixed currencies and field sources",Map.of("metrics",metrics,"provenance",proof));
    }
}

