package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import com.trs.simulation.evaluation.EvaluationMetrics.Value;
import com.trs.simulation.evaluation.SchemeEffects;
import java.math.BigDecimal;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Verifies comparison arithmetic independently of the engine. @author czhcc-trsdsj\czhcc */
class SchemeEffectsTest {
    @Test
    void improvementHasDirectionAndRequiresAPositiveDenominator() {
        var decrease = SchemeEffects.delta(value("4", "objects"), value("1", "objects"), "MIN");
        assertEquals(new BigDecimal("-3"), decrease.difference());
        assertEquals(new BigDecimal("3"), decrease.improvement());
        assertEquals(new BigDecimal("0.750000"), decrease.relative());
        assertNull(SchemeEffects.delta(value("0", "objects"), value("1", "objects"), "MAX")
                .relative());
        assertNull(
                SchemeEffects.delta(value("4", "USD"), value("1", "CNY"), "MIN").difference());
        assertNull(SchemeEffects.delta(value(null, "objects"), value("1", "objects"), "MIN")
                .improvement());
        assertNull(SchemeEffects.delta(value("4", "objects"), value("1", "objects"), "TARGET")
                .relative());
    }

    @Test
    void ranksEligibleValuesAndPreservesTies() {
        var a = new BigDecimal("1.00");
        var b = new BigDecimal("1");
        assertEquals(
                Map.of("a", 1, "b", 1, "control", 3),
                SchemeEffects.rank(Map.of("a", a, "b", b, "control", new BigDecimal("4")), "MIN"));
        assertEquals(
                Map.of("control", 1, "a", 2, "b", 2),
                SchemeEffects.rank(Map.of("a", a, "b", b, "control", new BigDecimal("4")), "MAX"));
        assertEquals(Map.of(), SchemeEffects.rank(Map.of("a", a), "OBSERVE"));
    }

    private Value value(String value, String unit) {
        return new Value(
                "impact",
                "Impact",
                null,
                unit,
                value == null ? "UNKNOWN" : "VALUE",
                value == null ? null : new BigDecimal(value),
                1,
                1,
                value == null ? 1 : 0,
                null,
                null);
    }
}
