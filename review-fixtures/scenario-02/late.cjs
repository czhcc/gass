const { chromium } = require("playwright-core"),
  assert = require("node:assert/strict"),
  fs = require("fs");
const { SESSION, RUN, SEQ, ROLE, OBJECT, URL } = process.env;
(async () => {
  const b = await chromium.launch({
    executablePath: process.env.GASS_STAGE6_BROWSER,
    args: ["--no-sandbox", "--disable-gpu"],
  });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  p.setDefaultTimeout(22000);
  try {
    await p
      .context()
      .addCookies([
        { name: "JSESSIONID", value: SESSION, url: URL, httpOnly: true },
      ]);
    const url = "/api/runs/" + RUN;
    let go,
      release = new Promise((r) => (go = r)),
      start,
      seen = new Promise((r) => (start = r)),
      first = true;
    await p.route("**/business-evaluation?*", async (route) => {
      if (!first) return route.continue();
      first = false;
      const response = await route.fetch();
      const data = await response.json();
      console.log(
        "held",
        data.sequence,
        data.values.map((m) => m.value),
      );
      start(data);
      await release;
      await route.fulfill({ response }).catch((e) => console.log(e.message));
    });
    await p.goto(URL + "/#/workbench?run=" + RUN + "&event=" + SEQ);
    await p.waitForTimeout(1600);
    const projection = async () => {
      const r = await p.request.get(
        URL + url + "/replay?sequence=" + SEQ + "&canvas=true",
      );
      assert(r.ok());
      return r.json();
    };
    const initial = await projection();
    const name = initial.entities.find((e) => e.id === OBJECT).name;
    await p.getByLabel("临时显示字段").selectOption("status");
    await p.getByRole("button", { name: "临时映射可见对象" }).click();
    await p.getByLabel("经度", { exact: true }).selectOption("easting");
    await p.getByLabel("纬度", { exact: true }).selectOption("northing");
    await p.getByRole("button", { name: "临时映射可见对象" }).click();
    const map = p.getByTestId("map");
    await map.locator('[data-point="' + OBJECT + '"]').waitFor();
    await p.screenshot({ path: process.env.OUTPUT + "/map-before.png" });
    await p.getByLabel("画布", { exact: true }).selectOption("flow");
    const flow = p.locator(".flow-surface");
    await flow.getByText(name, { exact: true }).first().waitFor();
    assert((await flow.innerText()).includes("STANDBY"));
    await p.screenshot({ path: process.env.OUTPUT + "/mapped-before.png" });
    await p.getByText("业务视角", { exact: true }).first().click();
    await p.getByText("业务目标与评价", { exact: true }).first().click();
    const data = await Promise.race([seen, p.waitForTimeout(15000)]);
    assert.equal(data.sequence, +SEQ);
    assert.deepEqual([data.values[0].eligible, +data.values[0].value], [3, 1]);
    const scope = async () => {
      const r = await p.request.get(URL + url + "/workbench");
      assert(r.ok());
      return (await r.json()).canvasScope;
    };
    assert((await scope()).includes(OBJECT));
    const response = await p.request.post(
      URL + url + "/knowledge/grants/revoke",
      { data: { roleId: ROLE, objectId: OBJECT } },
    );
    assert(response.ok());
    const panel = p.locator(".evaluation-view");
    await panel.getByText("0 / 2 / 0", { exact: false }).first().waitFor();
    go();
    await p.waitForTimeout(1200);
    let text = await panel.innerText();
    console.log(text);
    assert(text.includes("#" + SEQ));
    assert(
      text.includes("0 / 2 / 0") &&
        text.includes("0 个") &&
        !text.includes("1 / 3 / 0"),
    );
    const ids = await scope();
    console.log("scope after", ids);
    assert(!ids.includes(OBJECT));
    const narrowed = await projection();
    assert(!narrowed.entities.some((e) => e.id === OBJECT));
    assert(
      !narrowed.relations.some((e) =>
        [e.sourceId, e.targetId].includes(OBJECT),
      ),
    );
    assert.equal(narrowed.version, initial.version);
    await flow.waitFor();
    assert(!(await flow.innerHTML()).includes(name));
    assert(!(await flow.innerText()).includes("STANDBY"));
    assert.equal(await flow.locator("rect").count(), narrowed.entities.length);
    console.log(
      "mapped nodes",
      initial.entities.length,
      narrowed.entities.length,
    );
    await p.getByLabel("画布", { exact: true }).selectOption("graph");
    await p.getByLabel("画布", { exact: true }).selectOption("flow");
    await flow.waitFor();
    assert(!(await flow.innerHTML()).includes(name));
    await p.getByLabel("画布", { exact: true }).selectOption("map");
    await map.waitFor();
    assert(!(await map.innerHTML()).includes(OBJECT));
    assert(!(await map.innerHTML()).includes(name));
    assert.equal(
      await map.locator("[data-point]").count(),
      narrowed.entities.length,
    );
    assert(!(await panel.innerText()).includes("1562"));
    await p.screenshot({ path: process.env.OUTPUT + "/map-after.png" });
    for (let [width, height] of [
      [1440, 900],
      [1920, 1080],
    ]) {
      await p.setViewportSize({ width, height });
      await panel.scrollIntoViewIfNeeded();
      await p.waitForTimeout(500);
      await p.screenshot({
        path: process.env.OUTPUT + "/late-" + width + ".png",
      });
    }
  } catch (e) {
    console.log((await p.locator("body").innerText()).slice(0, 800));
    throw e;
  } finally {
    await b.close();
  }
})();
