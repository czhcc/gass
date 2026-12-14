const { chromium } = require("playwright-core"),
  assert = require("node:assert/strict"),
  fs = require("fs");
const base = process.env.GASS_URL || "http://127.0.0.1:5173";
const out = process.env.OUTPUT;
assert(
  out && process.env.STUDIO_ADMIN_PASSWORD && process.env.GASS_STAGE6_BROWSER,
);
fs.mkdirSync(out, { recursive: true });
function save(id, data) {
  fs.writeFileSync(out + "/" + id + ".json", JSON.stringify(data, null, 2));
}
(async () => {
  const b = await chromium.launch({
    executablePath: process.env.GASS_STAGE6_BROWSER,
    args: ["--no-sandbox", "--disable-gpu"],
  });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  p.setDefaultTimeout(25000);
  const button = (name) => p.getByRole("button", { name, exact: true }),
    click = async (name) => {
      await button(name).first().click();
      await p.waitForTimeout(350);
    },
    shot = async (name) => {
      await p.waitForTimeout(450);
      await p.screenshot({ path: out + "/" + name + ".png" });
    };
  const read = async (path) => {
    const r = await p.request.get(base + "/api" + path);
    assert(r.ok(), path);
    return r.json();
  };
  const id = () => new URLSearchParams(p.url().split("?")[1]).get("run");
  const tab = async (n) =>
    p
      .locator(".setup nav button")
      .nth(n - 1)
      .click();
  p.on("response", async (r) => {
    if (r.status() >= 400 && !r.url().includes("auth/me"))
      console.log(
        "HTTP",
        r.status(),
        r.url(),
        (await r.text().catch(() => "")).slice(0, 240),
      );
  });
  p.on("pageerror", (e) => console.log("pageerror", e.message));
  try {
    await p.goto(base + "/#/setup");
    await p.locator("input").first().fill("admin");
    await p.locator("input").last().fill(process.env.STUDIO_ADMIN_PASSWORD);
    await click("登录");
    await p.locator(".setup nav").waitFor();
    await click("跨区域调配 V3.0");
    await tab(4);
    assert.equal(await p.getByLabel("决策模式").inputValue(),"AUTO");
    await shot("policy");
    await tab(7);
    await click("校验配置");
    await p.locator(".setup article input[type=checkbox]").check();
    await click("创建暂停运行并打开工作台");
    await p.locator('[data-point="D1"]').waitFor();
    const run=id(), path="/runs/"+run;
    save("initial",await read("/setups/"+run+"/copy"));
    await click("演化推演");
    await click("继续计算");
    for(let n=0;n<100;n++){
      if((await read(path+"/state")).simulationTime===602)break;
      await p.waitForTimeout(300);
    }
    await p.waitForTimeout(1800);
    await click("刷新");
    await p.waitForTimeout(900);
    const state=await read(path+"/state"),events=await read(path+"/events"),
      tasks=await read(path+"/tasks"),evaluation=await read(path+"/business-evaluation"),
      report=await read(path+"/business-report");
    save("autonomous",{run,state,events,tasks,evaluation,report});
    console.log(run,state.simulationTime,events.length);
    await shot("auto1440");
    await p.setViewportSize({width:1920,height:1080});
    await p.locator(".wb-canvas-title select").first().selectOption("flow");
    await shot("auto1920");
    assert.equal(evaluation.status,"CRITERIA_MET");
    assert.equal(state.simulationTime,602);
    for(const [key,status] of Object.entries({A:"DOWN",B:"DOWN",C:"RUNNING",D3:"ACTIVE"}))
      assert.equal(state.entities.find(x=>x.id===key).properties.status,status);
    const byType=type=>events.filter(e=>e.eventType===type);
    assert.equal(byType("AGENT_DECISION").length,1);
    assert.equal(byType("USER_INTERVENTION").length,1);
    assert.deepEqual(byType("MASTER_REVIEW").map(e=>e.simulationTime),[2,242]);
    assert.equal(byType("GRAPH_QUERY_RESULT").length,2);
    assert.equal(+evaluation.values.find(v=>v.metricId==="total").value,9000);
  } catch(e) {
    await shot("error");
    console.log((await p.locator("body").innerText()).slice(0, 1100));
    throw e;
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
