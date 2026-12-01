import com.trs.simulation.SimulationTypes.Event;
import java.util.*;

class EvidenceFixture {
    static Event graph(long seq, List<String> scope, long version, Map<String,Object> overrides) {
        var result = new HashMap<String,Object>();
        result.put("version", version);
        result.putAll(overrides);
        var payload = new HashMap<String,Object>();
        if (scope != null) payload.put("scopeIds", scope);
        payload.put("result", result);
        return new Event("test-objective", seq, "GRAPH_QUERY_RESULT", 2, "q", payload);
    }

    public static void main(String[] args) throws Exception {
        var evidence = Class.forName(args[0] + ".ObjectiveEvidence");
        var check = evidence.getDeclaredMethod("usableForCompletion", Event.class, Set.class, long.class);
        check.setAccessible(true);
        var scope = Set.of("allowed");
        var events = List.of(
                graph(1,List.of("allowed"),5,Map.of()),
                graph(2,List.of("allowed"),4,Map.of()),
                graph(3,List.of("allowed","outside"),5,Map.of()),
                graph(4,List.of("allowed"),5,Map.of("truncated",true)),
                graph(5,List.of("allowed"),5,Map.of("pathRanking",Map.of("complete",false))),
                graph(6,List.of("allowed"),5,Map.of("pathRanking",Map.of("complete",true,"tiesTruncated",true))),
                new Event("test-objective",7,"ACTION_ACCEPTED",1,"a",Map.of("targetId","allowed","relatedIds",List.of("allowed"))),
                new Event("test-objective",8,"ACTION_REJECTED",1,"a",Map.of("targetId","allowed","relatedIds",List.of("allowed"))),
                graph(9,null,5,Map.of()));
        var expected = List.of(true,false,false,false,false,false,true,false,args[1].equals("baseline"));
        var labels = List.of("current query", "stale query", "out-of-scope query", "truncated query",
                "incomplete path search", "truncated path ties", "historical accepted Action", "rejected Action",
                "legacy query with missing scope IDs (baseline behavior)");
        for (int i = 0; i < events.size(); i++) {
            var actual = check.invoke(null, events.get(i), scope, 5L);
            if (!actual.equals(expected.get(i))) throw new AssertionError(labels.get(i)+": "+actual);
            System.out.println(labels.get(i)+": "+actual);
        }
    }
}
