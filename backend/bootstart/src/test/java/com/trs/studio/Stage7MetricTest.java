package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.evaluation.EvaluationMetrics;
import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import com.trs.simulation.evaluation.EvaluationMetrics.Frame;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** Independently checks frozen Stage 7 metric semantics. @author czhcc-trsdsj\czhcc */
class Stage7MetricTest {
    private static Definition metric(
            String aggregate,
            String observation,
            String field,
            String denominator,
            String group,
            String filter,
            String match,
            String missing,
            String expression) {
        return new Definition(
                "m",
                1,
                "Measure",
                "ITEM",
                aggregate,
                observation,
                field,
                denominator,
                group,
                group == null ? "units" : "MINOR",
                filter,
                match,
                missing,
                4,
                expression,
                "OBSERVE");
    }

    private static Entity item(String id, Object value, String currency) {
        return new Entity(
                id,
                "ITEM",
                id,
                value == null
                        ? Map.of("currency", currency)
                        : Map.of("amount", value, "denominator", 2, "currency", currency));
    }

    @Test
    void aggregatesPreciselyAndSeparatesCurrencyAndMissingValues() {
        var frame = new Frame(3, List.of(item("a", 2, "CNY"), item("b", 4, "CNY"), item("c", 6, "USD")));
        var operations = Map.of("COUNT", "3", "SUM", "12", "AVG", "4", "MAX", "6", "RATIO", "2");
        operations.forEach((op, expected) -> {
            var definition = metric(
                    op,
                    "SNAPSHOT",
                    "COUNT".equals(op) ? null : "amount",
                    "RATIO".equals(op) ? "denominator" : null,
                    null,
                    null,
                    null,
                    "UNKNOWN",
                    null);
            assertEquals(
                    0,
                    new BigDecimal(expected)
                            .compareTo(EvaluationMetrics.evaluate(definition, frame, List.of(), frame)
                                    .getFirst()
                                    .value()),
                    op);
        });
        var split = metric("SUM", "SNAPSHOT", "amount", null, "currency", null, null, "UNKNOWN", null);
        var report = EvaluationMetrics.evaluate(split, frame, List.of(), frame);
        assertEquals(
                List.of("CNY", "USD"),
                report.stream().map(EvaluationMetrics.Value::group).toList());
        assertEquals(0, new BigDecimal("6").compareTo(report.getFirst().value()));
        var missing = new Frame(3, List.of(item("a", null, "CNY")));
        assertEquals(
                "UNKNOWN",
                EvaluationMetrics.evaluate(split, missing, List.of(), missing)
                        .getFirst()
                        .status());
        assertNull(EvaluationMetrics.evaluate(split, missing, List.of(), missing)
                .getFirst()
                .value());
    }

    @Test
    void distinguishesZeroDenominatorAndRejectsInvalidOrUnscopedExpressions() {
        var ratio = metric("RATIO", "SNAPSHOT", "amount", "denominator", null, null, null, "UNKNOWN", null);
        var frame = new Frame(3, List.of(new Entity("a", "ITEM", "a", Map.of("amount", 2, "denominator", 0))));
        assertEquals(
                "UNDEFINED",
                EvaluationMetrics.evaluate(ratio, frame, List.of(), frame)
                        .getFirst()
                        .status());
        for (var expression : List.of("?", "entities.size()", "params.other")) {
            assertThrows(
                    IllegalArgumentException.class,
                    () -> EvaluationMetrics.validate(
                            metric("SUM", "SNAPSHOT", null, null, null, null, null, "UNKNOWN", expression)));
        }
    }

    @Test
    void usesLogicalTimeAndDoesNotCountImportsAsBusinessImpact() {
        var initial = new Frame(0, List.of(new Entity("a", "ITEM", "a", Map.of("status", "UP"))));
        var first = new Frame(1, List.of(new Entity("a", "ITEM", "a", Map.of("status", "DOWN"))));
        var resumed = new Frame(1, initial.entities());
        var downAgain = new Frame(2, first.entities());
        var done = new Frame(
                4, List.of(initial.entities().getFirst(), new Entity("b", "ITEM", "b", Map.of("status", "DOWN"))));
        var changes = List.of(
                new EvaluationMetrics.Change("ACTION", first),
                new EvaluationMetrics.Change("ACTION", resumed),
                new EvaluationMetrics.Change("ACTION", downAgain),
                new EvaluationMetrics.Change("ACTION", new Frame(4, initial.entities())),
                new EvaluationMetrics.Change("IMPORT", done));
        for (var entry : Map.of("EVER", 1, "FINAL", 0, "DURATION", 2).entrySet()) {
            var metric = metric("COUNT", entry.getKey(), null, null, null, "status", "DOWN", "UNKNOWN", null);
            assertEquals(
                    entry.getValue().intValue(),
                    EvaluationMetrics.evaluate(metric, initial, changes, done)
                            .getFirst()
                            .value()
                            .intValueExact());
        }
        var sum = metric("SUM", "SNAPSHOT", "amount", null, null, null, null, "UNKNOWN", null);
        var starting = new Frame(0, List.of(item("a", 100, "CNY")));
        var imported = new Frame(1, List.of(item("a", 100, "CNY"), item("b", 50, "CNY")));
        var finalFrame = new Frame(2, List.of(item("a", 90, "CNY"), item("b", 50, "CNY")));
        var value = EvaluationMetrics.evaluate(
                        sum,
                        starting,
                        List.of(
                                new EvaluationMetrics.Change("IMPORT", imported),
                                new EvaluationMetrics.Change("ACTION", finalFrame)),
                        finalFrame)
                .getFirst();
        assertEquals(50, value.importDelta().intValueExact());
        assertEquals(-10, value.actionDelta().intValueExact());
    }
}
