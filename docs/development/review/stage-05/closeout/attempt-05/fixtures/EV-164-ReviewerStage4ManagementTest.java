package com.trs.studio;

import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.common.Json;
import java.net.*;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import static org.junit.jupiter.api.Assertions.*;

/** Exercises the real authenticated rule management endpoints. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties={"spring.datasource.url=jdbc:sqlite::memory:","spring.datasource.hikari.maximum-pool-size=1"})
class ReviewerStage4ManagementTest extends ReviewerStage4Support {
    @LocalServerPort int port;
    final HttpClient http=HttpClient.newBuilder().cookieHandler(new CookieManager()).build();

    @Test void draftsValidatePreviewAndPublishWithoutEditingFrozenRuns() throws Exception {
        request("POST","/auth/login",Map.of("username","admin","password",System.getenv("REVIEWER_FIXTURE_PASSWORD")),200,null);
        var world=fixture(false,true,false,false,0);
        var draft=first(world,true);
        var clean=run(world,List.of(),90,500,null);
        var start=runs.events(clean,0);
        assertEquals(true,request("POST","/rules/validate",draft,200,null).get("valid"));
        var preview=request("POST","/rules/preview",Map.of("rule",draft,"event",
            Map.of("objectId","A","oldValue","NORMAL","newValue","FAILED")),200,null);
        assertEquals(1,((List<?>)preview.get("plans")).size());
        assertEquals(start,runs.events(clean,0));
        assertEquals(0,count("SELECT COUNT(*) FROM simulation_scheduled_event WHERE run_id=?",clean));
        assertTrue(catalog.drafts(world.id()).isEmpty());
        var saved=request("POST","/rules",draft,200,null);
        assertEquals(0,saved.get("revision"));
        String ruleId=(String)saved.get("id");
        assertThrows(IllegalArgumentException.class,()->run(world,List.of(ruleId),90,500,null));
        assertEquals(1,request("POST","/rules/"+ruleId+"/publish",Map.of(),200,null).get("revision"));
        var active=run(world,List.of(ruleId),90,500,null);
        var pinned=request("GET","/runs/"+active+"/rules",null,200,null);
        var changed=new LinkedHashMap<String,Object>(Json.read(Json.write(saved),Map.class));
        changed.put("enabled",false);
        request("PUT","/rules/"+ruleId,changed,200,null);
        assertEquals(2,request("POST","/rules/"+ruleId+"/publish",Map.of(),200,null).get("revision"));
        assertEquals(pinned,request("GET","/runs/"+active+"/rules",null,200,null));
        var inactive=run(world,List.of(ruleId),90,500,null);
        act(active,"start","FAIL_DEVICE","A",0);
        act(inactive,"start","FAIL_DEVICE","A",0);
        drain(active);
        drain(inactive);
        assertEquals("UNAVAILABLE",status(active,"B"));
        assertEquals("AVAILABLE",status(inactive,"B"));
        assertEquals(2,catalog.revisions(ruleId).size());
        System.out.println(Json.write(Map.of("preview",preview,"firstFrozen",pinned,"currentFrozen",runs.frozenRules(inactive))));
    }

    @Test void validatesParametersAndRejectsExternalSystemRuleOrigin() throws Exception {
        request("POST","/auth/login",Map.of("username","admin","password",System.getenv("REVIEWER_FIXTURE_PASSWORD")),200,null);
        var world=fixture(false,true,false,false,0);
        var draft=first(world,true);
        var bad=new LinkedHashMap<String,Object>(Json.read(Json.write(draft),Map.class));
        var action=new LinkedHashMap<String,Object>(Json.read(Json.write(((List<?>)bad.get("actions")).getFirst()),Map.class));
        action.put("parameterExpressions",Map.of("unknown","'value'"));
        bad.put("actions",List.of(action));
        request("POST","/rules/validate",bad,400,null);
        var run=full(world);
        var before=runs.events(run,0);
        // Ordinary request with a reserved origin is an API-contract negative case.
        request("POST","/runs/"+run+"/actions",Map.of("agentId","operator","expectedVersion",0,
            "actionOrigin","SYSTEM_RULE","decision",Map.of("actionType","FAIL_DEVICE","targetId","A","targetKind","ENTITY",
                "parameters",Map.of(),"reason","independent provenance check")),400,"origin-case");
        assertEquals(0,runs.state(run).version());
        assertEquals(before,runs.events(run,0));
        assertEquals(0,count("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=?",run));
    }

    Map<?,?> request(String method,String path,Object payload,int status,String key) throws Exception {
        var builder=HttpRequest.newBuilder(URI.create("http://127.0.0.1:"+port+"/api"+path))
            .timeout(Duration.ofSeconds(15)).header("Content-Type","application/json");
        if(key!=null) builder.header("Idempotency-Key",key);
        var reply=http.send(builder.method(method,payload==null?HttpRequest.BodyPublishers.noBody():
            HttpRequest.BodyPublishers.ofString(Json.write(payload))).build(),HttpResponse.BodyHandlers.ofString());
        assertEquals(status,reply.statusCode(),path+" "+reply.body());
        return status>=400?Map.of():Json.read(reply.body(),Map.class);
    }
}

