package com.trs.studio;

import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.agent.AgentScopeDecisionProvider;
import com.trs.simulation.common.Json;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.rule.TriggerRule;
import com.trs.simulation.rule.TriggerRuleCatalog;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.world.WorldService;
import java.util.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import static org.junit.jupiter.api.Assertions.*;

/** Fixed synthetic devices and independent outcomes for acceptance. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(properties={"spring.datasource.url=jdbc:sqlite::memory:","spring.datasource.hikari.maximum-pool-size=1"})
abstract class ReviewerStage4Support {
    @Autowired RunService runs;
    @Autowired WorldService worlds;
    @Autowired TriggerRuleCatalog catalog;
    @Autowired HistoryService history;
    @Autowired JdbcTemplate jdbc;
    @MockitoBean AgentScopeDecisionProvider decisions;
    static final String PATHS="relations.filter(r,r.enabled && r.relationType=='DEPENDS_ON' && r.targetId==event.objectId).map(r,r.sourceId)";

    World fixture(boolean backup, boolean enabled, boolean reversed, boolean initiallyBroken, int extra) {
        var weight=new ActionDefinition("WEIGHT_PROCESS","Weight","Weight","Set a numeric reviewer property",
            Map.of("type","object","properties",Map.of("weight",Map.of("type","number")),"required",List.of("weight"),"additionalProperties",false),
            List.of(),"CUSTOM",new ActionProgram(1,List.of(),List.of(new ActionOperation("SET_PROPERTY",
                Map.of("object","target.id","property","'weight'","value","params.weight"))),Map.of()));
        var processType=new TypeDefinition("ENTITY","PROCESS",List.of(action("PAUSE_PROCESS","status","'INTERRUPTED'",List.of()),weight));
        var systemType=new TypeDefinition("ENTITY","SYSTEM",List.of(
            action("SYSTEM_UNAVAILABLE","status","'UNAVAILABLE'",List.of(new ActionCondition("!target.properties.hasBackup","Backup is active","Backup is active"))),
            action("INSTALL_BACKUP","hasBackup","true",List.of()),action("SYSTEM_AVAILABLE","status","'AVAILABLE'",List.of())));
        var deviceType=new TypeDefinition("ENTITY","DEVICE",List.of(
            action("FAIL_DEVICE","status","'FAILED'",List.of()),
            action("RESTORE_DEVICE","status","'NORMAL'",List.of())));
        var entities=new ArrayList<Entity>(List.of(
            entity("A","DEVICE",initiallyBroken?"FAILED":"NORMAL"),
            new Entity("B","SYSTEM","System B",Map.of("status","AVAILABLE","hasBackup",backup)),
            entity("C","PROCESS","RUNNING"),entity("D","PROCESS","RUNNING"),entity("E","PROCESS","RUNNING")));
        for(int i=0;i<extra;i++) entities.add(entity("P"+i,"PROCESS","RUNNING"));
        return worlds.create(new World(null,"Independent propagation specimen","information",
            List.of("DEVICE","SYSTEM","PROCESS"),List.of("DEPENDS_ON"),
            entities,List.of(edge("ba",reversed?"A":"B",reversed?"B":"A",enabled),
                edge("cb","C","B",true),edge("db","D","B",true)),0,new Ontology(3,List.of(deviceType,systemType,processType))));
    }

    private Entity entity(String id,String type,String status) {return new Entity(id,type,id,Map.of("status",status));}
    private Relation edge(String id,String left,String right,boolean enabled) {
        return new Relation(id,left,right,"DEPENDS_ON",Map.of(),enabled,"FACT","synthetic reviewer relation");
    }
    private ActionDefinition action(String name,String key,String value,List<ActionCondition> guards) {
        return new ActionDefinition(name,name,name,name,
            Map.of("type","object","properties",Map.of(),"required",List.of(),"additionalProperties",false),
            List.of(),"CUSTOM",new ActionProgram(1,guards,List.of(new ActionOperation("SET_PROPERTY",
                Map.of("object","target.id","property","'"+key+"'","value",value))),Map.of()));
    }

    TriggerRule rule(World world,String name,String source,String destination,String action,String condition,
            String selector,String delay,List<String> visible,boolean enabled,List<String> origins) {
        return new TriggerRule(null,0,world.id(),name,"WORLD",null,enabled,20,
            new TriggerRule.Trigger("PROPERTY_CHANGED",source,"status"),condition,
            List.of(new TriggerRule.TriggerAction(action,destination,selector,Map.of(),delay)),origins,
            new TriggerRule.Grant(visible,List.of(destination),List.of(action)));
    }

    TriggerRule first(World world,boolean enabled) {
        return rule(world,"B depends on A","DEVICE","SYSTEM","SYSTEM_UNAVAILABLE",
            "event.oldValue!='FAILED' && event.newValue=='FAILED'",
            PATHS+".filter(id,entities.exists(e,e.id==id && e.properties.hasBackup==false))",
            "1",List.of("A","B","C","D"),enabled,List.of("USER_INTERVENTION","SYSTEM_RULE"));
    }

    TriggerRule second(World world) {
        return rule(world,"C and D depend on B","SYSTEM","PROCESS","PAUSE_PROCESS","event.newValue=='UNAVAILABLE'",
            PATHS,"1",List.of("A","B","C","D"),true,List.of("SYSTEM_RULE"));
    }

    String publish(World w,TriggerRule draft) {return catalog.publish(w,catalog.save(w,null,draft).id()).id();}

    String run(World world,List<String> ids,int work,int audit,EvaluationPolicy policy) {
        var scene=worlds.scenario(new Scenario(null,"Independent strict test",world.id(),
            List.of(new AgentDefinition("operator","Operator","Inspect experiment","mock",
                List.of("FAIL_DEVICE","RESTORE_DEVICE","INSTALL_BACKUP"),
                world.entities().stream().map(Entity::id).toList(),10)),
            10,audit,null,null,new SchedulingPolicy(1,"EVENT_DRIVEN","TICK",work),policy,ids));
        return runs.create(scene.id()).id();
    }

    String full(World w) {return run(w,List.of(publish(w,first(w,true)),publish(w,second(w))),90,500,null);}
    State act(String id,String key,String type,String target,long expected) {
        return runs.intervene(id,key,"operator",new Decision(type,target,Map.of(),"review input","ENTITY"),expected);
    }
    List<Event> events(String id,String name) {return runs.events(id,0).stream().filter(e->e.eventType().equals(name)).toList();}
    List<Event> auto(String id,String name) {
        return events(id,name).stream().filter(e->"SYSTEM_RULE".equals(e.payload().get("actionOrigin"))).toList();
    }
    long count(String sql,String id) {return jdbc.queryForObject(sql,Long.class,id);}
    Object status(String id,String entity) {
        return runs.state(id).entities().stream().filter(e->e.id().equals(entity)).findFirst().orElseThrow().properties().get("status");
    }
    void drain(String id) {
        for(int n=0;n<16 && runs.get(id).status().equals("PAUSED");n++) runs.step(id,"drain-"+n);
        assertEquals("COMPLETED",runs.get(id).status(),runs.events(id,0).toString());
    }
    void trace(String id,String sample) {
        System.out.println(Json.write(Map.of("sample",sample,"state",runs.state(id),"schedule",runs.scheduling(id),"events",runs.events(id,0))));
    }
}

