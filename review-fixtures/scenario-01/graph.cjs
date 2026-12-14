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
    await p.setViewportSize({ width: 1920, height: 1080 });
    await tab(7);
    await click("校验配置");
    await p.locator(".setup article input[type=checkbox]").check();
    await click("创建暂停运行并打开工作台");
    const canvas = p.locator(".wb-canvas-title select");
    await canvas.waitFor();
    await click("演化推演");
    await step();
    await step();
    await step();
    await canvas.selectOption("graph");
    await p.waitForTimeout(950);
    await shot("graph-before");
    // 在中文 1920×1080 下点击圆形布局的第四个节点，提交前确认选中对象。
    await p.mouse.click(883, 670);
    await p.locator('[data-highlight-id="D"]').waitFor({ timeout: 4000 });
    await shot("graph-selected");
    await canvas.selectOption("flow");
    await p
      .locator('.flow-surface [aria-label="备用设备 D"][aria-pressed=true]')
      .waitFor();
    await canvas.selectOption("graph");
    await p.locator(".compact-action button.primary").click();
    await p.waitForTimeout(750);
    const states = async () =>
      Object.fromEntries(
        (await read("/runs/" + id() + "/state")).entities.map((e) => [
          e.id,
          e.properties.status,
        ]),
      );
    console.log("after graph action", await states());
    assert.equal((await states()).D, "ACTIVE");
    assert.equal((await states()).C, "STOPPED");
    await step();
    await step();
    assert.equal((await states()).C, "RUNNING");
    console.log("after rule", await states());
    await shot("graph-restored");
  } finally {
    await b.close();
  }
})();
