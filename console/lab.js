const profiles = await (await fetch("profiles.json")).json();
const $ = (id) => document.getElementById(id);
const titles = {
  clean: "Nominal",
  stale: "Expired reading",
  replay: "Repeated sequence",
  foreign: "Wrong transaction",
  slip: "Lost support",
  hazard: "Unsafe environment",
  decay: "Support margin",
  stall: "Frozen controller",
  lost: "Exit after release",
  crash: "Controller exit",
  post: "Failed confirmation",
  jam: "Recovery jam",
  write: "Uncertain write",
};

const why = {
  prepare: "Reserve a single resource with a new transaction fence.",
  verify: "Check the receiving side while the source retains authority.",
  shared: "Keep both parties engaged while collecting successive readings.",
  confirm: "Transfer attempted. Wait for a separate observation of its effect.",
  committed: "The postcondition holds. Authority belongs to the destination.",
  safe: "Safe feedback received. Manual re-arm is still required.",
  locked:
    "No safe feedback before the recovery limit. Keep the resource locked.",
  stale: "The sample has expired.",
  replay: "This sequence number was already accepted.",
  foreign: "The transaction fence does not match.",
  slip: "Receiver evidence fell below its threshold.",
  hazard: "The environment breached its invariant.",
  lost: "Transfer attempted. The controller exited before proof arrived.",
  decay: "Receiver support cannot be established through actuation.",
  stall: "The coordinator is frozen. The supervisor acts independently.",
  crash: "The controller stopped sending. The supervisor acts on silence.",
  post: "The observed effect contradicts the attempted transfer.",
  jam: "Lost support triggers compensation.",
  write: "The transfer write failed. Its physical outcome is unknown.",
};

const shapes = {
  wafer:
    '<circle r="43"/><path d="M-36 -20h72m-79 20h86m-79 20h72M-20 -36v72M0 -43v86M20 -36v72" stroke="#305d54" stroke-width="1"/>',
  lift: '<rect x="-54" y="-33" width="108" height="66" rx="6"/><path d="M-39 -30v60m78 -60v60M-35 0h70" stroke="#305d54" stroke-width="6"/>',
  aisle:
    '<path d="M0 -48L48 0 0 48 -48 0Z"/><path d="M-23 0h44M6 -15L21 0 6 15" stroke="#305d54" fill="none" stroke-width="6"/>',
  sample:
    '<rect x="-19" y="-37" width="38" height="81" rx="17"/><rect x="-24" y="-45" width="48" height="18" rx="3"/><path d="M-16 4h32v18a16 16 0 0 1-32 0Z" fill="#305d54"/>',
};

const runs = new Map();
const guestRuns = new WeakSet(),
  bundled = new WeakSet();
let scenario = "wafer",
  fault = "clean",
  index = 0,
  events = [],
  timer;
const key = () => scenario + "-" + fault;
const profile = () => profiles[scenario];
const run = () => runs.get(key());
const ms = (ns) => (ns / 1e6).toFixed(2) + " ms";

function button(title, click) {
  const b = document.createElement("button");
  b.textContent = title;
  b.onclick = click;
  return b;
}

// Illustrated storyboards carry no measurements or timestamps.
function guide() {
  const states = ["prepare", "verify", "shared", "shared"];
  if (["clean", "post", "write", "lost"].includes(fault)) {
    while (states.length < profile().n + 2) states.push("shared");
    if (fault !== "write") states.push("confirm");
  }

  if (fault === "clean") states.push("committed");
  else states.push("recover", fault === "jam" ? "locked" : "safe");
  return states.map((state, i) => ({
    state,
    owner:
      {
        prepare: "source",
        verify: "source",
        shared: "both",
        confirm: "pending",
        committed: "destination",
      }[state] || "interlock",
    votes:
      state === "shared"
        ? i - 2
        : i < 2
          ? 0
          : ["clean", "post", "write", "lost"].includes(fault)
            ? profile().n
            : 1,
  }));
}

function arm(id, active) {
  $(id).innerHTML =
    '<g stroke="' +
    (active ? "#79e1d3" : "#72879c") +
    '" stroke-width="3" fill="#18334d"><rect x="40" y="102" width="93" height="66" rx="14"/><circle cx="86" cy="135" r="17"/><path d="M133 125h59v20h-59zM192 135v-45h40v13h-25v64h25v13h-40z"/></g>';
}

// How long could this one receive have stalled, holding all prior timestamps fixed?
function margin(pos) {
  const e = events[pos],
    last = events[pos - 1];
  if (e.reason !== "accept") return "";
  const limits = [
    ["deadline", run().limit_ms * 1e6 - e.ns],
    ["watchdog", run().watch_ms * 1e6 - (e.ns - last.ns)],
    ["new reading", run().fresh_ms * 1e6 - e.input.age_ns],
  ];
  if (scenario === "wafer" && e.input.phase !== 0)
    limits.push([
      "vacuum margin",
      (e.input.values[2] - 65) * 4e6 - 2e6 - e.input.age_ns + 1,
    ]);
  if (last.input)
    limits.push([
      "previous reading",
      run().fresh_ms * 1e6 - (e.ns - last.ns + last.input.age_ns),
    ]);
  const [gate, remaining] = limits.sort((a, b) => a[1] - b[1])[0];
  return " · First timing gate to close: " + gate + " at +" + ms(remaining);
}

function show(pos) {
  index = pos;
  const e = events[pos],
    p = profile(),
    active = e.owner;
  $("metrics").textContent = run()?.pulse_count
    ? "FIFO " +
      run().fifo_priority +
      "   ·   " +
      run().pulse_count +
      " pulses   ·   longest gap " +
      ms(run().max_gap_ns) +
      "   ·   release attempted " +
      (e.attempted ? "yes" : "no") +
      "   ·   emergency feedback " +
      e.observed +
      " / " +
      e.requested +
      " (bit masks)"
    : "";
  $("state").textContent = e.state.toUpperCase();
  $("state").className = active === "interlock" ? "bad" : "";
  $("owner").textContent =
    "Authority · " +
    {
      source: p.from,
      both: "Shared custody",
      pending: "Pending proof",
      destination: p.to,
      interlock: "Interlocked",
    }[active];
  $("votes").textContent = e.votes + " / " + p.n + " readings";
  arm("left", ["source", "both"].includes(active));
  arm("right", ["destination", "both"].includes(active));
  $("cargo").innerHTML =
    '<g fill="url(#glass)" stroke="#caffb5">' + shapes[scenario] + "</g>";
  $("gates").replaceChildren(
    ...p.labels.map((label, j) => {
      const row = document.createElement("div");
      row.className = "gate";
      const [lo, hi] = p.ranges[j],
        v = e.input?.values[j];
      const used =
        e.input &&
        [e.input.phase !== 3, true, e.input.phase !== 0, e.input.phase === 3][
          j
        ];
      const text = document.createElement("div");
      text.textContent = label;
      const range = document.createElement("b");
      range.textContent =
        ["Precondition", "Invariant", "Witness", "Postcondition"][j] +
        " · " +
        (lo === hi ? "= " + lo : lo + " … " + hi);
      text.append(range);
      const out = document.createElement("output");
      out.textContent = used ? v : "—";
      if (used && (v < lo || v > hi || (j === 2 && e.reason === "witness")))
        out.className = "bad";
      row.append(text, out);
      return row;
    }),
  );
  $("steps").replaceChildren(
    ...events.map((step, i) => {
      const b = button(step.state, () => {
        stop();
        show(i);
      });
      const t = document.createElement("span");
      t.textContent = run() ? ms(step.ns) : "0" + (i + 1);
      b.prepend(t);
      b.setAttribute("aria-pressed", i === index);
      return b;
    }),
  );
  const note =
    scenario === "wafer" && fault === "decay" && e.state === "recover"
      ? "66 kPa is in range, but 1 kPa of headroom covers only 4 ms. The sensor lag plus 2 ms command budget exceeds that."
      : e.state === "recover"
        ? why[fault] + " " + p.safe + "."
        : why[e.state];
  const proof = run()
    ? " [" +
      e.reason +
      "] " +
      (e.input ? "Seq " + e.input.seq + " · age " + ms(e.input.age_ns) : "")
    : "";
  $("detail").textContent = note + proof + (run() ? margin(pos) : "");
}

function stop() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "▶  Play steps";
}

function reset() {
  stop();
  const p = profile();
  $("title").textContent = p.title;
  $("from").textContent = p.from;
  $("to").textContent = p.to;
  $("resource").textContent = p.id + "  /  CUSTODY";
  $("mode").textContent = run()
    ? guestRuns.has(run())
      ? "Guest result"
      : bundled.has(run())
        ? "VMware recording"
        : "Imported replay"
    : "Contract guide";
  $("status").textContent = run()
    ? "Trace checks passed · " + runs.size + " loaded"
    : "Illustration only · No target data for this path";
  $("session").textContent = run()
    ? "Transaction " + run().tx
    : "Select a step to inspect the protocol";

  for (const b of $("tabs").children)
    b.setAttribute("aria-pressed", b.dataset.case === scenario);
  $("fault").value = fault;
  events = run()?.events ?? guide();
  show(0);
}

for (const [id, p] of Object.entries(profiles)) {
  const b = button(p.title, () => {
    scenario = id;
    reset();
  });
  b.dataset.case = id;
  $("tabs").append(b);
}

for (const [id, title] of Object.entries(titles))
  $("fault").add(new Option(title, id));
$("fault").onchange = (e) => {
  fault = e.target.value;
  reset();
};

$("play").onclick = () => {
  if (timer) return stop();
  if (index === events.length - 1) show(0);
  $("play").textContent = "Ⅱ  Pause";
  timer = setInterval(() => {
    show(index + 1);
    if (index === events.length - 1) stop();
  }, 850);
};

$("files").onchange = async (e) => {
  const batch = [];
  try {
    for (const file of e.target.files) {
      if (file.size > 65536) throw Error();
      const response = await fetch("/verify", { method: "POST", body: file });
      if (!response.ok) throw Error();
      batch.push(await response.json());
    }

    if (!batch.length) return;
    for (const r of batch) runs.set(r.scenario + "-" + r.fault, r);
    ({ scenario, fault } = batch[0]);
    reset();
  } catch {
    $("status").textContent =
      "Import rejected. Check the files with tools/audit.py.";
  } finally {
    e.target.value = "";
  }
};

reset();

$("launch").hidden = !(await (await fetch("/capabilities")).json()).guest;
$("launch").onclick = async () => {
  stop();
  $("launch").disabled = true;
  $("status").textContent = "Waiting for QNX…";
  try {
    const response = await fetch("/run", {
      method: "POST",
      headers: { "X-GripPact": "run" },
      body: JSON.stringify({ scenario, fault }),
    });
    if (!response.ok) throw Error();
    const trace = await response.json();
    guestRuns.add(trace);
    runs.set(trace.scenario + "-" + trace.fault, trace);
    if (scenario === trace.scenario && fault === trace.fault) {
      reset();
      $("play").click();
    }
  } catch {
    $("status").textContent = "No new result. Check SSH and the guest trace.";
  } finally {
    $("launch").disabled = false;
  }
};

$("journal").textContent = await (await fetch("evidence/broker.txt")).text();
$("bundle").onclick = async () => {
  $("bundle").disabled = true;
  try {
    const batch = [];

    for (const name of Object.keys(profiles))
      for (const path of Object.keys(titles)) {
        const data = await (
          await fetch("evidence/" + name + "-" + path + ".json")
        ).text();
        const response = await fetch("/verify", { method: "POST", body: data });
        if (!response.ok) throw Error();
        const r = await response.json();
        if (r.scenario !== name || r.fault !== path) throw Error();
        batch.push(r);
      }

    for (const r of batch) {
      bundled.add(r);
      runs.set(r.scenario + "-" + r.fault, r);
    }
    reset();
  } catch {
    $("status").textContent = "Recording check failed.";
  } finally {
    $("bundle").disabled = false;
  }
};
