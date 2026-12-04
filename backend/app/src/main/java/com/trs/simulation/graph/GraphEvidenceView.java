package com.trs.simulation.graph;

import com.trs.simulation.SimulationTypes.State;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Display projection of a persisted evidence coordinate. It is not an objective proof. @author czhcc-trsdsj\czhcc */
public record GraphEvidenceView(
        Type type,
        String runId,
        String originRunId,
        long eventSequence,
        long simulationTime,
        long stateVersion,
        boolean historical,
        String scope,
        Set<String> scopeIds,
        State snapshot,
        List<String> entityIds,
        List<String> relationIds,
        List<Path> paths,
        List<Metric> metrics,
        List<CausalLink> causalLinks,
        Set<String> limits,
        Map<String, Object> arguments,
        Map<String, Object> result) {

    /** Graph evidence formats. Unimplemented formats are never returned by this reader. @author czhcc-trsdsj\czhcc */
    public enum Type {
        NODE_RANKING,
        PATH,
        PATH_RANKING,
        SUBGRAPH,
        STATE_CHANGE,
        CAUSAL_CHAIN,
        BRANCH_DIFF,
        PATTERN_MATCH,
        INTERVENTION_RANKING
    }

    /** Ordered vertex path and the vertices contributing to its recorded metric. @author czhcc-trsdsj\czhcc */
    public record Path(List<String> nodeIds, List<Step> steps, List<String> countedNodeIds) {}

    /** Authorized relations compatible with one directed step of a vertex path. @author czhcc-trsdsj\czhcc */
    public record Step(String from, String to, List<String> relationIds, Resolution resolution) {}

    /** Distinguishes exact evidence from unresolved topology. @author czhcc-trsdsj\czhcc */
    public enum Resolution {
        EXACT,
        AMBIGUOUS,
        UNAVAILABLE
    }

    /** Actual algorithm scores and inferred bridge membership. @author czhcc-trsdsj\czhcc */
    public record Metric(String nodeId, double degree, double betweenness, boolean bridge) {}

    /** A real event-to-event link, separate from relations in the world graph. @author czhcc-trsdsj\czhcc */
    public record CausalLink(
            String runId,
            long sequence,
            String viaRunId,
            Long viaSequence,
            String edge,
            String eventType,
            long simulationTime) {}
}
