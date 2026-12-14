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
    const ids = Array.from(
      { length: 5 },
      (_, i) => JSON.parse(fs.readFileSync(out + "/case" + i + ".json")).run,
    );
    await p.setViewportSize({ width: 1920, height: 1080 });
    await p.goto(base + "/#/workbench?run=" + ids[3]);
    await p.locator('[data-point="D3"]').waitFor();
    await click("方案比较");
    const sel = p.locator(".comparison-toolbar select");
    await sel.nth(0).selectOption(ids[2]);
    await sel.nth(1).selectOption(ids[3]);
    await click("比较当前状态");
    const cc = p.getByLabel("比较画布", { exact: true });
    await cc.waitFor();
    for (const type of ["map", "flow"]) {
      await cc.selectOption(type);
      const graphs = p.locator(".comparison-graphs");
      await graphs.evaluate((el) => el.scrollIntoView({ block: "center" }));
      await shot("scrolled-" + type);
      await graphs.screenshot({ path: out + "/plots-" + type + ".png" });
    }
    await sel.nth(0).selectOption(ids[0]);
    await sel.nth(1).selectOption(ids[2]);
    const panel = p.locator(".scheme-effects");
    await panel.locator("form summary").click();
    for (const i of [3, 4])
      await panel.locator('input[value="' + ids[i] + '"]').check();
    await panel.locator("form summary").click();
    await click("评价所选方案");
    for (const [metric, name] of [
      ["cost", "D4"],
      ["downtime", "D2"],
      ["total", "D3"],
    ]) {
      await panel.locator("select").selectOption(JSON.stringify([metric, ""]));
      await click("评价所选方案");
      const conclusion = panel.locator(".scheme-conclusion");
      await conclusion.filter({ hasText: name }).waitFor();
      console.log(metric, await conclusion.innerText());
      await conclusion.evaluate((el) => el.scrollIntoView({ block: "start" }));
      await shot("rank-" + metric);
    }
  } catch (e) {
    await shot("rank-error");
    throw e;
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
