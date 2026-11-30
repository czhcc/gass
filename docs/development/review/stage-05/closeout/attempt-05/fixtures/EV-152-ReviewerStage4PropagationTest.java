package com.trs.studio;

import com.trs.simulation.SimulationTypes.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.verifyNoInteractions;

/** Checks deterministic rule flow and independent causal references. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage4PropagationTest extends ReviewerStage4Support {
    @Test void deterministicDeviceChainRunsWithoutModelsAndRetainsExplicitCausality() {
        var id=full(fixture(false,true,false,false,0));
        act(id,"user-fail","FAIL_DEVICE","A",0);
        assertEquals(0,runs.state(id).simulationTime());
        assertEquals(1,runs.state(id).version());
        assertEquals("FAILED",status(id,"A"));
        assertEquals(0,runs.step(id,"match-a").simulationTime());
        runs.inject(id,"observer-note",new ScheduledInput("USER_NOTE","E",7,Map.of()));
        assertEquals(1,runs.step(id,"affect-b").simulationTime());
        assertEquals("UNAVAILABLE",status(id,"B"));
        assertEquals(2,runs.step(id,"affect-c-d").simulationTime());
        var result=auto(id,"ACTION_ACCEPTED");
        assertEquals(List.of("B","C","D"),result.stream().map(e->e.payload().get("targetId")).toList());
        assertEquals(List.of(1L,2L,2L),result.stream().map(Event::simulationTime).toList());
        assertEquals(List.of("FAILED","UNAVAILABLE","INTERRUPTED","INTERRUPTED","RUNNING"),
            List.of("A","B","C","D","E").stream().map(e->status(id,e)).toList());
        assertEquals(4,runs.state(id).version());
        var changes=events(id,"WORLD_STATE_CHANGED");
        for(int i=0;i<result.size();i++){
            var e=result.get(i);
            var cause=(Map<?,?>)e.payload().get("causeEventRef");
            assertEquals(id,cause.get("runId"));
            long causeSequence=((Number)cause.get("sequence")).longValue();
            assertEquals(changes.get(i==0?0:1).sequence(),causeSequence);
            assertTrue(causeSequence<e.sequence());
            assertEquals(1,((Number)e.payload().get("ruleRevision")).intValue());
            assertEquals(changes.get(i+1).payload().get("actionRunId"),e.payload().get("actionRunId"));
            assertEquals(i+1,((Number)e.payload().get("inputVersion")).intValue());
            assertEquals(i+2,((Number)e.payload().get("outputVersion")).intValue());
        }
        assertEquals(3,count("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=? AND origin='SYSTEM_RULE'",id));
        verifyNoInteractions(decisions);
        trace(id,"independent T0-T2 traces and one future note");
    }

    @Test void backupEdgeDirectionAndBindingsHaveIndependentControls() {
        for(int sample=0;sample<5;sample++){
            var world=fixture(sample==0,sample!=1,sample==2,false,0);
            var ids=sample==4?List.<String>of():List.of(publish(world,first(world,sample!=3)));
            var id=run(world,ids,30,500,null);
            act(id,"origin","FAIL_DEVICE","A",0);
            drain(id);
            assertEquals("AVAILABLE",status(id,"B"),"case "+sample);
            assertEquals(1,runs.state(id).version());
            assertTrue(auto(id,"ACTION_ACCEPTED").isEmpty());
            if(sample<3)
                assertTrue(events(id,"RULE_MATCH_RECORDED").stream().anyMatch(e->"NO_MATCH_OR_TARGET".equals(e.payload().get("code"))));
        }
        verifyNoInteractions(decisions);
    }

    @Test void configuredHorizonLeavesRequiredFutureRuleWorkVisible() {
        var world=fixture(false,true,false,false,0);
        var id=run(world,List.of(publish(world,first(world,true)),publish(world,second(world))),90,500,
            new EvaluationPolicy("TEXT_ONLY",0,0L,1L,null,true,"HORIZON"));
        act(id,"user-fail","FAIL_DEVICE","A",0);
        drain(id);
        assertEquals("HORIZON_REACHED",runs.get(id).terminationReason());
        assertEquals("RUNNING",status(id,"D"));
        var work=(List<?>)runs.scheduling(id).get("work");
        assertEquals(2,work.stream().map(Map.class::cast).filter(x->"PENDING".equals(x.get("status"))
            && ((Number)x.get("dueTime")).longValue()==2 && "AUTO_ACTION".equals(x.get("type"))).count());
        trace(id,"horizon leaves C/D delayed");
    }
}

