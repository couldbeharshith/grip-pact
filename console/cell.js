const $ = (id) => document.getElementById(id);
const { rows } = await (await fetch("grid.json")).json();
const totals = [0, 0, 0],
  holds = [0, 0, 0];
for (const row of rows)
  row.forEach((start, k) => {
    totals[k] += Math.max(0, 340 - start);
    holds[k] += Math.max(0, start - 340);
  });
[
  "Last acknowledgment",
  "Freshness check only",
  "GripPact + decay bound",
].forEach((policy, k) => {
  const bar = document.createElement("div");
  bar.innerHTML =
    policy + " <b>" + totals[k].toLocaleString("en-US") + "</b><i></i>";
  bar.querySelector("i").style.width = (100 * totals[k]) / 25600 + "%";
  $("bars").append(bar);
});
$("trade").textContent =
  "The cost of caution: " +
  holds[2].toLocaleString("en-US") +
  " supported transfers withheld. These are exhaustive model cases, not failure probabilities.";
let draw = [() => {}, () => {}],
  frame;

function update() {
  const leak = +$("leak").value,
    lag = +$("lag").value,
    t = +$("time").value;
  const pressure = (ms) => Math.max(0, 80 - Math.max(0, ms - leak) / 4);
  const actual = pressure(400),
    measured = pressure(400 - lag),
    lower = measured - lag / 4;
  const row = rows[lag],
    go = leak >= row[2],
    unsafe = actual < 65;

  for (const id of ["lag", "leak", "time"])
    $(id + "V").textContent = $(id).value + " ms";
  for (const [k, id] of [
    [0, "ack"],
    [2, "pact"],
  ]) {
    const release = leak >= row[k];
    $(id).textContent =
      t < 160
        ? "Gripping"
        : t < 400
          ? "Checking"
          : !release
            ? "Release blocked"
            : unsafe
              ? "Unsupported"
              : "Released";
    $(id).className = t >= 400 && release && unsafe ? "warn" : "";
    draw[k / 2](t, release, pressure(t), unsafe);
  }

  $("aText").textContent =
    t < 160
      ? "Waiting for receiver vacuum."
      : "80 kPa at 160 ms. No further check before release.";
  $("gText").textContent =
    t < 400
      ? "Checking grip, tilt and three vacuum readings."
      : go
        ? "Lower bound meets the 65 kPa threshold."
        : unsafe
          ? "Vacuum may be insufficient. Source retains the wafer."
          : "Support exists, but the delayed reading cannot prove it.";
  $("readout").textContent =
    "At 400 ms   ·   Measured " +
    measured +
    " kPa   −   possible loss " +
    lag / 4 +
    " kPa   =   " +
    lower +
    " kPa minimum   /   actual " +
    actual +
    " kPa";
  $("math").textContent =
    "At " +
    lag +
    " ms delay, a freshness check alone would " +
    (leak >= row[1] ? "allow" : "block") +
    " release. The guarded adapter assumes a maximum loss of 0.25 kPa/ms and requires at least 65 kPa at release.";
}

function stop() {
  cancelAnimationFrame(frame);
  frame = 0;
  $("play").textContent = "▶  Replay handoff";
}

for (const slider of document.querySelectorAll("input"))
  slider.oninput = () => {
    stop();
    update();
  };
$("play").onclick = () => {
  if (frame) {
    stop();
    return;
  }

  const start = performance.now();
  $("play").textContent = "Ⅱ  Pause";
  function animate(now) {
    $("time").value = Math.min(740, (now - start) / 6);
    update();
    if (+$("time").value === 740) stop();
    else frame = requestAnimationFrame(animate);
  }

  frame = requestAnimationFrame(animate);
};

update();
try {
  const { station } = await import("./scene.js");
  draw = ["left", "right"].map((id) => station($(id)));
  update();
} catch (error) {
  console.warn(error);

  for (const id of ["left", "right"])
    $(id).textContent =
      "Enable WebGL 2 for the 3D view. Decision data remains available.";
}

$("compute").hidden = !(await (await fetch("/capabilities")).json()).guest;
$("compute").onclick = async () => {
  $("compute").disabled = true;
  $("result").textContent = "Running the QNX sweep…";
  try {
    const response = await fetch("/sweep", {
      method: "POST",
      headers: { "X-GripPact": "run" },
      body: "{}",
    });
    if (!response.ok) throw Error();
    const { grid, result } = await response.json();
    $("result").textContent =
      JSON.stringify(grid.rows) === JSON.stringify(rows)
        ? result.cases.toLocaleString("en-US") + " cases matched the recording."
        : "Warning: grid changed on target.";
  } catch {
    $("result").textContent = "Guest or grid verification failed.";
  } finally {
    $("compute").disabled = false;
  }
};
