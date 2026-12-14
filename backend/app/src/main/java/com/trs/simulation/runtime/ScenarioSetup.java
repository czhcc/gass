package com.trs.simulation.runtime;

import com.trs.simulation.SimulationTypes.AgentDefinition;
import com.trs.simulation.SimulationTypes.Decision;
import com.trs.simulation.SimulationTypes.EvaluationPolicy;
import com.trs.simulation.SimulationTypes.Outcome;
import com.trs.simulation.SimulationTypes.Run;
import com.trs.simulation.SimulationTypes.Scenario;
import com.trs.simulation.SimulationTypes.SchedulingPolicy;
import com.trs.simulation.SimulationTypes.State;
import com.trs.simulation.SimulationTypes.TeamConfig;
import com.trs.simulation.SimulationTypes.World;
import com.trs.simulation.action.DeclarativeActionEngine;
import com.trs.simulation.action.library.ActionLibraryService;
import com.trs.simulation.common.Json;
import com.trs.simulation.evaluation.EvaluationContract;
import com.trs.simulation.model.ModelService;
import com.trs.simulation.rule.RuleEvaluation;
import com.trs.simulation.rule.TriggerRule;
import com.trs.simulation.rule.TriggerRuleCatalog;
import com.trs.simulation.world.WorldService;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/** 以独立世界和不可变修订组装场景，共用既有创建和校验路径。 @author agent */
@Service
public class ScenarioSetup {
    private final BusinessObjectiveService objectives;
    private final WorldService worlds;
    private final TriggerRuleCatalog catalog;
    private final BusinessEvaluationService evaluation;
    private final ModelService models;
    private final ActionLibraryService actions;
    private final RunService runs;
    private final JdbcTemplate db;
    private final TransactionTemplate tx;

    ScenarioSetup(
            BusinessObjectiveService objectives,
            WorldService worlds,
            TriggerRuleCatalog catalog,
            BusinessEvaluationService evaluation,
            ModelService models,
            ActionLibraryService actions,
            RunService runs,
            JdbcTemplate db,
            TransactionTemplate tx) {
        this.objectives = objectives;
        this.worlds = worlds;
        this.catalog = catalog;
        this.evaluation = evaluation;
        this.models = models;
        this.actions = actions;
        this.runs = runs;
        this.db = db;
        this.tx = tx;
    }
    /** 受控矩形图元与字段绑定，不接收 SVG 源码。 @author agent */
    public record Node(
            String id,
            int x,
            int y,
            String stateField,
            String labelField,
            String unitField,
            Map<String, String> colors) {}
    /** 展示方向不修改关系方向。 @author agent */
    public record Edge(String id, boolean reverse) {}
    /** 布局版本随运行冻结。 @author agent */
    public record Layout(String defaultCanvas, int version, List<Node> nodes, List<Edge> edges, Boolean singleCanvas) {}
    /** 仅含模型引用，禁止把密钥写入运行配置。 @author agent */
    public record Draft(
            World world,
            List<AgentDefinition> agents,
            List<TriggerRule> rules,
            EvaluationContract evaluation,
            Layout layout,
            Decision initial,
            String actor) {}
    /** 试算参数及权限身份。 @author agent */
    public record Trial(Draft draft, String actor, Decision decision) {}

    /** 每次重新反序列化，保持模板隔离。 @author agent */
    public Draft template() {
        try {
            return Json.read(
                    new ClassPathResource("continuity.json").getContentAsString(StandardCharsets.UTF_8), Draft.class);
        } catch (IOException ex) {
            throw new IllegalStateException("Template unavailable", ex);
        }
    }

    /** 仅复制冻结的初始数据，不读取最新世界。 @author agent */
    public Draft copy(String id) {
        return readDraft(db, id);
    }

    private static Draft readDraft(JdbcTemplate db, String id) {
        var rows = db.queryForList("SELECT draft_json FROM simulation_setup WHERE run_id=?", String.class, id);
        if (rows.isEmpty()) return null;
        return Json.read(rows.getFirst(), Draft.class);
    }
    /** 返回不可变的版本索引。 @author agent */
    public Map<String, Object> summary(String id) {
        return summary(db, id);
    }

    static Map<String, Object> summary(JdbcTemplate db, String id) {
        var draft = readDraft(db, id);
        if (draft == null) return Map.of();
        return Map.of(
                "layout",
                draft.layout(),
                "objective",
                draft.evaluation().objective(),
                "tick",
                draft.evaluation().tick(),
                "name",
                draft.world().name(),
                "revisions",
                Json.read(
                        db.queryForObject(
                                "SELECT revisions_json FROM simulation_setup WHERE run_id=?", String.class, id),
                        Map.class));
    }

    private static void require(boolean ok, String message) {
        if (!ok) throw new IllegalArgumentException(message);
    }

    private void validateLayout(World w, Layout layout) {
        require(
                layout != null
                        && layout.version() > 0
                        && ("graph".equals(layout.defaultCanvas()) || "flow".equals(layout.defaultCanvas()))
                        && layout.nodes() != null
                        && layout.edges() != null
                        && layout.nodes().size() <= 200
                        && layout.edges().size() <= 1000,
                "Invalid canvas or layout size");
        var mapped = new HashSet<String>();
        for (var node : layout.nodes()) {
            var entity = w.entities().stream()
                    .filter(e -> e.id().equals(node.id()))
                    .findFirst()
                    .orElseThrow(() -> new IllegalArgumentException("Unknown layout entity"));
            require(
                    mapped.add(node.id()) && node.x() >= 90 && node.x() <= 750 && node.y() >= 55 && node.y() <= 425,
                    "Invalid layout position or duplicate binding");
            var fields = new HashSet<>(entity.properties().keySet());
            w.ontology().types().stream()
                    .filter(t -> t.type().equals(entity.type()) && t.properties() != null)
                    .forEach(t -> t.properties().forEach(p -> fields.add(p.code())));
            for (String field : new String[] {node.stateField(), node.labelField(), node.unitField()})
                require(field == null || field.isBlank() || fields.contains(field), "Unknown layout field: " + field);
            require(
                    node.colors() != null
                            && node.colors().size() <= 64
                            && node.colors().values().stream().allMatch(c -> c != null && c.matches("#[0-9a-fA-F]{6}")),
                    "Unsafe style");
        }
        if (Boolean.TRUE.equals(layout.singleCanvas()) && "flow".equals(layout.defaultCanvas()))
            require(mapped.size() == w.entities().size(), "Flow-only layouts must map every initial object");
        var links = new HashSet<String>();
        for (var edge : layout.edges())
            require(
                    links.add(edge.id())
                            && w.relations().stream()
                                    .anyMatch(r -> r.id().equals(edge.id())
                                            && mapped.contains(r.sourceId())
                                            && mapped.contains(r.targetId())),
                    "Invalid layout relation");
        require(!mapped.isEmpty() || "graph".equals(layout.defaultCanvas()), "Empty flow layout");
    }

    private AgentDefinition actor(Draft d, String id) {
        return d.agents().stream()
                .filter(a -> a.id().equals(id))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("Unknown actor"));
    }
    /** 在回滚事务中校验临时世界，直接调用声明式执行器，不生成收据。 @author agent */
    public Outcome trial(Trial trial) {
        return tx.execute(t -> {
            t.setRollbackOnly();
            var d = trial.draft();
            var w = worlds.create(d.world());
            return new DeclarativeActionEngine()
                    .execute(
                            w,
                            actor(d, trial.actor()),
                            trial.decision(),
                            new State("preview", 0, 0, w.entities(), w.relations()));
        });
    }
    /** 规则试算输入，不保存触发事件。 @author agent */
    public record RuleTrial(Draft draft, int index, Map<String, Object> event) {}

    private TriggerRule bind(World w, TriggerRule r) {
        return new TriggerRule(
                null,
                0,
                w.id(),
                r.name(),
                r.scope(),
                r.scopeId(),
                r.enabled(),
                r.priority(),
                r.trigger(),
                r.conditionExpression(),
                r.actions(),
                r.allowedOrigins(),
                r.grant(),
                r.responseType(),
                r.agentRequest());
    }
    /** 对可见目标执行既有规则计划器。 @author agent */
    public List<RuleEvaluation.Plan> previewRule(RuleTrial request) {
        return tx.execute(t -> {
            t.setRollbackOnly();
            var d = request.draft();
            require(request.index() >= 0 && request.index() < d.rules().size(), "Unknown rule");
            var w = worlds.create(d.world());
            var rule = bind(w, d.rules().get(request.index()));
            catalog.validate(w, rule);
            return RuleEvaluation.preview(
                    rule, new State("preview", 0, 0, w.entities(), w.relations()), request.event());
        });
    }
    /** 本地确定性理解，未能识别时保留手工确认路径。 @author agent */
    public BusinessObjectiveService.Proposal propose(Draft d) {
        return tx.execute(t -> {
            t.setRollbackOnly();
            var w = worlds.create(d.world());
            var root = d.agents().stream()
                    .filter(a ->
                            a.runtime() != null && "MASTER".equals(a.runtime().role()))
                    .findFirst()
                    .orElseThrow(() -> new IllegalArgumentException("Master required"));
            var scene = new Scenario(
                    null,
                    w.name(),
                    w.id(),
                    d.agents(),
                    10,
                    600,
                    new TeamConfig(root.id(), 4, 2, List.of(), List.of(), Map.of()),
                    d.evaluation().objective(),
                    new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 50),
                    new EvaluationPolicy("TEXT_ONLY", 0, 0L, d.evaluation().tick(), null, true, "HORIZON"),
                    List.of(),
                    null);
            return objectives.preview(new BusinessObjectiveService.Request(scene, "", null, false));
        });
    }
    /** 试建完整配置，并回滚所有发布、绑定及暂停运行。 @author agent */
    public void validate(Draft draft) {
        synchronized (runs) {
            tx.executeWithoutResult(t -> {
                t.setRollbackOnly();
                assemble(draft, null);
            });
        }
    }
    /** 相同请求只产生一个运行，不允许换参重试。 @author agent */
    public Run create(Draft draft, String key) {
        require(key != null && key.matches("[a-zA-Z0-9_-]{1,100}"), "Invalid idempotency key");
        synchronized (runs) {
            return tx.execute(t -> {
                var ids = db.queryForList("SELECT run_id FROM simulation_setup WHERE request_key=?", String.class, key);
                if (ids.isEmpty()) return assemble(draft, key);
                var id = ids.getFirst();
                require(Json.write(copy(id)).equals(Json.write(draft)), "Request key reused for different setup");
                return runs.get(id);
            });
        }
    }

    private Run assemble(Draft d, String key) {
        require(
                d != null
                        && d.world() != null
                        && d.agents() != null
                        && d.rules() != null
                        && d.evaluation() != null
                        && d.initial() != null
                        && Json.write(d).length() < 500000,
                "Incomplete or oversized setup");
        require(
                d.rules().size() <= 16
                        && d.agents().size() <= 20
                        && d.agents().stream()
                                .allMatch(a -> a != null
                                        && a.runtime() != null
                                        && a.id() != null
                                        && a.visibleEntityIds() != null
                                        && a.allowedActions() != null),
                "Missing role or invalid budget");
        var w = worlds.create(d.world());
        validateLayout(w, d.layout());
        var revisions = new LinkedHashMap<String, String>();
        for (var type : w.ontology().types())
            for (var a : type.actions()) {
                var entry = actions.create(new ActionLibraryService.Input(w.domainCode(), type.type(), a, 0));
                var saved = actions.publish(entry.id(), entry.version());
                require(saved.definition().equals(a), "Action revision mismatch");
                revisions.put(type.type() + "." + a.actionType(), saved.id() + "@" + saved.revision());
            }
        var ids = new ArrayList<String>();
        for (var r : d.rules()) {
            var bound = bind(w, r);
            var saved = catalog.publish(w, catalog.save(w, null, bound).id());
            ids.add(saved.id());
            revisions.put("R" + ids.size() + " " + saved.name(), saved.id() + "@" + saved.revision());
        }
        var agents = d.agents().stream()
                .map(a -> {
                    String model = "local".equals(a.modelId()) ? models.mock().id() : a.modelId();
                    require(
                            models.list().stream()
                                    .anyMatch(m -> m.id().equals(model) && "mock://local".equals(m.baseUrl())),
                            "Only local simulation models are authorized");
                    return new AgentDefinition(
                            a.id(),
                            a.name(),
                            a.goal(),
                            model,
                            a.allowedActions(),
                            a.visibleEntityIds(),
                            a.maxDecisions(),
                            a.runtime());
                })
                .toList();
        var root = agents.stream()
                .filter(a -> a.runtime() != null && "MASTER".equals(a.runtime().role()))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("Master required"));
        require(
                w.entities().stream().allMatch(e -> root.visibleEntityIds().contains(e.id())),
                "Initial world exceeds configuration visibility");
        var operator = actor(d, d.actor());
        require(
                operator.runtime() != null
                        && "MANUAL".equals(operator.runtime().role())
                        && operator.visibleEntityIds().contains(d.initial().targetId())
                        && operator.allowedActions().contains(d.initial().actionType())
                        && w.entities().stream()
                                .anyMatch(e -> e.id().equals(d.initial().targetId())
                                        && w.ontology().types().stream()
                                                .anyMatch(type -> type.type().equals(e.type())
                                                        && type.actions().stream()
                                                                .anyMatch(a -> a.actionType()
                                                                        .equals(d.initial()
                                                                                .actionType())))),
                "Initial action must be bound and authorized");
        var initial = new DeclarativeActionEngine()
                .execute(w, operator, d.initial(), new State("preview", 0, 0, w.entities(), w.relations()));
        require(
                initial.accepted() || "ACTION_PRECONDITION_FAILED".equals(initial.code()),
                "Invalid initial decision: " + initial.code());
        var tick = d.evaluation().tick();
        require(tick != null && tick > 0 && tick <= 1000000, "Invalid observation tick");
        var scene = worlds.scenario(new Scenario(
                null,
                w.name(),
                w.id(),
                agents,
                10,
                600,
                new TeamConfig(root.id(), 4, 2, List.of(), List.of(), Map.of()),
                null,
                new SchedulingPolicy(1, "EVENT_DRIVEN", "TICK", 50),
                new EvaluationPolicy("TEXT_ONLY", 0, 0L, tick, null, true, "HORIZON"),
                ids,
                null));
        evaluation.confirm(scene.id(), d.evaluation());
        var run = runs.create(scene.id(), 1L);
        db.update(
                "INSERT INTO simulation_setup(run_id,request_key,draft_json,revisions_json) VALUES(?,?,?,?)",
                run.id(),
                key,
                Json.write(d),
                Json.write(revisions));
        return run;
    }
}
