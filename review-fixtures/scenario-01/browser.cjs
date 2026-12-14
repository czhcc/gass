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
    if (process.env.WITHOUT_TEMPLATE === "1") {
      await p.locator(".setup .failure").waitFor();
      console.log("missing", await p.locator(".setup .failure").innerText());
      const old = await p.request.post(
        base + "/api/examples/information-leak",
        { data: {} },
      );
      console.log("existing scenario", old.status());
      assert(old.ok());
      await p
        .locator("input[type=file]")
        .setInputFiles(
          "../backend/bootstart/src/test/resources/fulfillment.json",
        );
      await p.locator(".setup nav").waitFor();
      await shot("order-config");
      await tab(7);
      await click("校验配置");
      console.log(await p.locator(".notice,.failure").first().innerText());
      await p.locator(".setup article input[type=checkbox]").check();
      await click("创建暂停运行并打开工作台");
      await p.locator(".wb-canvas-title select").waitFor();
      await click("演化推演");
      await step();
      await step();
      const data = await read("/runs/" + id() + "/state");
      console.log(data.entities.map((e) => e.properties));
      assert(JSON.stringify(data).includes("READY"));
      assert(JSON.stringify(data).includes("HELD"));
      await shot("without-template");
    } else {
      await p.locator(".setup nav").waitFor();
      await p.locator(".meta select").selectOption("D");
      await shot("setup");
      await tab(2);
      await click("独立试算");
      assert.match(
        await p.locator(".notice,.failure").first().innerText(),
        /试算通过/,
      );
      console.log(
        "trial",
        await p.locator(".notice,.failure").first().innerText(),
      );
      await tab(5);
      await click("解析目标草案");
      await shot("goal");
      await tab(6);
      await shot("visual");
      await tab(7);
      await click("校验配置");
      console.log(await p.locator(".notice,.failure").first().innerText());
      await p.locator(".setup article input[type=checkbox]").check();
      await click("创建暂停运行并打开工作台");
      await p.locator(".wb-canvas-title select").waitFor();
      const parent = id();
      assert.equal((await read("/runs/" + parent)).status, "PAUSED");
      console.log("created", parent);
      await shot("paused");
      await click("演化推演");
      for (let i = 0; i < 3; i++) await step();
      await shot("propagated");
      console.log((await p.locator("body").innerText()).slice(0, 700));
      const ev = await read("/runs/" + parent + "/events");
      const cut = ev
        .filter((e) => e.eventType === "WORLD_STATE_CHANGED")
        .at(-1).sequence;
      const canvas = p.locator(".wb-canvas-title select");
      const branch = async (label) => {
        await p.goto(base + "/#/workbench?run=" + parent);
        await p.waitForTimeout(750);
        await click("演化推演");
        await p.locator('.timeline-event[data-sequence="' + cut + '"]').click();
        await p.locator(".wb-fork input").waitFor();
        const before = await read("/runs/" + parent + "/events");
        await canvas.selectOption("graph");
        await p.waitForTimeout(500);
        assert.equal(
          await p.locator(".compact-action button.primary:enabled").count(),
          0,
        );
        await shot("history-graph");
        await canvas.selectOption("flow");
        await shot("history-flow");
        assert.deepEqual(await read("/runs/" + parent + "/events"), before);
        assert.equal(
          await p.locator(".compact-action button.primary:enabled").count(),
          0,
        );
        await p.locator(".wb-fork input").fill(label);
        await p.locator(".wb-fork button").click();
        await p.waitForTimeout(1000);
        assert.notEqual(id(), parent);
        console.log("branch", id(), label, cut);
        return id();
      };
      const left = await branch("保持待机");
      await step();
      await step();
      const right = await branch("启用备用");
      await p.locator('.flow-surface [aria-label="备用设备 D"]').click();
      await p.waitForTimeout(400);
      await shot("action");
      console.log(
        (await p.locator(".compact-action").innerText()).slice(0, 400),
      );
      await p.locator(".compact-action button.primary").click();
      await p.waitForTimeout(800);
      await shot("activated");
      await step();
      await step();
      await shot("restored");
      for (const i of [left, right]) {
        const row = await read("/runs/" + i + "/business-evaluation");
        const report = await read("/runs/" + i + "/business-report");
        assert.deepEqual(report.evaluation.values, row.values);
        save(i, report);
        console.log(
          i,
          row.values.map((v) => [v.metricId, v.value]),
        );
        assert.equal(+row.values[0].value, i === left ? 0 : 1);
        assert.equal(+row.values[1].value, 1);
      }

      await p.goto(base + "/#/workbench?run=" + right);
      await p.waitForTimeout(1100);
      await click("方案比较");
      const sel = p.locator(".comparison-toolbar select");
      await sel.nth(0).selectOption(left);
      await sel.nth(1).selectOption(right);
      await click("比较当前状态");
      const cc = p.locator('[aria-label="比较画布"]');
      await cc.waitFor();
      assert.equal(
        await p
          .locator('.comparison-graphs svg[aria-label="流程布局图"]')
          .count(),
        2,
      );
      await p
        .locator('.comparison-graphs [aria-label="流程 C"]')
        .first()
        .click();
      assert.equal(
        await p
          .locator(
            '.comparison-graphs [aria-label="流程 C"][aria-pressed=true]',
          )
          .count(),
        2,
      );
      await p
        .locator(".comparison-graphs")
        .evaluate((el) => el.scrollIntoView({ block: "center" }));
      await shot("dual-flow");
      await cc.selectOption("graph");
      await p.waitForTimeout(750);
      await shot("dual-graph");
      console.log(await p.locator(".observation-values").allInnerTexts());
      await p.setViewportSize({ width: 1920, height: 1080 });
      for (const key of ["low", "delay", "parcel"]) {
        await p.goto(base + "/#/setup?copy=" + parent);
        await p.locator(".setup nav").waitFor();
        await p.waitForTimeout(500);
        if (key === "parcel") {
          await p
            .locator("input[type=file]")
            .setInputFiles(
              "../backend/bootstart/src/test/resources/fulfillment.json",
            );
          await p.waitForTimeout(400);
          await tab(6);
          await p.getByLabel("运行时仅使用默认画布").check();
        } else {
          await p.locator(".meta select").selectOption("D");
          const input = p.getByLabel("availableCapacity", { exact: true });
          assert.equal(await input.inputValue(), "120");
          if (key === "low") {
            await input.fill("80");
            await tab(2);
            await click("独立试算");
            await shot("low-trial");
          } else {
            await tab(3);
            await click("业务恢复");
            await p.getByLabel("延迟（刻）").first().fill("2");
            await shot("delay-config");
            await tab(5);
            await p.getByLabel("观察时点").fill("4");
          }
        }
        await tab(6);
        await shot(key + "-preview");
        await tab(7);
        await click("校验配置");
        console.log(
          key,
          await p.locator(".notice,.failure").first().innerText(),
        );
        await p.locator(".setup article input[type=checkbox]").check();
        await click("创建暂停运行并打开工作台");
        if (key === "parcel") {
          await p.locator(".flow-surface").waitFor();
          assert.equal(await p.locator(".wb-canvas-title select").count(), 0);
        } else await p.locator(".wb-canvas-title select").waitFor();
        const run = id(),
          state = () => read("/runs/" + run + "/state");
        await click("演化推演");
        for (let n = 0; n < 5 && (await state()).simulationTime < 2; n++)
          await step();
        if (key === "parcel") {
          const data = await state();
          console.log(
            "fulfillment",
            data.entities.map((e) => e.properties),
          );
          assert(JSON.stringify(data).includes("READY"));
          assert(JSON.stringify(data).includes("HELD"));
          await shot("parcel");
          continue;
        }
        await p.locator('.flow-surface [aria-label="备用设备 D"]').click();
        await p.locator(".wb-canvas-title select").selectOption("graph");
        await p.waitForTimeout(500);
        await p.locator(".compact-action button.primary").click();
        await p.waitForTimeout(750);
        await shot(key + "-receipt");
        const events = await read("/runs/" + run + "/events");
        if (key === "low") {
          const refused = events
            .filter((e) => e.eventType === "ACTION_REJECTED")
            .at(-1);
          console.log(
            "rejected",
            JSON.stringify(refused?.payload).slice(0, 520),
          );
          assert(
            JSON.stringify(refused.payload).includes("80") &&
              JSON.stringify(refused.payload).includes("100"),
          );
        }
        await p.locator(".wb-canvas-title select").selectOption("flow");
        for (
          let n = 0;
          n < 6 && (await state()).simulationTime < (key === "low" ? 3 : 4);
          n++
        )
          await step();
        const result = await read("/runs/" + run + "/business-evaluation");
        console.log(
          key,
          result.values.map((v) => v.value),
        );
        assert.equal(+result.values[0].value, key === "low" ? 0 : 1);
        assert.equal(+result.values[1].value, key === "low" ? 1 : 2);
        const report = await read("/runs/" + run + "/business-report");
        save(run, report);
        assert.deepEqual(report.evaluation.values, result.values);
        console.log(
          "facts",
          report.facts.map((f) => f.kind),
        );
        await shot(key + "-result");
      }

      {
        await p.goto(base + "/#/setup");
        await p.locator(".setup nav").waitFor();
        const copy = await read("/setups/" + right + "/copy");
        const data = JSON.parse(
          JSON.stringify(copy).replaceAll('"D"', '"reserve_77"'),
        );
        data.world.entities.reverse();
        data.world.name = "甲线连续性·更名与重排";
        const node = data.layout.nodes.find((n) => n.id === "reserve_77");
        node.colors.STANDBY = "#9922cc";
        node.labelField = "status";
        node.unitField = "";
        node.x += 45;
        data.layout.defaultCanvas = "graph";
        await p
          .locator("input[type=file]")
          .setInputFiles({
            name: "alternate.json",
            mimeType: "application/json",
            buffer: Buffer.from(JSON.stringify(data)),
          });
        await p.waitForTimeout(300);
        await tab(7);
        await click("校验配置");
        console.log(await p.locator(".notice,.failure").first().innerText());
        await p.locator(".setup article input[type=checkbox]").check();
        await click("创建暂停运行并打开工作台");
        const canvas = p.locator(".wb-canvas-title select");
        await canvas.waitFor();
        await p.waitForTimeout(650);
        assert.equal(await canvas.inputValue(), "graph");
        await click("演化推演");
        await step();
        await step();
        await step();
        await canvas.selectOption("flow");
        const d = p.locator('.flow-surface [aria-label="备用设备 D"]');
        assert.equal(await d.locator("rect").getAttribute("fill"), "#9922cc");
        assert.equal(
          await d
            .locator("text")
            .last()
            .textContent()
            .then((s) => s.trim()),
          "STANDBY",
        );
        await shot("mapping");
        await d.click();
        await canvas.selectOption("graph");
        await p.locator("[data-highlight-id=reserve_77]").waitFor();
        await shot("mapping-graph");
        await p.locator(".compact-action button.primary").click();
        await p.waitForTimeout(850);
        for (
          let i = 0;
          i < 4 && (await read("/runs/" + id() + "/state")).simulationTime < 3;
          i++
        )
          await step();
        const after = await read("/runs/" + id() + "/state");
        console.log(after.entities.map((e) => [e.id, e.properties.status]));
        assert.equal(
          after.entities.find((e) => e.id === "C").properties.status,
          "RUNNING",
        );
        assert.deepEqual(await read("/setups/" + right + "/copy"), copy);
        assert.equal(
          (await read("/setups/template")).layout.defaultCanvas,
          "flow",
        );
      }
    }
  } catch (e) {
    await shot("failure");
    console.error(e, (await p.locator("body").innerText()).slice(0, 1100));
    process.exitCode = 1;
  } finally {
    await b.close();
  }
})();
