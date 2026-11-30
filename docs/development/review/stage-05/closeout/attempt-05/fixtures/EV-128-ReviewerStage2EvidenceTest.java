package com.trs.studio;
import com.trs.simulation.SimulationTypes.Event;
import com.trs.simulation.evidence.ObjectiveEvidence;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Independent audit identity and objective evidence checks. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage2EvidenceTest {
    @Test void explicitIdentityMatchesAcrossUnrelatedEvents() {
        var meta = Map.<String,Object>of("actionRunId","change-9","runId","r","actorId","actor","commandId","review-command",
            "inputVersion",5,"outputVersion",6,"actionOrigin","AGENT_ACTION","targetId","doc","relatedIds",List.of("doc","owner"));
        var proposal = new HashMap<>(meta);
        proposal.put("action",Map.of("parameters",Map.of("ownerId","owner")));
        var change = new HashMap<>(meta);
        change.put("before",Map.of("version",5,"entities",List.of(Map.of("id","doc","properties",Map.of("reviewed",false)))));
        change.put("after",Map.of("version",6,"entities",List.of(Map.of("id","doc","properties",Map.of("reviewed",true)))));
        var history = List.of(new Event("r",11,"ACTION_PROPOSED",7,"actor",proposal),
                new Event("r",12,"QUERY",7,"actor",Map.of()),new Event("r",13,"ACTION_ACCEPTED",7,"actor",meta),
                new Event("r",14,"QUERY",7,"actor",Map.of()),new Event("r",15,"WORLD_STATE_CHANGED",7,"actor",change));
        var result = ObjectiveEvidence.historicalActions(history,Set.of("doc","owner"),true,Set.of(13L)).get(13L);
        assertEquals("change-9",result.get("actionRunId"));
        assertEquals(Map.of("reviewed",true),result.get("targetPropertiesWritten"));
        assertEquals(Map.of("ownerId","owner"),result.get("parameters"));
        assertTrue(ObjectiveEvidence.historicalActions(history,Set.of("doc"),false,Set.of(13L)).isEmpty());
    }
    @Test void completeSearchWithUnreturnedTiesIsInsufficientForObjective() {
        var result = Map.<String,Object>of("version",6,"pathRanking",Map.of("complete",true,"tiesTruncated",true));
        var event = new Event("r",4,"GRAPH_QUERY_RESULT",7,"actor",Map.of("result",result,"scopeIds",List.of("doc")));
        assertFalse(ObjectiveEvidence.usableForCompletion(event,Set.of("doc"),6,false));
    }
}
