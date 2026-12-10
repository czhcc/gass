package com.trs.simulation.graph;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.SimulationTypes.Relation;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;

/** Interprets explicit modelled replacement and dependency relationships in an authorized snapshot. @author czhcc-trsdsj\czhcc */
public final class ReplacementOptions {
    public static final String TOOL = "graph_replacement_options";
    public static final String SUBSTITUTES = "SUBSTITUTES_FOR";
    public static final String DEPENDS = "DEPENDS_ON";
    private static final Set<String> FAILED = Set.of("DOWN", "FAILED", "FAULTED", "UNAVAILABLE", "STOPPED", "OFFLINE");
    private static final Set<String> READY = Set.of("STANDBY", "AVAILABLE", "READY");

    private ReplacementOptions() {}

    /** Selects enabled, incoming edges with an explicit replacement or dependency meaning. @author czhcc-trsdsj\czhcc */
    public static List<Relation> edges(List<Relation> edges, String subject) {
        return edges.stream()
                .filter(r -> r.enabled()
                        && subject.equals(r.targetId())
                        && !subject.equals(r.sourceId())
                        && Set.of(SUBSTITUTES, DEPENDS).contains(r.relationType()))
                .toList();
    }

    /** Computes observations and availability per actual relation, without claiming an Action outcome. @author czhcc-trsdsj\czhcc */
    public static Map<String, Object> facts(List<Entity> entities, List<Relation> edges, String subject) {
        var byId = entities.stream().collect(Collectors.toMap(Entity::id, entity -> entity));
        var replacements = new TreeSet<String>();
        var dependents = new TreeSet<String>();
        for (var edge : edges) {
            if (!byId.containsKey(edge.sourceId())) continue;
            (SUBSTITUTES.equals(edge.relationType()) ? replacements : dependents).add(edge.sourceId());
        }
        var candidates = replacements.stream()
                .map(id -> Map.of("id", id, "availability", availability(status(byId.get(id)))))
                .toList();
        String observed = status(byId.get(subject));
        String finding = candidates.isEmpty()
                ? "NO_CANDIDATES"
                : candidates.stream().anyMatch(c -> "AVAILABLE".equals(c.get("availability")))
                        ? "SUPPORTED_CANDIDATES"
                        : candidates.stream().anyMatch(c -> "UNVERIFIED".equals(c.get("availability")))
                                ? "CANDIDATES_NEED_CHECK"
                                : "NO_AVAILABLE_CANDIDATES";
        return Map.of(
                "subjectId",
                subject,
                "status",
                observed,
                "incident",
                FAILED.contains(observed)
                        ? "OBSERVED_FAILURE"
                        : "UNKNOWN".equals(observed) ? "STATE_UNVERIFIED" : "HYPOTHETICAL",
                "dependents",
                List.copyOf(dependents),
                "candidates",
                candidates,
                "finding",
                finding);
    }

    /** Reads the declared operational status of a visible object. @author czhcc-trsdsj\czhcc */
    public static String status(Entity entity) {
        return entity != null && entity.properties().get("status") instanceof String text && !text.isBlank()
                ? text
                : "UNKNOWN";
    }

    private static String availability(String status) {
        if (READY.contains(status)) return "AVAILABLE";
        return FAILED.contains(status) ? "UNAVAILABLE" : "UNVERIFIED";
    }
}
