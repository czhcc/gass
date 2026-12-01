import com.trs.simulation.SimulationTypes.*;
import java.util.*;

class GraphFixture {
    static void require(boolean condition, String name) {
        if (!condition) throw new AssertionError(name);
        System.out.println("PASS " + name);
    }

    static Entity node(String id, String type) {
        return new Entity(id, type, id, Map.of());
    }

    static Relation edge(String a, String b, boolean active) {
        return new Relation(a + "_" + b, a, b, "LINK", Map.of(), active, "FACT", "reviewer fixture");
    }

    static Map<?, ?> rank(Class<?> graphs, List<Entity> nodes, List<Relation> links, int depth, int limit)
            throws Exception {
        return (Map<?, ?>) graphs.getMethod("rankPaths", List.class, List.class, String.class, String.class,
                        String.class, int.class, int.class)
                .invoke(null, nodes, links, nodes.getFirst().id(), "", "TEAM", depth, limit);
    }

    public static void main(String[] args) throws Exception {
        var graphs = Class.forName(args[0] + ".GraphQueries");
        var nodes = List.of(node("s", "ROOT"), node("b", "TEAM"), node("c", "TEAM"), node("d", "END"));
        var links = List.of(edge("s","b",true), edge("b","c",true), edge("c","b",true),
                edge("c","d",true), edge("s","c",false), edge("d","s",true));
        var r = rank(graphs, nodes, links, 64, 2);
        require(r.get("paths").equals(List.of(List.of("s","b","c"), List.of("s","b","c","d")))
                && r.get("maxCount").equals(2) && r.get("tieCount").equals(2)
                && r.get("complete").equals(true) && r.get("tiesTruncated").equals(false),
                "enabled directed edges, simple paths and two complete equal optima");
        r = rank(graphs, nodes, links, 64, 1);
        require(r.get("paths").equals(List.of(List.of("s","b","c"))) && r.get("tiesTruncated").equals(true)
                && r.get("complete").equals(true), "return truncation preserves complete search");
        r = rank(graphs, nodes, links, 1, 2);
        require(r.get("maxCount").equals(1) && r.get("complete").equals(false), "one-hop depth limit");

        var chain = new ArrayList<Entity>();
        var edges = new ArrayList<Relation>();
        for (int i = 0; i <= 65; i++) {
            chain.add(node("n" + i, "TEAM"));
            if (i > 0) edges.add(edge("n" + (i-1), "n" + i, true));
        }
        var readerType = Class.forName(args[0] + ".RunGraphReadService");
        var reader = readerType.getConstructor().newInstance();
        var read = readerType.getMethod("read", AgentDefinition.class, State.class, String.class, Map.class);
        var visible = chain.stream().map(Entity::id).toList();
        var runtime = new AgentRuntime("QUERY", "query", "Query", List.of("graph_path"));
        var agent = new AgentDefinition("q", "q", "", "mock", List.of(), visible, 2, runtime);
        var state = new State("initial", 0, 0, chain, edges);
        var defaults = Map.of("from","n0","rankByType","TEAM");
        var first = read.invoke(reader, agent, state, "graph_path", defaults);
        var result = (Map<?, ?>) first.getClass().getMethod("result").invoke(first);
        r = (Map<?, ?>) result.get("pathRanking");
        require(r.get("maxDepth").equals(64) && r.get("maxCount").equals(65)
                && r.get("complete").equals(false), "64-hop default and incomplete longer chain");
        try {
            read.invoke(reader, agent, state, "graph_path", Map.of("from","n0","rankByType","TEAM","maxDepth",65));
            throw new AssertionError("65 explicit hops were accepted");
        } catch (java.lang.reflect.InvocationTargetException e) {
            require(e.getCause() instanceof IllegalArgumentException, "65-hop request rejected");
        }
        var reused = first.getClass().getMethod("reused");
        require(reused.invoke(first).equals(false) && reused.invoke(read.invoke(reader, agent, state, "graph_path",
                Map.of("from","n0","to","","rankByType","TEAM","maxDepth",64,"limit",50,"offset",0))).equals(true),
                "normalization hits the same cache entry");
        require(reused.invoke(read.invoke(reader, agent, new State("other", 0, 0, chain, edges), "graph_path", defaults))
                .equals(false), "different run/branch cannot reuse the result");
        var smaller = new AgentDefinition("q", "q", "", "mock", List.of(), visible.subList(0, 65), 2, runtime);
        require(reused.invoke(read.invoke(reader, smaller, state, "graph_path", defaults)).equals(false),
                "different precise scope cannot reuse the result");
        require(reused.invoke(read.invoke(reader, agent, new State("initial", 1, 1, chain, edges), "graph_path", defaults))
                .equals(false), "different version cannot reuse the result");

        var dense = new ArrayList<Entity>();
        var arcs = new ArrayList<Relation>();
        for (int i = 0; i < 10; i++) dense.add(node("v" + i, "TEAM"));
        for (var a : dense) for (var b : dense) if (!a.id().equals(b.id())) arcs.add(edge(a.id(), b.id(), true));
        r = rank(graphs, dense, arcs, 64, 1);
        require(r.get("candidatePaths").equals(49999) && r.get("complete").equals(false)
                && r.get("maxCount").equals(10) && r.get("tiesTruncated").equals(true),
                "50,000 visit ceiling including start, deepest path and return truncation");
    }
}
