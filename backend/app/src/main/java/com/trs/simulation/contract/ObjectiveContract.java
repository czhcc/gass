package com.trs.simulation.contract;

import com.fasterxml.jackson.annotation.JsonInclude;

/** Frozen requirements of a text objective. @author czhcc-trsdsj\codexsandboxoffline */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record ObjectiveContract(
        int schemaVersion,
        int parserVersion,
        String objectiveSha256,
        Resolution resolution,
        Scope scope,
        Completeness completeness,
        Proof proof,
        Binding binding,
        Timing timing,
        String reason) {
    /** Whether the submitted inputs determine a consistent objective. @author czhcc-trsdsj\codexsandboxoffline */
    public enum Resolution {
        RESOLVED,
        UNDETERMINED,
        CONFLICT
    }

    /** Domain of the requested conclusion. @author czhcc-trsdsj\codexsandboxoffline */
    public enum Scope {
        RUN_GRAPH,
        EXTERNAL_RANGE,
        EXTERNAL_GRAPH,
        UNDETERMINED
    }

    /** Data the proof must account for. @author czhcc-trsdsj\codexsandboxoffline */
    public enum Completeness {
        QUERY,
        DOMAIN,
        EXISTS
    }

    /** Accepted audit evidence for the requested operation. @author czhcc-trsdsj\codexsandboxoffline */
    public enum Proof {
        LOCAL_RESULT,
        PATH_RANKING,
        OBJECT_OBSERVATION,
        EXTERNAL_POINT,
        EXTERNAL_COVERAGE
    }

    /** Canonical query parameters derived from the objective. @author czhcc-trsdsj\codexsandboxoffline */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Binding(
            String entityId, String from, String to, String rankByType, String providerCode, String selector) {}

    /** Exact observation time and earliest evaluation time are independent of scope. @author czhcc-trsdsj\codexsandboxoffline */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Timing(Long observationTick, Long notBeforeTick) {}
}
