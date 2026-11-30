package com.trs.studio;

import com.trs.simulation.common.Json;
import com.trs.simulation.rule.RuleEvaluation;
import com.trs.simulation.rule.TriggerRule;
import com.trs.simulation.action.expression.CelExpressions;
import com.trs.simulation.SimulationTypes.State;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Checks authored rules against explicit runtime and configuration constraints. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage4RuleSafetyTest extends ReviewerStage4Support {
    @Test void noOpAndRejectedActionDoNotAdvanceVersionOrQueueMoreWork() {
        var id=full(fixture(false,true,false,false,0));
        act(id,"first","FAIL_DEVICE","A",0);
        act(id,"repeat-no-op","FAIL_DEVICE","A",1);
        act(id,"invalid-type","FAIL_DEVICE","B",1);
        assertEquals(1,runs.state(id).version());
        assertEquals(1,events(id,"WORLD_STATE_CHANGED").size());
        assertEquals(1,events(id,"DOMAIN_EVENT_SCHEDULED").size());
        assertEquals(1,events(id,"ACTION_REJECTED").size());
        assertEquals(2,events(id,"ACTION_ACCEPTED").size());
        assertEquals(3,count("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND origin='USER_INTERVENTION'",id));
    }

    @Test void beforeExecutionRechecksBackupAndKeepsParentAction() {
        var id=full(fixture(false,true,false,false,0));
        act(id,"first","FAIL_DEVICE","A",0);
        runs.step(id,"match");
        assertEquals(1,events(id,"RULE_ACTION_SCHEDULED").size());
        act(id,"new-backup","INSTALL_BACKUP","B",1);
        drain(id);
        assertEquals(2,runs.state(id).version());
        assertEquals("FAILED",status(id,"A"));
        assertEquals("AVAILABLE",status(id,"B"));
        assertEquals(1,auto(id,"ACTION_REJECTED").size());
        assertEquals(1,auto(id,"ACTION_REJECTED").getFirst().simulationTime());
        assertEquals(1,count("SELECT COUNT(*) FROM simulation_scheduled_event WHERE run_id=? AND auto_action=1 AND work_status='FAILED'",id));
        trace(id,"negative precondition with persisted parent");
    }

    @Test void validationAndPureEvaluationEnforceDeclaredTypesBudgetsAndRange() {
        var w=fixture(false,true,false,false,0);
        for(var sample:List.of(
            rule(w,"non-rule variable","DEVICE","SYSTEM","SYSTEM_UNAVAILABLE","params.bound==true","'B'","1",List.of("A","B"),true,null),
            rule(w,"negative delay","DEVICE","SYSTEM","SYSTEM_UNAVAILABLE","true","'B'","-1",List.of("A","B"),true,null),
            rule(w,"unknown target","DEVICE","UNKNOWN","SYSTEM_UNAVAILABLE","true","'B'","1",List.of("A","B"),true,null),
            rule(w,"unsupported action","DEVICE","DEVICE","SYSTEM_UNAVAILABLE","true","'A'","1",List.of("A","B"),true,null)))
            assertThrows(IllegalArgumentException.class,()->catalog.validate(w,sample),sample.name());
        var syntax=assertThrows(IllegalArgumentException.class,()->CelExpressions.validateRule("(".repeat(3000),true));
        assertTrue(syntax.getMessage().contains("2048"));
        var budget=assertThrows(IllegalArgumentException.class,()->CelExpressions.evaluateRule("true",Map.of("event","x".repeat(250001))));
        assertTrue(budget.getMessage().contains("budget"));
        var lower=rule(w,"dynamic negative","DEVICE","SYSTEM","SYSTEM_UNAVAILABLE","true","'B'","0-1",List.of("A","B"),true,null);
        assertThrows(IllegalArgumentException.class,()->RuleEvaluation.preview(lower,new State("review",0,0,w.entities(),w.relations()),Map.of("objectId","A")));
        var hidden=rule(w,"outside scope","DEVICE","PROCESS","PAUSE_PROCESS","true","'E'","1",List.of("A","B","C"),true,null);
        var id=run(w,List.of(publish(w,hidden)),90,500,null);
        act(id,"change","FAIL_DEVICE","A",0);
        drain(id);
        assertEquals(1,runs.state(id).version());
        assertEquals("RUNNING",status(id,"E"));
        assertTrue(events(id,"RULE_MATCH_RECORDED").stream().anyMatch(e->"RULE_EVALUATION_FAILED".equals(e.payload().get("code"))));
        assertTrue(events(id,"RULE_ACTION_SCHEDULED").isEmpty());
    }

    @Test void initializationReplayAndImportedSourceDoNotPropagate() {
        var initialized=full(fixture(false,true,false,true,0));
        drain(initialized);
        assertEquals(0,runs.state(initialized).version());
        assertTrue(events(initialized,"RULE_ACTION_SCHEDULED").isEmpty());
        var id=full(fixture(false,true,false,false,0));
        act(id,"seed","FAIL_DEVICE","A",0);
        var historyPoint=events(id,"WORLD_STATE_CHANGED").getFirst().sequence();
        var before=runs.events(id,0);
        history.stateAt(id,historyPoint);
        assertEquals(before,runs.events(id,0));
        // A synthetic source classification models a future import without invoking an import subsystem.
        jdbc.update("UPDATE simulation_event SET payload_json=JSON_SET(payload_json,'$.actionOrigin','EXTERNAL_IMPORT') WHERE run_id=? AND sequence_no=?",id,historyPoint);
        drain(id);
        assertEquals(1,runs.state(id).version());
        assertTrue(events(id,"RULE_ACTION_SCHEDULED").isEmpty());
        assertTrue(events(id,"RULE_MATCH_RECORDED").stream().anyMatch(e->"ORIGIN_FILTERED".equals(e.payload().get("code"))));
        trace(id,"fixture source filter");
    }

    @Test void equivalentNumericRelationPropertyIsNotAStateChange() {
        var w=fixture(false,true,false,false,0);
        var a=new com.trs.simulation.SimulationTypes.Relation("weight","B","A","DEPENDS_ON",Map.of("weight",1),true,"FACT","review");
        var b=new com.trs.simulation.SimulationTypes.Relation("weight","B","A","DEPENDS_ON",Map.of("weight",1.0),true,"FACT","review");
        assertTrue(com.trs.simulation.state.StateDiff.between(new State("review",0,0,w.entities(),List.of(a)),
            new State("review",0,0,w.entities(),List.of(b))).isEmpty());
    }
}
