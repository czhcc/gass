package com.trs.studio;
import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.common.Json;
import com.trs.simulation.agent.AgentScopeDecisionProvider;
import com.trs.simulation.runtime.RunService;
import java.net.*;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

/** Independent authenticated HTTP scenario for an answered objective with pending work. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties={"spring.datasource.url=jdbc:sqlite::memory:","spring.datasource.hikari.maximum-pool-size=1"})
class ReviewerStage4ObjectiveFlowTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @Autowired RunService runs;
    @MockitoBean AgentScopeDecisionProvider decisions;
    final HttpClient http=HttpClient.newBuilder().cookieHandler(new CookieManager()).connectTimeout(Duration.ofSeconds(10)).build();
    @Autowired com.trs.simulation.model.ModelService models;
    @Autowired com.trs.simulation.world.WorldService worlds;
    @Autowired com.trs.simulation.scenario.ScenarioProfiles profiles;
    @Autowired com.trs.simulation.rule.TriggerRuleCatalog catalog;

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(booleans={false,true})
    void sdkAnswerIsRevalidatedAfterAnActionAndWaitsForRequiredWork(boolean failReport) throws Exception {
        post("/auth/login",Map.of("username","admin","password",System.getenv("REVIEWER_FIXTURE_PASSWORD")),null,200);
        var world=post("/examples/information-leak",Map.of(),null,200);
        var calls=new java.util.concurrent.atomic.AtomicInteger();
        var references=new java.util.concurrent.CopyOnWriteArrayList<Long>();
        var activeRun=new java.util.concurrent.atomic.AtomicReference<String>();
        var provider=com.sun.net.httpserver.HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        provider.createContext("/v1/chat/completions", exchange -> {
            try {
                var request=Json.read(new String(exchange.getRequestBody().readAllBytes(),java.nio.charset.StandardCharsets.UTF_8),Map.class);
                String input=Json.write(request.get("messages"));
                String tool;
                Object args;
                Map<String,Object> message;
                String finish;
                if(input.contains("endGraph") && input.contains("historicalActions")) {
                    if(failReport){
                        exchange.sendResponseHeaders(502,-1);
                        exchange.close();
                        return;
                    }
                    tool="generate_response";
                    args=Map.of("response",Map.of("conclusion","Current graph checked",
                        "evidenceSequences",List.of(references.getLast()),"limitations","Review fixture"));
                } else {
                    int phase=calls.getAndIncrement()%5;
                    switch(phase) {
                        case 0 -> {tool="delegate_research"; args=Map.of("goal","Inspect the current document");}
                        case 1 -> {tool="graph_query"; args=Map.of("tool","graph_get_entity","arguments",Map.of("entityId","document_f"));}
                        case 2 -> {tool=null; args=null;}
                        case 3 -> {
                            tool="complete_objective";
                            String id=activeRun.get();
                            long current=runs.state(id).version();
                            long seq=runs.events(id,0).reversed().stream().filter(e->e.eventType().equals("GRAPH_QUERY_RESULT")
                                && e.payload().get("result") instanceof Map<?,?> row
                                && ((Number)row.get("version")).longValue()==current).findFirst().orElseThrow().sequence();
                            references.add(seq);
                            args=Map.of("summary","Reviewed current document","evidenceSequences",List.of(seq));
                        }
                        default -> {tool="generate_response"; args=Map.of("response",Map.of("summary","Reviewed","findings",List.of(),"nextTasks",List.of()));}
                    }
                }
                if(tool==null) {
                    message=Map.of("role","assistant","content","The current document was observed.");
                    finish="stop";
                } else {
                    message=Map.of("role","assistant","tool_calls",List.of(Map.of("id","review-call-"+calls.get(),
                        "type","function","function",Map.of("name",tool,"arguments",Json.write(args)))));
                    finish="tool_calls";
                }
                var data=Json.write(Map.of("id","review-response-"+calls.get(),"object","chat.completion","created",1,
                    "model","fixture","choices",List.of(Map.of("index",0,"finish_reason",finish,"message",message))))
                    .getBytes(java.nio.charset.StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type","application/json");
                exchange.sendResponseHeaders(200,data.length);
                try(var out=exchange.getResponseBody()){out.write(data);}
            } catch(RuntimeException ex) {
                var data=ex.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(500,data.length);
                try(var out=exchange.getResponseBody()){out.write(data);}
            }
        });
        provider.start();
        try {
            var model=models.save(new com.trs.simulation.model.ModelService.Input("reviewer-provider",
                "http://127.0.0.1:"+provider.getAddress().getPort()+"/v1","fixture",null,null,0,1024,5,1));
            var configured=profiles.scenario("information",worlds.get((String)world.get("id")),model.id(),"review phase 3",6);
            var p=configured.team();
            var source=worlds.get(configured.worldId());
            var draft=new com.trs.simulation.rule.TriggerRule(null,0,source.id(),"Independent follow-up","WORLD",null,true,20,
                new com.trs.simulation.rule.TriggerRule.Trigger("PROPERTY_CHANGED","DOCUMENT","reviewed"),"event.newValue == true",
                List.of(new com.trs.simulation.rule.TriggerRule.TriggerAction("MARK_REVIEWED","PERSON","'person_a'",Map.of(),"3")),
                List.of("USER_INTERVENTION"),new com.trs.simulation.rule.TriggerRule.Grant(
                    List.of("document_f","person_a"),List.of("PERSON"),List.of("MARK_REVIEWED")));
            String ruleId=catalog.publish(source,catalog.save(source,null,draft).id()).id();
            var scene=new com.trs.simulation.SimulationTypes.Scenario(null,configured.name(),configured.worldId(),
                configured.agents(),6,1000,new com.trs.simulation.SimulationTypes.TeamConfig(p.rootAgentId(),
                    p.maxDelegationsPerRound(),p.maxActionsPerRound(),p.mockRules(),List.of(),p.inputActions()),
                "Review the information world and refresh evidence after related work",
                new com.trs.simulation.SimulationTypes.SchedulingPolicy(1,"EVENT_DRIVEN","TICK",24),
                new com.trs.simulation.SimulationTypes.EvaluationPolicy("TEXT_ONLY",1,0L,null,null,false,"OBJECTIVE"),List.of(ruleId));
            var registered=post("/scenarios",Json.read(Json.write(scene),Map.class),null,200);
            var created=post("/scenarios/"+registered.get("id")+"/runs",Map.of(),null,200);
            String id=(String)created.get("id");
            activeRun.set(id);
            String path="/runs/"+id;
            post(path+"/inject",Map.of("eventType","USER_NOTE","targetId","document_f","simulationTime",9,"parameters",Map.of()),"nine",204);
            String actor=configured.agents().stream().filter(a->a.allowedActions().contains("MARK_REVIEWED")).findFirst().orElseThrow().id();
            assertEquals(1,post(path+"/actions",Map.of("agentId",actor,"expectedVersion",0,"decision",
                Map.of("actionType","MARK_REVIEWED","targetKind","ENTITY","targetId","document_f","parameters",Map.of(),
                       "reason","Independent follow-up trigger")),"mark",200).get("version"));
            assertEquals(0,post(path+"/step",Map.of(),"initial-answer",200).get("simulationTime"));
            assertEquals("PAUSED",get(path).get("status"));
            assertEquals("NOT_EVALUATED",get(path+"/outcome").get("result"));
            assertEquals(1,references.size());
            assertEquals(3,post(path+"/step",Map.of(),"due-rule",200).get("simulationTime"));
            if ("PAUSED".equals(get(path).get("status"))) {
                assertEquals(3,post(path+"/step",Map.of(),"evaluate-after-rule",200).get("simulationTime"));
            }
            assertEquals("COMPLETED",get(path).get("status"));
            assertEquals("NO_CONDITIONS",get(path+"/outcome").get("result"));
            assertEquals(2,references.size());
            var events=runs.events(id,0);
            assertEquals(List.of(1,2),events.stream().filter(e->e.eventType().equals("OBJECTIVE_COMPLETION_RECORDED"))
                    .map(e->((Number)e.payload().get("version")).intValue()).toList());
            var report=events.stream().filter(e->e.eventType().equals("OBJECTIVE_REVIEWED")).findFirst().orElseThrow();
            assertEquals(failReport ? "UNAVAILABLE" : "AVAILABLE",report.payload().get("status"),report.toString());
            assertEquals(3,get(path+"/replay?sequence="+report.sequence()).get("simulationTime"));
            var stream=http.send(HttpRequest.newBuilder(uri(path+"/stream"))
                .header("Last-Event-ID",String.valueOf(report.sequence()-1)).timeout(Duration.ofSeconds(15)).GET().build(),
                HttpResponse.BodyHandlers.ofLines());
            assertEquals(200,stream.statusCode());
            try(var lines=stream.body()){
                assertEquals("id:"+report.sequence(),lines.findFirst().orElseThrow());
            }
            assertEquals(events,runs.events(id,0));
            var delivered=events.stream().filter(e->e.eventType().equals("RULE_ACTION_PROCESSED")).findFirst().orElseThrow();
            assertEquals(3,delivered.simulationTime());
            assertEquals("SYSTEM_RULE",delivered.payload().get("actionOrigin"));
            assertEquals(2,runs.state(id).version());
            var queue=(List<Map<String,Object>>)get(path+"/scheduling").get("work");
            assertTrue(queue.stream().anyMatch(x->((Number)x.get("dueTime")).intValue()==9 && "PENDING".equals(x.get("status"))));
            assertEquals(0,events.stream().filter(e->e.eventType().equals("SIMULATION_EVENT_CREATED")).count());
            assertTrue(delivered.sequence()<report.sequence());
            runs.recover();
            assertEquals("NO_CONDITIONS",get(path+"/outcome").get("result"));
            assertEquals(report,runs.events(id,0).stream()
                .filter(e->e.eventType().equals("OBJECTIVE_REVIEWED")).findFirst().orElseThrow());
            System.out.println(Json.write(Map.of("delivered",delivered,"reportSequence",report.sequence())));
            System.out.println(Json.write(Map.of("queryRefs",references,"logicalTime",report.simulationTime(),
                  "report",report.payload(),"outcome",get(path+"/outcome"))));
        } finally {
            provider.stop(0);
        }
    }

    private URI uri(String path){return URI.create("http://127.0.0.1:"+port+"/api"+path);}
    private Map<?,?> get(String path) throws Exception {
        var response=http.send(HttpRequest.newBuilder(uri(path)).GET().build(),HttpResponse.BodyHandlers.ofString());
        assertEquals(200,response.statusCode(),response.body());
        return Json.read(response.body(),Map.class);
    }
    private Map<?,?> post(String path,Map<?,?> body,String key,int status) throws Exception {
        var request=HttpRequest.newBuilder(uri(path)).timeout(Duration.ofSeconds(20)).header("Content-Type","application/json");
        if(key!=null) request.header("Idempotency-Key",key);
        var response=http.send(request.POST(HttpRequest.BodyPublishers.ofString(Json.write(body))).build(),HttpResponse.BodyHandlers.ofString());
        assertEquals(status,response.statusCode(),response.body());
        return response.body().isBlank()?Map.of():Json.read(response.body(),Map.class);
    }
}
