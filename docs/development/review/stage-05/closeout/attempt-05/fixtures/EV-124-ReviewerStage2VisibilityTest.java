package com.trs.studio;
import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.evidence.ObjectiveEvidence;
import com.trs.simulation.graph.RunGraphReadService;
import com.trs.simulation.state.VisibilityPolicy;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Independent review of task scopes, cache isolation, and legacy citations. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage2VisibilityTest {
    @Test void explicitTaskScopeDoesNotReintroduceDerivedTransaction() {
        var state = new State("run",1,2,List.of(new Entity("debit","BANK_ACCOUNT","Debit",Map.of()),
                new Entity("credit","BANK_ACCOUNT","Credit",Map.of()),
                new Entity("tx","TRANSACTION","Receipt",Map.of("sourceId","debit","targetId","credit","amountMinor",42))),List.of());
        var agent = new AgentDefinition("q","Query","Observe","mock",List.of(),List.of("debit","credit"),3,
                new AgentRuntime("QUERY","query","Query",List.of("graph_get_entity")));
        var reads = new RunGraphReadService();
        var args = Map.<String,Object>of("entityId","tx");
        assertFalse(reads.read(agent,state,"graph_get_entity",args).reused());
        var narrowed = VisibilityPolicy.restrict(agent,List.of("debit","credit"));
        assertThrows(IllegalArgumentException.class, () -> reads.read(narrowed,state,"graph_get_entity",args),
                "the explicit task scope lists both account IDs but excludes the transaction");
    }
    @Test void unknownHistoricalScopeAndHiddenNestedReferencesStayRestricted() {
        var event = new Event("r",2,"GRAPH_QUERY_RESULT",1,"q",Map.of("result",Map.of("version",4)));
        assertFalse(ObjectiveEvidence.usableForCompletion(event, Set.of("allowed"),4,false));
        assertTrue(ObjectiveEvidence.usableForCompletion(event, Set.of("allowed","other"),4,true));
        var state = new State("r",1,4,List.of(new Entity("allowed","OBJECT","Visible",
                Map.of("nested",List.of(Map.of("secret","other")),"retained",1)),new Entity("other","OBJECT","Hidden",Map.of())),List.of());
        var projected = VisibilityPolicy.project(state,Set.of("allowed"));
        assertEquals(Map.of("retained",1),projected.entities().getFirst().properties());
    }
}
