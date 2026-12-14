import { model } from "./models.js";
import { editor } from "./editor.js";
import { inspect } from "./proof.js";
import { dependencyMap } from "./map.js";

const $ = (id) => document.getElementById(id),
  txt = (id, str) => ($(id).textContent = str);
const scenes = {
  eclipse: [
    "Can the rover fold its solar array?",
    "Two battery packs must sustain 285 W. The heater waits for the power bus while the radio relays images.",
  ],
  bridge: [
    "Can the center leg retract?",
    "Two supports must carry the load together while a modular robot changes shape.",
  ],
  wafer: [
    "Can the gripper let go?",
    "Check the seal at the end of the release window, then watch for a loss of suction.",
  ],
  swarm: [
    "Who gets the crossing?",
    "Four robots request two zones each. Watch R4 move while R2 and R3 wait.",
  ],
};

const faults = {
  clean: "No fault",
  kill: "Kill broker after dispatch",
  drift: "Lose support after commit",
  freeze: "Freeze participant",
  veto: "Refuse a vote",
  stale: "Send expired sample",
  replay: "Repeat a vote",
  lost: "Exit before confirmation",
  jam: "Block recovery feedback",
  late: "Delay action request",
  fence: "Use old transaction ID",
  effect: "Report failed action",
  slow: "Delay acknowledgement",
  driver_stall: "Delay driver past expiry",
};

const why = {
  vote_no: "A participant refused.",
  stale: "An observation expired.",
  replay: "The same vote arrived twice.",
  silence: "The quorum timed out.",
  invariant: "A monitored condition failed after commit.",
  bad_effect: "Fresh evidence contradicts the command.",
  margin: "The predicted value fell below its limit.",
  capacity: "Combined support fell below the required load.",
  actuator_timeout: "The driver missed its deadline.",
  wrong_fence: "The transaction ID did not match.",
  unknown_outcome:
    "The broker died after dispatch. The new process found the saved intent.",
  restart_cancel: "The restart cancelled this queued request.",
  interlocked: "A required zone remains interlocked.",
};

const palette = {
  wait: "#d3dde2",
  prepare: "#e9ad36",
  armed: "#c78330",
  sent: "#3062a3",
  confirm: "#628aca",
  guarded: "#25988c",
  done: "#116e61",
  recover: "#e17945",
  safe: "#bb6034",
  denied: "#92949e",
  locked: "#b63925",
};

const plans = await fetch("plans.json").then((r) => r.json());
const live = await fetch("/capabilities")
  .then((r) => r.json())
  .then((d) => !!d.guest)
  .catch(() => false);
txt("network", live ? "QNX 8 · VMware enabled" : "Offline · recordings");
for (const [k, v] of Object.entries(faults)) $("fault").add(new Option(v, k));
let scene = "bridge",
  plan,
  req,
  record,
  focus = 0,
  events = [],
  time = 0,
  end = 1,
  playing = false,
  busy = false,
  custom = false,
  previous = 0,
  frames = {},
  lanes = [];
const elements = [
  "fault",
  "job",
  "peer",
  "reset",
  "run",
  "open",
  "edit",
  "play",
  "step",
  "seek",
  "save",
  "parallel",
  "shared",
  "toggle",
];

function lock(flag) {
  busy = flag;
  for (const key of elements) $(key).disabled = flag;
  for (const b of document.querySelectorAll(
    "#tabs button,#tracks button,#witness button,#decisions button",
  ))
    b.disabled = flag;
  txt(
    "run",
    busy
      ? "Waiting for QNX…"
      : live
        ? "Run on QNX   →"
        : "Replay recording   →",
  );
}

function stop() {
  playing = false;
  txt("play", "▶");
}

function options(id, items, n) {
  $(id).replaceChildren(...items.map((v, i) => new Option(v.name, i)));
  $(id).value = n;
}

function select(j, v = 0) {
  focus = j;
  options("job", plan.jobs, j);
  options("peer", plan.jobs[j].peers, v);
  const job = plan.jobs[j];
  txt(
    "resources",
    "Reserve together · " +
      plan.resources.filter((_, k) => job.mask & (1 << k)).join(" + "),
  );
  $("readings").replaceChildren(
    ...job.peers.map((p) => {
      const row = document.createElement("div");
      row.className = "reading";

      for (const [tag, text] of [
        ["span", p.name],
        ["code", "≥ " + p.minimum],
        ["b", "— " + p.unit],
      ]) {
        const el = document.createElement(tag);
        el.textContent = text;
        row.append(el);
      }

      return row;
    }),
  );
  txt(
    "metric",
    job.rounds +
      " rounds · " +
      job.budget +
      " ms action · " +
      job.monitor +
      " ms watch",
  );
  $("witness").replaceChildren();
}

function choose(key) {
  scene = key;
  custom = false;
  plan = structuredClone(plans[key]);
  select(0);
  txt("title", scenes[key][0]);
  txt("intro", scenes[key][1]);

  for (const b of document.querySelectorAll("#tabs button"))
    b.classList.toggle("active", b.dataset.scene === scene);
  for (const k of Object.keys(scenes)) $(k).hidden = k !== key;
  $("hint").hidden = key === "wafer";
  mapMode = false;
  if (key === "eclipse") return;
  try {
    frames[key] ??= model($(key), key);
  } catch {
    frames[key] = () => {};
    txt("hint", "WebGL unavailable · trace only");
    $("hint").hidden = false;
  }
}

let mapMode = false,
  drawMap,
  drawStates,
  forced = false;

function mapLayout() {
  const source = plans[scene];
  forced =
    scene === "eclipse" ||
    plan.jobs.length !== source.jobs.length ||
    plan.jobs.some((job, i) => {
      const base = source.jobs[i];
      return (
        job.mask !== base.mask ||
        job.name !== base.name ||
        job.peers.length !== base.peers.length ||
        job.peers.some(
          (p, k) =>
            p.name !== base.peers[k].name || p.unit !== base.peers[k].unit,
        )
      );
    }) ||
    plan.resources.join("|") !== source.resources.join("|");
  drawMap = dependencyMap($("eclipse"), plan, (j) => {
    if (busy) return;
    select(j);
    if (req) {
      paint();
      witness();
    } else render(drawStates);
  });
  $("toggle").hidden = forced;
  if (forced && scene !== "eclipse") {
    txt("title", "Custom transaction plan");
    txt(
      "intro",
      "Select a job to inspect the resources it needs and the evidence it supplied.",
    );
  }
}

function render(states) {
  drawStates = states;
  const show = forced || mapMode;
  $("hint").hidden = scene === "wafer" || show;
  $("toggle").textContent = show ? "3D view" : "Resource map";
  if (scene !== "eclipse") $(scene).hidden = show;
  $("eclipse").hidden = !show;
  if (show) drawMap(states, focus);
  else frames[scene](states);
}

$("toggle").onclick = () => {
  mapMode = !mapMode;
  if (drawStates) render(drawStates);
};

const post = (path, data) =>
  fetch("/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-GripPact": "run" },
    body: JSON.stringify(data),
  });

function download(data, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

function tracks() {
  lanes = req.plan.jobs.map((job, j) => {
    const lane = document.createElement("button");
    lane.className = "lane";
    lane.innerHTML = "<strong></strong><span><u></u></span><em></em>";
    lane.firstChild.textContent = job.name;
    lane.onclick = () => {
      select(j);
      paint();
      witness();
    };
    const steps = events.filter(
      (r) =>
        r.j === j && !["sample", "monitor_ok", "round_ok"].includes(r.event),
    );
    steps.forEach((r, k) => {
      const bar = document.createElement("b");
      bar.style.left = (100 * r.us) / end + "%";
      bar.style.width = (100 * ((steps[k + 1]?.us ?? end) - r.us)) / end + "%";
      bar.style.background = palette[r.state];
      bar.title = r.state + " · " + r.event;
      lane.children[1].prepend(bar);
    });
    return lane;
  });
  $("tracks").replaceChildren(...lanes);
}

function snapshot(j, job) {
  const past = events.filter((r) => r.j === j && r.us <= time);
  const last = past.at(-1),
    phase = last?.state ?? "wait",
    sent = past.find((r) => r.event === "dispatch_once"),
    failure = past.find((r) => r.state === "recover" || r.state === "denied");
  const values = [];

  for (const r of past) if (r.event === "sample") values[r.peer] = r.value;
  const progress = sent
    ? Math.min(1, ((failure?.us ?? time) - sent.us) / (job.monitor * 800))
    : 0;
  return {
    phase,
    sent,
    values,
    failed: !!failure,
    reason: failure?.event,
    ms: time / 1000,
    motion: phase === "done" ? 1 : Math.max(0, progress),
    last,
  };
}

function describe(s, job) {
  let cause = why[s.reason] ?? "";
  if (s.reason === "actuator_timeout" && ["safe", "locked"].includes(s.phase)) {
    const endpoint = record.rows.find(row => row.plant === focus);
    if (endpoint) {
      cause = endpoint.applications
        ? "Reply timed out. The endpoint acted once. Retrying could repeat the action."
        : "Command timed out. The endpoint recorded no action.";
    }
  }

  if (s.failed)
    return (
      cause +
      " " +
      ({
        safe: "Recovery confirmed. Resources stay interlocked.",
        locked: "No recovery proof. Manual intervention required.",
        denied: "No command issued.",
        recover: "Waiting for recovery feedback.",
      }[s.phase] ?? "")
    );
  if (s.last?.event === "kill_before_proof")
    return "The driver acted. SIGKILL interrupts the broker before confirmation.";
  if (s.last?.event === "restore")
    return "A new process is reading the journal. It cannot repeat the command.";
  return {
    wait: "Waiting for the entire resource set. No partial locks are held.",
    prepare:
      "All resources reserved. Collecting independent votes, round " +
      s.last?.round +
      " of " +
      job.rounds +
      ".",
    armed: "Intent saved to disk. Check the time margin again before dispatch.",
    sent: "One command issued. The effect is still unknown.",
    confirm:
      "The driver replied. Every observer must now take a fresh reading.",
    guarded:
      "Effect confirmed. Keep the resources reserved for " +
      job.monitor +
      " ms and recheck every reading.",
    done: forced
      ? job.name + " completed. All requested resources were released."
      : {
          bridge:
            "The remaining supports passed every check. The center leg can stay retracted.",
          wafer:
            "The seal held through the watch period. Custody is confirmed.",
          swarm: "Route complete. Both zones were released together.",
        }[scene],
  }[s.phase];
}

function paint() {
  if (!req) return;
  const states = req.plan.jobs.map((job, j) => snapshot(j, job)),
    s = states[focus];
  render(states);
  txt("clock", (time / 1000).toFixed(2) + " ms");
  $("seek").value = time;
  if (!s) return;
  txt("phase", s.phase === "safe" ? "Recovered" : s.phase);
  txt("story", describe(s, req.plan.jobs[focus]));
  const job = req.plan.jobs[focus];
  Array.from($("readings").children).forEach((row, i) => {
    const p = job.peers[i],
      v = s.values[i];
    row.lastChild.textContent = (v ?? "—") + " " + p.unit;
    const min = s.sent ? p.post : p.minimum;
    row.children[1].textContent = "≥ " + min;
    row.lastChild.style.color =
      v != null && (v < min || v > p.maximum) ? "#b13e15" : "";
  });
  const cert = record?.report.certificates[focus];
  txt(
    "metric",
    job.capacity
      ? "Required " +
          job.capacity +
          " · " +
          (cert && s.sent
            ? "Projected " + cert.capacity
            : "Watch " + job.monitor + " ms")
      : cert && s.sent
        ? "Dispatch floor · " + cert.floors.join(" / ")
        : job.rounds +
          " rounds · " +
          job.budget +
          " ms action · " +
          job.monitor +
          " ms watch",
  );
  lanes.forEach((el, i) => {
    el.classList.toggle("selected", i === focus);
    el.lastChild.textContent = states[i].phase;
    el.querySelector("u").style.left = (100 * time) / end + "%";
  });
}

function witness() {
  inspect(record, focus, (us) => {
    stop();
    time = us;
    paint();
  });
  $("witness").replaceChildren();
  const w = record?.report.certificates[focus]?.witnesses[0];
  if (!w) return;
  const p = plan.jobs[focus].peers[w.peer];
  txt(
    "witness",
    "What if " +
      p.name.toLowerCase() +
      " decays at " +
      w.rate +
      " instead of " +
      p.loss +
      " " +
      p.unit +
      "/s? At the recorded deadline the predicted reading falls to " +
      w.after[w.peer] +
      " " +
      p.unit +
      ".",
  );
  if (!live) return;
  const b = document.createElement("button");
  b.textContent = "Test these readings on QNX →";
  b.onclick = () => {
    plan.jobs[focus].peers.forEach((peer, i) => (peer.after = w.after[i]));
    custom = true;
    $("fault").value = "clean";
    run(true);
  };
  $("witness").append(b);
}

function finish(data, label, auto) {
  mapLayout();
  record = data;
  req = record.request;
  events = data.rows.filter((r) => r.event);
  end = data.report.elapsed;
  $("seek").max = end;
  txt("source", label);
  txt("notice", "");
  const stats = data.rows.find((r) => r.complete),
    servers = data.rows.filter((r) => r.server);
  txt(
    "stats",
    data.report.actors +
      " workers · " +
      data.report.peak +
      " peak active · " +
      stats.ticks +
      " pulses · " +
      stats.records +
      " journal entries",
  );
  txt(
    "logmeta",
    "PID " +
      servers.map((s) => s.server).join(" → ") +
      " · SHA256 " +
      data.sha256.slice(0, 12),
  );
  $("events").replaceChildren(
    ...events.map((r) => {
      const b = document.createElement("button");
      b.textContent =
        (r.us / 1000).toFixed(3).padStart(10) +
        " ms   J" +
        (r.j + 1) +
        "  " +
        r.state.padEnd(9) +
        "  " +
        r.event.padEnd(19) +
        "  " +
        (r.event === "sample"
          ? req.plan.jobs[r.j].peers[r.peer].name +
            " = " +
            r.value +
            "   age " +
            r.age_us +
            " µs"
          : "ledger #" + r.wal);
      b.onclick = () => {
        if (!busy) {
          stop();
          select(r.j);
          time = r.us;
          paint();
          witness();
        }
      };
      return b;
    }),
  );
  tracks();
  time = auto ? 0 : end;
  paint();
  witness();
  if (auto) play();
}

async function run(remote = false, auto = true) {
  if (busy) return;
  const input = {
    scene,
    fault: $("fault").value,
    plan: structuredClone(plan),
    target: focus,
    victim: +$("peer").value,
  };
  if (!remote && custom) {
    txt(
      "notice",
      "Recorded runs use the default contract and first participant. Reset to replay.",
    );
    return;
  }

  stop();
  lock(true);
  txt("notice", "");
  try {
    if (!remote) {
      select(0);
      const r = await fetch("records/" + scene + "-" + input.fault + ".json");
      const data = await r.json();
      if (!(await post("audit-record", data)).ok)
        throw Error("Recording failed its checks. Use the local lab server.");
      finish(data, "Recorded QNX · checked", auto);
      return;
    }

    txt("source", "Connecting…");
    const response = await post("trial", input);
    if (!response.ok)
      throw Error(
        response.status === 409
          ? "Another trial is running."
          : "Contract rejected or guest unavailable.",
      );
    const reader = response.body
      .pipeThrough(new TextDecoderStream())
      .getReader();
    let buffer = "",
      rows = [],
      result;
    req = input;
    record = null;
    inspect(null);
    time = 0;
    lanes = [];
    events = [];

    for (const id of ["tracks", "events", "logmeta", "witness", "stats"])
      $(id).replaceChildren();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (buffer + value).split("\n");
      buffer = lines.pop();

      for (const line of lines) {
        const row = JSON.parse(line);
        if (row.error) throw Error(row.error);
        if (row.result) {
          result = row.result;
          continue;
        }

        rows.push(row);
        if (row.server) txt("source", "Live · PID " + row.server);
        if (row.event) {
          events.push(row);
          time = row.us;
          end = Math.max(time, 1);
          $("seek").max = end;
        }
      }

      paint();
    }
    if (!result) throw Error("Incomplete guest trace.");
    finish({ ...result, rows }, "QNX replay · checked", true);
  } catch (e) {
    stop();
    txt("notice", e.message);
    txt("source", "Run unavailable");
  } finally {
    lock(false);
    $("save").disabled = !record;
  }
}

let pauseUntil = 0;

function play() {
  if (time >= end) time = 0;
  pauseUntil = 0;
  previous = performance.now();
  playing = true;
  txt("play", "Ⅱ");
}

function tick(now) {
  if (playing && now >= pauseUntil) {
    const guide = $("speed").value === "guide";
    const next = Math.min(
      end,
      time +
        Math.max(0, now - previous) *
          1000 *
          (guide ? (scene === "swarm" ? 0.3 : 0.15) : Number($("speed").value)),
    );
    const decision =
      guide &&
      events.find(
        (r) =>
          r.us > time &&
          r.us <= next &&
          r.j === focus &&
          ([
            "reserved_all",
            "dispatch_once",
            "kill_before_proof",
            "effect_confirmed",
          ].includes(r.event) ||
            r.state === "recover"),
      );
    time = decision ? decision.us : next;
    pauseUntil = now + (decision ? 1100 : 0);
    previous = pauseUntil;
    paint();
    if (time >= end) stop();
  }

  requestAnimationFrame(tick);
}

$("seek").oninput = () => {
  stop();
  time = +$("seek").value;
  paint();
};

$("play").onclick = () => (playing ? stop() : play());
$("step").onclick = () => {
  stop();
  if (time >= end) time = 0;
  time =
    events.find(
      (r) =>
        r.j === focus &&
        r.us > time &&
        !["sample", "monitor_ok"].includes(r.event),
    )?.us ?? end;
  paint();
};

function reset(key, fault = "clean") {
  choose(key);
  $("fault").value = fault;
  $("speed").value = "guide";
  run(false, fault !== "clean");
}

$("reset").onclick = () => reset(scene);
for (const b of document.querySelectorAll("#tabs button"))
  b.onclick = () => reset(b.dataset.scene);
$("job").onchange = () => {
  select(+$("job").value);
  if (req) {
    paint();
    witness();
  }
};

$("run").onclick = () => run(live);
$("fault").onchange = () => {
  if (!live) run();
  else txt("notice", "Ready to run. The viewer shows the previous trial.");
};

$("save").onclick = () => download(record, "grippact-" + record.trial);
$("open").onclick = () => $("file").click();

async function importRun(data, label = "Imported · checked", auto = false) {
  if (!(await post("audit-record", data)).ok) throw Error();
  const input = data.request;
  stop();
  choose(input.scene);
  plan = structuredClone(input.plan);
  custom = true;
  select(input.target, input.victim);
  $("fault").value = input.fault;
  finish(data, label, auto);
  lock(false);
}

$("file").onchange = async (e) => {
  try {
    await importRun(JSON.parse(await e.target.files[0].text()));
  } catch {
    txt("notice", "Could not validate this run. Use the local lab server.");
  } finally {
    e.target.value = "";
  }
};

async function benchmark() {
  const result = await fetch("scale.json").then((r) => r.json());
  const max = Math.max(...result.shared_ms, ...result.disjoint_ms);
  for (const [i, samples] of [result.shared_ms, result.disjoint_ms].entries()) {
    const row = document.createElement("div");
    const sorted = [...samples].sort((a, b) => a - b);
    row.textContent =
      (i ? "Independent" : "Shared") +
      " · " +
      ((sorted[4] + sorted[5]) / 2).toFixed(1) +
      " ms median";
    const chart = document.createElement("div");

    for (const t of samples) {
      const bar = document.createElement("span");
      bar.title = t + " ms";
      bar.style.height = (t * 100) / max + "%";
      chart.append(bar);
    }

    row.append(chart);
    $("timings").append(row);
  }
  txt(
    "ratio",
    "The shared batch took " +
      result.median_ratio.toFixed(2) +
      "× as long at the median. These are guest observations with simulated 120 ms watch periods. No timing guarantee is implied.",
  );

  for (const [i, id] of ["shared", "parallel"].entries()) {
    $(id).onclick = async () => {
      if (busy) return;
      lock(true);
      try {
        const response = await fetch("scale.json.gz");
        const data = await new Response(
          response.body.pipeThrough(new DecompressionStream("gzip")),
        ).json();
        await importRun(data[i], "Benchmark · checked", true);
        $("title").scrollIntoView();
      } catch {
        txt(
          "notice",
          "Could not verify benchmark replay. Use Chrome or Edge with the lab server.",
        );
      } finally {
        lock(false);
      }
    };
  }
}

benchmark().catch(() => ($("scale").hidden = true));
$("edit").onclick = () =>
  editor(plan, focus, download, (newPlan) => {
    stop();
    plan = newPlan;
    custom = true;
    record = null;
    req = null;
    inspect(null);
    events = [];
    lanes = [];
    select(Math.min(focus, plan.jobs.length - 1));

    for (const id of ["tracks", "events", "logmeta", "stats", "clock"])
      $(id).replaceChildren();
    mapLayout();
    render(
      plan.jobs.map(() => ({ values: [], motion: 0, ms: 0, phase: "idle" })),
    );
    txt("phase", "Draft");
    txt("source", "Draft contract");
    txt(
      "story",
      live
        ? "Run the edited rules on the guest to collect evidence."
        : "Start the VMware lab to execute edited contracts.",
    );

    for (const key of ["save", "play", "seek", "step"]) $(key).disabled = true;
  });
requestAnimationFrame(tick);
const replayCase = new URLSearchParams(location.search).get("case");
reset("bridge", Object.hasOwn(faults, replayCase) ? replayCase : "clean");
