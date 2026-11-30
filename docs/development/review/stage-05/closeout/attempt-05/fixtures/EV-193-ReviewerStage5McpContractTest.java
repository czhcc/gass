package com.trs.studio;

import com.sun.net.httpserver.HttpServer;
import com.trs.simulation.common.Json;
import com.trs.simulation.knowledge.*;
import com.trs.simulation.knowledge.KnowledgeGraphProvider.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/** Verifies the actual adapter against an independent loopback JSON-RPC fixture. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage5McpContractTest {
    @Test void mapsOnlyConfiguredReadsAndPreservesStructuredScope() throws Exception {
        var inbound=new CopyOnWriteArrayList<Map>();
        var attempts=new AtomicInteger();
        var s=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        s.createContext("/review",exchange->{
            var body=Json.read(new String(exchange.getRequestBody().readAllBytes(),StandardCharsets.UTF_8),Map.class);
            inbound.add(body);
            var method=String.valueOf(body.get("method"));
            if(method.equals("notifications/initialized")){exchange.sendResponseHeaders(202,-1);exchange.close();return;}
            var payload=switch(method){
                case "initialize" -> Map.of("protocolVersion","2025-06-18","capabilities",Map.of("tools",Map.of()));
                case "tools/list" -> Map.of("tools",List.of(Map.of("name","standalone_lookup","annotations",Map.of("readOnlyHint",true)),
                    Map.of("name","unrelated_tool","annotations",Map.of("readOnlyHint",false))));
                case "tools/call" -> {
                    attempts.incrementAndGet();
                    yield Map.of("structuredContent",Map.of("sourceVersion","independent-v2","fetchedAt","2026-02-02T01:02:03Z",
                        "coverage",Map.of("queryScope","narrow sample","completeness","PARTIAL","truncated",true,"hasMore",true),
                        "entities",List.of(),"relations",List.of()));
                }
                default -> throw new AssertionError(method);
            };
            byte[] response=Json.write(Map.of("jsonrpc","2.0","id",body.get("id"),"result",payload)).getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type","application/json");
            exchange.sendResponseHeaders(200,response.length);
            try(var out=exchange.getResponseBody()){out.write(response);}
        });
        s.start();
        try {
            var client=client(s,24000);
            assertThrows(IllegalArgumentException.class,()->client.query(new Query(Operation.EXPAND,"node-a",1,4)));
            assertEquals(0,inbound.size());
            var result=client.query(new Query(Operation.SEARCH,"node-a",0,4));
            assertEquals("independent-v2",result.sourceVersion());
            assertEquals("narrow sample",result.coverage().queryScope());
            assertTrue(result.coverage().truncated());
            assertTrue(result.coverage().hasMore());
            assertEquals(1,attempts.get());
            assertEquals(List.of("initialize","notifications/initialized","tools/list","tools/call"),inbound.stream().map(m->m.get("method")).toList());
            assertEquals(Map.of("name","standalone_lookup","arguments",Map.of("selector","node-a","depth",0,"limit",4)),inbound.getLast().get("params"));
            System.out.println(Json.write(inbound));
        } finally {s.stop(0);}
    }

    @Test void redirectAndProtocolSizeAreRefusedByLocalAdapter() throws Exception {
        var followed=new AtomicInteger();
        var s=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        s.createContext("/review",x->{
            x.getRequestBody().readAllBytes();
            x.getResponseHeaders().set("Location","/unexpected");
            x.sendResponseHeaders(302,-1);
            x.close();
        });
        s.createContext("/unexpected",x->{followed.incrementAndGet();x.sendResponseHeaders(204,-1);x.close();});
        s.start();
        try{
            var request=new Query(Operation.SEARCH,"A",0,4);
            assertThrows(IllegalStateException.class,()->client(s,1024).query(request));
            assertEquals(0,followed.get());
            s.removeContext("/review");
            s.createContext("/review",x->{
                x.getRequestBody().readAllBytes();
                x.getResponseHeaders().set("Content-Type","application/json");
                byte[] data=("\""+"z".repeat(3000)+"\"").getBytes(StandardCharsets.UTF_8);
                x.sendResponseHeaders(200,data.length);
                try(var out=x.getResponseBody()){out.write(data);}
            });
            assertThrows(IllegalStateException.class,()->client(s,1024).query(request));
        } finally{s.stop(0);}
    }
    McpKnowledgeGraphProvider client(HttpServer s,int cap) {
        return new McpKnowledgeGraphProvider("standalone",URI.create("http://127.0.0.1:"+s.getAddress().getPort()+"/review"),
            Map.of(Operation.SEARCH,"standalone_lookup"),Duration.ofSeconds(3),cap,()->null);
    }
}

