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
import java.util.regex.Matcher;
import java.util.regex.Pattern;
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

    private interface StrictLayout {
        @com.fasterxml.jackson.annotation.JsonAnySetter
        default void unknownField(String field, Object value) {
            throw new IllegalArgumentException("Unsupported layout field");
        }
    }

    /** 受控矩形图元与字段绑定，不接收 SVG 源码。 @author agent */
    public record Node(
            String id, int x, int y, String stateField, String labelField, String unitField, Map<String, String> colors)
            implements StrictLayout {}
    /** 展示方向不修改关系方向。 @author agent */
    public record Edge(String id, boolean reverse) implements StrictLayout {}
    /** 只支持离线经纬网，坐标字段及其整数缩放由模板指定。 @author agent */
    public record Geo(String base, String lon, String lat, int scale, Map<String, String> sites, List<String> routes)
            implements StrictLayout {}
    /** 关系来源为可操作对象，目标为需求路径节点。 @author agent */
    public record Search(
            String relation,
            String action,
            String reference,
            String binding,
            List<String> prices,
            List<String> delays,
            String unit,
            String rateObject,
            String rateField,
            Policy policy)
            implements StrictLayout {}
    /** 绑定评价对象的状态字段和一次本地决策的优化目标。 @author agent */
    public record Policy(String mode, String priority, String field, String trigger, String success)
            implements StrictLayout {}
    /** 试算不提交业务状态。 @author agent */
    public record Option(
            String id,
            String edge,
            String target,
            String action,
            boolean accepted,
            String message,
            java.math.BigDecimal estimate,
            String unit,
            java.math.BigDecimal minutes,
            java.math.BigDecimal forecast,
            long version) {}

    private void checkBindings(World w, Draft draft) {
        var geo = draft.layout().geo();
        var objects = w.entities().stream().collect(java.util.stream.Collectors.toMap(x -> x.id(), x -> x));
        if (geo != null) {
            require(
                    "grid-v1".equals(geo.base())
                            && geo.scale() > 0
                            && geo.sites() != null
                            && !geo.sites().isEmpty()
                            && geo.routes() != null
                            && new HashSet<>(geo.routes()).size()
                                    == geo.routes().size(),
                    "Invalid map layout");
            geo.sites().forEach((key, site) -> {
                require(objects.containsKey(key) && objects.containsKey(site), "Unknown map binding");
                var p = objects.get(site).properties();
                require(
                        p.get(geo.lon()) instanceof Number x
                                && Math.abs(x.doubleValue() / geo.scale()) <= 180
                                && p.get(geo.lat()) instanceof Number y
                                && Math.abs(y.doubleValue() / geo.scale()) <= 90,
                        "Invalid map geometry");
            });
            for (var id : geo.routes())
                require(
                        w.relations().stream()
                                .anyMatch(r -> r.id().equals(id)
                                        && geo.sites().containsKey(r.sourceId())
                                        && geo.sites().containsKey(r.targetId())),
                        "Invalid map route");
        }
        var s = draft.search();
        if (s == null) return;
        require(
                w.relationTypes().contains(s.relation())
                        && actor(draft, draft.actor()).allowedActions().contains(s.action())
                        && "CNY".equals(s.unit())
                        && objects.containsKey(s.rateObject())
                        && s.rateField() != null
                        && sum(objects.get(s.rateObject()).properties(), List.of(s.rateField())) != null
                        && s.prices() != null
                        && s.delays() != null
                        && s.reference() != null
                        && s.binding() != null,
                "Invalid candidate query");
        var p = s.policy();
        if (p != null) {
            require(
                    List.of("AUTO", "MANUAL", "OBSERVE").contains(p.mode())
                            && List.of("TIME", "PRICE", "TOTAL").contains(p.priority())
                            && p.field() != null
                            && objects.get(s.rateObject()).properties().containsKey(p.field())
                            && p.success() != null
                            && p.trigger() != null
                            && !p.trigger().equals(p.success()),
                    "Invalid decision policy");
            if ("AUTO".equals(p.mode())) {
                var root = role(draft, "MASTER");
                var worker = role(draft, "ACTION");
                var reader = role(draft, "QUERY");
                require(
                        root.runtime().tools().containsAll(List.of(worker.id(), reader.id()))
                                && reader.runtime().tools().contains("graph_subgraph")
                                && worker.allowedActions().contains(s.action()),
                        "Autonomous policy requires query and authorized action workers");
            }
        }
        for (var keys : List.of(s.prices(), s.delays()))
            require(
                    !keys.isEmpty() && keys.size() <= 16 && keys.size() == new HashSet<>(keys).size(),
                    "Invalid candidate fields");
        for (var link : w.relations())
            if (s.relation().equals(link.relationType()))
                require(objects.get(link.sourceId()).properties().containsKey(s.reference()), "Missing reference");
        var refs = new HashSet<>();
        for (var e : w.entities())
            if (e.properties().containsKey(s.reference())) {
                var ref = e.properties().get(s.reference());
                require(
                        ref instanceof String
                                && refs.add(ref)
                                && objects.containsKey(ref)
                                && w.relations().stream()
                                        .anyMatch(r -> r.enabled()
                                                && r.relationType().equals(s.binding())
                                                && r.sourceId().equals(ref)
                                                && r.targetId().equals(e.id())),
                        "Invalid or duplicate reference");
                require(
                        sum(e.properties(), s.prices()) != null && sum(e.properties(), s.delays()) != null,
                        "Missing price or duration");
            }
    }

    private static java.math.BigDecimal sum(Map<String, Object> p, List<String> fields) {
        var total = java.math.BigDecimal.ZERO;
        for (var key : fields) {
            if (!(p.get(key) instanceof Number n)) return null;
            var amount = new java.math.BigDecimal(n.toString());
            if (amount.signum() < 0) return null;
            total = total.add(amount);
        }
        return total;
    }
    /** 按当前授权投影查找候选并用同一声明式执行器试算，绝不返回试算状态。 @author agent */
    public List<Option> candidates(String id) {
        synchronized (runs) {
            var d = readDraft(db, id);
            if (d == null || d.search() == null || !revoked(db, id).isEmpty()) return List.of();
            var s = d.search();
            var frame = runs.canvasSnapshot(runs.state(id), true);
            var ids = new HashSet<>(actor(d, d.actor()).visibleEntityIds());
            for (var a : d.agents())
                if (List.of("MASTER", "QUERY").contains(a.runtime().role())) ids.retainAll(a.visibleEntityIds());
            if (d.agents().stream()
                    .noneMatch(a -> "QUERY".equals(a.runtime().role())
                            && a.runtime().tools() != null
                            && a.runtime().tools().contains("graph_subgraph"))) return List.of();
            var state = com.trs.simulation.state.VisibilityPolicy.project(frame, ids);
            return options(d, state, actor(d, d.actor()));
        }
    }

    static AgentDefinition role(Draft d, String role) {
        return d.agents().stream()
                .filter(a -> role.equals(a.runtime().role()))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("Missing role " + role));
    }

    static List<Option> options(Draft d, State state, AgentDefinition worker) {
        var s = d.search();
        var rate = state.entities().stream()
                .filter(x -> x.id().equals(s.rateObject()))
                .map(x -> sum(x.properties(), List.of(s.rateField())))
                .filter(java.util.Objects::nonNull)
                .findFirst()
                .orElse(null);
        var options = new ArrayList<Option>();
        for (var r : state.relations()) {
            if (!r.enabled() || !s.relation().equals(r.relationType())) continue;
            var e = state.entities().stream()
                    .filter(x -> x.id().equals(r.sourceId()))
                    .findFirst()
                    .orElseThrow();
            var trial = new DeclarativeActionEngine()
                    .execute(d.world(), worker, new Decision(s.action(), e.id(), Map.of(), "preview", "ENTITY"), state);
            var price = sum(e.properties(), s.prices());
            var minutes = sum(e.properties(), s.delays());
            var forecast = rate != null && minutes != null && price != null && trial.accepted()
                    ? price.add(rate.multiply(minutes)
                            .divide(java.math.BigDecimal.valueOf(60), 2, java.math.RoundingMode.HALF_UP))
                    : null;
            options.add(new Option(
                    e.id(),
                    r.id(),
                    r.targetId(),
                    s.action(),
                    trial.accepted(),
                    trial.message(),
                    price,
                    s.unit(),
                    minutes,
                    forecast,
                    state.version()));
        }
        return options;
    }
    /** 布局版本随运行冻结。 @author agent */
    public record Layout(
            String defaultCanvas, int version, List<Node> nodes, List<Edge> edges, Boolean singleCanvas, Geo geo)
            implements StrictLayout {}
    /** 仅含模型引用，禁止把密钥写入运行配置。 @author agent */
    public record Draft(
            World world,
            List<AgentDefinition> agents,
            List<TriggerRule> rules,
            EvaluationContract evaluation,
            Layout layout,
            Decision initial,
            String actor,
            Search search) {}
    /** 试算参数及权限身份。 @author agent */
    public record Trial(Draft draft, String actor, Decision decision) {}

    /** 每次重新反序列化，保持模板隔离。 @author agent */
    public Draft template() {
        return load("continuity.json");
    }
    /** 读取受控模板目录。 @author agent */
    public Draft template(String key) {
        require(key.matches("[a-z][a-z0-9-]{0,40}"), "Invalid template");
        return load("templates/" + key + ".json");
    }

    private Draft load(String path) {
        try {
            return Json.read(new ClassPathResource(path).getContentAsString(StandardCharsets.UTF_8), Draft.class);
        } catch (IOException ex) {
            throw new IllegalStateException("Template unavailable", ex);
        }
    }

    /** 仅复制冻结的初始数据，不读取最新世界。 @author agent */
    public Draft copy(String id) {
        synchronized (runs) {
            if (!revoked(db, id).isEmpty()) throw new IllegalStateException("Cannot copy a restricted setup");
            return readDraft(db, id);
        }
    }

    static String mode(Draft d) {
        return d == null || d.search() == null || d.search().policy() == null
                ? "MANUAL"
                : d.search().policy().mode();
    }

    static boolean matches(Draft d, State state, boolean recovery) {
        var p = d.search().policy();
        return state.entities().stream()
                .anyMatch(e -> e.id().equals(d.search().rateObject())
                        && (recovery ? p.success() : p.trigger())
                                .equals(e.properties().get(p.field())));
    }

    static Draft readDraft(JdbcTemplate db, String id) {
        var rows = db.queryForList("SELECT draft_json FROM simulation_setup WHERE run_id=?", String.class, id);
        if (rows.isEmpty()) return null;
        return Json.read(rows.getFirst(), Draft.class);
    }
    /** 返回不可变的版本索引。 @author agent */
    public Map<String, Object> summary(String id) {
        synchronized (runs) {
            return summary(db, id);
        }
    }

    static java.util.Set<String> revoked(JdbcTemplate db, String id) {
        return new HashSet<>(db.queryForList("""
                SELECT object_id FROM simulation_knowledge_revocation r
                JOIN simulation_run s ON s.id=r.run_id
                WHERE r.run_id=? AND r.role_id=json_extract(s.scenario_json,'$.team.rootAgentId')
                """, String.class, id));
    }

    static Map<String, Object> summary(JdbcTemplate db, String id) {
        var draft = readDraft(db, id);
        if (draft == null) return Map.of();
        var hidden = revoked(db, id);
        if (!hidden.isEmpty()) {
            // 文本目标和修订名称也可能包含受限身份。仅保留当前可见对象和连线的布局。
            var source = draft.layout();
            var nodes = source.nodes().stream()
                    .filter(n -> !hidden.contains(n.id()))
                    .toList();
            var valid = new HashSet<String>();
            for (var edge : draft.world().relations()) {
                if (!hidden.contains(edge.id())
                        && !hidden.contains(edge.sourceId())
                        && !hidden.contains(edge.targetId())) valid.add(edge.id());
            }
            var edges =
                    source.edges().stream().filter(e -> valid.contains(e.id())).toList();
            var projected = new Layout("graph", source.version(), nodes, edges, false, null);
            return Map.of(
                    "restricted",
                    true,
                    "layout",
                    projected,
                    "objective",
                    "",
                    "tick",
                    draft.evaluation().tick(),
                    "name",
                    "",
                    "revisions",
                    Map.of());
        }
        return Map.of(
                "decisionMode",
                mode(draft),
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
                        && ("graph".equals(layout.defaultCanvas())
                                || "flow".equals(layout.defaultCanvas())
                                || ("map".equals(layout.defaultCanvas()) && layout.geo() != null))
                        && layout.nodes() != null
                        && layout.edges() != null
                        && layout.nodes().size() <= 200
                        && layout.edges().size() <= 1000,
                "Invalid canvas or layout size");
        var mapped = new HashSet<String>();
        for (var node : layout.nodes()) {
            require(node != null && node.id() != null, "Invalid node");
            for (var other : layout.nodes()) {
                if (other == null || other == node) continue;
                require(
                        Math.abs((long) node.x() - other.x()) >= 172 || Math.abs((long) node.y() - other.y()) >= 96,
                        "Overlapping layout nodes: " + node.id() + ", " + other.id());
            }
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
                    edge != null
                            && edge.id() != null
                            && links.add(edge.id())
                            && w.relations().stream()
                                    .anyMatch(r -> r.id().equals(edge.id())
                                            && mapped.contains(r.sourceId())
                                            && mapped.contains(r.targetId())),
                    "Invalid layout relation");
        require(!mapped.isEmpty() || !"flow".equals(layout.defaultCanvas()), "Empty flow layout");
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
            var parsed = objectives.preview(new BusinessObjectiveService.Request(scene, "", null, false));
            var contract = d.evaluation();
            var text = contract.objective();
            // 对明确列出所有方案名称的比较问题，用当前授权契约补充草案，不替代最终确认。
            if (!"COMPARE".equals(contract.mode())
                    || !text.matches("(?is).*(比较|对照|compare).*")
                    || contract.schemes().size() < 2) return parsed;
            var checked = evaluation.preview(scene, contract);
            if (!checked.issues().isEmpty()) return parsed;
            var ticks = Pattern.compile("(?i)(?<![a-z0-9_])T([0-9]+)").matcher(text);
            while (ticks.find()) if (!ticks.group(1).equals(String.valueOf(contract.tick()))) return parsed;
            String compact = text;
            String expanded = text;
            for (var item : checked.subjects()) {
                if (!item.name().endsWith(" " + item.id())) continue;
                var id = Pattern.compile("(?<![a-zA-Z0-9_])" + Pattern.quote(item.id()) + "(?![a-zA-Z0-9_])");
                var label = item.name()
                        .substring(0, item.name().length() - item.id().length())
                        .strip();
                compact = id.matcher(compact).replaceAll("");
                expanded = id.matcher(expanded).replaceAll(Matcher.quoteReplacement(label));
            }
            for (var name : contract.schemes()) {
                var phrase = name.replaceAll("\\s+", "");
                if (phrase.isBlank()
                        || !(text.contains(name)
                                || compact.replaceAll("\\s+", "").contains(phrase)
                                || expanded.replaceAll("\\s+", "").contains(phrase))) return parsed;
            }
            var subjects = checked.subjects().stream()
                    .filter(subject -> contract.subjectIds().isEmpty()
                            || contract.subjectIds().contains(subject.id()))
                    .map(subject -> new BusinessObjectiveService.Subject(subject.name(), subject.type()))
                    .toList();
            var observations = contract.definitions().stream()
                    .map(metric -> new BusinessObjectiveService.Observation(
                            metric.observation(),
                            metric.entityType(),
                            metric.filterField(),
                            metric.filterValue(),
                            metric.groupBy()))
                    .toList();
            return new BusinessObjectiveService.Proposal(
                    contract.mode(),
                    "CONFIGURED",
                    "SCHEME_COMPARISON",
                    subjects,
                    contract.schemes(),
                    observations,
                    contract.tick(),
                    List.of(),
                    "REVIEW_CONFIGURED_METRICS",
                    false,
                    null,
                    null);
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
        checkBindings(w, d);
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
