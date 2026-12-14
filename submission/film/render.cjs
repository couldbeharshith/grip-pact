const { chromium } = require("playwright-core"),
  fs = require("fs"),
  { spawn } = require("child_process"),
  { once } = require("events");
(async () => {
  const b = await chromium.launch({
    executablePath:
      process.env.CHROME ||
      "C:/Program Files/Google/Chrome/Application/chrome.exe",
    args: [
      "--enable-unsafe-swiftshader",
      "--disable-background-timer-throttling",
    ],
  });
  try {
    const p = await b.newPage({ viewport: { width: 1600, height: 1000 } });
    p.on("pageerror", console.error);
    await p.goto("http://127.0.0.1:3000/demo.html?render");
    await p.waitForFunction(() => !!window.paint);
    const cover = await p.evaluate(() => {
      window.cover();
      return document
        .querySelector("#film")
        .toDataURL("image/jpeg", 0.96)
        .split(",")[1];
    });
    fs.writeFileSync("console/film/cover.jpg", Buffer.from(cover, "base64"));
    if (process.argv.includes("--check")) {
      const data = await p.evaluate(() => {
        const cv = document.createElement("canvas");
        cv.width = 1440;
        cv.height = 1350;
        const c = cv.getContext("2d");
        [3, 9, 17, 24, 37, 41, 50, 64, 75, 89, 94, 103, 124, 138, 149].forEach(
          (t, i) => {
            paint(t);
            c.drawImage(
              document.getElementById("film"),
              (i % 3) * 480,
              Math.floor(i / 3) * 270,
              480,
              270,
            );
          },
        );
        return cv.toDataURL().split(",")[1];
      });
      fs.writeFileSync("build/check.png", Buffer.from(data, "base64"));
      return;
    }

    const ff = spawn(
      process.env.FFMPEG || "ffmpeg",
      [
        "-loglevel",
        "error",
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-r",
        "24",
        "-i",
        "pipe:0",
        "-vcodec",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "16",
        "-preset",
        "veryfast",
        "-threads",
        "5",
        "-color_range",
        "tv",
        "build/picture.mp4",
      ],
      { stdio: ["pipe", "inherit", "inherit"] },
    );
    const done = once(ff, "exit");
    await p.exposeFunction("storeFrame", async (frame, n) => {
      const buf = Buffer.from(frame, "base64");

      for (let i = 0; i < n; i++)
        if (!ff.stdin.write(buf)) await once(ff.stdin, "drain");
    });
    await p.evaluate(async () => {
      const film = document.getElementById("film");

      for (let i = 0; i < 152 * 24;) {
        const t = i / 24;
        let n = 1;
        if ((t >= 40 && t < 55) || (t >= 67 && t < 78) || (t >= 91 && t < 95))
          n = 4;
        if (
          (t >= 9 && t < 11) ||
          (t >= 22 && t < 28) ||
          (t >= 35 && t < 40) ||
          (t >= 63 && t < 67) ||
          (t >= 88 && t < 91) ||
          (t >= 102 && t < 106) ||
          (t >= 113 && t < 116) || t >= 147
        )
          n = 8;
        else if (t >= 116) n = 2;
        n = Math.min(n, Math.ceil(t + 1 / 24) * 24 - i, 152 * 24 - i);
        paint(t);
        await storeFrame(film.toDataURL("image/jpeg", 0.966).split(",")[1], n);
        i += n;
        if (i % 120 === 0) console.log("seconds " + i / 24);
      }
    });
    ff.stdin.end();
    if ((await done)[0]) throw Error("encode failed");
  } finally {
    await b.close();
  }
})();
