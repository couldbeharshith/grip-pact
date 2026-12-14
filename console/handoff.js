import { station } from "./scene.js";

const el = id => document.getElementById(id);
const play = el("play");
const lag = 45;
const { rows } = await fetch("grid.json").then(r => r.json());
let leak = 310;
let frame;

function rig(id) {
  try {
    return station(el(id));
  } catch {
    return (time, release, pressure, unsafe) => {
      el(id).textContent = time < 400 ? "Holding wafer" :
        !release ? "Grip retained" : unsafe ? "Wafer lost" : "Transferred";
    };
  }
}

const draw = [rig("left"), rig("right")];
const pressure = t => Math.max(0, 80 - Math.max(0, t - leak) / 4);
const release = policy => leak >= rows[lag][policy];

function paint(time) {
  const unsafe = pressure(400) < 65;
  draw[0](time, release(0), pressure(Math.min(time,400)), unsafe);
  draw[1](time, release(2), pressure(Math.min(time,400)), unsafe);
}

function reset(onset) {
  cancelAnimationFrame(frame);
  leak = onset;
  el("leak").setAttribute("aria-pressed", leak === 310);
  el("stable").setAttribute("aria-pressed", leak === 470);
  el("ack").className = el("guard").className = "";
  el("ack").textContent = "Trusts the earlier OK";
  el("guard").textContent = "Checks support at release";
  el("result").textContent = "Both robots need 65 kPa of suction to release the wafer.";
  play.textContent = "▶  Run handoff";
  paint(250);
}

function run(onset = leak) {
  reset(onset);
  play.textContent = "↻  Restart";
  const start = performance.now();

  function step(now) {
    const time = matchMedia("(prefers-reduced-motion: reduce)").matches
      ? 650 : Math.min(650, 250 + (now - start) / 8);
    paint(time);
    if (time < 650) {
      frame = requestAnimationFrame(step);
      return;
    }
    const drop = release(0) && pressure(400) < 65;
    el("ack").textContent = drop ? "Wafer dropped" : "Wafer transferred";
    el("ack").className = drop ? "bad" : "good";
    el("guard").textContent = release(2) ? "Wafer transferred" : "Release blocked · wafer held";
    el("guard").className = "good";
    el("result").textContent = drop
      ? "The sensor read 68.75 kPa. By release, only 57.5 remained. GripPact kept its grip."
      : "Even with 45 ms of possible loss, 68.75 kPa clears the 65 kPa minimum.";
    play.textContent = "↻  Replay";
  }
  frame = requestAnimationFrame(step);
}

el("leak").onclick = () => run(310);
el("stable").onclick = () => run(470);
play.onclick = () => run();
reset(leak);
play.disabled = false;
