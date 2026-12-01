from run_review import ROOT,REPO,write,PYTHON,MVN,JAVA,NODE,PNPM,SETTINGS,capture
from launch import CHROME
from pathlib import Path
import os,sys
sys.path.insert(0,str(ROOT/"trusted-tools"))
import stage6_infra_smoke as smoke
import capture_stage6 as collect
import stage_gate as gate
driver_chunk=r'''
    await call("Page.enable");
    await call("Page.addScriptToEvaluateOnNewDocument", { source: `(() => {
        // Install before the workbench creates its native connection.
        const Native = globalThis.EventSource;
        const listeners = [];
        let current;
        globalThis.EventSource = class extends Native {
            constructor(...args) {
                super(...args);
                if (!current) current = this;
            }
            addEventListener(type, listener, options) {
                if (this === current && type === "simulation") listeners.push([listener, options]);
                return super.addEventListener(type, listener, options);
            }
        };
        globalThis.closeReviewerStream = () => current.close();
        globalThis.replayReviewerStream = after => {
            if (listeners.length === 0) throw Error("No actual application listener");
            const route = new URL(current.url);
            route.searchParams.set("after", String(after));
            const next = new Native(route.toString());
            for (const [listener, options] of listeners) next.addEventListener("simulation", listener, options);
            globalThis.reviewerReplayStream = next;
        };
    })()` });
'''
old_wait='''                await eventually(() => streamConnections >= connectionsAtStart + 2 && streamEvents > previous + 3
                    && lastSequence >= persisted, "reconnected SSE delivered the persisted tail");'''
new_wait='''                await eventually(() => streamConnections >= connectionsAtStart + 1 && lastSequence >= persisted,
                    "first connection delivered the persisted tail");
                const beforeReplay = streamEvents;
                await delay(200);
                await evaluate("closeReviewerStream()");
                await delay(250);
                await evaluate("replayReviewerStream(" + (persisted - 3) + ")");
                await eventually(() => streamConnections >= connectionsAtStart + 2 && streamEvents >= beforeReplay + 3
                    && lastSequence >= persisted, "new EventSource replayed the approved persisted range");'''
original_init=smoke.initialize
original_definitions=smoke.product_definitions

def initialize(root,history,*,real_product=False):
    source,baseline,pin,fixtures=original_init(root,history,real_product=real_product)
    rel="scripts/acceptance/stage6_product_fixture.mjs"
    path=source/rel
    data=path.read_text(encoding="utf-8")
    assert data.count(old_wait)==1 and data.count('    await call("Network.enable");')==1
    data=data.replace('throw Error("workbench operation failed")', 'throw Error(row.exceptionDetails.exception?.description ?? "workbench operation failed")').replace(old_wait,new_wait).replace('    await call("Network.enable");','    await call("Network.enable");\n'+driver_chunk)
    path.write_bytes(data.encode("utf-8"))
    gate.git(source,"-c","core.autocrlf=false","add",rel)
    gate.git(source,"commit","-qm","Pin independent explicit-history replay fixture")
    baseline=gate.git(source,"rev-parse","HEAD").stdout.strip()
    pin["commit"]=baseline
    fixtures[rel]=collect.file_digest(path)
    write(ROOT/"reviewer-replay-fixture-sha.json",{"fixture":rel,"sha256":fixtures[rel],"sampleBaseline":baseline})
    return source,baseline,pin,fixtures

def definitions(fixtures,**kw):
    browser,recovery=original_definitions(fixtures,**kw)
    window=next(x for x in browser["proof"]["browser"]["scenarios"] if x["id"]=="workbench-delivery")
    assert window.pop("deliveryFault")=="reverse-first-pair-repeat"
    window["reconnect"]={"strategy":"replay","maxLookback":3}
    return browser,recovery

def run():
    smoke.initialize=initialize
    smoke.product_definitions=definitions
    # The stock injection-specific controls already run against their own policy.
    def replay_controls(root,source,baseline,index_path,index):
        import copy
        row=next(item for item in index["evidence"] if item["kind"]=="COMMAND_METADATA" and Path(item["path"]).parent.name=="stage6-browser")
        p=Path(row["path"])
        observed=gate.load_json(p)
        windows=observed["runtime"]["cycles"][0]["observed"]["browserWindows"]
        win=next(w for w in windows if w["id"]=="workbench-delivery")
        signals=win["sseClient"]
        first,second=win["sseConnections"]
        checkpoint=next(i["checkpoint"] for i in signals if i["kind"]=="close")
        from urllib.parse import urlsplit,parse_qs
        applied=int(parse_qs(urlsplit(second["address"]).query)["after"][0])
        retained=[row["value"]["data"]["sequence"] for row in win["network"] if row["value"].get("proxyRef")==second["proxyRef"]]
        assert checkpoint-applied==3 and retained==list(range(applied+1,checkpoint+1))
        assert [r["client"] for r in signals if r["kind"]=="open"][0]!=[r["client"] for r in signals if r["kind"]=="open"][1]
        write(ROOT/"physical-approved-replay.json",{"checkpoint":checkpoint,"queryAfter":applied,"received":retained,
              "clientSignals":signals,"connections":win["sseConnections"],"timeline":win["dom"]["timeline"]})
        changed=copy.deepcopy(index)
        routes=observed["runtime"]["cycles"][0]["observed"]["proxyRoutes"]
        route=next(x for x in routes if x["id"]==second["proxyRef"])
        assert route.get("lastEventId") is None
        route["lastEventId"]=applied
        next(r for r in changed["evidence"] if r["id"]==row["id"])["sha256"]=smoke.stage6.digest(smoke.json_bytes(observed))
        smoke.replace_control(p,observed,lambda:smoke.replace_control(index_path,changed,lambda:smoke.execute_cli(
            root,source,baseline,"cli-replay-unexpected-header","did not reconnect within the approved historical replay cursor")))
    smoke.product_runtime_controls=replay_controls
    tools={"java":JAVA,"javac":str(Path(JAVA).with_name("javac.exe")),"chrome":CHROME,"node":NODE,"mvn":MVN,"pnpm":str(ROOT/"pnpm.cmd")}
    smoke.smoke(ROOT/"actual-replay-final",tools,ROOT/"candidate",real_product=True,dependencies=REPO/"frontend/node_modules")

if __name__=="__main__":
    if sys.argv[-1]=="run":
        run()
    else:
        env=dict(os.environ,JAVA_HOME=str(Path(JAVA).parents[1]),GASS_TOOL_NODE=NODE,GASS_TOOL_PNPM=PNPM,MAVEN_ARGS=f"-o -s {SETTINGS}",CI="true")
        raise SystemExit(capture("actual-replay-final",ROOT,[[PYTHON,"-B","real_replay_final.py","run"]],env))
