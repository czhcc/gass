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
  const step = async () => {
    await click("计算单步");
    await p.waitForTimeout(350);
    console.log(
      "step",
      id(),
      (await read("/runs/" + id() + "/state")).simulationTime,
    );
  };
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
    await tab(4); await p.getByLabel("决策模式").selectOption("MANUAL");
    await tab(5);
    await click("解析目标草案");
    await shot("goal");
    await tab(6);
    await shot("preview");
    await tab(7);
    await click("校验配置");
    console.log(await p.locator(".notice,.failure").first().innerText());
    await p.locator(".setup article input[type=checkbox]").check();
    await click("创建暂停运行并打开工作台");
    await p.locator('[data-point="D1"]').waitFor();
    const parent = id();
    save("input", await read("/setups/" + parent + "/copy"));
    await click("演化推演");
    for (let n = 0; n < 3; n++) await step();
    const ev = await read("/runs/" + parent + "/events");
    const cut = ev
      .filter((e) => e.eventType === "WORLD_STATE_CHANGED")
      .at(-1).sequence;
    save("origin", { parent, cut, ev });
    await click("查询候选");
    await shot("discovery");
    const options = await read("/setups/" + parent + "/candidates");
    save("options", options);
    assert.deepEqual(
      options
        .filter((x) => x.accepted)
        .map((x) => x.id)
        .sort(),
      ["D2", "D3", "D4"],
    );
    await click("关闭");
    const canvas = p.locator(".wb-canvas-title select").first();
    const swap = async (key) => {
      await p.locator('[data-point="D2"]').click();
      for (const kind of ["flow", "graph", "map"]) {
        await canvas.selectOption(kind);
        await shot(key + kind);
        if (key === "history")
          assert.equal(
            await p.locator(".compact-action button.primary:enabled").count(),
            0,
          );
      }
      assert.deepEqual(await read("/runs/" + parent + "/events"), ev);
    };
    await swap("live");
    const ids = [];
    for (let i = 0; i < 5; i++) {
      await p.goto(base + "/#/workbench?run=" + parent);
      await p.waitForTimeout(750);
      await click("演化推演");
      await p.locator('.timeline-event[data-sequence="' + cut + '"]').click();
      await p.locator(".wb-fork input").waitFor();
      if (!i) await swap("history");
      await p.locator(".wb-fork input").fill(i ? "调配 D" + i : "不干预");
      await p.locator(".wb-fork button").click();
      await p.waitForTimeout(1000);
      const run = id();
      assert.notEqual(run, parent);
      ids.push(run);
      const path = "/runs/" + run;
      if (i) {
        await p.locator('[data-point="D' + i + '"]').click();
        await p
          .locator(".compact-action select")
          .nth(2)
          .selectOption("RESERVE");
        await shot("reserve" + i);
        await p.locator(".compact-action button.primary").click();
        await p.waitForTimeout(800);
        await shot("decision" + i);
      }
      const frames = [];
      for (let n = 0; n < 7; n++) {
        const state = await read(path + "/state");
        frames.push(state);
        if (state.simulationTime === 602) break;
        await step();
      }
      const events = await read(path + "/events"),
        evaluation = await read(path + "/business-evaluation"),
        report = await read(path + "/business-report");
      save("case" + i, { run, frames, events, evaluation, report });
      assert.equal(frames.at(-1).simulationTime, 602);
      assert.equal(
        +evaluation.values.find((v) => v.metricId === "total").value,
        [10000, 10000, 11000, 9000, 12000][i],
      );
      await shot("result" + i);
    }
    for (const [metric, winner] of [
      ["cost", 4],
      ["total", 3],
      ["downtime", 2],
    ]) {
      const result = await read(
        "/runs/business-comparison?control=" +
          ids[0] +
          ids
            .slice(1)
            .map((x) => "&scheme=" + x)
            .join("") +
          "&metric=" +
          metric,
      );
      save(metric, result);
      assert.deepEqual(
        result.schemes.filter((s) => s.rank === 1).map((s) => s.runId),
        [ids[winner]],
      );
    }
    await p.setViewportSize({ width: 1920, height: 1080 });
    await click("方案比较");
    const sel = p.locator(".comparison-toolbar select");
    await sel.nth(0).selectOption(ids[2]);
    await sel.nth(1).selectOption(ids[3]);
    await click("比较当前状态");
    const cc = p.locator('[aria-label="比较画布"]');
    await cc.waitFor();
    for (const c of ["map", "flow", "graph"]) {
      await cc.selectOption(c);
      await shot("pair-" + c);
      if (c === "map")
        assert.equal(
          await p.locator(".comparison-graphs [data-testid=map]").count(),
          2,
        );
    }
    console.log("verified", ids);
  } catch (e) {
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
