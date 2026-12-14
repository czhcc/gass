package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.common.Json;
import com.trs.simulation.config.WorldCatalogInitializer;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.runtime.BusinessEvaluationService;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.runtime.ScenarioSetup;
import com.trs.simulation.runtime.ScenarioSetup.Draft;
import com.trs.simulation.world.WorldService;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

/** 对冻结配置、真实调度与干预收据做端到端断言。 @author agent */
@SpringBootTest(properties = {"spring.datasource.url=jdbc:sqlite::memory:"})
class ScenarioSetupTest {
    @Autowired
    ScenarioSetup service;

    @Autowired
    RunService runs;

    @Autowired
    HistoryService history;

    @Autowired
    BusinessEvaluationService evaluation;

    @Autowired
    JdbcTemplate db;

    @Test
    void seedCatalogBeforeHttpRequestsCanHoldTheSingleConnection(
            @Autowired WorldCatalogInitializer initializer, @Autowired WorldService catalog) {
        var initial = catalog.list();
        assertTrue(initial.stream().anyMatch(world -> "demo-bank".equals(world.id())));
        var first = db.queryForObject("SELECT COUNT(*) FROM simulation_run", Integer.class);
        initializer.afterSingletonsInstantiated();
        assertEquals(initial, catalog.list());
        service.validate(service.template());
        assertEquals(first, db.queryForObject("SELECT COUNT(*) FROM simulation_run", Integer.class));
    }

    private String status(String id, String object) {
        return runs.state(id).entities().stream()
                .filter(e -> object.equals(e.id()))
                .findFirst()
                .orElseThrow()
                .properties()
                .get("status")
                .toString();
    }

    @Test
    void revokedMappingCannotBeRecoveredFromSetupEndpoints() {
        var d = service.template();
        var id = service.create(d, "revoked-mapping").id();
        var sibling = history.fork(id, 0, "parallel", "separate");
        String root = d.agents().stream()
                .filter(a -> "MASTER".equals(a.runtime().role()))
                .findFirst()
                .orElseThrow()
                .id();
        db.update("INSERT INTO simulation_knowledge_revocation VALUES (?,?,?,?)", id, root, "D", 1);
        assertThrows(IllegalStateException.class, () -> service.copy(id));
        var summary = service.summary(id);
        assertEquals(true, summary.get("restricted"));
        assertTrue(!Json.write(summary).contains("\"D\""));
        assertTrue(!Json.write(summary).contains("\"DB\""));
        assertEquals(summary, runs.workbench(id).get("setup"));
        assertEquals(d.layout(), service.copy(sibling.id()).layout());
    }

    @Autowired
    org.springframework.web.context.WebApplicationContext context;

    @Test
    void rejectUnboundMarkupInTransportAndOverlappingGeometry() throws Exception {
        var http = org.springframework.test.web.servlet.setup.MockMvcBuilders.webAppContextSetup(context)
                .build();
        String template = Json.write(service.template());
        int before = db.queryForObject("SELECT COUNT(*) FROM simulation_run", Integer.class);
        for (var marker : java.util.List.of("layout", "nodes", "edges", "overlap")) {
            String anchor = marker.equals("layout") ? "\"layout\":{" : "\"" + marker + "\":[{";
            String bad = marker.equals("overlap")
                    ? template.replace("\"x\":125", "\"x\":420")
                    : template.replace(anchor, anchor + "\"svg\":\"<svg onload='alert(1)'/>\",");
            assertTrue(!bad.equals(template));
            http.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post("/api/setups")
                            .sessionAttr("username", "admin")
                            .header("Idempotency-Key", UUID.randomUUID().toString())
                            .contentType("application/json")
                            .content(bad))
                    .andExpect(org.springframework.test.web.servlet.result.MockMvcResultMatchers.status()
                            .isBadRequest());
        }
        assertEquals(before, db.queryForObject("SELECT COUNT(*) FROM simulation_run", Integer.class));
    }

    @Test
    void configuredSchemeNamesProduceASuggestionButVagueQuestionsDoNot() {
        var template = service.template();
        var proposed = service.propose(template);
        assertEquals("COMPARE", proposed.mode());
        assertTrue(proposed.issues().isEmpty());
        assertEquals(template.evaluation().schemes(), proposed.schemes());
        assertEquals(4, proposed.observations().size());
        var sentence = "A 故障导致 C 停机后，比较保持 D 待机和启用 D，判断 C 能否在 T3 恢复运行，并查看停机时长和剩余故障。";
        var example =
                Json.read(Json.write(template).replace(template.evaluation().objective(), sentence), Draft.class);
        assertEquals(proposed, service.propose(example));
        var conflict = Json.read(Json.write(example).replace("T3", "T8"), Draft.class);
        assertNotEquals("CONFIGURED", service.propose(conflict).origin());
        var vague = Json.read(Json.write(template).replace(template.evaluation().objective(), "请做得更好"), Draft.class);
        assertTrue(!service.propose(vague).issues().isEmpty());
    }

    @Test
    void invalidBindingAndUnsafeStyleRollback() {
        var template = Json.write(service.template());
        int count = db.queryForObject("SELECT COUNT(*) FROM simulation_run", Integer.class);
        for (String bad : new String[] {
            template.replace("\"defaultCanvas\":\"flow\"", "\"defaultCanvas\":\"map\""),
            template.replace("\"stateField\":\"status\"", "\"stateField\":\"absent\""),
            template.replace("#16a34a", "url(https://bad.invalid)")
        }) {
            assertThrows(
                    IllegalArgumentException.class,
                    () -> service.create(
                            Json.read(bad, Draft.class), UUID.randomUUID().toString()));
        }
        assertEquals(count, db.queryForObject("SELECT COUNT(*) FROM simulation_run", Integer.class));
    }

    @ParameterizedTest
    @CsvSource({"120,100,1,true", "80,100,1,false", "91,103,1,false", "100,100,2,true"})
    void business(int capacity, int demand, int delay, boolean accepted) {
        var draft = service.template();
        draft.world().entities().get(3).properties().put("availableCapacity", capacity);
        draft.world().entities().get(2).properties().put("requiredCapacity", demand);
        var json = Json.write(draft)
                .replaceFirst("(?s)(.*)\"delayExpression\":\"1\"", "$1\"delayExpression\":\"" + delay + "\"")
                .replace("\"tick\":3", "\"tick\":" + (2 + delay));
        draft = Json.read(json, Draft.class);
        var trial = service.trial(
                new ScenarioSetup.Trial(draft, "manual", new Decision("ENABLE", "D", Map.of(), "preview", "ENTITY")));
        assertEquals(accepted, trial.accepted(), trial.message());
        String key = UUID.randomUUID().toString();
        String root = service.create(draft, key).id();
        assertEquals(root, service.create(draft, key).id());
        assertEquals("PAUSED", runs.get(root).status());
        assertEquals("UP", status(root, "A"));
        runs.step(root, "start");
        runs.step(root, "start");
        assertEquals("DOWN", status(root, "A"));
        assertEquals(0, runs.state(root).simulationTime());
        runs.step(root, "next");
        assertEquals("DOWN", status(root, "B"));
        assertTrue(runs.events(root, 0).stream().anyMatch(e -> e.eventType().contains("REASONING_REQUEST")));
        runs.step(root, "stop");
        assertEquals("STOPPED", status(root, "C"));
        assertEquals(2, runs.state(root).simulationTime());
        var cut = runs.events(root, 0).getLast().sequence();
        String left = history.fork(root, cut, "control", "left").id();
        String right = history.fork(root, cut, "scheme", "right").id();
        runs.intervene(
                right,
                "activate",
                "manual",
                new Decision("ENABLE", "D", Map.of(), "manual", "ENTITY"),
                runs.state(right).version());
        assertEquals(accepted ? "ACTIVE" : "STANDBY", status(right, "D"));
        assertEquals("STOPPED", status(right, "C"));
        if (!accepted)
            assertTrue(runs.events(right, 0).stream()
                    .anyMatch(e -> e.eventType().equals("ACTION_REJECTED")
                            && e.payload().get("reason").toString().contains("" + capacity)
                            && e.payload().get("reason").toString().contains("" + demand)));
        for (String id : new String[] {left, right}) {
            for (int i = 0; i < 5 && runs.state(id).simulationTime() < 2 + delay; i++) runs.step(id, "go" + i);
            assertEquals(2 + delay, runs.state(id).simulationTime());
            assertEquals("UP", status(id, "E"));
            assertEquals("DOWN", status(id, "B"));
            assertEquals("STOPPED", status(left, "C"));
        }
        assertEquals(accepted ? "RUNNING" : "STOPPED", status(right, "C"));
        assertEquals(
                delay,
                evaluation.read(right, null, null).values().stream()
                        .filter(v -> v.metricId().equals("downtime"))
                        .findFirst()
                        .orElseThrow()
                        .value()
                        .intValue());
        assertEquals(
                "UP",
                service.copy(right).world().entities().getFirst().properties().get("status"));
        assertEquals(
                120, service.template().world().entities().get(3).properties().get("availableCapacity"));
    }

    @Test
    void invalidSupplyNeverPasses() {
        for (String condition : new String[] {"unit", "missing", "disabled", "hidden"}) {
            var d = service.template();
            var props = d.world().entities().get(3).properties();
            switch (condition) {
                case "unit" -> props.put("capacityUnit", "incompatible");
                case "missing" -> props.remove("availableCapacity");
                case "disabled" ->
                    d = Json.read(Json.write(d).replace("\"enabled\":true", "\"enabled\":false"), Draft.class);
                case "hidden" -> d.agents().getLast().visibleEntityIds().remove("C");
                default -> throw new AssertionError();
            }
            var trial = service.trial(
                    new ScenarioSetup.Trial(d, "manual", new Decision("ENABLE", "D", Map.of(), "preview", "ENTITY")));
            assertTrue(!trial.accepted(), condition);
        }
    }

    @Test
    void selectedSubjectsIncludeAuthorizedObjectsOutsideMetricType() throws java.io.IOException {
        String fixture = new org.springframework.core.io.ClassPathResource("fulfillment.json")
                .getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        var draft = Json.read(
                fixture.replace("AUTHORIZED_TYPES", "SELECTED_OBJECTS")
                        .replace("\"subjectIds\": []", "\"subjectIds\": [\"sale_91\",\"sh_72\",\"sh_88\"]"),
                Draft.class);
        var id = service.create(draft, "mixed-types").id();
        runs.step(id, "pay");
        runs.step(id, "ship");
        var result = evaluation.read(id, null, null);
        assertEquals("CRITERIA_MET", result.status());
        assertEquals(1, result.values().getFirst().value().intValue());
        assertEquals(2, result.values().getFirst().eligible());
    }

    @Test
    void fulfillmentUsesDifferentOntologyAndRestrictedCashier() throws java.io.IOException {
        var data = new org.springframework.core.io.ClassPathResource("fulfillment.json")
                .getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        var draft = Json.read(data, Draft.class);
        var id = service.create(draft, "fulfill-order").id();
        runs.step(id, "paid");
        runs.step(id, "dispatch");
        assertEquals("READY", runs.state(id).entities().getFirst().properties().get("dispatch"));
        assertEquals("HELD", runs.state(id).entities().getLast().properties().get("dispatch"));
        assertEquals(
                1, evaluation.read(id, null, null).values().getFirst().value().intValue());
        assertEquals(7, service.copy(id).layout().version());
        var changed = Json.read(data.replace("\"enabled\": true", "\"enabled\": false"), Draft.class);
        assertThrows(IllegalArgumentException.class, () -> service.create(changed, "fulfill-order"));
        var control = service.create(changed, "fulfill-other").id();
        runs.step(control, "paid");
        runs.step(control, "dispatch");
        assertEquals(
                0,
                evaluation.read(control, null, null).values().getFirst().value().intValue());
    }

    @Test
    void preflightRestoresStorageAndEarlierForkRetainsInput() {
        var d = service.template();
        var count = db.queryForObject("SELECT COUNT(*) FROM action_library", Integer.class);
        service.validate(d);
        assertEquals(count, db.queryForObject("SELECT COUNT(*) FROM action_library", Integer.class));
        var run = service.create(d, "pending-initial").id();
        runs.step(run, "once");
        var early = history.fork(run, 1, "before", "early").id();
        assertEquals("UP", status(early, "A"));
        runs.step(early, "start");
        assertEquals("DOWN", status(early, "A"));
    }
}
