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
    const auto = process.env.AUTONOMOUS === "1";
    const file = out + "/transport.json";
    if (!fs.existsSync(file)) {
      const draft = await read("/setups/template/dispatch");
      if (!auto) {
        draft.search.policy.mode = "MANUAL";
        draft.evaluation.mode = "COMPARE";
      }
      const run = (await post("/setups", draft)).id;
      const path = "/runs/" + run;
      const key = crypto.randomUUID();
      for (let i = 0; i < 3; i++) await post(path + "/step", undefined, i===2 && auto ? key : crypto.randomUUID());
      const version = (await read(path + "/state")).version;
      const data = {
        agentId: "manual",
        expectedVersion: version,
        decision: {
          actionType: "RESERVE",
          targetId: "D3",
          parameters: {},
          reason: "transport",
          targetKind: "ENTITY",
        },
      };
      if (!auto) await post(path + "/actions", data, key);
      const state = auto ? await read(path + "/state") : await post(path + "/step");
      await post(path + "/pause");
      assert.equal(
        state.entities.find((e) => e.id === "J3").properties.freight,
        2000,
      );
      save("transport", {
        run,
        data,
        key,
        state,
        events: await read(path + "/events"),
      });
      console.log("paused", run);
    } else {
      const { run, data, key, state } = JSON.parse(fs.readFileSync(file));
      const path = "/runs/" + run;
      assert.deepEqual(await read(path + "/state"), state);
      if (auto) await post(path + "/step", undefined, key);
      else await post(path + "/actions", data, key);
      assert.deepEqual(await read(path + "/state"), state);
      const events = await read(path + "/events");
      const child = await post(path + "/fork", {
        sequence: events.at(-1).sequence,
        label: "运输途中",
      });
      if (!auto) await post(path + "/actions", {
        ...data,
        expectedVersion: state.version,
      });
      assert.deepEqual(await read(path + "/state"), state);
      for (const id of [run, child.id]) {
        const url = "/runs/" + id;
        const frames = [];
        for (let n = 0; n < 6; n++) {
          const row = await read(url + "/state");
          frames.push(row);
          const j = row.entities.find((x) => x.id === "J3").properties;
          assert.equal(
            j.freight + j.setupFee + j.usageFee,
            row.simulationTime < 182
              ? 2000
              : row.simulationTime < 242
                ? 3000
                : 5000,
          );
          if (row.simulationTime === 602) break;
          await post(url + "/step");
        }
        if (id === run)
          assert.equal(
            (await read("/runs/" + child.id + "/state")).simulationTime,
            2,
          );
        const events = await read(url + "/events");
        const evaluation = await read(url + "/business-evaluation");
        save("restart-" + id, { frames, events, evaluation });
        assert.equal(
          +evaluation.values.find((x) => x.metricId === "total").value,
          9000,
        );
        assert.equal(
          events.filter(
            (e) =>
              e.eventType === "ACTION_ACCEPTED" &&
              e.payload.actionType === "SHIP",
          ).length,
          id === run ? 1 : 0,
        );
        if (auto) {
          assert.equal(evaluation.status,"CRITERIA_MET");
          assert.equal(events.filter(e=>e.eventType==="AGENT_DECISION").length,id===run?1:0);
          assert(events.some(e=>e.eventType==="MASTER_REVIEW" && e.simulationTime===242));
        }
        console.log("resumed", id);
      }
    }
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
