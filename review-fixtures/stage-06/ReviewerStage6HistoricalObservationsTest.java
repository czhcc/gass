package com.trs.studio;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.common.Json;
import com.trs.simulation.domain.examples.Examples;
import com.trs.simulation.rule.TriggerRule;
import com.trs.simulation.rule.TriggerRuleCatalog;
import com.trs.simulation.scenario.ScenarioProfiles;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.dao.DataAccessException;

/** Measures real provenance, edits and import receipts in the original bank fixture. @author czhcc-trsdsj\codexsandboxoffline */
class ReviewerStage6HistoricalObservationsTest extends ReviewerStage5Support {

    @Autowired
    ScenarioProfiles profiles;

    @Autowired
    TriggerRuleCatalog catalog;

    @Test
    void importsPendingCandidateAfterRolledBackReceiptWithoutUndoingLocalEdits() throws IOException {
        var run = create();
        transfer(run, "writer", "account_a", "account_b", "20.00", "pending-import");
        var before = runs.state(run);
        var candidate = query(run, "A");
        var sources = knowledge.provenance(run, OWNER, "account_a");
        assertTrue(sources.stream().anyMatch(source -> "SIMULATED".equals(source.origin())));

        db.execute("CREATE TRIGGER stage6_historical_failed_import BEFORE INSERT ON simulation_knowledge_import "
                + "BEGIN SELECT RAISE(ABORT,'historical capture rollback'); END");
        try {
            assertThrows(DataAccessException.class, () -> knowledge.commit(run, OWNER, candidate.id()));
        } finally {
            db.execute("DROP TRIGGER stage6_historical_failed_import");
        }
        assertEquals(before, runs.state(run));
        assertTrue(events(run, "WORLD_EXPANDED").isEmpty());
        runs.recover();
        var receipt = knowledge.commit(run, OWNER, candidate.id());
        var replayed = knowledge.commit(run, OWNER, candidate.id());
        assertEquals(receipt, replayed);
        var state = runs.state(run);
        var edge = state.relations().stream()
                .filter(relation -> relation.id().equals("transfer_ab"))
                .findFirst()
                .orElseThrow();
        assertFalse(edge.enabled());
        assertEquals(8000, balance(run, "account_a"));
        assertEquals(2000, balance(run, "account_b"));
        assertEquals(5000, balance(run, imported(run)));
        var after = knowledge.provenance(run, OWNER, "account_a");
        assertTrue(after.containsAll(sources));
        var expansions = events(run, "WORLD_EXPANDED");
        assertEquals(1, expansions.size());
        emit("pending-import.json", Map.of("sourcesBefore", sources, "sourcesAfter", after,
                "before", before, "after", state, "committed", receipt, "replayed", replayed,
                "expansions", expansions, "edge", edge));
    }

    @Test
    void readsHistoricalSimulatedOriginWithoutProviderOrPersistentMutation() throws IOException {
        var run = create();
        ingest(run, "A");
        var account = imported(run);
        transfer(run, "writer", account, "account_a", "1.00", "historical-origin");
        var cut = events(run, "WORLD_STATE_CHANGED").getLast().sequence();
        var atCut = runs.state(run);
        var sources = knowledge.provenance(run, OWNER, account);
        var checkpoint = history.fork(run, cut, "Read simulated history", "history-capture");
        transfer(run, "writer", account, "account_a", "2.00", "later-parent-only");
        var live = runs.state(run);
        var journal = runs.events(run, 0);
        int providerBefore = provider.calls.get();
        var historySnapshot = history.stateAt(run, cut);
        var childSources = knowledge.provenance(checkpoint.id(), OWNER, account);
        var historicalSources = knowledge.provenance(run, OWNER, account, cut);
        int providerAfter = provider.calls.get();
        assertEquals(atCut, historySnapshot);
        assertEquals(sources, historicalSources);
        assertEquals(historicalSources, childSources);
        assertEquals(live, runs.state(run));
        assertEquals(journal, runs.events(run, 0));
        assertEquals(providerBefore, providerAfter);
        emit("historical-read.json", Map.of("atCut", atCut, "historySnapshot", historySnapshot, "liveBefore", live,
                "liveAfter", runs.state(run), "journalBefore", journal, "journalAfter", runs.events(run, 0),
                "sources", historicalSources, "providerBefore", providerBefore, "providerAfter", providerAfter));
    }

    @Test
    void commitsInformationRuleActionWithAnActualAncestorCauseAndIsolatesTheParent() throws IOException {
        var world = worlds.create(Examples.informationLeak());
        var base = profiles.scenario("information", world, models.mock().id(), "Independent information rule", 6);
        var rule = new TriggerRule(null, 0, world.id(), "Independent review propagation", "WORLD", null, true, 20,
                new TriggerRule.Trigger("PROPERTY_CHANGED", "DOCUMENT", "reviewed"), "event.newValue == true",
                List.of(new TriggerRule.TriggerAction("MARK_REVIEWED", "PERSON", "'person_a'", Map.of(), "3")),
                List.of("USER_INTERVENTION"),
                new TriggerRule.Grant(List.of("document_f", "person_a"), List.of("PERSON"), List.of("MARK_REVIEWED")));
        var published = catalog.publish(world, catalog.save(world, null, rule).id());
        var scenario = worlds.scenario(new Scenario(null, base.name(), world.id(), base.agents(), 6, 1000,
                base.team(), null, new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 24), null, List.of(published.id())));
        var parent = runs.create(scenario.id()).id();
        var actor = base.agents().stream()
                .filter(agent -> agent.allowedActions().contains("MARK_REVIEWED"))
                .findFirst().orElseThrow().id();
        runs.intervene(parent, "historical-device-mark", actor,
                new Decision("MARK_REVIEWED", "document_f", Map.of(), "Independent information rule"), 0);
        var before = runs.state(parent);
        var journal = runs.events(parent, 0);
        long cut = events(parent, "WORLD_STATE_CHANGED").getLast().sequence();
        var child = history.fork(parent, cut, "Replay pending information rule", "rule-replay").id();
        for (int step = 0; step < 4 && events(child, "RULE_ACTION_PROCESSED").isEmpty(); step++) {
            runs.step(child, "historical-rule-step-" + step);
        }
        var committed = events(child, "ACTION_ACCEPTED").stream().filter(event ->
                "SYSTEM_RULE".equals(event.payload().get("actionOrigin"))).toList();
        assertEquals(1, committed.size());
        var action = committed.getFirst();
        var ref = (Map<?, ?>) action.payload().get("causeEventRef");
        assertEquals(parent, ref.get("runId"));
        var cause = journal.stream()
                .filter(event -> event.sequence() == ((Number) ref.get("sequence")).longValue())
                .findFirst().orElseThrow();
        assertTrue(cause.sequence() <= cut);
        assertEquals(before, runs.state(parent));
        assertEquals(journal, runs.events(parent, 0));
        emit("leak-causal-action.json", Map.of("action", action, "cause", cause, "cut", cut,
                "parentBefore", before, "parentAfter", runs.state(parent),
                "eventsBefore", journal, "eventsAfter", runs.events(parent, 0)));
    }

    private static void emit(String file, Object data) throws IOException {
        Files.writeString(Path.of(System.getenv("REVIEWER_REPAIR_OUTPUT"), file), Json.write(data));
    }
}
