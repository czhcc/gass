package com.trs.simulation.evaluation;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import java.math.BigDecimal;
import java.util.List;

/** Independently frozen business evaluation; does not participate in ObjectiveProof or run termination. @author czhcc-trsdsj\czhcc */
public record EvaluationContract(
        long revision,
        String objective,
        String mode,
        String scope,
        List<String> subjectIds,
        List<String> schemes,
        Long tick,
        List<Definition> definitions,
        List<Criterion> criteria,
        String limits) {
    /** A named metric, optional group, and exact business threshold. @author czhcc-trsdsj\czhcc */
    public record Criterion(
            String metricId,
            String group,
            String operator,
            @JsonFormat(shape = JsonFormat.Shape.STRING) BigDecimal threshold) {}

    /** Deserializes legacy or partial drafts without inventing missing business requirements. @author czhcc-trsdsj\czhcc */
    public EvaluationContract {
        subjectIds = subjectIds == null ? List.of() : List.copyOf(subjectIds);
        schemes = schemes == null ? List.of() : List.copyOf(schemes);
        definitions = definitions == null ? List.of() : List.copyOf(definitions);
        criteria = criteria == null ? List.of() : List.copyOf(criteria);
    }
}
