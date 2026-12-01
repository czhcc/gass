from http_fixture import ROOT, compare, normalize, save
import json
from collections import Counter

baseline, candidate = [json.loads((ROOT / f"{version}-http-trace.json").read_text(encoding="utf-8")) for version in ("baseline","candidate")]
fields = {"actionRunId","actionOrigin","actorId","commandId","inputVersion","outputVersion","relatedIds","runId","taskId","inputEventId","stateDiff","scopeIds","scopeStatus"}
removed = Counter()
verified_execution = []

def projection(old,new,path=""):
    if isinstance(old,list) and isinstance(new,list):
        return [projection(old[i], val,path+f"/{i}") if i<len(old) else val for i,val in enumerate(new)]
    if isinstance(old,dict) and isinstance(new,dict):
        out = {}
        for key,value in new.items():
            if key in old:
                out[key] = projection(old[key],value,path+'/'+key)
            elif (key == "effectiveArguments" and path.rsplit("/",1)[-1]=="payload"
                  and new.get("tool")=="graph_subgraph" and new.get("arguments")=={}
                  and "result" in new and path in verified_fields):
                removed[key]+=1
            elif key in fields:
                removed[key]+=1
            else: out[key] = value
        return out
    return new

verified_fields=set()
for run,trace in candidate.items():
    events = trace["/events"]
    actions = {}
    for index,event in enumerate(events):
        p=event["payload"]
        if "effectiveArguments" in p or event["eventType"]=="GRAPH_QUERY_RESULT":
            assert event["eventType"]=="GRAPH_QUERY_RESULT" and p["tool"]=="graph_subgraph"
            assert "effectiveArguments" not in baseline[run]["/events"][index]["payload"]
            assert p["arguments"]=={} and p["effectiveArguments"]=={"entityId":"","depth":2,"offset":0,"limit":50}
            assert p["result"]["offset"]==0 and p["result"]["limit"]==50
            verified_fields.add(f"/{run}//events/{index}/payload")
            verified_execution.append({"phase":run,"sequence":event["sequence"],
                "arguments":p["arguments"],"effectiveArguments":p["effectiveArguments"]})
        if event["eventType"] in {"ACTION_PROPOSED","ACTION_ACCEPTED","ACTION_REJECTED","WORLD_STATE_CHANGED","ACTION_TASK_RECEIPT"}:
            assert p["runId"] == event["runId"] and p["actorId"] == event["agentId"]
            assert p["actionOrigin"] in {"AGENT_ACTION","USER_INTERVENTION"} and p["commandId"]
            assert isinstance(p["relatedIds"],list)
            key=p["actionRunId"]
            identity=(p["runId"],p["commandId"],p["actionOrigin"],p["actorId"],p["inputVersion"],p["outputVersion"])
            assert actions.setdefault(key,identity)==identity,(run,event["sequence"])
            if event["eventType"]=="WORLD_STATE_CHANGED":
                assert p["evidence"]=="SIMULATED" and p["stateDiff"] and p["outputVersion"]==p["inputVersion"]+1
def ordered_scopes(value):
    if isinstance(value,list):
        return [ordered_scopes(item) for item in value]
    if isinstance(value,dict):
        result = {key:ordered_scopes(item) for key,item in value.items()}
        if isinstance(result.get("scopeIds"),list):
            scope = result["scopeIds"]
            assert len(scope)==len(set(scope))
            result["scopeIds"] = sorted(scope)
        return result
    return value

assert verified_execution
diffs=compare(normalize(ordered_scopes(baseline)),normalize(ordered_scopes(projection(baseline,candidate))))
assert removed["effectiveArguments"]==len(verified_execution)
counts=Counter("/".join(str(y) for y in item[0].split("/")[-3:]) for item in diffs)
save(ROOT/"stage2-http-analysis.json",{"differences":diffs,"verifiedExtraMetadataCounts":dict(removed),"differenceCount":len(diffs),"verifiedEffectiveArguments":verified_execution})
print(f"New audit identity/version validated. {len(diffs)} differences beyond stage 2 additive metadata.")
for row in diffs[:45]:
    print(repr(row)[:250])
print(counts.most_common(30))


raise SystemExit(bool(diffs))
