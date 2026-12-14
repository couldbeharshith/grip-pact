const { chromium } = require("playwright-core"),
  assert = require("node:assert");
(async () => {
  const b = await chromium.launch({
    executablePath:
      process.env.CHROME ||
      "C:/Program Files/Google/Chrome/Application/chrome.exe",
  });
  try {
    const p = await b.newPage({ viewport: { width: 1340, height: 820 } });
    p.on("pageerror", console.error);
    await p.goto("http://127.0.0.1:3000/demo.html");
    await p.waitForFunction(
      () => document.querySelector("video").readyState >= 3,
    );
    await p.click("#start");
    await p.waitForFunction(() => !document.querySelector("video").paused);
    await p.screenshot({ path: "build/demo.png" });
    assert.equal(
      await p.evaluate(() => document.querySelector("video").duration),
      152,
    );

    for (const val of ["40", "91", "11", "106", "116", "129", "142", "0"]) {
      await p.selectOption("#chapter", val);
      await p.waitForFunction((t) => {
        const v = document.querySelector("video");
        return v.currentTime > t + 0.08 && v.currentTime < t + 0.9 && !v.paused;
      }, Number(val));
    }

    await p.setViewportSize({ width: 390, height: 820 });
    assert.equal(await p.evaluate(() => document.body.scrollWidth), 390);
    console.log(
      "Video playback, duration, eight chapter jumps and mobile width verified.",
    );
  } finally {
    await b.close();
  }
})();
