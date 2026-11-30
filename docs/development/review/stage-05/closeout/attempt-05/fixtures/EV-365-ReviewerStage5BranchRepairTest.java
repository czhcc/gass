package com.trs.studio;

import java.util.*;
import java.nio.file.*;
import org.junit.jupiter.api.Test;
import com.trs.simulation.common.Json;
import static org.junit.jupiter.api.Assertions.*;

/** Reviews branch ancestry and re-import against separately fixed values and source coordinates. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5BranchRepairTest extends ReviewerStage5Support {
    @Test void beforeAndAfterForkAndReimportPreserveSourceAndValues() throws Exception {
        var root=create();
        var first=ingest(root,"A");
        var object=imported(root);
        transfer(root,"writer",object,"account_a","1.00","authoritative-simulation");
        var change=events(root,"WORLD_STATE_CHANGED").getLast();
        long cut=change.sequence();
        var before=history.fork(root,first.eventSequence(),"before local edit","reference").id();
        var child=history.fork(root,cut,"after local edit","edited").id();
        assertEquals(5000,balance(before,object));
        assertEquals(4900,balance(child,object));
        assertTrue(knowledge.provenance(before,OWNER,object).stream().noneMatch(x->x.origin().equals("SIMULATED")));
        var initialSources=knowledge.provenance(child,OWNER,object);
        var exact=initialSources.stream().filter(x->x.origin().equals("SIMULATED")).findFirst().orElseThrow();
        assertEquals(root,exact.sourceRunId());
        assertEquals(cut,exact.eventSequence());
        assertEquals(change.payload().get("actionRunId"),exact.receiptId());
        assertTrue(exact.fields().contains("properties.balanceMinor"));
        assertEquals(root,initialSources.stream().filter(x->x.origin().equals("EXTERNAL")).findFirst().orElseThrow().sourceRunId());
        transfer(root,"writer",object,"account_a","2.00","future-parent-edit");
        assertEquals(4700,balance(root,object));
        var repeated=ingest(child,"A");
        assertFalse(repeated.changed());
        assertEquals(2,repeated.stateVersion());
        assertEquals(4900,balance(child,object));
        assertTrue(repeated.conflicts().contains(object));
        assertEquals(initialSources,knowledge.provenance(child,OWNER,object));
        transfer(child,"writer",object,"account_a","0.50","child-only-edit");
        var next=events(child,"WORLD_STATE_CHANGED").getLast();
        var grandchild=history.fork(child,next.sequence(),"nested edited snapshot","nested").id();
        var nested=knowledge.provenance(grandchild,OWNER,object);
        var simulated=nested.stream().filter(x->x.origin().equals("SIMULATED")).toList();
        assertEquals(List.of(root,child),simulated.stream().map(x->x.sourceRunId()).toList());
        assertEquals(List.of(cut,next.sequence()),simulated.stream().map(x->x.eventSequence()).toList());
        assertEquals(4850,balance(grandchild,object));
        Files.writeString(Path.of(System.getenv("REVIEWER_REPAIR_OUTPUT"),"branch-reimport.json"),Json.write(Map.of(
            "root",root,"child",child,"beforeMinor",balance(before,object),"nestedMinor",balance(grandchild,object),
            "rootMinor",balance(root,object),"childInheritedMinor",4900,"reimport",repeated,"nestedSources",nested)));
    }
}

