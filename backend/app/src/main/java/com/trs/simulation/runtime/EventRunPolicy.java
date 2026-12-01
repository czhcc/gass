package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Run;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.contract.ObjectiveContract.Resolution;
import com.trs.simulation.evidence.ObjectiveEvidence.CompletionCheck;
import com.trs.simulation.evidence.ObjectiveProof;
import com.trs.simulation.graph.KnowledgeCoverage;
import java.util.Objects;

/** Interprets the frozen event-mode clock and evaluation boundaries. @author czhcc-trsdsj\codexsandboxoffline */
final class EventRunPolicy {
    private static final EvaluationPolicy DEFAULT = new EvaluationPolicy(null, null, null, null, null, null, null);
    private final EventClockScheduler queue;
    private final RunStateRepository store;
    private final DurableReasoning reasoning;
    private final ReasoningRequests requests;

    EventRunPolicy(
            EventClockScheduler queue,
            RunStateRepository store,
            DurableReasoning reasoning,
            ReasoningRequests requests) {
        this.queue = queue;
        this.store = store;
        this.reasoning = reasoning;
        this.requests = requests;
    }

    long nextTime(Run run, Scenario scene, State current) {
        var policy = policy(scene);
        var due = nextDue(run.id());
        long now = current.simulationTime();
        if (needsObjectiveRound(run, scene, current) || horizonReached(run.step(), now, policy)) return now;
        if ("OBJECTIVE".equals(policy.completionMode())
                && !policy.requireQuiescence()
                && queue.pendingRuleWork(run.id()) == 0
                && requests.unfinished(run.id()) == 0
                && answered(run.id(), current.version())) {
            long evaluationTime = Math.max(now, earliestTime(policy));
            if (due == null || evaluationTime < due) return evaluationTime;
        }
        var observation = observationTime(policy);
        if (observation != null && now < observation && (due == null || observation < due)) return observation;
        if (due != null) {
            return Math.max(
                    now, policy.horizonSimulationTime() == null ? due : Math.min(due, policy.horizonSimulationTime()));
        }
        if ("HORIZON".equals(policy.completionMode()) && policy.horizonSimulationTime() != null) {
            return policy.horizonSimulationTime();
        }
        return Math.max(now, earliestTime(policy));
    }

    boolean needsObjectiveRound(Run run, Scenario scene, State current) {
        if (scene.objective() == null) return false;
        var policy = policy(scene);
        var observation = observationTime(policy);
        if (observation != null && current.simulationTime() < observation) return false;
        if (run.step() < policy.earliestRound()
                || ("HORIZON".equals(policy.completionMode())
                        && policy.horizonRound() != null
                        && run.step() < policy.horizonRound())) return true;
        if (answered(run.id(), current.version())) return false;
        var coverage = store.knowledgeCoverage(run.id());
        return store.events(run.id(), 0).reversed().stream()
                .noneMatch(event -> "REASONING_ROUND_FINISHED".equals(event.eventType())
                        && event.simulationTime() == current.simulationTime()
                        && event.payload().get("inputVersion") instanceof Number version
                        && version.longValue() == current.version()
                        && KnowledgeCoverage.current(coverage, event.runId(), event.payload()));
    }

    boolean answered(String id, long version) {
        var proofContext = store.objectiveContext(id);
        if (proofContext.current().version() != version) {
            return false;
        }
        var history = store.events(id, 0);
        return history.reversed().stream()
                .anyMatch(event ->
                        ObjectiveProof.recorded(proofContext, history, event).check() == CompletionCheck.SUPPORTED);
    }

    /** Captures the deterministic evaluation boundary and remaining work. @author czhcc-trsdsj\codexsandboxoffline */
    record Verdict(String queueState, long remaining, boolean answered, boolean ready) {}

    Verdict verdict(Run run, Scenario scene, State current) {
        if (reasoning.pending(run.id()) != null) return null;
        var policy = policy(scene);
        long time = current.simulationTime();
        var due = nextDue(run.id());
        long pendingRequests = requests.unfinished(run.id());
        long remaining = queue.unfinished(run.id()) + pendingRequests;
        boolean answered = answered(run.id(), current.version());
        boolean ready = run.step() >= policy.earliestRound() && time >= earliestTime(policy);
        boolean horizon = horizonReached(run.step(), time, policy) && (due == null || due > time);
        if (horizon && (ready || !needsObjectiveRound(run, scene, current))) {
            return new Verdict("HORIZON_REACHED", remaining, answered, ready);
        }
        if (ready
                && answered
                && "OBJECTIVE".equals(policy.completionMode())
                && queue.pendingRuleWork(run.id()) == 0
                && pendingRequests == 0
                && (!policy.requireQuiescence() || remaining == 0)) {
            return new Verdict(remaining == 0 ? "QUIESCENT" : "PENDING", remaining, true, true);
        }
        if (remaining == 0
                && time >= earliestTime(policy)
                && !needsObjectiveRound(run, scene, current)
                && (!"HORIZON".equals(policy.completionMode()) || horizon || policy.horizonSimulationTime() == null)) {
            return new Verdict(
                    "QUIESCENT", 0, answered, ready && (!"HORIZON".equals(policy.completionMode()) || horizon));
        }
        return null;
    }

    private Long nextDue(String id) {
        Long work = queue.nextDue(id);
        Long request = requests.nextDue(id);
        if (request == null) return work;
        return work == null ? request : Math.min(work, request);
    }

    private boolean horizonReached(int round, long time, EvaluationPolicy policy) {
        return policy.horizonSimulationTime() != null && time >= policy.horizonSimulationTime()
                || policy.horizonRound() != null && round >= policy.horizonRound();
    }

    private long earliestTime(EvaluationPolicy policy) {
        long time = policy.earliestSimulationTime();
        var contract = policy.objectiveContract();
        if (contract == null || contract.resolution() != Resolution.RESOLVED || contract.timing() == null) return time;
        var timing = contract.timing();
        if (timing.notBeforeTick() != null) time = Math.max(time, timing.notBeforeTick());
        return timing.observationTick() == null ? time : Math.max(time, timing.observationTick());
    }

    private Long observationTime(EvaluationPolicy policy) {
        var contract = policy.objectiveContract();
        return contract != null && contract.resolution() == Resolution.RESOLVED && contract.timing() != null
                ? contract.timing().observationTick()
                : null;
    }

    EvaluationPolicy policy(Scenario scene) {
        return Objects.requireNonNullElse(scene.evaluationPolicy(), DEFAULT);
    }
}
