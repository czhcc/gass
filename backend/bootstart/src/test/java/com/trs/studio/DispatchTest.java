package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.common.Json;
import com.trs.simulation.history.HistoryService;
import com.trs.simulation.runtime.BusinessEvaluationService;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.runtime.ScenarioSetup;
import com.trs.simulation.runtime.ScenarioSetup.Draft;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

/** 对冻结配置、真实调度与干预收据做端到端断言。 @author agent */
@SpringBootTest(properties = {"spring.datasource.url=jdbc:sqlite::memory:"})
class DispatchTest {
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

    private String status(String id, String object) {
        return runs.state(id).entities().stream()
                .filter(e -> object.equals(e.id()))
                .findFirst()
                .orElseThrow()
                .properties()
                .get("status")
                .toString();
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(
            strings = {"ADD cost total", "DIV cost 0", "ADD rate cost", "ADD cost absent"})
    void invalid(String expr) {
        assertThrows(
                IllegalArgumentException.class,
                () -> service.validate(
                        Json.read(Json.write(manualDraft()).replace("ADD cost loss", expr), Draft.class)));
    }

    @Autowired
    com.trs.simulation.runtime.SchemeComparisonService comparisons;

    @Test
    void dispatch() {
        var draft = manualDraft();
        assertEquals("flow", service.template().layout().defaultCanvas());
        var root = service.create(draft, "shared").id();
        for (int i = 0; i < 3; i++) runs.step(root, "step" + i);
        assertEquals("STOPPED", status(root, "C"));
        var cut = runs.events(root, 0).getLast().sequence();
        assertEquals(4, service.candidates(root).size());
        var branches = new java.util.ArrayList<String>();
        for (int i = 0; i <= 4; i++) {
            String target = "D" + i;
            String id = history.fork(root, cut, target, target).id();
            branches.add(id);
            if (i > 0) {
                var choice = new Decision("RESERVE", target, Map.of(), "manual", "ENTITY");
                var version = runs.state(id).version();
                runs.intervene(id, "reserve", "manual", choice, version);
                assertEquals(
                        i == 1 ? "STANDBY" : "RESERVED",
                        status(id, target),
                        () -> runs.events(id, 0).getLast().toString());
            }
            for (int n = 0; n < 7 && runs.state(id).simulationTime() < 602; n++) {
                runs.step(id, "next" + n);
                System.out.println(target + " " + runs.state(id).simulationTime() + " " + status(id, "C") + " "
                        + (i > 0 ? status(id, target) : ""));
            }
            assertEquals(602, runs.state(id).simulationTime());
            assertEquals(i < 2 ? "STOPPED" : "RUNNING", status(id, "C"));
            assertEquals("DOWN", status(id, "B"));
            assertEquals("UP", status(id, "E"));
            var values = evaluation.read(id, null, null).values();
            assertEquals(
                    new int[] {600, 600, 120, 240, 480}[i],
                    values.get(1).value().intValue());
            assertEquals(
                    new int[] {10000, 10000, 11000, 9000, 12000}[i],
                    values.stream()
                            .filter(v -> v.metricId().equals("total"))
                            .findFirst()
                            .orElseThrow()
                            .value()
                            .intValueExact());
        }
        int n = 0;
        for (var m : java.util.List.of("downtime", "cost", "total")) {
            var report = comparisons.compare(branches.getFirst(), branches.subList(1, 5), m, "");
            var winners = report.schemes().stream()
                    .filter(s -> Integer.valueOf(1).equals(s.rank()))
                    .map(s -> s.runId())
                    .toList();
            assertEquals(
                    java.util.List.of(branches.get(new int[] {2, 4, 3}[n++])),
                    winners,
                    () -> report.schemes().stream()
                            .map(s -> s.criteria() + s.reasons())
                            .toList()
                            .toString());
        }
    }

    private String stopped(String json) {
        var id = service.create(
                        Json.read(json, Draft.class),
                        java.util.UUID.randomUUID().toString())
                .id();
        for (int i = 0; i < 3; i++) runs.step(id, "init" + i);
        return id;
    }

    private void intervene(String id, String action, String target) {
        runs.intervene(
                id,
                "manual-" + target,
                "manual",
                new Decision(action, target, Map.of(), "test", "ENTITY"),
                runs.state(id).version());
    }

    private String finish(String id, String metric) {
        for (int i = 0; i < 7 && "PAUSED".equals(runs.get(id).status()); i++) runs.step(id, "go" + i);
        return evaluation.read(id, null, null).values().stream()
                .filter(x -> metric.equals(x.metricId()))
                .findFirst()
                .orElseThrow()
                .value()
                .stripTrailingZeros()
                .toPlainString();
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.CsvSource({
        "0,10000,480,D4",
        "250,10000,480,D3D4",
        "3000,10000,480,D2",
        "1000,6000,240,D3",
        "1000,4000,240,NONE"
    })
    void limits(int rate, int budget, int minutes, String best) {
        var json = Json.write(manualDraft())
                .replace("\"hourRate\":1000", "\"hourRate\":" + rate)
                .replace("\"budget\":10000", "\"budget\":" + budget)
                .replace("\"maxMinutes\":480", "\"maxMinutes\":" + minutes);
        var root = stopped(json);
        var cut = runs.events(root, 0).getLast().sequence();
        var control = history.fork(root, cut, "control", "c").id();
        finish(control, "total");
        var branches = new java.util.LinkedHashMap<String, String>();
        for (var o : service.candidates(root)) {
            var id = history.fork(root, cut, o.id(), o.id()).id();
            intervene(id, "RESERVE", o.id());
            assertEquals(o.accepted(), "RESERVED".equals(status(id, o.id())));
            finish(id, "total");
            branches.put(id, o.id());
        }
        var ranked = comparisons.compare(control, new java.util.ArrayList<>(branches.keySet()), "total", "");
        var winners = ranked.schemes().stream()
                .filter(x -> Integer.valueOf(1).equals(x.rank()))
                .map(x -> branches.get(x.runId()))
                .sorted()
                .collect(java.util.stream.Collectors.joining());
        assertEquals(best, winners.isEmpty() ? "NONE" : winners);
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.CsvSource({
        "90,40,1000,130,11166.67",
        "107,30,1000,137,11283.33",
        "91,30,1,121,9002.02"
    })
    void times(int travel, int install, int rate, int minutes, String expected) {
        var id = stopped(Json.write(manualDraft())
                .replace("\"travelMinutes\":90", "\"travelMinutes\":" + travel)
                .replace("\"installMinutes\":30", "\"installMinutes\":" + install)
                .replace("\"hourRate\":1000", "\"hourRate\":" + rate));
        intervene(id, "RESERVE", "D2");
        assertEquals(expected, finish(id, "total"));
        assertEquals("" + minutes, finish(id, "downtime"));
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(
            strings = {"compatible", "available", "occupied", "capacityUnit", "availableCapacity", "disabled"})
    void rejected(String field) {
        var draft = manualDraft();
        var props = draft.world().entities().stream()
                .filter(e -> "D2".equals(e.id()))
                .findFirst()
                .orElseThrow()
                .properties();
        switch (field) {
            case "capacityUnit" -> props.put(field, "箱");
            case "availableCapacity" -> props.remove(field);
            case "disabled" -> {}
            default -> props.put(field, "occupied".equals(field));
        }
        var json = Json.write(draft);
        if (field.equals("disabled")) json = json.replaceFirst("(\"id\":\"D2B\".*?\"enabled\":)true", "$1false");
        var id = stopped(json);
        assertEquals(
                0,
                service.candidates(id).stream()
                        .filter(o -> o.id().equals("D2") && o.accepted())
                        .count());
        intervene(id, "RESERVE", "D2");
        assertEquals("STANDBY", status(id, "D2"));
        assertEquals("0", finish(id, "cost"));
    }

    @Test
    void equality() {
        var id = stopped(Json.write(manualDraft()).replace("\"availableCapacity\":80", "\"availableCapacity\":100"));
        intervene(id, "RESERVE", "D1");
        assertEquals("1000", finish(id, "cost"));
        assertEquals("60", finish(id, "downtime"));
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(booleans = {true, false})
    void printOrder(boolean matching) throws Exception {
        String input = new org.springframework.core.io.ClassPathResource("print.json")
                .getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        var d = Json.read(matching ? input : input.replace("\"stock\": \"A3\"", "\"stock\": \"B2\""), Draft.class);
        var id = service.create(d, "print" + matching).id();
        runs.step(id, "hold");
        assertEquals(matching, service.candidates(id).getFirst().accepted());
        intervene(id, "BOOK", "press");
        assertEquals(matching ? "210" : "150", finish(id, "total"));
        assertEquals(matching ? "40" : "100", finish(id, "downtime"));
    }

    @Test
    void validation() {
        var d = manualDraft();
        var src = Json.write(d);
        for (var bad : java.util.List.of(
                src.replace("grid-v1", "https://invalid.example"),
                src.replace("113264400", "213264400"),
                src.replace("\"slot\":\"J2\"", "\"slot\":\"J1\""),
                src.replace("\"hourRate\":1000", "\"hourRate\":-1"),
                src.replace("\"unit\":\"CNY\"", "\"unit\":\"USD\""),
                src.replace("\"freight\":1500,", ""),
                src.replace("ADD cost loss", "ADD " + "cost ".repeat(18)))) {
            org.junit.jupiter.api.Assertions.assertNotEquals(src, bad);
            assertThrows(IllegalArgumentException.class, () -> service.validate(Json.read(bad, Draft.class)));
        }
    }

    @Test
    void executionAndRecoveryAreSeparate() {
        var draft = manualDraft();
        var rules = new java.util.ArrayList<>(draft.rules());
        rules.removeLast();
        draft = new Draft(
                draft.world(),
                draft.agents(),
                rules,
                draft.evaluation(),
                draft.layout(),
                draft.initial(),
                draft.actor(),
                draft.search());
        var id = stopped(Json.write(draft));
        intervene(id, "RESERVE", "D2");
        assertEquals("9000", finish(id, "cost"));
        assertEquals("ACTIVE", status(id, "D2"));
        assertEquals("STOPPED", status(id, "C"));
    }

    @Test
    void importReceiptOrder() {
        var fields = new java.util.LinkedHashSet<>(java.util.List.of("zeta", "alpha", "beta"));
        var receipt = new com.trs.simulation.runtime.KnowledgeExpansionService.Receipt(
                "r",
                "provider",
                "v",
                "t",
                1,
                2,
                3,
                4,
                true,
                null,
                Map.of("e", fields),
                java.util.List.of(),
                Map.of(),
                Map.of("e", fields),
                Map.of());
        assertEquals(
                java.util.List.of("alpha", "beta", "zeta"),
                java.util.List.copyOf(receipt.changedFields().get("e")));
        assertEquals(Json.write(receipt), Json.write(Json.read(Json.write(receipt), receipt.getClass())));
    }

    private Draft manualDraft() {
        return Json.read(
                Json.write(service.template("dispatch"))
                        .replace("\"mode\":\"AUTO\"", "\"mode\":\"MANUAL\"")
                        .replace("\"EVOLUTION\"", "\"COMPARE\""),
                Draft.class);
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.CsvSource({
        "TOTAL,1000,10000,D3,9000",
        "TIME,1000,10000,D2,11000",
        "PRICE,1000,10000,D4,12000",
        "TOTAL,3000,10000,D2,15000",
        "TOTAL,1000,3000,NONE,10000"
    })
    void autonomous(String goal, int rate, int budget, String expected, String amount) {
        String json = Json.write(service.template("dispatch"));
        var id = stopped(json.replace("\"priority\":\"TOTAL\"", "\"priority\":\"" + goal + "\"")
                .replace("\"hourRate\":1000", "\"hourRate\":" + rate)
                .replace("\"budget\":10000", "\"budget\":" + budget));
        runs.step(id, "init2");
        assertEquals(amount, finish(id, "total"));
        boolean feasible = !expected.equals("NONE");
        assertEquals(feasible ? "RUNNING" : "STOPPED", status(id, "C"));
        assertEquals(
                feasible ? "CRITERIA_MET" : "CRITERIA_NOT_MET",
                evaluation.read(id, null, null).status());
        if (feasible) assertEquals("ACTIVE", status(id, expected));
        assertEquals("DOWN", status(id, "B"));
        assertEquals(
                feasible ? 1L : 0L,
                runs.events(id, 0).stream()
                        .filter(e -> e.eventType().equals("AGENT_DECISION"))
                        .count());
        assertEquals(feasible ? 2 : 1, runs.get(id).step());
    }

    @Test
    void observeOnly() {
        var id = stopped(Json.write(service.template("dispatch")).replace("\"mode\":\"AUTO\"", "\"mode\":\"OBSERVE\""));
        assertThrows(IllegalStateException.class, () -> intervene(id, "RESERVE", "D2"));
        assertEquals("600", finish(id, "downtime"));
    }

    @Test
    void occupiedAndUnavailable() {
        var draft = service.template("dispatch");
        draft.world().entities().stream()
                .filter(e -> "D3".equals(e.id()))
                .findFirst()
                .orElseThrow()
                .properties()
                .put("occupied", true);
        var id = stopped(Json.write(draft));
        assertEquals("11000", finish(id, "total"));
        assertEquals("ACTIVE", status(id, "D2"));
        var revoked = Json.write(draft).replace("\"allowedActions\":[\"RESERVE\"]", "\"allowedActions\":[]");
        assertThrows(IllegalArgumentException.class, () -> service.validate(Json.read(revoked, Draft.class)));
    }

    @Test
    void noRestorationNoSuccess() {
        var d = service.template("dispatch");
        var rules = new java.util.ArrayList<>(d.rules());
        rules.removeLast();
        var id = stopped(Json.write(new Draft(
                d.world(), d.agents(), rules, d.evaluation(), d.layout(), d.initial(), d.actor(), d.search())));
        assertEquals("600", finish(id, "downtime"));
        assertEquals("ACTIVE", status(id, "D3"));
        assertEquals("STOPPED", status(id, "C"));
        assertEquals(1, runs.get(id).step());
    }
}
