const $ = (id) => document.getElementById(id);
const fmt = (n) => n.toLocaleString("en-US");

export function inspect(record, j, seek) {
  for (const id of ["decisions", "inspection", "receipt"])
    $(id).replaceChildren();
  $("proof").hidden = !record;
  if (!record) return;
  const { rows, report, request } = record,
    job = request.plan.jobs[j],
    cert = report.certificates[j];
  const events = rows.filter((r) => r.j === j && r.event);
  const stages = {
    reserved_all: "Reserve",
    intent_synced: "Persist",
    dispatch_once: "Dispatch",
    kill_before_proof: "SIGKILL",
    restore: "Restart",
    effect_confirmed: "Confirm",
    released_all: "Release",
    compensated: "Interlock",
    feedback_timeout: "Lock",
  };

  for (const r of events) {
    const label = stages[r.event] ?? (r.state === "recover" ? "Fault" : null);
    if (!label) continue;
    const b = document.createElement("button");
    b.textContent = label;
    b.title = (r.us / 1000).toFixed(3) + " ms · " + r.event;
    b.onclick = () => seek(r.us);
    $("decisions").append(b);
  }

  const plant = rows.find((r) => r.plant === j);
  const servers = rows.filter((r) => r.server).map((r) => r.server);
  $("receipt").textContent = "Job " + (j + 1) + " / " + job.name;
  function line(title, content) {
    const div = document.createElement("div"),
      b = document.createElement("strong"),
      p = document.createElement("p");
    b.textContent = title;
    p.textContent = content;
    div.append(b, p);
    $("inspection").append(div);
  }

  line(
    "Broker PID " + servers.join(" → "),
    servers.length === 2
      ? "SIGKILL interrupted the first broker. A second process read the journal before admitting requests."
      : "A single QNX process serialized device requests and timer pulses.",
  );
  const dispatched = events.filter((r) => r.event === "dispatch_once").length;
  const driver = rows.find(
    (r) => r.j === j && r.actor && r.peer === job.peers.length,
  );
  line(
    dispatched + " dispatch · " + plant.applications + " applied",
    "Driver PID " +
      driver.actor +
      ". " +
      (plant.secured
        ? "Recovery feedback covered all requested resources."
        : report.final[j] === "done"
          ? "Post-action checks passed before release."
          : report.final[j] === "denied"
            ? "The request never held a partial reservation."
            : "No recovery feedback. The lock remains."),
  );
  const observer = rows.find(
    (r) => r.j === j && r.actor && r.peer === request.victim,
  );
  const exit = rows.find((r) => r.exit === observer?.actor);
  if (exit?.code) {
    line(
      "Observer PID " + exit.exit,
      exit.code === 33
        ? "Exited before sending confirmation. The broker waited for the lease to expire."
        : "The harness stopped a nonresponsive worker after the trial. Recovery ran independently.",
    );
  } else if (cert) {
    const i = job.peers.findIndex((p) => p.loss > 0),
      p = job.peers[i];
    line(
      "Dispatch proof",
      i < 0
        ? "Projected readings " + cert.floors.join(" / ")
        : p.name +
            " · " +
            p.before +
            " − " +
            p.error +
            " bias − " +
            (p.before - p.error - cert.floors[i]) +
            " loss = " +
            cert.floors[i] +
            " " +
            p.unit +
            " over " +
            (cert.horizon_ns[i] / 1e6).toFixed(2) +
            " ms. Minimum " +
            p.minimum +
            " " +
            p.unit +
            ".",
    );
  } else
    line(
      "No grant",
      "The broker never authorized a change to this job. Inspect the selected event for its reason.",
    );
}

async function loadStudy() {
  const data = await fetch("records/exploration.json").then((r) => r.json());
  const filters = ["Loss (kPa/s)", "Bias (kPa)", "Action (ms)"].map(
    (name, i) => {
      const label = document.createElement("label"),
        list = document.createElement("select");
      list.add(new Option("All", ""));

      for (const n of new Set(data.grid.map((r) => r[i])))
        list.add(new Option(n, n));
      list.onchange = update;
      label.append(name, list);
      $("filters").append(label);
      return list;
    },
  );
  function update() {
    const rows = data.grid.filter((row) =>
      filters.every((f, i) => !f.value || Number(f.value) === row[i]),
    );
    const totals = rows.reduce(
      (a, row) => a.map((n, i) => n + row[i]),
      Array(9).fill(0),
    );
    const [, , , holds, bad, lost, unsafe, blocked, restored] = totals;
    $("comparison").replaceChildren();

    for (const [title, fail, miss] of [
      ["250 kPa/s · no bias allowance", bad, lost],
      ["260 kPa/s · 2 kPa allowance", unsafe, blocked],
      ["Bounded + fresh sample", unsafe, blocked - restored],
    ]) {
      const el = document.createElement("div"),
        bar = document.createElement("div"),
        fill = document.createElement("div"),
        out = document.createElement("code");
      fill.style.width = (100 * (holds - miss)) / holds + "%";
      bar.append(fill);
      out.textContent =
        fmt(holds - miss) +
        " supported releases · " +
        fmt(fail) +
        " unsupported";
      el.append(title, bar, out);
      $("comparison").append(el);
    }

    $("tradeoff").textContent =
      "Across " +
      fmt(rows.length * 25600) +
      " schedules, the bounded policy withheld " +
      fmt(blocked) +
      " of " +
      fmt(holds) +
      " supported transfers. Sampling again recovered " +
      fmt(restored) +
      " of them.";
  }

  update();
  $("paths").textContent =
    "Four jobs, three resources, " +
    fmt(data.sets) +
    " request combinations. QNX checked " +
    fmt(data.leaves) +
    " paths through all modeled completion orders and outcomes. No double allocation or stalled queue occurred. This assumes every active job eventually completes, recovers or locks.";
}

loadStudy().catch(() => ($("research").hidden = true));
