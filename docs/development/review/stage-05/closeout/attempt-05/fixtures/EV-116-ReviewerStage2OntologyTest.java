package com.trs.studio;
import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.action.DeclarativeActionEngine;
import com.trs.simulation.domain.examples.Examples;
import com.trs.simulation.state.OntologyConstraints;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Independent frozen ontology and legacy primitive review. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage2OntologyTest {
    @Test void checksDefaultsRangeExactTypeImmutabilityUnknownAndCardinality() {
        var rules = List.of(new PropertyDefinition("score","INTEGER",true,true,2,"value >= 1 && value <= 3"),
                new PropertyDefinition("label","STRING",true,false,"A","value in ['A','B']"));
        var type = new TypeDefinition("ENTITY","NODE",List.of(),rules,false);
        var relation = new RelationDefinition("LINK",List.of("NODE"),List.of("NODE"),1,1,null,null);
        var a = new Entity("a","NODE","A",Map.of());
        var b = new Entity("b","NODE","B",Map.of());
        var edge = new Relation("ab","a","b","LINK",Map.of(),true,"FACT","review");
        var world = new World("synthetic","Synthetic","fixture",List.of("NODE"),List.of("LINK"),List.of(a,b),
                List.of(edge),0,new Ontology(3,List.of(type),List.of(relation),null));
        var prepared = OntologyConstraints.prepareTemplate(world);
        assertEquals(Map.of("score",2,"label","A"),prepared.entities().getFirst().properties());
        var original = new State("run",0,0,prepared.entities(),prepared.relations());
        var other = original.entities().getLast();
        for (var properties : List.<Map<String,Object>>of(Map.of("score","2","label","A"),Map.of("label","A"),
                Map.of("score",4,"label","A"),Map.of("score",2,"label","C"),Map.of("score",2,"label","B"),
                Map.of("score",2,"label","A","extra",1))) {
            var changed = new Entity("a","NODE","A",properties);
            assertThrows(IllegalArgumentException.class, () -> OntologyConstraints.validateCandidate(prepared,original,
                    new State("run",0,0,List.of(changed,other),List.of(edge))), properties.toString());
        }
        for (var edges : List.of(List.of(edge,edge),List.of(edge,new Relation("ab2","a","b","LINK",Map.of(),true,"FACT","review")),
                List.of(new Relation("ax","a","missing","LINK",Map.of(),true,"FACT","review")))) {
            assertThrows(IllegalArgumentException.class, () -> OntologyConstraints.validateCandidate(prepared,original,
                    new State("run",0,0,original.entities(),edges)));
        }
    }
    @Test void legalLegacyTransferAtTemplateBalanceBoundaryStillExecutes() {
        var world = Examples.bankTransfer();
        var entities = world.entities().stream().map(e -> e.id().equals("account_b")
                ? new Entity(e.id(),e.type(),e.name(),Map.of("currency","CNY","balanceMinor",1_000_000_000_000L)) : e).toList();
        var state = new State("legacy",1,0,entities,world.relations());
        var agent = new AgentDefinition("transfer","Transfer","Review","mock",List.of("TRANSFER"),List.of("account_a","account_b"),5);
        var request = new Decision("TRANSFER","account_b",Map.of("sourceId","account_a","amount","0.01","currency","CNY"),"test","ENTITY");
        var outcome = new DeclarativeActionEngine().execute(world,agent,request,state);
        assertTrue(outcome.accepted(), outcome.code()+" "+outcome.message());
        assertEquals(1_000_000_000_001L, ((Number)outcome.state().entities().stream()
                .filter(e->e.id().equals("account_b")).findFirst().orElseThrow().properties().get("balanceMinor")).longValue());
    }
}
