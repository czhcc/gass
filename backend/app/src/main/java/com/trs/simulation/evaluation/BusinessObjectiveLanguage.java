package com.trs.simulation.evaluation;

import com.trs.simulation.SimulationTypes.Entity;
import com.trs.simulation.evaluation.EvaluationContract.Criterion;
import com.trs.simulation.evaluation.EvaluationMetrics.Definition;
import java.math.BigDecimal;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/** Grounds bounded readings in authorized objects, supported fields and explicitly supplied business facts. @author czhcc-trsdsj\czhcc */
public final class BusinessObjectiveLanguage {
    /** Validated facts available when interpreting a draft. @author czhcc-trsdsj\czhcc */
    public record Context(List<Entity> entities, Set<String> states, Set<String> actionTargets, Long configuredTick) {}

    /** A verified reading or the specific missing information. @author czhcc-trsdsj\czhcc */
    public record Reading(
            String mode, String kind, EvaluationContract contract, List<String> issues, List<String> referencedIds) {}

    private static final Pattern TICK = Pattern.compile("(?i)(?:(?<![a-z0-9])T|刻\\s*|tick\\s+)([0-9]{1,10})(?![0-9])");
    private static final Pattern PATH_QUERY = Pattern.compile(
            "(最[多长短]|排序|涉及|经过).{0,24}(路径|链路)|(路径|链路).{0,20}(涉及|排序|最多)|rank.{0,40}paths?|paths?.{0,40}(most|fewest|shortest)");
    private static final Pattern IMPACT_QUERY = Pattern.compile("(控制|阻断|干预|切断).{0,35}(传播范围|传播影响|影响范围|受影响)|"
            + "(reduce|minimize|limit).{0,30}(spread|propagation).{0,40}(interven|block)|"
            + "(block|interven).{0,40}(reduce|limit|minimize).{0,24}(spread|propagation)");
    private static final Pattern DISCOVERY_QUERY =
            Pattern.compile("(是否|有没有|有无|查找|找找|看看|有哪些|能否|还有|能不能).{0,32}(替代|替换|顶替|备选|备用|别的办法|其他办法)|"
                    + "(故障|失效|停机|坏了).{0,28}(什么|哪些|有没有).{0,12}(处理方案|应对方案|恢复办法|解决办法)|"
                    + "(替代|替换|备选|备用).{0,14}(有哪些|是否存在)|"
                    + "(any|look for|find|identify|available).{0,30}(alternatives?|replacements?|backups?)");
    private static final Pattern FUNDS = Pattern.compile("(资金|余额|金额).{0,16}(变化|变动|余额|变化情况|核对)|"
            + "(分析|观察|核对|追踪).{0,24}(资金|余额|金额)|"
            + "(check|analy[sz]e|track|observe).{0,35}(balance|funds|cash)");
    private static final Pattern UNSUPPORTED_FINANCE = Pattern.compile(
            "收益率|利润率|汇率|利率|成交量|均价|手续费|最大回撤|(?i:exchange rate|return on|interest rate|profit margin|drawdown|fees)");
    private static final Pattern COMPARE_PAIR = Pattern.compile("(比较|对照).{0,34}(启用|启动|激活).{0,15}(不启用|不启动|不激活|保持待机)|"
            + "(启用|启动|激活).{0,15}(不启用|不启动|不激活|保持待机).{0,35}(比较|对照)|"
            + "compar.{0,36}(enable|activat|start).{0,18}(without|not|standby)");
    private static final Pattern STATE_QUESTION =
            Pattern.compile("(是否|能否|判断|目标|直到|检查).{0,23}(恢复运行|恢复服务|正常运行|停止运行|保持运行|发生故障)|"
                    + "(restore|recover|resum|running|operating).{0,25}(process|service)|"
                    + "(whether|verify).{0,40}(running|operating|stopped|failed)");
    private static final Pattern COUNT_QUERY = Pattern.compile("(统计|核对|计算).{0,26}(数量|个数|多少)|(count|number of).{0,38}");
    private static final Set<String> ACTIVE_STATES = Set.of("RUNNING", "ACTIVE", "UP", "AVAILABLE", "HEALTHY");
    private static final Set<String> FAILED_STATES = Set.of("FAILED", "FAULTED", "DOWN", "STOPPED", "UNAVAILABLE");

    private BusinessObjectiveLanguage() {}

    /** Resolves a bounded person-ranking question after the user supplies the local graph and starting object. @author czhcc-trsdsj\czhcc */
    public static String pathStart(String objective, String clarification, List<Entity> visible) {
        if (!normalize(objective, true).matches("(请)?(找出|查找|分析|列出)(涉及|经过)(最多人员|人员最多)的(信息传播|传播)?(路径|链路)[。.!！?？]?"))
            return null;
        var bound = Pattern.compile("从([^,，。]+)出发[,，]?在当前授权图谱(内|中)[。.!！]?").matcher(normalize(clarification, true));
        if (!bound.matches()) return null;
        var starts = visible.stream()
                .filter(e -> normalize(e.name(), true).equals(bound.group(1)))
                .map(Entity::id)
                .toList();
        return starts.size() == 1 ? starts.getFirst() : null;
    }

    /** Interprets a bounded query without silently supplying the missing semantics. @author czhcc-trsdsj\czhcc */
    public static Reading interpret(String statement, Context context) {
        return interpret(statement, "", context, null);
    }

    /** Uses optional clarification and a model-selected reading subject to the same grounding rules. @author czhcc-trsdsj\czhcc */
    public static Reading interpret(String objective, String clarification, Context context, String modelKind) {
        String text = normalize(objective + " " + clarification, false);
        var issues = new ArrayList<String>();
        var mentioned = matches(text, context.entities());
        var explicitTicks = new java.util.TreeSet<Long>();
        TICK.matcher(text).results().forEach(m -> explicitTicks.add(Long.parseLong(m.group(1))));
        Long tick = explicitTicks.isEmpty() ? context.configuredTick() : explicitTicks.first();
        String kind = PATH_QUERY.matcher(text).find()
                ? "PATH"
                : COMPARE_PAIR.matcher(text).find()
                        ? "STATE_COMPARISON"
                        : IMPACT_QUERY.matcher(text).find()
                                ? "IMPACT"
                                : DISCOVERY_QUERY.matcher(text).find()
                                        ? "ALTERNATIVE_DISCOVERY"
                                        : FUNDS.matcher(text).find()
                                                ? "BALANCE"
                                                : STATE_QUESTION.matcher(text).find()
                                                        ? "STATE"
                                                        : COUNT_QUERY
                                                                        .matcher(text)
                                                                        .find()
                                                                ? "COUNT"
                                                                : null;
        if (kind == null) kind = modelKind;
        if (kind == null) return unresolved("UNDETERMINED", "UNKNOWN", List.of("UNSUPPORTED_OBJECTIVE"), mentioned);
        if (modelKind != null && !kind.equals(modelKind)) {
            return unresolved("UNDETERMINED", "UNKNOWN", List.of("MODEL_INVALID"), List.of());
        }
        if ("PATH".equals(kind)) {
            return unresolved("ANALYSIS", kind, List.of("PATH_BOUNDARY"), mentioned);
        }
        if ("ALTERNATIVE_DISCOVERY".equals(kind)) {
            return unresolved(
                    "ANALYSIS",
                    kind,
                    List.of(mentioned.size() == 1 ? "DISCOVERY_ONLY" : "DISCOVERY_SUBJECT"),
                    mentioned);
        }
        if ("IMPACT".equals(kind)) {
            if (mentioned.isEmpty()) issues.add("PROPAGATION_SOURCE");
            issues.add("IMPACT_DEFINITION");
            issues.add("COMPARE_SCHEMES");
            if (tick == null) issues.add("OBSERVATION_TIME");
            return unresolved("COMPARE", kind, issues, mentioned);
        }
        String mode = switch (kind) {
            case "BALANCE", "COUNT" -> "ANALYSIS";
            case "STATE_COMPARISON" -> "COMPARE";
            default -> "EVOLUTION";
        };
        if (tick == null) issues.add("OBSERVATION_TIME");
        if (explicitTicks.size() > 1 || tick != null && tick > 1_000_000_000L) issues.add("TIME_CONFLICT");
        List<Definition> definitions = new ArrayList<>();
        List<Criterion> criteria = new ArrayList<>();
        List<String> schemes = new ArrayList<>();
        List<Entity> subjects = mentioned;

        if ("BALANCE".equals(kind)) {
            if (UNSUPPORTED_FINANCE.matcher(objective).find()) issues.add("UNSUPPORTED_MEASURE");
            subjects = mentioned.stream()
                    .filter(e -> e.properties().get("currency") instanceof String
                            && e.properties().get("balanceMinor") instanceof Number)
                    .toList();
            if (subjects.isEmpty()) issues.add("ACCOUNT_SUBJECT");
            for (String type : subjects.stream().map(Entity::type).distinct().toList()) {
                definitions.add(definition(
                        "balance-" + definitions.size(),
                        "Balance",
                        type,
                        "SUM",
                        "balanceMinor",
                        "currency",
                        "MINOR",
                        null,
                        null));
            }
        } else if ("COUNT".equals(kind)) {
            if (subjects.isEmpty()) issues.add("COUNT_SCOPE");
            for (String type : subjects.stream().map(Entity::type).distinct().toList()) {
                definitions.add(definition(
                        "count-" + definitions.size(),
                        "Object count",
                        type,
                        "COUNT",
                        null,
                        null,
                        "objects",
                        null,
                        null));
            }
        } else if ("STATE".equals(kind) || "STATE_COMPARISON".equals(kind)) {
            if ("COMPARE".equals(mode)) {
                var options = mentioned.stream()
                        .filter(e -> context.actionTargets().contains(e.id()) && actionMention(text, e))
                        .toList();
                if (!COMPARE_PAIR.matcher(text).find() || options.size() != 1) issues.add("COMPARE_SCHEMES");
                else {
                    var name = options.getFirst().name();
                    schemes.add("启用 " + name);
                    schemes.add("不启用 " + name);
                    var id = options.getFirst().id();
                    subjects = subjects.stream().filter(e -> !e.id().equals(id)).toList();
                }
            }
            var target = failureGoal(text) ? FAILED_STATES : ACTIVE_STATES;
            String normalizedState = preferredState(text, target);
            int outcomeClause = Math.max(text.lastIndexOf("判断"), text.lastIndexOf("whether"));
            String outcomeText = outcomeClause < 0 ? text : text.substring(outcomeClause);
            subjects = subjects.stream()
                    .filter(e -> e.properties().get("status") instanceof String && stateTarget(outcomeText, e))
                    .toList();
            if (subjects.size() != 1
                    || normalizedState == null
                    || !context.states().contains(normalizedState)) {
                issues.add("OBSERVED_STATE");
            } else {
                definitions.add(definition(
                        "observed-state",
                        "Objects meeting the state",
                        subjects.getFirst().type(),
                        "COUNT",
                        null,
                        null,
                        "objects",
                        "status",
                        normalizedState));
                criteria.add(new Criterion("observed-state", null, "GE", BigDecimal.ONE));
            }
        } else {
            issues.add("UNSUPPORTED_OBJECTIVE");
        }
        if (subjects.stream().map(e -> normalize(e.name(), true)).distinct().count() < subjects.size()) {
            issues.add("AMBIGUOUS_SUBJECT");
        }
        if (!issues.isEmpty()) return unresolved(mode, kind, issues, mentioned);
        return new Reading(
                mode,
                kind,
                new EvaluationContract(
                        0,
                        objective,
                        mode,
                        "SELECTED_OBJECTS",
                        ids(subjects),
                        schemes,
                        tick,
                        definitions,
                        criteria,
                        ""),
                List.of(),
                ids(mentioned));
    }

    private static Reading unresolved(String mode, String kind, List<String> issues, List<Entity> mentioned) {
        return new Reading(mode, kind, null, List.copyOf(issues), ids(mentioned));
    }

    private static List<String> ids(List<Entity> entities) {
        return entities.stream().map(Entity::id).toList();
    }

    private static Definition definition(
            String id,
            String name,
            String type,
            String op,
            String field,
            String grouping,
            String unit,
            String filter,
            String expected) {
        return new Definition(
                id,
                0,
                name,
                type,
                op,
                "SNAPSHOT",
                field,
                null,
                grouping,
                unit,
                filter,
                expected,
                "UNKNOWN",
                0,
                null,
                filter != null ? "TARGET" : "OBSERVE");
    }

    private static List<Entity> matches(String text, List<Entity> entities) {
        String compact = normalize(text, true);
        var candidates = entities.stream()
                .filter(e -> {
                    var name = normalize(e.name(), true);
                    return name.length() >= 2 && compact.contains(name);
                })
                .toList();
        return candidates.stream()
                .filter(e -> candidates.stream()
                        .noneMatch(other -> !other.id().equals(e.id())
                                && normalize(other.name(), true).length()
                                        > normalize(e.name(), true).length()
                                && normalize(other.name(), true).contains(normalize(e.name(), true))))
                .toList();
    }

    private static boolean actionMention(String text, Entity entity) {
        return Pattern.compile("(启用|激活|启动|enable|activate|start).{0,8}" + Pattern.quote(normalize(entity.name(), true)))
                .matcher(normalize(text, true))
                .find();
    }

    private static boolean stateTarget(String text, Entity entity) {
        String name = Pattern.quote(normalize(entity.name(), true));
        return Pattern.compile(name + ".{0,14}(恢复|运行|停止|故障|running|operat|recover|stopped|failed)|"
                        + "(是否|能否|whether).{0,10}" + name)
                .matcher(normalize(text, true))
                .find();
    }

    private static boolean failureGoal(String text) {
        return text.contains("停止运行") || text.contains("保持停机") || text.contains("be stopped");
    }

    private static String preferredState(String text, Set<String> allowed) {
        for (var code : allowed) {
            if (Pattern.compile("(?<![a-z])" + code.toLowerCase(Locale.ROOT) + "(?![a-z])")
                    .matcher(text)
                    .find()) {
                return code;
            }
        }
        if (text.contains("停机") || text.contains("停止运行")) return "STOPPED";
        if (text.contains("恢复") || text.contains("运行") || text.contains("recover") || text.contains("operating")) {
            return "RUNNING";
        }
        return null;
    }

    private static String normalize(String text, boolean compact) {
        String value = Normalizer.normalize(text, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
        return compact ? value.replaceAll("\\s+", "") : value;
    }
}
