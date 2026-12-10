package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.evaluation.BusinessObjectiveLanguage;
import com.trs.simulation.evaluation.BusinessObjectiveLanguage.Context;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;

/** Exercises grounded business readings independently of the model. @author czhcc-trsdsj\czhcc */
class BusinessObjectiveLanguageTest {
    private static final List<Entity> OBJECTS = List.of(
            new Entity("main", "DEVICE", "主机甲", Map.of("status", "FAILED")),
            new Entity("backup", "DEVICE", "备用机乙", Map.of("status", "STANDBY")),
            new Entity("process", "FLOW", "生产线丙", Map.of("status", "RUNNING")),
            new Entity("book", "ACCOUNT", "账户 A", Map.of("balanceMinor", 10001, "currency", "CNY")),
            new Entity("person", "PERSON", "人员甲", Map.of()));

    @Test
    void bindsComparisonAndReusesConfiguredTimeWithoutInventingActions() {
        var result = BusinessObjectiveLanguage.interpret(
                "主机甲故障后，比较启用和不启用备用机乙两种方案，判断生产线丙能否恢复运行。", new Context(OBJECTS, Set.of("RUNNING"), Set.of("backup"), 3L));
        assertEquals("COMPARE", result.mode());
        assertEquals(List.of("process"), result.contract().subjectIds());
        assertEquals(3L, result.contract().tick());
        assertEquals("RUNNING", result.contract().definitions().getFirst().filterValue());
        assertEquals(2, result.contract().schemes().size());
        assertTrue(result.issues().isEmpty());
    }

    @Test
    void separatesPathProofBankMetricsAndAnUnresolvedIntervention() {
        var ctx = new Context(OBJECTS, Set.of("RUNNING"), Set.of("backup"), null);
        var path = BusinessObjectiveLanguage.interpret("找出涉及最多人员的信息传播路径。", ctx);
        assertEquals("ANALYSIS", path.mode());
        assertNull(path.contract());
        assertTrue(path.issues().contains("PATH_BOUNDARY"));
        var impact = BusinessObjectiveLanguage.interpret("控制哪一个传播节点，可以最大程度减少传播范围？", ctx);
        assertEquals("COMPARE", impact.mode());
        assertTrue(impact.issues().contains("IMPACT_DEFINITION"));
        assertNull(impact.contract());
        var bank = BusinessObjectiveLanguage.interpret("在T2分析账户A的资金变化情况。", ctx);
        assertEquals("ANALYSIS", bank.mode());
        assertEquals("currency", bank.contract().definitions().getFirst().groupBy());
        assertEquals(List.of("book"), bank.contract().subjectIds());
        assertTrue(bank.contract().criteria().isEmpty());
    }

    @Test
    void pathClarificationBindsOnlyAuthorizedUniqueStartingObject() {
        var goal = "找出涉及最多人员的信息传播路径。";
        assertEquals("person", BusinessObjectiveLanguage.pathStart(goal, "从人员甲出发，在当前授权图谱内。", OBJECTS));
        assertNull(BusinessObjectiveLanguage.pathStart(goal, "从没有授权的对象出发，在当前授权图谱内。", OBJECTS));
        assertNull(BusinessObjectiveLanguage.pathStart("找出涉及最多人员的路径，限定终点为人员乙。", "从人员甲出发，在当前授权图谱内。", OBJECTS));
    }

    @Test
    void doesNotSubstituteBalanceForAnUnsupportedFinancialMeasure() {
        var result =
                BusinessObjectiveLanguage.interpret("分析账户A的资金变化和收益率。", new Context(OBJECTS, Set.of(), Set.of(), 0L));
        assertTrue(result.issues().contains("UNSUPPORTED_MEASURE"));
        assertNull(result.contract());
    }

    @Test
    void separatesFindingAlternativesFromEvaluatingKnownOptions() {
        var context = new Context(OBJECTS, Set.of("RUNNING"), Set.of("backup"), null);
        var missing = BusinessObjectiveLanguage.interpret("故障发生时是否有可以替换的方案", context);
        assertEquals(List.of("DISCOVERY_SUBJECT"), missing.issues());
        var known = BusinessObjectiveLanguage.interpret("主机甲坏了，有没有别的办法？", context);
        assertEquals("ANALYSIS", known.mode());
        assertEquals("ALTERNATIVE_DISCOVERY", known.kind());
        assertEquals(List.of("main"), known.referencedIds());
        assertEquals(List.of("DISCOVERY_ONLY"), known.issues());
        assertNull(known.contract());
    }

    @Test
    void modelCannotAddAnUnstatedComparisonAlternative() {
        var result = BusinessObjectiveLanguage.interpret(
                "启用备用机乙后查看生产线丙恢复运行。",
                "",
                new Context(OBJECTS, Set.of("RUNNING"), Set.of("backup"), 3L),
                "STATE_COMPARISON");
        assertTrue(result.issues().contains("COMPARE_SCHEMES"));
        assertNull(result.contract());
    }

    @Test
    void blocksAmbiguousOrUnknownObjectsAndUnsupportedValues() {
        var both = new java.util.ArrayList<>(OBJECTS);
        both.add(new Entity("duplicate", "ACCOUNT", "账户A", Map.of("balanceMinor", 0, "currency", "CNY")));
        assertTrue(BusinessObjectiveLanguage.interpret("T2分析账户A的资金变化情况", new Context(both, Set.of(), Set.of(), null))
                .issues()
                .contains("AMBIGUOUS_SUBJECT"));
        var insufficient =
                BusinessObjectiveLanguage.interpret("分析账户Z的资金变化情况", new Context(OBJECTS, Set.of(), Set.of(), null));
        assertNull(insufficient.contract());
        assertFalse(insufficient.issues().isEmpty());
    }
}
