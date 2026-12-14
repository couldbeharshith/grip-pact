const { chromium } = require("playwright-core"),
  fs = require("fs"),
  { execFileSync } = require("child_process");
const dir = "console/film/";
(async () => {
  const b = await chromium.launch({
    executablePath:
      process.env.CHROME ||
      "C:/Program Files/Google/Chrome/Application/chrome.exe",
    args: ["--enable-unsafe-swiftshader"],
  });
  try {
    const p = await b.newPage({
      viewport: { width: 1280, height: 960 },
      deviceScaleFactor: 1.35,
    });
    const result = {};
    const save = async (name) => p.screenshot({ path: dir + name + ".png" });
    await p.goto("http://127.0.0.1:3000/traces.html");
    await p.waitForSelector("#launch");

    for (const id of ["stall", "lost"]) {
      await p.selectOption("#fault", id);
      if (id === "stall") await save("before");
      const reply = p.waitForResponse((r) => r.url().endsWith("/run"));
      await p.click("#launch");
      if (id === "stall") await save("pending");
      const r = await (await reply).json();
      if (
        r.fault !== id ||
        r.scenario !== "wafer" ||
        r.events.at(-1).state !== "safe"
      )
        throw Error("Unexpected path");
      result[id] = r;
      await p.waitForFunction(
        () => document.querySelector("#mode").textContent === "Guest result",
      );
      await p.click("#play");

      for (let i = 0; i < r.events.length; i++) {
        await p.locator("#steps button").nth(i).click();
        await save(id + i);
      }
    }

    const host = execFileSync(
      "ssh",
      [
        "-F",
        process.env.USERPROFILE + "/GripPactVM/ssh.conf",
        "-oBatchMode=yes",
        "gp-local",
        "uname -a",
      ],
      { encoding: "utf8" },
    ).trim();
    if (!host.includes("8.0.0")) throw Error(host);
    result.host = host;
    await p.goto("http://127.0.0.1:3000/");
    await p.waitForSelector("#compute");
    await p.click("#compute");
    await p.waitForFunction(() =>
      document.querySelector("#result").textContent.includes("matched"),
    );
    await p.waitForTimeout(500);
    await p.screenshot({ path: dir + "sweep.png", fullPage: true });
    fs.writeFileSync(dir + "runs.json", JSON.stringify(result, null, 2));
    console.log(
      host,
      result.stall.events.map((e) => [e.ns, e.state]),
      result.lost.events.map((e) => [e.ns, e.state]),
    );
  } finally {
    await b.close();
  }
})();
