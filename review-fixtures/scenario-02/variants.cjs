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
    assert(r.ok(), path + " " + r.status());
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
    const crypto = require("node:crypto");
    const post = async (path, data, key = crypto.randomUUID()) => {
      const r = await p.request.post(base + "/api" + path, {
        data,
        headers: { "Idempotency-Key": key },
      });
      assert(
        r.ok(),
        path + " " + r.status() + " " + (await r.text()).slice(0, 180),
      );
      return r.json();
    };
    const template = await read("/setups/template/dispatch");
    const draft = JSON.parse(JSON.stringify(template).replaceAll("D2", "West"));
    draft.search.policy.mode="MANUAL";
    draft.evaluation.mode="COMPARE";
    draft.world.entities.reverse();
    draft.world.relations.reverse();
    draft.world.name = "跨厂转供";
    draft.world.entities.find((e) => e.id === "S2").properties.lonE6 =
      112990000;
    draft.world.relations.find((r) => r.id === "D4B").enabled = false;
    const create = async (input) => {
      const run = (await post("/setups", input)).id;
      for (let i = 0; i < 3; i++) await post("/runs/" + run + "/step");
      return run;
    };
    const parent = await create(draft);
    const options = await read("/setups/" + parent + "/candidates");
    assert.deepEqual(options.map((o) => o.id).sort(), ["D1", "D3", "West"]);
    const cut = (await read("/runs/" + parent + "/events")).at(-1).sequence;
    const ids = [];
    for (const id of ["West", "D3"]) {
      const branch = (
        await post("/runs/" + parent + "/fork", { sequence: cut, label: id })
      ).id;
      ids.push(branch);
      const path = "/runs/" + branch;
      const version = (await read(path + "/state")).version;
      await post(path + "/actions", {
        agentId: "manual",
        expectedVersion: version,
        decision: {
          actionType: "RESERVE",
          targetId: id,
          parameters: {},
          reason: "comparison",
          targetKind: "ENTITY",
        },
      });
      const frame = await post(path + "/step");
      assert.equal(frame.simulationTime, 2);
      assert.equal(
        frame.entities.find((e) => e.id === id).properties.status,
        "IN_TRANSIT",
      );
      save("during-" + id, frame);
    }
    await p.goto(base + "/#/workbench?run=" + ids[0]);
    await p.locator('[data-point="West"]').waitFor();
    await click("方案比较");
    const sel = p.locator(".comparison-toolbar select");
    await sel.nth(0).selectOption(ids[0]);
    await sel.nth(1).selectOption(ids[1]);
    await click("比较当前状态");
    await p.getByLabel("比较画布", { exact: true }).waitFor();
    assert.equal(
      await p.locator(".comparison-graphs [data-testid=map]").count(),
      2,
    );
    await shot("transport-pair");
    const copy = await read("/setups/" + ids[0] + "/copy");
    assert.equal(
      copy.world.entities.find((x) => x.id === "West").properties.status,
      "STANDBY",
    );
    copy.agents.find((a) => a.runtime.role === "QUERY").visibleEntityIds =
      copy.agents
        .find((a) => a.runtime.role === "QUERY")
        .visibleEntityIds.filter((x) => x !== "West");
    const restricted = await create(copy);
    const fewer = await read("/setups/" + restricted + "/candidates");
    assert(!JSON.stringify(fewer).includes("West"));
    assert.deepEqual(await read("/setups/template/dispatch"), template);
    const errors = [];
    for (const geo of [
      { base: "https://invalid.example" },
      { svg: "<script/>" },
      { lon: "undeclared" },
      { routes: ["unknown"] },
    ]) {
      const r = await p.request.post(base + "/api/setups/validate", {
        data: {
          ...draft,
          layout: { ...draft.layout, geo: { ...draft.layout.geo, ...geo } },
        },
      });
      assert.equal(r.status(), 400);
      errors.push({ geo, status: r.status() });
    }
    save("variants", { parent, cut, options, ids, restricted, fewer, errors });
    console.log(parent, ids, restricted);
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
