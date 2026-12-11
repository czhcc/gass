package com.trs.simulation.evaluation;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.trs.simulation.evaluation.EvaluationMetrics.Value;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

/** Computes effects and competition ranks for eligible observations. @author czhcc-trsdsj\czhcc */
public final class SchemeEffects {
    private SchemeEffects() {}

    /** Exact change and optional direction-aware improvement ratio. @author czhcc-trsdsj\czhcc */
    public record Delta(
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal difference,
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal improvement,
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal relative) {}

    /** Computes effects for matched, observed buckets with identical units. @author czhcc-trsdsj\czhcc */
    public static Delta delta(Value baseline, Value sample, String direction) {
        if (!usable(baseline)
                || !usable(sample)
                || !Objects.equals(baseline.unit(), sample.unit())
                || !Objects.equals(baseline.group(), sample.group())
                || !baseline.metricId().equals(sample.metricId())) return new Delta(null, null, null);
        var difference = sample.value().subtract(baseline.value());
        var improvement = switch (direction) {
            case "MIN" -> difference.negate();
            case "MAX" -> difference;
            default -> null;
        };
        var relative = improvement == null || baseline.value().signum() <= 0
                ? null
                : improvement.divide(baseline.value(), 6, RoundingMode.HALF_UP);
        return new Delta(difference, improvement, relative);
    }

    /** Only complete values contribute to a comparison. @author czhcc-trsdsj\czhcc */
    public static boolean usable(Value value) {
        return value != null && value.value() != null && "VALUE".equals(value.status());
    }

    /** Ranks comparable values in their declared direction and retains exact ties. @author czhcc-trsdsj\czhcc */
    public static Map<String, Integer> rank(Map<String, BigDecimal> values, String direction) {
        if (!"MIN".equals(direction) && !"MAX".equals(direction)) return Map.of();
        var order = Comparator.<Map.Entry<String, BigDecimal>, BigDecimal>comparing(Map.Entry::getValue);
        if ("MAX".equals(direction)) order = order.reversed();
        var ranked = values.entrySet().stream()
                .sorted(order.thenComparing(Map.Entry::getKey))
                .toList();
        var result = new LinkedHashMap<String, Integer>();
        BigDecimal previous = null;
        int rank = 0;
        for (int i = 0; i < ranked.size(); i++) {
            var entry = ranked.get(i);
            if (previous == null || previous.compareTo(entry.getValue()) != 0) rank = i + 1;
            result.put(entry.getKey(), rank);
            previous = entry.getValue();
        }
        return result;
    }
}
