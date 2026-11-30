package com.trs.studio;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Checks the engine's frozen assessment independent of model-generated prose. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage3EvaluationTest extends ReviewerStage3Support {
    @Test void anAnswerCannotBypassConfiguredTimeAndFutureWorkRemainsExplicit() {
        var id=run(true,10,"Review the recorded answer",
            new EvaluationPolicy("TEXT_ONLY",0,9L,null,null,false,"OBJECTIVE"));
        recordAnswer(id);
        schedule(id,"near",2,0);
        schedule(id,"after-assessment",50,0);
        assertEquals(2,runs.step(id,"before-evaluation").simulationTime());
        assertEquals("PAUSED",runs.get(id).status());
        assertEquals("NOT_EVALUATED",runs.outcome(id).result());
        assertEquals(9,runs.step(id,"at-evaluation").simulationTime());
        assertEquals("OBJECTIVE_REVIEW_COMPLETED",runs.get(id).terminationReason());
        assertEquals("NO_CONDITIONS",runs.outcome(id).result());
        assertEquals("PENDING",runs.scheduling(id).get("queueState"));
        assertEquals(1,events(id,"SIMULATION_EVENT_CREATED").size());
    }
    @Test void horizonStopsWithFutureWorkWhileEmptyQueueIsQuiescent() {
        var horizon=run(true,10,null,new EvaluationPolicy("TEXT_ONLY",0,0L,30L,null,true,"HORIZON"));
        schedule(horizon,"beyond",31,0);
        assertEquals(30,runs.step(horizon,"end-at-horizon").simulationTime());
        assertEquals("HORIZON_REACHED",runs.get(horizon).terminationReason());
        assertTrue(events(horizon,"SIMULATION_EVENT_CREATED").isEmpty());
        var empty=run(true,10,null,null);
        assertEquals(0,runs.step(empty,"quiescent").simulationTime());
        assertEquals("QUIESCENT",runs.get(empty).terminationReason());
        assertEquals("NO_CONDITIONS",runs.outcome(empty).result());
    }

    @Test void conditionFailureAndEvaluationErrorAreDistinctDurableVerdicts() {
        var outcome = new String[][]{
            {"false","FAILED","OBJECTIVE_NOT_MET","COMPLETED"},
            {"metrics['missing_reviewer_metric'] == 1","ERROR","OBJECTIVE_EVALUATION_FAILED","FAILED"},
        };
        for (var sample:outcome) {
            var profile=profiles.scenario("information",worlds.get(world),models.mock().id(),"condition result",8);
            var team=profile.team();
            var checked=new com.trs.simulation.SimulationTypes.TeamConfig(team.rootAgentId(),team.maxDelegationsPerRound(),
                team.maxActionsPerRound(),team.mockRules(),java.util.List.of(new com.trs.simulation.SimulationTypes.GoalCondition(
                    "review","验证","Review",sample[0])),team.inputActions());
            var scene=new com.trs.simulation.SimulationTypes.Scenario(null,"condition result",world,profile.agents(),8,500,
                checked,null,new com.trs.simulation.SimulationTypes.SchedulingPolicy(1,"EVENT_DRIVEN","TICK",10),
                new EvaluationPolicy("CONDITIONS",0,0L,7L,null,true,"HORIZON"));
            String id=runs.create(worlds.scenario(scene).id()).id();
            assertEquals(7,runs.step(id,"review-horizon").simulationTime());
            assertEquals(sample[1],runs.outcome(id).result());
            assertEquals(sample[2],runs.get(id).terminationReason());
            assertEquals(sample[3],runs.get(id).status());
            assertEquals(1,events(id,"SCENARIO_EVALUATED").size());
            runs.recover();
            assertEquals(sample[1],runs.outcome(id).result());
        }
    }

    @Test void refusesConflictingPolicyAndFreezesPerRunCutoffAcrossScenarioEdits() {
        var profile=profiles.scenario("information",worlds.get(world),models.mock().id(),"conflicting policy",8);
        var clock=new com.trs.simulation.SimulationTypes.SchedulingPolicy(1,"EVENT_DRIVEN","TICK",10);
        var team=profile.team();
        var textTeam=new com.trs.simulation.SimulationTypes.TeamConfig(team.rootAgentId(),team.maxDelegationsPerRound(),
            team.maxActionsPerRound(),team.mockRules(),java.util.List.of(new com.trs.simulation.SimulationTypes.GoalCondition("review","验证","Review","true")),team.inputActions());
        var conflict=new com.trs.simulation.SimulationTypes.Scenario(null,"conflicting policy",world,profile.agents(),
            8,500,textTeam,null,clock,new EvaluationPolicy("CONDITIONS",9,0L,30L,null,true,"HORIZON"));
        assertEquals("Evaluation policy does not match the scenario",
            assertThrows(IllegalArgumentException.class,()->worlds.scenario(conflict)).getMessage());
        var original=worlds.scenario(new com.trs.simulation.SimulationTypes.Scenario(null,"frozen policy",world,profile.agents(),
            8,500,textTeam,null,clock,new EvaluationPolicy("CONDITIONS",0,0L,7L,null,true,"HORIZON")));
        var oldRun=runs.create(original.id()).id();
        worlds.scenario(new com.trs.simulation.SimulationTypes.Scenario(original.id(),"edited policy",world,profile.agents(),
            8,500,textTeam,null,clock,new EvaluationPolicy("CONDITIONS",0,0L,15L,null,true,"HORIZON")));
        var newRun=runs.create(original.id()).id();
        assertEquals(7,runs.step(oldRun,"old-cutoff").simulationTime());
        assertEquals(15,runs.step(newRun,"new-cutoff").simulationTime());
        assertEquals("SUCCEEDED",runs.outcome(oldRun).result());
        assertEquals("OBJECTIVE_MET",runs.get(oldRun).terminationReason());
        assertEquals("SUCCEEDED",runs.outcome(newRun).result());
        assertEquals("OBJECTIVE_MET",runs.get(newRun).terminationReason());
    }
}
