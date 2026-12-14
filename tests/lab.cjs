// Run with a local Chrome install and playwright-core. No video recording.
const { chromium } = require("playwright-core"),
  assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({
    executablePath:
      process.env.CHROME_PATH ||
      "C:/Program Files/Google/Chrome/Application/chrome.exe",
    args: ["--enable-unsafe-swiftshader"],
  });
  try {
    const page = await browser.newPage({
        viewport: { width: 1366, height: 890 },
      }),
      errors = [];
    page.setDefaultTimeout(12000);
    page.on("pageerror", (e) => {
      errors.push(e);
      console.error(e);
    });
    const lab = process.env.LAB_URL || "http://127.0.0.1:3000";
    const shot = async (name) => {
      if (process.env.SHOTS) {
        await page.waitForTimeout(300);
        await page.screenshot({
          path: process.env.SHOTS + "/" + name + ".png",
        });
      }
    };
    const ready = async () =>
      page.waitForFunction(
        () =>
          document.querySelector("#stats")?.textContent.includes("workers") &&
          !document.querySelector("#run").disabled,
      );
    const end = async () => page.locator("#seek").press("End");
    const run = async (fault, phase) => {
      await page.selectOption("#fault", fault);
      await page.click("#run");
      await ready();
      await end();
      console.log(
        fault,
        await page.textContent("#notice"),
        await page.textContent("#source"),
        await page.textContent("#story"),
      );
      assert.equal(await page.textContent("#phase"), phase);
      assert.match(await page.textContent("#source"), /checked/);
    };
    await page.goto(lab + "/arena/");
    await ready();
    await shot("bridge");
    await page.click("#scale summary");
    await page.click("#parallel");
    await ready();
    assert.match(
      await page.textContent("#stats"),
      /36 workers · 6 peak active/,
    );
    await page.click("#reset");
    await ready();
    await page.click("#research summary");
    assert.match(await page.textContent("#tradeoff"), /91,726/);
    await page.selectOption("#filters select:first-of-type >> nth=0", "260");
    assert.match(await page.textContent("#tradeoff"), /153,600/);
    await page.click("#research summary");
    await page.click("#decisions button:text('Dispatch')");
    assert.equal(await page.textContent("#phase"), "sent");
    await page.click("#play");
    await page.waitForFunction(
      () => document.querySelector("#phase").textContent === "guarded",
    );
    await end();
    const live = (await (await page.request.get(lab + "/capabilities")).json())
      .guest;
    if (live) {
      await page.click("#witness button");
      await ready();
      await end();
      assert.equal(await page.textContent("#phase"), "Recovered");
      await page.click("#reset");
      await ready();
      await run("kill", "Recovered");
      assert.match(
        await page.textContent("#inspection"),
        /1 dispatch · 1 applied/,
      );
      assert.match(await page.textContent("#logmeta"), /→/);
      const pending = page.waitForEvent("download");
      await page.click("#save");
      const path = await (await pending).path();
      const record = JSON.parse(require("node:fs").readFileSync(path));
      assert.equal(record.rows.find((r) => "plant" in r).applications, 1);
      await page.setInputFiles("#file", path);
      await page.waitForFunction(() =>
        document.querySelector("#source").textContent.includes("Imported"),
      );
      await page.click("#edit");
      await shot("editor");
      await page.getByLabel(/Combined minimum/).fill("113");
      await page.click(".apply");
      await run("clean", "Recovered");
      assert.match(await page.textContent("#story"), /Combined/);
    }

    for (const mode of ["wafer", "swarm"]) {
      await page.click('[data-scene="' + mode + '"]');
      await ready();
      await shot(mode);
      if (live) {
        await run(
          mode === "wafer" ? "drift" : "jam",
          mode === "wafer" ? "Recovered" : "locked",
        );
        if (mode === "swarm") {
          assert.deepEqual(await page.locator(".lane em").allTextContents(), [
            "locked",
            "denied",
            "done",
            "done",
          ]);
          await page.selectOption("#job", "3");
          await page.selectOption("#peer", "2");
          await run("freeze", "Recovered");
        }
      } else {
        await page.selectOption("#fault", "kill");
        await ready();
        await end();
        assert.equal(await page.textContent("#phase"), "Recovered");
      }
    }

    await page.click('[data-scene="eclipse"]');
    await ready();
    await page.click("#decisions button:text('Reserve')");
    await shot("eclipse");
    assert.equal(await page.locator(".asset[data-mode=held]").count(), 2);
    if (live) {
      await run("drift", "Recovered");
      assert.deepEqual(await page.locator(".lane em").allTextContents(), [
        "safe",
        "denied",
        "done",
      ]);
    }

    await page.setViewportSize({ width: 390, height: 844 });
    await page.click('[data-scene="bridge"]');
    await ready();
    await shot("mobile");
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.equal(errors.length, 0);
    console.log("Browser checks passed", live ? "live" : "offline");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
