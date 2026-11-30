package com.trs.studio;

import com.trs.simulation.SimulationTypes.Event;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessException;
import static org.junit.jupiter.api.Assertions.*;

/** Exercises real queue transactions, independent snapshots and bounded propagation. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage4RecoveryTest extends ReviewerStage4Support {
    void fault(String type,Runnable step) {
        jdbc.execute("CREATE TRIGGER review_rule_fault BEFORE INSERT ON simulation_event WHEN NEW.event_type='"+type+
            "' BEGIN SELECT RAISE(ABORT,'review rule rollback'); END");
        try {assertThrows(DataAccessException.class,step::run);}
        finally {jdbc.execute("DROP TRIGGER review_rule_fault");}
    }

    @Test void failuresRollbackMatchAndAutomaticCommitThenExactRedeliveryIsIdempotent() {
        var id=full(fixture(false,true,false,false,0));
        act(id,"parent","FAIL_DEVICE","A",0);
        for(var boundary:List.of("RULE_ACTION_SCHEDULED","DOMAIN_EVENT_PROCESSED")){
            fault(boundary,()->runs.step(id,"match-retry"));
            assertEquals(1,runs.state(id).version());
            assertTrue(events(id,"RULE_ACTION_SCHEDULED").isEmpty());
            runs.recover();
        }
        runs.step(id,"match-retry");
        assertEquals(1,events(id,"RULE_ACTION_SCHEDULED").size());
        jdbc.update("UPDATE simulation_scheduled_event SET delivered=0,work_status='PENDING',completed_sequence=NULL WHERE run_id=? AND work_kind='DOMAIN_EVENT' AND auto_action=0",id);
        runs.step(id,"redeliver-parent");
        assertEquals(1,events(id,"RULE_ACTION_SCHEDULED").size());
        for(var boundary:List.of("DOMAIN_EVENT_SCHEDULED","RULE_ACTION_PROCESSED")){
            fault(boundary,()->runs.step(id,"execute-retry"));
            assertEquals(1,runs.state(id).version());
            assertEquals(0,runs.state(id).simulationTime());
            assertEquals(0,count("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND origin='SYSTEM_RULE'",id));
            runs.recover();
        }
        runs.step(id,"execute-retry");
        assertEquals(2,runs.state(id).version());
        jdbc.update("UPDATE simulation_scheduled_event SET delivered=0,work_status='PENDING',completed_sequence=NULL WHERE run_id=? AND auto_action=1 AND simulation_time=1",id);
        runs.step(id,"redeliver-rule");
        assertEquals(2,runs.state(id).version());
        drain(id);
        assertEquals(3,auto(id,"ACTION_ACCEPTED").size());
        assertEquals(3,events(id,"RULE_ACTION_SCHEDULED").size());
        assertEquals(4,runs.state(id).version());
        trace(id,"transaction cuts and duplicate deliveries");
    }

    @Test void pauseAtDepthFanoutAndSameTickBudgetRetainsWork() {
        for(int budget:List.of(6,100)){
            var world=fixture(false,true,false,false,0);
            var ids=List.of(
                publish(world,rule(world,"restore","DEVICE","DEVICE","RESTORE_DEVICE","event.newValue=='FAILED'","'A'","0",List.of("A"),true,null)),
                publish(world,rule(world,"fail again","DEVICE","DEVICE","FAIL_DEVICE","event.newValue=='NORMAL'","'A'","0",List.of("A"),true,null)));
            var id=run(world,ids,budget,500,null);
            act(id,"initiate","FAIL_DEVICE","A",0);
            runs.step(id,"bounded");
            assertEquals(budget==6?"MAX_WORK_PER_TIME":"MAX_RULE_DEPTH",runs.get(id).terminationReason());
            assertEquals(0,runs.state(id).simulationTime());
            assertEquals(budget==6?3:16,auto(id,"ACTION_ACCEPTED").size());
            assertEquals("PENDING",runs.scheduling(id).get("queueState"));
        }
        var world=fixture(false,true,false,false,34);
        var visible=world.entities().stream().map(x->x.id()).toList();
        var id=run(world,List.of(publish(world,rule(world,"fan-out","DEVICE","PROCESS","PAUSE_PROCESS","true",
            "entities.filter(e,e.type=='PROCESS').map(e,e.id)","0",visible,true,null))),100,500,null);
        act(id,"initiate","FAIL_DEVICE","A",0);
        runs.step(id,"fan-out");
        assertEquals("MAX_RULE_FAN_OUT",runs.get(id).terminationReason());
        assertEquals(1,runs.state(id).version());
        assertTrue(auto(id,"ACTION_ACCEPTED").isEmpty());
        assertEquals("PENDING",runs.scheduling(id).get("queueState"));
        trace(id,"fan-out bound");
    }

    @Test void forksBeforeMatchAfterMatchAndAfterEffectWithIndependentState() {
        var id=full(fixture(false,true,false,false,0));
        long start=runs.events(id,0).getLast().sequence();
        act(id,"parent","FAIL_DEVICE","A",0);
        long cut=events(id,"WORLD_STATE_CHANGED").getFirst().sequence();
        runs.step(id,"match");
        long matched=events(id,"RULE_ACTION_SCHEDULED").getFirst().sequence();
        runs.step(id,"execute");
        long changed=events(id,"WORLD_STATE_CHANGED").getLast().sequence();
        var origin=history.fork(id,start,"before changes","before").id();
        var beforeMatch=history.fork(id,cut,"before match","unmatched").id();
        var afterMatch=history.fork(id,matched,"after match","matched").id();
        var afterEffect=history.fork(id,changed,"after B changed","applied").id();
        assertEquals(0,runs.state(origin).version());
        assertEquals("NORMAL",status(origin,"A"));
        assertEquals(1,runs.state(beforeMatch).version());
        assertEquals(1,runs.state(afterMatch).version());
        assertEquals(2,runs.state(afterEffect).version());
        assertEquals(1,runs.state(afterEffect).simulationTime());
        assertEquals(runs.frozenRules(id),runs.frozenRules(afterMatch));
        for(var child:List.of(beforeMatch,afterMatch,afterEffect)){
            drain(child);
            assertEquals(4,runs.state(child).version());
            assertEquals("INTERRUPTED",status(child,"D"));
            assertEquals(2,runs.state(id).version());
            var first=auto(child,"ACTION_ACCEPTED").getFirst();
            var ref=(Map<?,?>)first.payload().get("causeEventRef");
            assertEquals(id,ref.get("runId"));
            assertEquals(child.equals(afterEffect)?changed:cut,((Number)ref.get("sequence")).longValue());
            trace(child,"historical fork "+child);
        }
    }

    @Test void branchBudgetsPreserveFiniteWorkAndLimitCrossObjectCycles() {
        var w=fixture(false,true,false,false,0);
        var rules=List.of(
            publish(w,rule(w,"a-to-b","DEVICE","SYSTEM","SYSTEM_UNAVAILABLE","event.newValue=='FAILED'","'B'","0",List.of("A","B"),true,null)),
            publish(w,rule(w,"b-to-a","SYSTEM","DEVICE","RESTORE_DEVICE","event.newValue=='UNAVAILABLE'","'A'","0",List.of("A","B"),true,null)),
            publish(w,rule(w,"a-to-b-reset","DEVICE","SYSTEM","SYSTEM_AVAILABLE","event.newValue=='NORMAL'","'B'","0",List.of("A","B"),true,null)),
            publish(w,rule(w,"b-to-a-reset","SYSTEM","DEVICE","FAIL_DEVICE","event.newValue=='AVAILABLE'","'A'","0",List.of("A","B"),true,null)));
        var id=run(w,rules,100,500,null);
        act(id,"start","FAIL_DEVICE","A",0);
        runs.step(id,"bounded-cross-object");
        assertEquals("MAX_RULE_DEPTH",runs.get(id).terminationReason());
        assertEquals(0,runs.state(id).simulationTime());
        assertEquals(List.of("B","A","B","A"),auto(id,"ACTION_ACCEPTED").subList(0,4).stream().map(e->e.payload().get("targetId")).toList());
        assertEquals("PENDING",runs.scheduling(id).get("queueState"));

        var narrow=run(w,rules.subList(0,2),100,500,null);
        act(narrow,"start","FAIL_DEVICE","A",0);
        drain(narrow);
        assertEquals(2,auto(narrow,"ACTION_ACCEPTED").size());
        assertEquals("QUIESCENT",runs.get(narrow).terminationReason());
        assertEquals("NORMAL",status(narrow,"A"));
        assertEquals("UNAVAILABLE",status(narrow,"B"));

        var large=fixture(false,true,false,false,29);
        var visible=large.entities().stream().map(x->x.id()).toList();
        var manyRules=List.of(publish(large,rule(large,"late fan-out","DEVICE","PROCESS","PAUSE_PROCESS","true",
            "entities.filter(e,e.type=='PROCESS').map(e,e.id)","100",visible,true,null)));
        var many=run(large,manyRules,100,2000,null);
        for(int n=0;n<17;n++) act(many,"change-"+n,n%2==0?"FAIL_DEVICE":"RESTORE_DEVICE","A",n);
        runs.step(many,"run-work-cap");
        assertEquals("MAX_RULE_WORK",runs.get(many).terminationReason());
        assertEquals(512,count("SELECT COUNT(*) FROM simulation_scheduled_event WHERE run_id=? AND auto_action=1",many));
        assertEquals(17,runs.state(many).version());
        assertEquals(0,runs.state(many).simulationTime());
        assertEquals("PENDING",runs.scheduling(many).get("queueState"));
        System.out.println("Independent work cap verified: 512 pending automatic actions, version 17, time 0");
    }

    @Test void sameTickFifteenExternalEntriesAndRulesKeepTheirDeterministicOrder() {
        var id=full(fixture(false,true,false,false,0));
        act(id,"start","FAIL_DEVICE","A",0);
        runs.step(id,"match");
        runs.step(id,"apply-at-one");
        var expected=new ArrayList<String>();
        for(int n=0;n<15;n++) {
            String note="note-"+(20-n);
            expected.add(note);
            runs.inject(id,note,new com.trs.simulation.SimulationTypes.ScheduledInput("USER_NOTE","E",2,Map.of(),0));
        }
        runs.step(id,"two");
        assertEquals(expected,events(id,"SIMULATION_EVENT_CREATED").stream().map(e->e.payload().get("scheduledEventId")).toList());
        assertTrue(events(id,"SIMULATION_EVENT_CREATED").stream().allMatch(e->e.simulationTime()==2));
        assertEquals(List.of("B","C","D"),auto(id,"ACTION_ACCEPTED").stream().map(e->e.payload().get("targetId")).toList());
        assertEquals(4,runs.state(id).version());
        trace(id,"same time external and rule work");
    }

    @Test void ruleResponsesWithEquivalentNumericParametersUseOneWorkAndOneReceipt() {
        var w=fixture(false,true,false,false,0);
        var responses=List.of(
            new com.trs.simulation.rule.TriggerRule.TriggerAction("WEIGHT_PROCESS","PROCESS","'C'",Map.of("weight","1"),"1"),
            new com.trs.simulation.rule.TriggerRule.TriggerAction("WEIGHT_PROCESS","PROCESS","'C'",Map.of("weight","1.0"),"1"));
        var rule=new com.trs.simulation.rule.TriggerRule(null,0,w.id(),"Equivalent numeric responses","WORLD",null,true,10,
            new com.trs.simulation.rule.TriggerRule.Trigger("PROPERTY_CHANGED","DEVICE","status"),"event.newValue=='FAILED'",
            responses,List.of("USER_INTERVENTION"),new com.trs.simulation.rule.TriggerRule.Grant(
                List.of("A","C"),List.of("PROCESS"),List.of("WEIGHT_PROCESS")));
        var run=run(w,List.of(publish(w,rule)),60,500,null);
        act(run,"start","FAIL_DEVICE","A",0);
        drain(run);
        assertEquals(1,events(run,"RULE_ACTION_SCHEDULED").size());
        assertEquals(1,auto(run,"ACTION_ACCEPTED").size());
        assertEquals(1,count("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND origin='SYSTEM_RULE'",run));
        assertEquals(2,runs.state(run).version());
        trace(run,"numeric equality deduplication");
    }

    @Test void sameHistoricalCheckpointWithOneBackupProducesTheExpectedCounterfactual() {
        var source=full(fixture(false,true,false,false,0));
        var sequence=runs.events(source,0).getLast().sequence();
        var without=history.fork(source,sequence,"no backup","no-backup").id();
        var with=history.fork(source,sequence,"authorized backup","with-backup").id();
        assertEquals(runs.frozenRules(without),runs.frozenRules(with));
        act(with,"install","INSTALL_BACKUP","B",0);
        act(without,"same-fault","FAIL_DEVICE","A",0);
        act(with,"same-fault","FAIL_DEVICE","A",1);
        drain(without);
        drain(with);
        assertEquals(List.of("B","C","D"),auto(without,"ACTION_ACCEPTED").stream().map(e->e.payload().get("targetId")).toList());
        assertTrue(auto(with,"ACTION_ACCEPTED").isEmpty());
        assertEquals(List.of("FAILED","AVAILABLE","RUNNING","RUNNING","RUNNING"),
            List.of("A","B","C","D","E").stream().map(e->status(with,e)).toList());
        assertEquals(List.of("FAILED","UNAVAILABLE","INTERRUPTED","INTERRUPTED","RUNNING"),
            List.of("A","B","C","D","E").stream().map(e->status(without,e)).toList());
        assertEquals(0,runs.state(source).version());
        assertEquals(2,count("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND origin='USER_INTERVENTION'",with));
        assertEquals(4,runs.state(without).version());
        assertEquals(2,runs.state(with).version());
        trace(without,"counterfactual no backup at same fork");
        trace(with,"counterfactual with backup at same fork");
    }
}
