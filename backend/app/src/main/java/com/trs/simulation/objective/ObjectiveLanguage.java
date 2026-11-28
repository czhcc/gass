package com.trs.simulation.objective;

import com.trs.simulation.contract.ObjectiveContract.Proof;
import com.trs.simulation.contract.ObjectiveContract.Scope;
import com.trs.simulation.contract.ObjectiveContract.Timing;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** Bounded compositional grammar for text objectives. @author czhcc-trsdsj\codexsandboxoffline */
final class ObjectiveLanguage {
    private static final Pattern TOKEN =
            Pattern.compile("[\\p{IsHan}]+|[a-z0-9_]+(?:-[a-z0-9_]+)*|[^\\s]", Pattern.CASE_INSENSITIVE);
    private static final Pattern HAN = Pattern.compile("[\\p{IsHan}]+");
    private static final Pattern ID = Pattern.compile("[a-z0-9_]+(?:-[a-z0-9_]+)*");
    private static final Set<String> QUANTIFIERS = Set.of("all", "whole", "every", "entire", "each");
    private static final Set<String> LOCAL = Set.of("current", "authorized", "local");
    private static final Set<String> GRAPHS = Set.of("run", "simulation", "graph", "subgraph");
    private static final Set<String> SOURCES =
            Set.of("source", "provider", "registry", "catalogue", "catalog", "dataset");
    private static final Set<String> OBSERVE = Set.of("inspect", "observe", "review", "reassess", "check", "describe");
    private static final Map<String, String> CHINESE = Map.ofEntries(
            Map.entry("只", "only"),
            Map.entry("仅", "only"),
            Map.entry("对", "in"),
            Map.entry("在", "in"),
            Map.entry("当前", "current"),
            Map.entry("此", "current"),
            Map.entry("授权", "authorized"),
            Map.entry("本地", "local"),
            Map.entry("运行", "run"),
            Map.entry("推演", "simulation"),
            Map.entry("模拟", "simulation"),
            Map.entry("图谱", "graph"),
            Map.entry("子图", "subgraph"),
            Map.entry("路径", "paths"),
            Map.entry("中", "in"),
            Map.entry("内", "in"),
            Map.entry("的", "of"),
            Map.entry("进行", "perform"),
            Map.entry("排名", "rank"),
            Map.entry("排序", "rank"),
            Map.entry("比较", "compare"),
            Map.entry("从", "from"),
            Map.entry("到", "to"),
            Map.entry("所有", "all"),
            Map.entry("全部", "all"),
            Map.entry("全图", "whole graph"),
            Map.entry("外部", "external"),
            Map.entry("数据源", "source"),
            Map.entry("来源", "source"),
            Map.entry("记录", "record"),
            Map.entry("查找", "find"),
            Map.entry("包括", "include"),
            Map.entry("时刻", "tick"),
            Map.entry("时间", "tick"),
            Map.entry("直到", "until"),
            Map.entry("等待", "wait"),
            Map.entry("和", "and"),
            Map.entry("文档", "document"),
            Map.entry("检查", "inspect"),
            Map.entry("人员", "people"));
    private static final List<String> HAN_WORDS = CHINESE.keySet().stream()
            .sorted(Comparator.comparingInt(String::length).reversed())
            .toList();

    private ObjectiveLanguage() {}

    record Parsed(
            Scope domain,
            Proof operation,
            String recordId,
            String from,
            String to,
            String rankType,
            Integer maxDepth,
            String source,
            String selector,
            Timing timing,
            boolean whole,
            boolean complete) {}

    private record Token(String normalized, String raw) {}

    private record Domain(Scope scope, boolean whole, String source, String selector) {
        private Domain(Scope scope, boolean whole) {
            this(scope, whole, null, null);
        }
    }

    static boolean hasExplicitExternalDomain(String objective) {
        return explicitExternalDomain(
                tokenize(objective).stream().map(Token::normalized).toList());
    }

    static Parsed parse(String text) {
        var words = tokenize(text);
        var tokens = words.stream().map(Token::normalized).toList();
        var cursor = new Cursor(words);
        Long observed = cursor.observation();
        cursor.take(",");
        boolean only = cursor.take("only");
        var domain = cursor.location();
        boolean chinese = domain != null && cursor.take("in");
        if (chinese) {
            cursor.take("of");
            cursor.take("in");
        } else if (domain != null) {
            cursor.take(",");
        }
        boolean whole = false;
        String subject = null;
        String from = null;
        String to = null;
        String rankType = null;
        Integer maxDepth = null;
        Proof operation = null;
        if (chinese) {
            boolean paths = cursor.paths();
            cursor.take("perform");
            if (paths && cursor.rank()) {
                operation = Proof.PATH_RANKING;
            }
        } else if (cursor.rank() || cursor.take("compare")) {
            whole = cursor.oneOf(QUANTIFIERS);
            cursor.take("closest");
            boolean people = cursor.people();
            boolean paths = !people && cursor.paths();
            if (people) rankType = "PERSON";
            // An unqualified graph can be bound by a structured declaration, but never counts as explicit locality.
            boolean graph = !people && !paths && cursor.graph();
            if (!people && !paths && !graph) return incomplete(tokens, observed, null);
            if (cursor.take("from")) {
                from = cursor.identifier();
                if (from == null) return incomplete(tokens, observed, null);
            }
            if (cursor.take("to")) {
                to = cursor.identifier();
                if (to == null) return incomplete(tokens, observed, null);
            }
            operation = Proof.PATH_RANKING;
        } else if (cursor.oneOf(OBSERVE)) {
            subject = cursor.identifier();
            cursor.sequence("if", "it", "changes");
            if (subject != null) operation = Proof.OBJECT_OBSERVATION;
        } else if (cursor.oneOf(Set.of("confirm", "verify", "find"))) {
            cursor.take("that");
            boolean limited = cursor.sequence("one", "matching", "record");
            if (cursor.take("record")) {
                subject = cursor.identifier();
            }
            boolean exists = cursor.take("exists");
            if (limited || subject != null && exists) operation = Proof.EXTERNAL_POINT;
        }
        String source = null;
        if (operation == Proof.EXTERNAL_POINT && cursor.take("in")) {
            cursor.take("named");
            if (!cursor.oneOf(SOURCES)) {
                source = cursor.identifier();
                if (source == null) return incomplete(tokens, observed, null);
            }
            domain = new Domain(Scope.EXTERNAL_RANGE, false);
        }
        if (operation == Proof.PATH_RANKING && cursor.sequence("by", "count", "of")) {
            if (rankType != null) return incomplete(tokens, observed, null);
            rankType = cursor.identifier();
            if (rankType == null) return incomplete(tokens, observed, null);
        }
        if (domain == null) {
            cursor.take("only");
            domain = cursor.location();
        } else if (cursor.location() != null) {
            // A second domain requires interpreting its relation to the first. This grammar does not silently drop it.
            return incomplete(tokens, observed, null);
        }
        if (operation == Proof.PATH_RANKING && (cursor.sequence("at", "most") || cursor.take("within"))) {
            Long depth = cursor.tick();
            if (depth == null || depth < 1 || depth > 64 || !cursor.take("hops")) {
                return incomplete(tokens, observed, null);
            }
            maxDepth = depth.intValue();
        }
        Long notBefore = cursor.waitUntil();
        cursor.take(".");
        if (operation == null || !cursor.end() || only && domain == null) {
            return incomplete(tokens, observed, notBefore);
        }
        Scope scope = domain == null ? Scope.UNDETERMINED : domain.scope();
        return new Parsed(
                scope,
                operation,
                subject,
                from,
                to,
                rankType,
                maxDepth,
                source != null ? source : domain == null ? null : domain.source(),
                domain == null ? null : domain.selector(),
                timing(observed, notBefore),
                whole || domain != null && domain.whole(),
                true);
    }

    private static Parsed incomplete(List<String> tokens, Long observed, Long notBefore) {
        // Preserve a known external domain even when the requested operation or selector is unresolved.
        // A mixed or unconsumed local expression never supplies an affirmative local bound.
        Scope scope = explicitExternalDomain(tokens)
                ? Scope.EXTERNAL_GRAPH
                : tokens.stream().anyMatch(SOURCES::contains) ? Scope.EXTERNAL_RANGE : Scope.UNDETERMINED;
        boolean whole = tokens.stream().anyMatch(QUANTIFIERS::contains);
        if (scope == Scope.EXTERNAL_RANGE && whole) scope = Scope.EXTERNAL_GRAPH;
        boolean ranking = tokens.stream().anyMatch(Set.of("rank", "order", "sort", "ranking")::contains)
                && tokens.stream().anyMatch(Set.of("path", "paths", "routes", "people", "person", "persons")::contains);
        return new Parsed(
                scope,
                ranking ? Proof.PATH_RANKING : null,
                null,
                null,
                null,
                null,
                null,
                null,
                null,
                timing(observed, notBefore),
                whole,
                false);
    }

    private static boolean explicitExternalDomain(List<String> tokens) {
        for (int i = 0; i + 1 < tokens.size(); i++) {
            String next = tokens.get(i + 1);
            if ("external".equals(tokens.get(i))
                    && (GRAPHS.contains(next)
                            || SOURCES.contains(next)
                            || "knowledge".equals(next)
                            || "whole".equals(next))) return true;
        }
        return false;
    }

    private static Timing timing(Long observed, Long notBefore) {
        if (observed == null && notBefore == null) return null;
        return new Timing(observed, notBefore);
    }

    private static List<Token> tokenize(String text) {
        if (text == null || text.length() > 4000) return List.of();
        var result = new ArrayList<Token>();
        var matcher = TOKEN.matcher(text.replace('’', '\''));
        while (matcher.find()) {
            String raw = matcher.group();
            String token = raw.toLowerCase(Locale.ROOT);
            if (HAN.matcher(token).matches()) {
                addHanTokens(token, result);
            } else if ("。".equals(token) || "！".equals(token) || "!".equals(token)) {
                result.add(new Token(".", raw));
            } else if ("，".equals(token)) {
                result.add(new Token(",", raw));
            } else if (!Set.of("the", "a", "an").contains(token)) {
                result.add(new Token(token, raw));
            }
        }
        return result;
    }

    private static void addHanTokens(String text, List<Token> result) {
        int start = 0;
        while (start < text.length()) {
            int offset = start;
            String word = HAN_WORDS.stream()
                    .filter(candidate -> text.startsWith(candidate, offset))
                    .findFirst()
                    .orElse(null);
            if (word == null) {
                String unknown = text.substring(start, start + 1);
                result.add(new Token(unknown, unknown));
                start++;
            } else {
                for (String concept : CHINESE.get(word).split(" ")) result.add(new Token(concept, word));
                start += word.length();
            }
        }
    }

    private static final class Cursor {
        private final List<Token> tokens;
        private int index;

        private Cursor(List<Token> tokens) {
            this.tokens = tokens;
        }

        private boolean end() {
            return index == tokens.size();
        }

        private boolean peek(String... alternatives) {
            return !end() && List.of(alternatives).contains(tokens.get(index).normalized());
        }

        private boolean take(String expected) {
            if (!peek(expected)) return false;
            index++;
            return true;
        }

        private boolean oneOf(Set<String> group) {
            if (end() || !group.contains(tokens.get(index).normalized())) return false;
            index++;
            return true;
        }

        private boolean sequence(String... phrase) {
            int start = index;
            for (String token : phrase) {
                if (!take(token)) {
                    index = start;
                    return false;
                }
            }
            return true;
        }

        private boolean rank() {
            return oneOf(Set.of("rank", "order", "sort"))
                    || sequence("produce", "ranking", "of")
                    || sequence("provide", "ranking", "of")
                    || sequence("give", "ranking", "of");
        }

        private boolean paths() {
            return oneOf(Set.of("path", "paths", "routes"));
        }

        private boolean people() {
            return oneOf(Set.of("person", "people", "persons"));
        }

        private boolean graph() {
            boolean found = oneOf(GRAPHS);
            while (oneOf(GRAPHS)) {}
            return found;
        }

        private Domain location() {
            int start = index;
            if (!oneOf(Set.of("in", "within", "inside", "across"))
                    && !sequence("restricted", "to")
                    && !sequence("limited", "to")) {
                return null;
            }
            boolean whole = oneOf(QUANTIFIERS);
            boolean local = false;
            while (oneOf(LOCAL)) local = true;
            boolean external = take("external");
            whole |= oneOf(QUANTIFIERS);
            if (graph() && (local || external)) {
                return new Domain(external ? Scope.EXTERNAL_GRAPH : Scope.RUN_GRAPH, whole);
            }
            if (take("dataset")) {
                String selector = identifier();
                String source = sequence("from", "provider") ? identifier() : null;
                if (selector != null) return new Domain(Scope.EXTERNAL_RANGE, whole, source, selector);
            }
            if (oneOf(SOURCES)) {
                return new Domain(whole ? Scope.EXTERNAL_GRAPH : Scope.EXTERNAL_RANGE, whole);
            }
            index = start;
            return null;
        }

        private String identifier() {
            if (end()
                    || !ID.matcher(tokens.get(index).normalized()).matches()
                    || Set.of("in", "only", "within", "to", "from", "and", "exists")
                            .contains(tokens.get(index).normalized())) {
                return null;
            }
            return tokens.get(index++).raw();
        }

        private Long observation() {
            int start = index;
            if (take("at") || take("in")) {
                take("simulation");
                if (take("tick")) {
                    Long value = tick();
                    if (value != null) return value;
                }
            } else if (!end() && tokens.get(index).normalized().matches("t[0-9]+")) {
                Long value = tickValue(tokens.get(index).normalized().substring(1));
                if (value != null) {
                    index++;
                    return value;
                }
            }
            index = start;
            return null;
        }

        private Long waitUntil() {
            int start = index;
            take("and");
            if (sequence("wait", "until")) {
                take("simulation");
                if (take("tick")) {
                    Long value = tick();
                    if (value != null) return value;
                }
            }
            index = start;
            return null;
        }

        private Long tick() {
            if (end()) return null;
            Long value = tickValue(tokens.get(index).normalized());
            if (value != null) index++;
            return value;
        }

        private Long tickValue(String value) {
            try {
                long tick = Long.parseLong(value);
                return tick >= 0 ? tick : null;
            } catch (NumberFormatException invalid) {
                return null;
            }
        }
    }
}
