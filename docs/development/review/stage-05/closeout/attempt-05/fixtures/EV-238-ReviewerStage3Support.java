package com.trs.studio;
import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.agent.AgentScopeDecisionProvider;
import com.trs.simulation.common.Json;
import com.trs.simulation.domain.examples.Examples;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.world.WorldService;
import java.util.*;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

/** Independent strict-clock fixture with deterministic mock decisions and isolated SQLite. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(properties={"spring.datasource.url=jdbc:sqlite::memory:","spring.datasource.hikari.maximum-pool-size=1"})
abstract class ReviewerStage3Support {
    @Autowired RunService runs;
    @Autowired WorldService worlds;
    @Autowired HistoryService history;
    @Autowired JdbcTemplate jdbc;
    @MockitoBean AgentScopeDecisionProvider decisions;
    @Autowired com.trs.simulation.model.ModelService models;
    @Autowired com.trs.simulation.scenario.ScenarioProfiles profiles;
    String world;
    @BeforeEach void createWorld() {
        world=worlds.create(Examples.informationLeak()).id();
        when(decisions.decide(any(),any())).thenReturn(new Decision("ANALYZE_RELATIONS","document_f",Map.of(),"review"));
    }
    String run(boolean strict,int budget,String goal,EvaluationPolicy evaluation) {
        var actor=new AgentDefinition("reviewer","Reviewer","Assess","model",
                List.of("ANALYZE_RELATIONS","MARK_REVIEWED"),List.of("document_f"),12);
        var s=new Scenario(null,"independent",world,List.of(actor),12,500,null,goal,
                strict ? new SchedulingPolicy(1,"EVENT_DRIVEN","TICK",budget) : null,evaluation);
        if(goal!=null){
            var profile=profiles.scenario("information",worlds.get(world),models.mock().id(),"review with team",12);
            var team=profile.team();
            s=new Scenario(null,"independent",world,profile.agents(),12,500,new TeamConfig(team.rootAgentId(),
                team.maxDelegationsPerRound(),team.maxActionsPerRound(),team.mockRules(),List.of(),team.inputActions()),
                goal,new SchedulingPolicy(1,"EVENT_DRIVEN","TICK",budget),evaluation);
        }
        return runs.create(worlds.scenario(s).id()).id();
    }
    void schedule(String run,String key,long time,int priority) {
        runs.inject(run,key,new ScheduledInput("USER_NOTE","document_f",time,Map.of("message","review"),priority));
    }
    List<Event> events(String id,String kind) {
        return runs.events(id,0).stream().filter(e->e.eventType().equals(kind)).toList();
    }
    void recordAnswer(String id) {
        long seq=runs.events(id,0).getLast().sequence()+1;
        var s=runs.state(id);
        jdbc.update("INSERT INTO simulation_event VALUES (?,?,?,?,?,?)",id,seq,"OBJECTIVE_COMPLETION_RECORDED",
            s.simulationTime(),"reviewer",Json.write(Map.of("version",s.version(),"round",0,"summary","Recorded reviewer answer","evidenceSequences",List.of(1))));
    }
}
