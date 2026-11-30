package com.trs.studio;

import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.state.VisibilityPolicy;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Independent authorization and dynamic-scope reconciliation through the normal runtime. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5AuthorityTest extends ReviewerStage5Support {
    @Test void frozenReadWriteAndExplicitTaskIntersectionAgree(){
        var run=create();
        var receipt=ingest(run,"A");
        var id=imported(run);
        var state=runs.state(run);
        var reader=reader(run,"reader");
        var writer=reader(run,"writer");
        var other=reader(run,"other");
        var args=Map.<String,Object>of("entityId",id);
        assertTrue(graph.read(reader,state,"graph_get_entity",args).scopeIds().contains(id));
        assertThrows(IllegalArgumentException.class,()->graph.read(other,state,"graph_get_entity",args));
        var narrow=VisibilityPolicy.delegated(reader,writer,new TaskRequest("Only A",List.of("account_a"),List.of(),null));
        assertEquals(Set.of("account_a"),VisibilityPolicy.readableIds(narrow,state));
        assertThrows(IllegalArgumentException.class,()->graph.read(narrow,state,"graph_get_entity",args));
        var caps=runs.actionCapabilities(run).agents().stream().filter(x->x.agentId().equals("reader")).findFirst().orElseThrow();
        assertTrue(caps.capabilities().stream().noneMatch(x->id.equals(x.targetId())));
        assertEquals(1,transfer(run,"reader","account_a",id,"1.00","blocked-reader").version());
        assertEquals("ACTION_TARGET_READ_ONLY",events(run,"ACTION_REJECTED").getLast().payload().get("code"));
        assertEquals(2,transfer(run,"writer",id,"account_a","1.00","authorized-writer").version());
        assertEquals(4900,balance(run,id));
        var tx=runs.state(run).entities().stream().filter(x->x.type().equals("TRANSACTION")).findFirst().orElseThrow().id();
        assertFalse(VisibilityPolicy.readableIds(narrow,runs.state(run)).contains(tx));
        assertFalse(VisibilityPolicy.readableIds(other,runs.state(run)).contains(tx));
        assertThrows(IllegalArgumentException.class,()->knowledge.provenance(run,"other",id));
        trace("authority intersection and action outcomes",Map.of("grant",receipt,"refusals",events(run,"ACTION_REJECTED"),
            "permitted",events(run,"ACTION_ACCEPTED")));
    }

    @Test void revokePersistsAcrossNoOpReimportAndHistoryKeepsEarlierScope(){
        var run=create();
        var receipt=ingest(run,"A");
        var id=imported(run);
        var atGrant=history.fork(run,receipt.eventSequence(),"before revoke","before").id();
        long seq=knowledge.revoke(run,OWNER,"writer",id);
        assertEquals(seq,knowledge.revoke(run,OWNER,"writer",id));
        assertEquals(1,runs.state(run).version());
        assertFalse(VisibilityPolicy.readableIds(reader(run,"writer"),runs.state(run)).contains(id));
        assertTrue(VisibilityPolicy.readableIds(reader(atGrant,"writer"),runs.state(atGrant)).contains(id));
        assertFalse(ingest(run,"A").changed());
        assertFalse(VisibilityPolicy.readableIds(reader(run,"writer"),runs.state(run)).contains(id));
        trace("persistent revocation",events(run,"EXTERNAL_GRANT_REVOKED"));
    }

    @Test void workerUsesApprovalWithoutWideningAnExplicitTaskScope(){
        var run=create();
        var narrowed=com.trs.simulation.runtime.ReviewerStage5TaskProbe.query(knowledge,run,"narrow",true,SOURCE,FIXED);
        assertEquals(List.of("A"),narrowed.batch().entities().stream().map(e->e.externalId()).toList());
        var proposal=com.trs.simulation.runtime.ReviewerStage5TaskProbe.query(knowledge,run,"open",false,SOURCE,FIXED);
        assertEquals(List.of("A","C"),proposal.batch().entities().stream().map(e->e.externalId()).toList());
        assertThrows(IllegalArgumentException.class,()->knowledge.commit(run,OWNER,proposal.id()));
        assertThrows(IllegalArgumentException.class,()->com.trs.simulation.runtime.ReviewerStage5TaskProbe.request(
            knowledge,run,"another",false,proposal.id()));
        com.trs.simulation.runtime.ReviewerStage5TaskProbe.request(knowledge,run,"open",false,proposal.id());
        assertEquals(0,runs.step(run,"waiting").version());
        assertEquals(0,runs.state(run).simulationTime());
        assertEquals(proposal,knowledge.inspect(run,OWNER,proposal.id()));
        var approved=knowledge.commit(run,OWNER,proposal.id());
        assertEquals(1,approved.stateVersion());
        assertTrue(VisibilityPolicy.readableIds(reader(run,"reader"),runs.state(run)).contains(imported(run)));
        trace("approved task scope and audit",Map.of("proposal",proposal,"receipt",approved,"approvalWait",events(run,"EXTERNAL_IMPORT_REQUESTED")));
    }
}
