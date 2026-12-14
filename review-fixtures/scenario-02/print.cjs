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
    await p.locator(".setup nav,.setup .failure").first().waitFor();
    p.on("dialog", (d) => d.accept());
    await p.setViewportSize({ width: 1920, height: 1080 });
    await p
      .locator("input[type=file]")
      .setInputFiles("../backend/bootstart/src/test/resources/print.json");
    await p.locator(".setup nav").waitFor();
    await tab(6);
    await shot("press-preview");
    await tab(7);
    await click("校验配置");
    console.log(await p.locator(".notice,.failure").first().innerText());
    await p.locator(".setup article input[type=checkbox]").check();
    await click("创建暂停运行并打开工作台");
    await p.locator('[data-point="press"]').waitFor();
    await click("演化推演");
    await step();
    await click("查询候选");
    await shot("press-choices");
    await click("关闭");
    await p.locator('[data-point="press"]').click();
    await p.locator(".compact-action button.primary").click();
    await p.waitForTimeout(650);
    const path = "/runs/" + id();
    for (let n = 0; n < 6; n++) {
      if ((await read(path + "/state")).simulationTime === 100) break;
      await step();
    }
    await shot("press-printing");
    const evaluation = await read(path + "/business-evaluation");
    save("press", {
      run: id(),
      events: await read(path + "/events"),
      report: await read(path + "/business-report"),
      evaluation,
    });
    assert.equal(
      +evaluation.values.find((x) => x.metricId === "total").value,
      210,
    );
    assert.equal(
      +evaluation.values.find((x) => x.metricId === "downtime").value,
      40,
    );
  } catch (e) {
    await shot("press-error");
    throw e;
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
