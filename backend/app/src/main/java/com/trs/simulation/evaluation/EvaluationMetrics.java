package com.trs.simulation.evaluation;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.action.expression.CelExpressions;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.stream.Collectors;

/** Computes business metrics over authorized, persisted observation frames. @author czhcc-trsdsj\czhcc */
public final class EvaluationMetrics {
    /** A scenario-local definition, versioned with the confirmed evaluation contract. @author czhcc-trsdsj\czhcc */
    public record Definition(
            String id,
            long revision,
            String name,
            String entityType,
            String aggregate,
            String observation,
            String field,
            String denominatorField,
            String groupBy,
            String unit,
            String filterField,
            String filterValue,
            String missingPolicy,
            Integer scale,
            String expression,
            String direction) {
        /** Older drafts without a direction are for observation alone. @author czhcc-trsdsj\czhcc */
        public Definition {
            if (direction == null) direction = "OBSERVE";
        }
    }

    /** Authoritative authorized entities at a logical time. @author czhcc-trsdsj\czhcc */
    public record Frame(long tick, List<Entity> entities) {}

    /** A persisted action or knowledge change in event order. @author czhcc-trsdsj\czhcc */
    public record Change(String origin, Frame frame) {}

    /** One grouping bucket, with actual sample sizes and optional additive attribution. @author czhcc-trsdsj\czhcc */
    public record Value(
            String metricId,
            String name,
            String group,
            String unit,
            String status,
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal value,
            int observed,
            int eligible,
            int missing,
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal importDelta,
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal actionDelta) {}

    private record Sample(
            String id,
            String group,
            boolean match,
            boolean missing,
            BigDecimal value,
            BigDecimal denominator,
            boolean error) {}

    private record Bucket(BigDecimal value, String status, int observed, int eligible, int missing) {}

    private record Amounts(BigDecimal imported, BigDecimal action) {
        Amounts add(String origin, BigDecimal value) {
            return "IMPORT".equals(origin)
                    ? new Amounts(imported.add(value), action)
                    : new Amounts(imported, action.add(value));
        }
    }

    private static final List<String> AGGREGATES = List.of("COUNT", "SUM", "AVG", "MAX", "RATIO", "DERIVED");
    private static final List<String> OBSERVATIONS = List.of("SNAPSHOT", "FINAL", "EVER", "DURATION");
    private static final BigDecimal ZERO = BigDecimal.ZERO;
    private static final int MAX_SAMPLES = 10_000;

    private EvaluationMetrics() {}

    /** Validates a definition without executing it on an unauthorized graph. @author czhcc-trsdsj\czhcc */
    public static void validate(Definition d) {
        if (blank(d.id())
                || d.id().length() > 80
                || blank(d.name())
                || d.name().length() > 160
                || blank(d.entityType())
                || blank(d.unit())
                || !AGGREGATES.contains(orEmpty(d.aggregate()))
                || !OBSERVATIONS.contains(orEmpty(d.observation()))
                || !List.of("UNKNOWN", "SKIP_WITH_COVERAGE").contains(orEmpty(d.missingPolicy()))
                || !List.of("MIN", "MAX", "TARGET", "OBSERVE").contains(d.direction())
                || d.scale() == null
                || d.scale() < 0
                || d.scale() > 12
                || blank(d.filterField()) != blank(d.filterValue())) {
            throw new IllegalArgumentException("Incomplete or unsupported metric definition");
        }
        if (!"SNAPSHOT".equals(d.observation()) && (!"COUNT".equals(d.aggregate()) || blank(d.filterField()))) {
            throw new IllegalArgumentException("Impact and duration require a count with a business state condition");
        }
        if ("COUNT".equals(d.aggregate()) && !blank(d.expression())
                || !"COUNT".equals(d.aggregate()) && blank(d.field()) == blank(d.expression())
                || "RATIO".equals(d.aggregate()) && blank(d.denominatorField())) {
            throw new IllegalArgumentException("Select a numeric field or expression, and a denominator for a ratio");
        }
        if ("MINOR".equals(d.unit()) && !"currency".equals(d.groupBy())) {
            throw new IllegalArgumentException("Amounts in minor units must be grouped by currency");
        }
        if (!"DERIVED".equals(d.aggregate()) && !blank(d.expression())) CelExpressions.validateMetric(d.expression());
    }

    /** Computes one metric; an unknown or unobserved sample does not become zero. @author czhcc-trsdsj\czhcc */
    public static List<Value> evaluate(Definition d, Frame initial, List<Change> changes, Frame at) {
        validate(d);
        if (at.entities().size() > MAX_SAMPLES) throw new IllegalArgumentException("Evaluation object budget exceeded");
        if (!"SNAPSHOT".equals(d.observation())) return temporal(d, initial, changes, at);
        var end = snapshot(d, at);
        var deltas = attribution(d, initial, changes, end);
        return end.entrySet().stream()
                .map(row -> value(d, row.getKey(), row.getValue(), deltas.get(row.getKey())))
                .toList();
    }

    private static Map<String, Bucket> snapshot(Definition d, Frame frame) {
        var buckets = samples(d, frame).values().stream()
                .collect(Collectors.groupingBy(Sample::group, TreeMap::new, Collectors.toList()));
        if (buckets.isEmpty()) buckets.put("", List.of());
        var result = new TreeMap<String, Bucket>();
        boolean unknownGroup = !blank(d.groupBy())
                && buckets.getOrDefault("", List.of()).stream().anyMatch(Sample::missing);
        buckets.forEach((group, items) -> {
            var reported = aggregate(d, group, items);
            if (unknownGroup && !group.isEmpty() && "VALUE".equals(reported.status())) {
                reported = new Bucket(
                        "UNKNOWN".equals(d.missingPolicy()) ? null : reported.value(),
                        "UNKNOWN".equals(d.missingPolicy()) ? "UNKNOWN" : "PARTIAL",
                        reported.observed(),
                        reported.eligible(),
                        reported.missing());
            }
            result.put(group, reported);
        });
        return result;
    }

    private static Bucket aggregate(Definition d, String group, List<Sample> samples) {
        var observed = samples.stream()
                .filter(s -> s.match() && !s.missing() && !s.error())
                .toList();
        int missing = (int) samples.stream().filter(Sample::missing).count();
        int count = observed.size();
        if (samples.stream().anyMatch(Sample::error)) return new Bucket(null, "ERROR", count, samples.size(), missing);
        if (missing > 0 && ("UNKNOWN".equals(d.missingPolicy()) || group.isEmpty() && !blank(d.groupBy()))) {
            return new Bucket(null, "UNKNOWN", count, samples.size(), missing);
        }
        var sum = observed.stream().map(Sample::value).reduce(ZERO, BigDecimal::add);
        BigDecimal number = switch (d.aggregate()) {
            case "COUNT" -> BigDecimal.valueOf(count);
            case "SUM" -> sum;
            case "MAX" ->
                observed.stream().map(Sample::value).max(BigDecimal::compareTo).orElse(null);
            case "AVG" -> divide(sum, BigDecimal.valueOf(count), d.scale());
            case "RATIO" ->
                divide(sum, observed.stream().map(Sample::denominator).reduce(ZERO, BigDecimal::add), d.scale());
            default -> throw new IllegalArgumentException("Invalid aggregate");
        };
        return new Bucket(
                number,
                number == null ? "UNDEFINED" : missing > 0 ? "PARTIAL" : "VALUE",
                count,
                samples.size(),
                missing);
    }

    private static Map<String, Amounts> attribution(
            Definition d, Frame start, List<Change> changes, Map<String, Bucket> end) {
        if (!List.of("COUNT", "SUM").contains(d.aggregate()) || changes.isEmpty()) return Map.of();
        var previous = snapshot(d, start);
        var result = new TreeMap<String, Amounts>();
        var unproved = new HashSet<String>();
        var zero = new Bucket(ZERO, "VALUE", 0, 0, 0);
        for (var change : changes) {
            var next = snapshot(d, change.frame());
            var keys = new TreeSet<>(previous.keySet());
            keys.addAll(next.keySet());
            for (var group : keys) {
                var a = previous.getOrDefault(group, zero);
                var b = next.getOrDefault(group, zero);
                if (!"VALUE".equals(a.status())
                        || !"VALUE".equals(b.status())
                        || !List.of("IMPORT", "ACTION").contains(change.origin())) {
                    unproved.add(group);
                } else {
                    result.put(
                            group,
                            result.getOrDefault(group, new Amounts(ZERO, ZERO))
                                    .add(change.origin(), b.value().subtract(a.value())));
                }
            }
            previous = next;
        }
        var last = previous;
        result.keySet().removeIf(group -> unproved.contains(group) || !sameAmount(last.get(group), end.get(group)));
        return result;
    }

    private static boolean sameAmount(Bucket a, Bucket b) {
        return a != null
                && b != null
                && "VALUE".equals(a.status())
                && "VALUE".equals(b.status())
                && a.value().compareTo(b.value()) == 0;
    }

    private static List<Value> temporal(Definition d, Frame start, List<Change> changes, Frame at) {
        var previous = samples(d, start);
        var active = new java.util.HashMap<String, Sample>();
        var ever = new java.util.HashMap<String, Sample>();
        var duration = new TreeMap<String, BigDecimal>();
        var unproved = new HashSet<String>();
        var groups = new TreeSet<String>();
        previous.values().forEach(s -> {
            groups.add(s.group());
            if (s.missing()) unproved.add(s.group());
        });
        long tick = start.tick();
        for (var change : changes) {
            long nextTick = change.frame().tick();
            accrue(duration, active, nextTick - tick);
            var next = samples(d, change.frame());
            for (var sample : next.values()) {
                groups.add(sample.group());
                if (sample.missing()) unproved.add(sample.group());
                if (!sample.match() || sample.missing()) continue;
                var before = previous.get(sample.id());
                if (active.containsKey(sample.id())) {
                    active.put(sample.id(), sample);
                } else if ("ACTION".equals(change.origin()) && (before == null || !before.match())) {
                    active.put(sample.id(), sample);
                    ever.putIfAbsent(sample.id(), sample);
                } else if (!List.of("ACTION", "IMPORT").contains(change.origin())
                        && (before == null || !before.match())) {
                    unproved.add(sample.group());
                }
            }
            active.keySet()
                    .removeIf(key -> !next.containsKey(key)
                            || !next.get(key).match()
                            || next.get(key).missing());
            previous = next;
            tick = nextTick;
        }
        accrue(duration, active, at.tick() - tick);
        var finalSamples = samples(d, at);
        finalSamples.values().forEach(s -> {
            groups.add(s.group());
            if (s.missing()) unproved.add(s.group());
        });
        if (groups.isEmpty()) groups.add("");
        var output = new ArrayList<Value>();
        for (String group : groups) {
            int count = (int) ("EVER".equals(d.observation()) ? ever.values() : active.values())
                    .stream().filter(s -> group.equals(s.group())).count();
            BigDecimal number =
                    "DURATION".equals(d.observation()) ? duration.getOrDefault(group, ZERO) : BigDecimal.valueOf(count);
            int eligible = (int) finalSamples.values().stream()
                    .filter(s -> group.equals(s.group()))
                    .count();
            boolean unknown = unproved.contains(group)
                    || unproved.contains("") && !blank(d.groupBy())
                    || !previous.equals(finalSamples);
            output.add(value(
                    d,
                    group,
                    new Bucket(
                            unknown ? null : number, unknown ? "UNKNOWN" : "VALUE", count, eligible, unknown ? 1 : 0),
                    null));
        }
        return List.copyOf(output);
    }

    private static void accrue(Map<String, BigDecimal> durations, Map<String, Sample> active, long ticks) {
        if (ticks < 0) throw new IllegalArgumentException("Observation precedes its evidence");
        if (ticks > 0)
            active.values().forEach(s -> durations.merge(s.group(), BigDecimal.valueOf(ticks), BigDecimal::add));
    }

    private static Map<String, Sample> samples(Definition d, Frame frame) {
        var result = new TreeMap<String, Sample>();
        for (var entity : frame.entities()) {
            if (!d.entityType().equals(entity.type())) continue;
            var properties = entity.properties();
            String group = blank(d.groupBy()) ? "" : Objects.toString(properties.get(d.groupBy()), "");
            if (!blank(d.groupBy()) && group.isBlank()
                    || !blank(d.filterField()) && properties.get(d.filterField()) == null) {
                result.put(entity.id(), new Sample(entity.id(), group, false, true, ZERO, ZERO, false));
                continue;
            }
            boolean match =
                    blank(d.filterField()) || d.filterValue().equals(String.valueOf(properties.get(d.filterField())));
            if (!match || "COUNT".equals(d.aggregate())) {
                result.put(entity.id(), new Sample(entity.id(), group, match, false, BigDecimal.ONE, ZERO, false));
                continue;
            }
            try {
                var raw = blank(d.expression())
                        ? properties.get(d.field())
                        : CelExpressions.evaluateMetric(d.expression(), properties);
                var amount = number(raw);
                var divisor = "RATIO".equals(d.aggregate()) ? number(properties.get(d.denominatorField())) : ZERO;
                result.put(
                        entity.id(),
                        new Sample(
                                entity.id(), group, true, amount == null || divisor == null, amount, divisor, false));
            } catch (IllegalArgumentException e) {
                result.put(entity.id(), new Sample(entity.id(), group, true, false, null, null, true));
            }
        }
        return result;
    }

    private static BigDecimal number(Object raw) {
        if (!(raw instanceof Number)) return null;
        try {
            return new BigDecimal(raw.toString());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static BigDecimal divide(BigDecimal a, BigDecimal b, int scale) {
        return b.signum() == 0 ? null : a.divide(b, scale, RoundingMode.HALF_UP);
    }

    private static Value value(Definition d, String group, Bucket bucket, Amounts deltas) {
        return new Value(
                d.id(),
                d.name(),
                group,
                "DURATION".equals(d.observation()) ? "object-ticks" : d.unit(),
                bucket.status(),
                bucket.value(),
                bucket.observed(),
                bucket.eligible(),
                bucket.missing(),
                deltas == null ? null : deltas.imported(),
                deltas == null ? null : deltas.action());
    }

    private static boolean blank(String s) {
        return s == null || s.isBlank();
    }

    private static String orEmpty(String s) {
        return s == null ? "" : s;
    }
}
