package com.trs.studio;
import com.trs.simulation.SimulationTypes.*;
import com.trs.simulation.domain.examples.Examples;
import com.trs.simulation.runtime.RunService;
import com.trs.simulation.state.StateDiff;
import com.trs.simulation.world.WorldService;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.junit.jupiter.api.Assertions.*;

/** Independent durable commit boundary checks. @author czhcc-trsdsj\codexsandboxoffline */
@SpringBootTest(properties={"spring.datasource.url=jdbc:sqlite::memory:","spring.datasource.hikari.maximum-pool-size=1"})
class ReviewerStage2CommitTest {
    @Autowired RunService runs;
    @Autowired WorldService worlds;
    @Autowired JdbcTemplate jdbc;
    @Test void auditWriteFailureRollsBackSnapshotAndReceiptThenSameKeyCanRetry() {
        var world = worlds.create(Examples.informationLeak());
        var agent = new AgentDefinition("reviewer","Reviewer","Review","model",List.of("DISABLE_SYNC"),
                List.of("system_s","system_t"),3);
        var scene = worlds.scenario(new Scenario(null,"isolated-audit-failure",world.id(),List.of(agent),5,100));
        var run = runs.create(scene.id());
        var before = runs.state(run.id());
        var events = runs.events(run.id(),0);
        var action = new Decision("DISABLE_SYNC","system_s",Map.of("destinationId","system_t"),"review","ENTITY");
        jdbc.execute("CREATE TRIGGER reviewer_fail_audit BEFORE INSERT ON simulation_event "+
                "WHEN NEW.event_type = 'WORLD_STATE_CHANGED' BEGIN SELECT RAISE(ABORT,'reviewer fault'); END");
        try {
            assertThrows(DataAccessException.class, () -> runs.intervene(run.id(),"reviewer-01",agent.id(),action,0));
        } finally {
            jdbc.execute("DROP TRIGGER reviewer_fail_audit");
        }
        assertEquals(before,runs.state(run.id()));
        assertEquals(events,runs.events(run.id(),0));
        assertThrows(NoSuchElementException.class,() -> runs.replay(run.id(),1));
        assertEquals(0,jdbc.queryForObject("SELECT COUNT(*) FROM simulation_action_receipt WHERE run_id=?",Integer.class,run.id()));
        var committed = runs.intervene(run.id(),"reviewer-01",agent.id(),action,0);
        assertEquals(1,committed.version());
        var audit = runs.events(run.id(),events.getLast().sequence());
        assertEquals(4,audit.size());
        String identity = (String)audit.getLast().payload().get("actionRunId");
        assertNotNull(identity);
        audit.forEach(e -> {
            assertEquals(identity,e.payload().get("actionRunId"));
            assertEquals("USER_INTERVENTION",e.payload().get("actionOrigin"));
            assertEquals("reviewer",e.payload().get("actorId"));
            assertEquals("reviewer-01",e.payload().get("commandId"));
            assertEquals(0,((Number)e.payload().get("inputVersion")).intValue());
            assertEquals(1,((Number)e.payload().get("outputVersion")).intValue());
        });
        runs.recover();
        assertEquals(committed,runs.intervene(run.id(),"reviewer-01",agent.id(),action,0));
        assertEquals(audit,runs.events(run.id(),events.getLast().sequence()));
        assertThrows(IllegalStateException.class,() -> runs.intervene(run.id(),"reviewer-01",agent.id(),
                new Decision("DISABLE_SYNC","system_s",Map.of("destinationId","system_t"),"different","ENTITY"),0));
    }
    @Test void finalDiffDistinguishesNullFromMissingAndTreatsNumericRepresentationsAsEqual() {
        var prior = new Entity("item","TEST","Item",Map.of("score",5));
        var props = new LinkedHashMap<String,Object>();
        props.put("score",new java.math.BigDecimal("5.00"));
        props.put("nullable",null);
        var changed = new Entity("item","TEST","Item",props);
        var diff = StateDiff.between(new State("r",0,0,List.of(prior),List.of()),
                new State("r",1,0,List.of(changed),List.of()));
        var field = diff.getFirst().fields().getFirst();
        assertEquals(1,diff.getFirst().fields().size());
        assertEquals("properties.nullable",field.code());
        assertFalse(field.beforePresent());
        assertTrue(field.afterPresent());
        assertNull(field.after());
    }
}
