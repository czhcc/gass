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
    const draft = await read("/setups/template");
    const before = (await read("/runs")).map((r) => r.id).sort();
    const changes = {
      duplicate: (l) => l.nodes.push(l.nodes[0]),
      wrongField: (l) => (l.nodes[0].stateField = "notPresent"),
      outside: (l) => (l.nodes[0].x = -1),
      unsupported: (l) => (l.defaultCanvas = "map"),
      dangling: (l) => (l.edges[0].id = "missing"),
      unsafe: (l) => (l.nodes[0].colors.UP = "url(https://invalid.test)"),
      empty: (l) => {
        l.nodes = [];
        l.edges = [];
      },
      partial: (l) => {
        l.singleCanvas = true;
        l.nodes = l.nodes.filter((n) => n.id !== "E");
      },
    };
    for (const [key, change] of Object.entries(changes)) {
      const data = structuredClone(draft);
      change(data.layout);
      const r = await p.request.post(base + "/api/setups", {
        data,
        headers: { "Idempotency-Key": require("node:crypto").randomUUID() },
      });
      console.log(key, r.status());
      assert([400, 422].includes(r.status()));
    }
    const requests = [];
    p.on("request", (r) => {
      if (r.url().includes("invalid.test")) requests.push(r.url());
    });
    for (const raw of [
      '<svg onload="alert(1)"></svg>',
      '<image href="https://invalid.test/a"/>',
    ]) {
      const data = structuredClone(draft);
      data.layout.svg = raw;
      await p
        .locator("input[type=file]")
        .setInputFiles({
          name: "unsafe.json",
          mimeType: "application/json",
          buffer: Buffer.from(JSON.stringify(data)),
        });
      await p.locator(".setup .failure").waitFor();
      assert.match(await p.locator(".failure").innerText(), /不安全/);
      console.log("rejected SVG", raw);
    }
    assert.deepEqual(requests, []);
    const incomplete = structuredClone(draft);
    incomplete.layout.nodes = incomplete.layout.nodes.filter(
      (n) => n.id !== "E",
    );
    await p
      .locator("input[type=file]")
      .setInputFiles({
        name: "partial.json",
        mimeType: "application/json",
        buffer: Buffer.from(JSON.stringify(incomplete)),
      });
    await tab(6);
    await p
      .locator(".legend")
      .getByText(/部分对象未映射/)
      .waitFor();
    await shot("unmapped");
    assert.deepEqual((await read("/runs")).map((r) => r.id).sort(), before);
    console.log("no added run, no external resource");
  } finally {
    await b.close();
  }
})();
