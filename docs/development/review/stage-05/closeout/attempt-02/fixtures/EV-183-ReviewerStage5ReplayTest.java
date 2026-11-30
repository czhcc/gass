package com.trs.studio;

import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Historical checkpoints, frozen provenance and offline behavior. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5ReplayTest extends ReviewerStage5Support {
    @Test void forkUsesHistoricalIdentitySourceAndPermissionsWithoutExternalRead(){
        var run=create();
        long before=runs.events(run,0).getLast().sequence();
        var receipt=ingest(run,"A");
        var id=imported(run);
        int calls=provider.calls.get();
        var earlier=history.fork(run,before,"before import","before").id();
        var later=history.fork(run,receipt.eventSequence(),"after import","after").id();
        assertEquals(0,history.stateAt(run,before).version());
        assertEquals(receipt.stateVersion(),history.stateAt(run,receipt.eventSequence()).version());
        assertEquals(0,runs.state(later).simulationTime());
        assertEquals(0,runs.get(later).step());
        assertTrue(knowledge.provenance(earlier,OWNER,id).isEmpty());
        assertEquals(knowledge.provenance(run,OWNER,id),knowledge.provenance(later,OWNER,id));
        assertEquals(calls,provider.calls.get());
        ingest(run,"USD");
        assertFalse(runs.state(later).entities().stream().anyMatch(e->"USD specimen".equals(e.name())));
        trace("fork snapshots",Map.of("before",runs.state(earlier),"after",runs.state(later),"parent",runs.state(run)));
    }
    @Test void forkRetainsFieldProvenanceForInheritedSimulatedWrite() throws Exception {
        var run=create();
        ingest(run,"A");
        var id=imported(run);
        transfer(run,"writer",id,"account_a","1.00","simulated-edit");
        long changed=events(run,"WORLD_STATE_CHANGED").getLast().sequence();
        var parent=knowledge.provenance(run,OWNER,id);
        assertTrue(parent.stream().anyMatch(p->p.origin().equals("SIMULATED") && p.fields().contains("properties.balanceMinor")));
        var fork=history.fork(run,changed,"inherit simulated balance","after-simulated").id();
        var child=knowledge.provenance(fork,OWNER,id);
        assertEquals(balance(run,id),balance(fork,id));
        trace("field provenance at inherited simulated balance",Map.of("parent",parent,"child",child,"balance",balance(fork,id),"sourceSequence",changed));
        java.nio.file.Files.writeString(java.nio.file.Path.of(System.getenv("REVIEWER_STAGE5_OUTPUT"),"fork-source-difference.json"),
            com.trs.simulation.common.Json.write(Map.of("parentRun",run,"childRun",fork,"parentSources",parent,
                "childSources",child,"sourceSequence",changed,"parentBalance",balance(run,id),"childBalance",balance(fork,id))));
        assertTrue(child.stream().anyMatch(p->p.origin().equals("SIMULATED") && p.fields().contains("properties.balanceMinor")),
            "Fork preserving the simulated balance must preserve its simulated field origin");
    }
}

