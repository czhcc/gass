package com.trs.simulation.evaluation;

import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import com.trs.simulation.evaluation.EvaluationMetrics.Value;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.HashMap;
import java.util.List;

/** 仅组合本授权快照内的在前标量。每次计算执行一项有量纲的运算。 @author agent */
public final class DerivedMetric {
    private DerivedMetric() {}
    /** 约束同单位加减与按分钟折算小时费率。 @author agent */
    public static void validate(Definition d, List<Definition> definitions) {
        if (!"DERIVED".equals(d.aggregate())) return;
        var prior = new HashMap<String, Definition>();
        for (var x : definitions) {
            if (x.id().equals(d.id())) break;
            prior.put(x.id(), x);
        }
        if (d.expression() == null || d.expression().length() > 1500)
            throw new IllegalArgumentException("Invalid formula");
        String[] p = d.expression().split(" ");
        if (p.length < 3
                || p.length > 18
                || d.groupBy() != null
                || d.filterField() != null
                || d.denominatorField() != null
                || !"UNKNOWN".equals(d.missingPolicy())) throw new IllegalArgumentException("Invalid scalar formula");
        for (int i = 1; i < p.length; i++) {
            var x = prior.get(p[i]);
            if (x == null || x.groupBy() != null || !"UNKNOWN".equals(x.missingPolicy()))
                throw new IllegalArgumentException("Expected earlier ungrouped metric: " + p[i]);
            boolean valid = switch (p[0]) {
                case "ADD", "SUB" -> d.unit().equals(x.unit());
                case "HOURLY" ->
                    p.length == 3
                            && (i == 1
                                    ? "DURATION".equals(x.observation()) && "object-ticks".equals(x.unit())
                                    : (d.unit() + "/hour").equals(x.unit()));
                default -> false;
            };
            if (!valid) throw new IllegalArgumentException("Invalid operation or incompatible units");
        }
    }
    /** 证据不足时不产生数值，小时费用只在最后除以六十并舍入。 @author agent */
    public static Value calculate(Definition d, List<Value> values) {
        String[] p = d.expression().split(" ");
        int count = 0;
        BigDecimal amount = null;
        for (int i = 1; i < p.length; i++) {
            String id = p[i];
            var rows = values.stream().filter(v -> id.equals(v.metricId())).toList();
            if (rows.size() != 1) break;
            var v = rows.getFirst();
            if ("HOURLY".equals(p[0]) && v.eligible() != 1) break;
            if (!"VALUE".equals(v.status()) || v.value() == null || v.eligible() == 0 || v.missing() != 0) break;
            count++;
            amount = i == 1
                    ? v.value()
                    : switch (p[0]) {
                        case "ADD" -> amount.add(v.value());
                        case "SUB" -> amount.subtract(v.value());
                        case "HOURLY" ->
                            amount.multiply(v.value()).divide(BigDecimal.valueOf(60), d.scale(), RoundingMode.HALF_UP);
                        default -> throw new IllegalArgumentException("Unsupported operator");
                    };
        }
        int missing = p.length - 1 - count;
        return new Value(
                d.id(),
                d.name(),
                "",
                d.unit(),
                missing == 0 ? "VALUE" : "UNKNOWN",
                missing == 0 ? amount.setScale(d.scale(), RoundingMode.HALF_UP) : null,
                count,
                p.length - 1,
                missing,
                null,
                null);
    }
}
