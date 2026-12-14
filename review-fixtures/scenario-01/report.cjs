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
    const rows = fs
      .readdirSync(out)
      .filter((n) => n.endsWith(".json"))
      .map((n) => JSON.parse(fs.readFileSync(out + "/" + n)))
      .filter((x) => x.point);
    const test = rows.find(
      (x) => x.cut && x.evaluation.values[0].value === "1",
    );
    const { runId: run } = test.point;
    await p.goto(base + "/#/workbench?run=" + run);
    const canvas = p.locator(".wb-canvas-title select");
    await canvas.waitFor();
    await p.getByText("业务视角", { exact: true }).first().click();
    const report = p.locator(".business-report");
    await report.locator(".report-conclusion").waitFor();
    console.log((await report.innerText()).slice(0, 420));
    await shot("report");
    const anchor = report.locator("button.report-location").first();
    const before = await read("/runs/" + run + "/events");
    console.log("selected", await anchor.innerText());
    await anchor.click();
    await p.waitForTimeout(900);
    await shot("evidence-flow");
    const url = p.url();
    await canvas.selectOption("graph");
    await shot("evidence-graph");
    assert.equal(url, p.url());
    assert.deepEqual(before, await read("/runs/" + run + "/events"));
    console.log("coordinate", url);
  } finally {
    await b.close();
  }
})();
