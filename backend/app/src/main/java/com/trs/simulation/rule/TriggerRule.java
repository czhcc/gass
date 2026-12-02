package com.trs.simulation.rule;

import java.util.List;
import java.util.Map;

/** Declarative rule, versioned independently from the world's Action definitions. @author czhcc-trsdsj\codexsandboxoffline */
public record TriggerRule(
        String id,
        Integer revision,
        String worldId,
        String name,
        String scope,
        String scopeId,
        Boolean enabled,
        Integer priority,
        Trigger trigger,
        String conditionExpression,
        List<TriggerAction> actions,
        List<String> allowedOrigins,
        Grant grant,

        @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
        String responseType,

        @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
        AgentRequest agentRequest) {
    /** Provides input defaults while keeping published revisions explicit. @author czhcc-trsdsj\codexsandboxoffline */
    public TriggerRule {
        revision = revision == null ? 0 : revision;
        enabled = enabled == null || enabled;
        priority = priority == null ? 0 : priority;
    }

    /** Preserves the stage-four Action rule constructor and serialized shape. @author czhcc-trsdsj\codexsandboxoffline */
    public TriggerRule(
            String id,
            Integer revision,
            String worldId,
            String name,
            String scope,
            String scopeId,
            Boolean enabled,
            Integer priority,
            Trigger trigger,
            String conditionExpression,
            List<TriggerAction> actions,
            List<String> allowedOrigins,
            Grant grant) {
        this(
                id,
                revision,
                worldId,
                name,
                scope,
                scopeId,
                enabled,
                priority,
                trigger,
                conditionExpression,
                actions,
                allowedOrigins,
                grant,
                null,
                null);
    }

    /** Frozen request goal, permission ceiling and optional logical merge window. @author czhcc-trsdsj\codexsandboxoffline */
    public record AgentRequest(
            String targetAgentId,
            String objective,
            List<String> scopeIds,
            List<String> allowedActions,
            Long delayTicks,
            String mergeKey,
            Long mergeWindowTicks,

            @com.fasterxml.jackson.annotation.JsonInclude(
                    com.fasterxml.jackson.annotation.JsonInclude.Include.NON_EMPTY)
            Map<String, List<String>> externalIds) {
        /** Takes a copy of any provider-scoped read ceiling. @author czhcc-trsdsj\codexsandboxoffline */
        public AgentRequest {
            var ordered = new java.util.TreeMap<String, List<String>>();
            if (externalIds != null) {
                externalIds.forEach((source, ids) -> ordered.put(source, List.copyOf(ids)));
            }
            externalIds = java.util.Collections.unmodifiableMap(ordered);
        }
    }
    /** Selects one documented kind of simulation change. @author czhcc-trsdsj\codexsandboxoffline */
    public record Trigger(String eventType, String objectType, String property) {}

    /** Plans a delayed invocation of an existing, type-owned Action. @author czhcc-trsdsj\codexsandboxoffline */
    public record TriggerAction(
            String actionType,
            String targetType,
            String targetExpression,
            Map<String, String> parameterExpressions,
            String delayExpression) {}

    /** Caps reads and target selection independently from the rule expressions. @author czhcc-trsdsj\codexsandboxoffline */
    public record Grant(
            List<String> visibleEntityIds,
            List<String> targetTypes,
            List<String> allowedActions,

            @com.fasterxml.jackson.annotation.JsonInclude(
                    com.fasterxml.jackson.annotation.JsonInclude.Include.NON_EMPTY)
            Map<String, List<String>> externalIds) {
        /** Preserves existing rules without external observations. @author czhcc-trsdsj\codexsandboxoffline */
        public Grant(List<String> visibleEntityIds, List<String> targetTypes, List<String> allowedActions) {
            this(visibleEntityIds, targetTypes, allowedActions, Map.of());
        }

        /** Copies the explicit read-only source identities. @author czhcc-trsdsj\codexsandboxoffline */
        public Grant {
            var sources = new java.util.TreeMap<String, List<String>>();
            if (externalIds != null) externalIds.forEach((code, ids) -> sources.put(code, List.copyOf(ids)));
            externalIds = java.util.Collections.unmodifiableMap(sources);
        }
    }
}
