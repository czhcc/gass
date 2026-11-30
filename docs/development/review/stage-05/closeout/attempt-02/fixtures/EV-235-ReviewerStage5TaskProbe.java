package com.trs.simulation.runtime;

import com.trs.simulation.knowledge.KnowledgeGraphProvider.Query;
import java.util.Set;

/** Reviewer-only bridge to the package-scoped task approval boundary. @author czhcc-trsdsj\codexsandboxoffline */
public final class ReviewerStage5TaskProbe {
    private ReviewerStage5TaskProbe(){}
    private static KnowledgeExpansionService.TaskScope task(String id,boolean narrow) {
        return new KnowledgeExpansionService.TaskScope(id,"reader","writer",Set.of("account_a"),narrow,()->{});
    }
    public static KnowledgeExpansionService.Candidate query(KnowledgeExpansionService k,String run,String id,
            boolean narrow,String source,Query q) {
        return k.queryForTask(run,task(id,narrow),source,q);
    }
    public static void request(KnowledgeExpansionService k,String run,String id,boolean narrow,String candidate) {
        k.requestForTask(run,task(id,narrow),candidate);
    }
}

