package com.trs.studio;

import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.common.Json;
import com.trs.simulation.domain.examples.Examples;
import com.trs.simulation.graph.RunGraphReadService;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.knowledge.*;
import com.trs.simulation.knowledge.ExternalSubgraph.*;
import com.trs.simulation.knowledge.KnowledgeGraphProvider.*;
import com.trs.simulation.knowledge.OntologyMapping.*;
import com.trs.simulation.knowledge.SubgraphImport.Identities;
import com.trs.simulation.model.ModelService;
import com.trs.simulation.runtime.KnowledgeExpansionService;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.world.WorldService;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import org.springframework.beans.factory.annotation.*;
import org.springframework.boot.test.context.*;
import org.springframework.context.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

/** Reviewer-owned fixed world and providers for the fifth-stage matrix. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(classes={StudioApplication.class,ReviewerStage5Support.Sources.class},
    properties={"spring.datasource.url=jdbc:sqlite::memory:","spring.datasource.hikari.maximum-pool-size=1"})
abstract class ReviewerStage5Support {
    static final String SOURCE="review-source", OTHER="review-mirror", OWNER="owner";
    static final Query FIXED=new Query(Operation.EXPAND,"A",1,6);
    static final String FRESH="2026-02-02T01:02:03Z";
    @Autowired RunService runs;
    @Autowired WorldService worlds;
    @Autowired HistoryService history;
    @Autowired KnowledgeExpansionService knowledge;
    @Autowired ModelService models;
    @Autowired RunGraphReadService graph;
    @Autowired JdbcTemplate db;
    @Autowired @Qualifier("reviewSource") Source provider;

    @TestConfiguration
    static class Sources {
        @Bean Source reviewSource(){return new Source(SOURCE);}
        @Bean Source reviewMirror(){return new Source(OTHER);}
    }
    static class Source implements KnowledgeGraphProvider {
        final String code;
        final AtomicInteger calls=new AtomicInteger();
        volatile CountDownLatch entered;
        volatile CountDownLatch proceed;
        Source(String code){this.code=code;}
        public String providerCode(){return code;}
        public ExternalSubgraph query(Query q){
            calls.incrementAndGet();
            if(q.selector().equals("offline")) throw new IllegalStateException("offline sample");
            if(q.selector().equals("blocked")){
                entered.countDown();
                try {assertTrue(proceed.await(10,TimeUnit.SECONDS));}
                catch(InterruptedException error){Thread.currentThread().interrupt();throw new IllegalStateException(error);}
            }
            var a=entity("A","Upstream A","CNY",10000);
            var c=entity("C","Equal name","CNY",5000);
            List<ExternalEntity> data=switch(q.selector()){
                case "empty" -> List.of();
                case "USD" -> List.of(entity("U","USD specimen","USD",1200));
                case "other-id" -> List.of(entity("different-C","Equal name","CNY",700));
                case "bad-type" -> List.of(new ExternalEntity("X","UNKNOWN","Wrong type",Map.of()));
                case "bad-number" -> List.of(a,entity("Y","Non-integral","CNY",4.125));
                case "excess" -> List.of(a,c);
                case "blocked" -> List.of(c);
                default -> List.of(a,c);
            };
            var edges=q.selector().equals("A")?List.of(
                new ExternalRelation("old","wire","A","B",Map.of()),
                new ExternalRelation("derived","wire","A","C",Map.of())):
                q.selector().equals("dangling")?List.of(new ExternalRelation("missing","wire","A","MISSING",Map.of())):List.<ExternalRelation>of();
            if(code.equals(OTHER)){data=List.of(c);edges=List.of();}
            var coverage=switch(q.selector()) {
                case "empty" -> new Coverage("accounts/fixed-scope","COMPLETE",false,false);
                case "unknown" -> new Coverage("accounts/unresolved","UNKNOWN",false,false);
                default -> new Coverage("accounts/authorized","PARTIAL",true,true);
            };
            return new ExternalSubgraph("version-42",FRESH,coverage,data,edges);
        }
    }
    static ExternalEntity entity(String id,String display,String currency,Number v){
        return new ExternalEntity(id,"account",display,Map.of("balance",v,"currency",currency));
    }
    World bank(){
        var base=Examples.bankTransfer();
        return worlds.create(new World(null,"Reviewer two accounts","bank",base.entityTypes(),base.relationTypes(),
            List.of(new Entity("account_a","BANK_ACCOUNT","A",Map.of("currency","CNY","balanceMinor",10000L)),
                    new Entity("account_b","BANK_ACCOUNT","B",Map.of("currency","CNY","balanceMinor",0L))),
            List.of(new Relation("transfer_ab","account_a","account_b","TRANSFER_TO",Map.of(),false,"FACT","fixed historical disabled edge")),
            1,base.ontology()));
    }
    ExpansionPolicy.Source source(String code,boolean bound){
        return new ExpansionPolicy.Source(new OntologyMapping(code,4,Map.of("account",new EntityType("BANK_ACCOUNT",
            Map.of("balance",new Field("balanceMinor",Unit.INTEGER),"currency",new Field("currency",Unit.VALUE)))),
            Map.of("wire",new EdgeType("TRANSFER_TO",false,Map.of()))),
          bound?new Identities(Map.of("A","account_a","B","account_b"),Map.of("old","transfer_ab")):Identities.empty(),
          bound?Map.of("C",Set.of("writer","reader")):Map.of(),
          bound?Map.of("C",Set.of("writer")):Map.of(),
          bound?Map.of("reader",Set.of(FIXED)):Map.of());
    }
    String create(){return create(bank(),30,100);}
    String create(World w,int calls,int total){
        var model=models.mock().id();
        var ids=List.of("account_a","account_b");
        var agents=List.of(
            new AgentDefinition("writer","Writer","Do permitted local work",model,List.of("TRANSFER","FLAG_RISK"),ids,5),
            new AgentDefinition("reader","Reader","Read permitted objects",model,List.of("TRANSFER"),ids,5),
            new AgentDefinition("other","Unrelated","Stay in local range",model,List.of(),List.of("account_a"),5));
        var p=new ExpansionPolicy(Set.of(OWNER),Map.of(SOURCE,source(SOURCE,true),OTHER,source(OTHER,false)),calls,2,6,8,total);
        return runs.create(worlds.scenario(new Scenario(null,"Reviewer bank",w.id(),agents,12,500,null,null,
            new SchedulingPolicy(1,"EVENT_DRIVEN","TICK",60),null,null,p)).id()).id();
    }
    KnowledgeExpansionService.Candidate query(String run,String name){
        return knowledge.query(run,OWNER,SOURCE,q(name));
    }
    Query q(String name){return new Query(Operation.SEARCH,name,0,6);}
    KnowledgeExpansionService.Receipt ingest(String run,String name){return knowledge.commit(run,OWNER,query(run,name).id());}
    String imported(String run){
        return runs.state(run).entities().stream().filter(e->"Equal name".equals(e.name())).findFirst().orElseThrow().id();
    }
    State transfer(String run,String actor,String source,String target,String amount,String key){
        return runs.intervene(run,key,actor,new Decision("TRANSFER",target,
            Map.of("sourceId",source,"amount",amount,"currency","CNY"),"synthetic bank operation"),runs.state(run).version());
    }
    long balance(String id,String acct){
        return ((Number)runs.state(id).entities().stream().filter(e->acct.equals(e.id())).findFirst().orElseThrow().properties().get("balanceMinor")).longValue();
    }
    List<Event> events(String run,String kind){return runs.events(run,0).stream().filter(e->e.eventType().equals(kind)).toList();}
    int count(String query,String run){return db.queryForObject(query,Integer.class,run);}
    AgentDefinition reader(String run,String id){
        var a=runs.agents(run).stream().filter(x->x.id().equals(id)).findFirst().orElseThrow();
        return new AgentDefinition(a.id(),a.name(),a.goal(),a.modelId(),a.allowedActions(),a.visibleEntityIds(),5,
            new AgentRuntime("QUERY","local_read","Read approved graph",List.of("graph_get_entity","graph_path")),
            a.taskScopeLimit(),a.readOnlyEntityIds());
    }
    void trace(String name,Object sample){System.out.println(Json.write(Map.of("fixture",name,"evidence",sample)));}
}

