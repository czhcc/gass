from run_review import ROOT,write
from pathlib import Path
import json
sample=ROOT/"product-live"
def data(p):
    return json.loads((sample/p).read_bytes())
browser=data("stage6-browser/capture.json")
cycle=browser["runtime"]["cycles"][0]
observed=cycle["observed"]
rows=[]
for row in observed["browserWindows"]:
    nav=row["navigation"]
    world_before=row["before"]["body"]
    world_after=row["state"]["body"]
    rows.append({"scenario":row["id"],"loader":nav["loader"],"frame":nav["frame"],"kind":nav["kind"],
        "route":nav["route"],"runId":row["dom"]["runId"],"domVersion":row["dom"]["version"],
        "versionBefore":world_before["version"],"versionAfter":world_after["version"],
        "timeBefore":world_before["simulationTime"],"timeAfter":world_after["simulationTime"],
        "networkMethods":sorted({item["value"].get("method") for item in row["network"]}),
        "networkKinds":sorted({item["value"]["kind"] for item in row["network"]}),
        "networkSseCount":sum(item["value"]["kind"]=="SSE" for item in row["network"])})
assert len(rows)==3 and rows[0]["loader"]!=rows[1]["loader"]==rows[2]["loader"]
assert rows[2]["kind"]=="same-document"
print(rows); assert any(r["versionBefore"]<r["versionAfter"] for r in rows) and all(r["networkMethods"]==["GET"] for r in rows)
assert {r["method"] for r in observed["proxyRoutes"]}=={"GET"}
recovery=data("stage6-jvm-recovery/capture.json")
cycles=recovery["runtime"]["cycles"]
db1=cycles[0]["databaseAfter"]
db2=cycles[1]["databaseBefore"]
assert (db1["inode"],db1["device"])==(db2["inode"],db2["device"])
pids=[r["services"]["backend"]["pid"] for r in cycles]
assert pids[0]!=pids[1]
rounds=[]
for item in cycles:
    product=item["observed"]["productRecovery"]
    rounds.append({"authentication":item["observed"]["productAuthentication"],
        "action":product["action"],"beforeVersion":product["before"]["state"]["version"],
        "afterVersion":product["after"]["state"]["version"],"beforeReceiptCount":len(product["before"]["receipts"]),
        "afterReceipts":product["after"]["receipts"],"beforeEventCount":len(product["before"]["events"]),
        "afterEventCount":len(product["after"]["events"])})
report=data("stage6-browser/cycle-1/browser.json")["observations"]
assert [report[0][k] for k in ("httpRef","sseRef")]==[report[-1][k] for k in ("httpRef","sseRef")]
write(ROOT/"independent-product-observations.json",{"browserAuth":observed["productAuthentication"],"browserWindows":rows,
    "sharedEvidence":report[-1],"proxyMethodSet":sorted({r["method"] for r in observed["proxyRoutes"]}),
    "readOnlyLimit":"The positive fixture's real step POST advanced the persisted state; the protected per-window network trace and proxy ledger retain GET only.",
    "recovery":{"backendPids":pids,"databaseIdentity":{"device":db1["device"],"inode":db1["inode"]},"cycles":rounds},
    "productGate":data("cli-positive.json")})
