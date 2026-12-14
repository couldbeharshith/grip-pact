const $ = (id) => document.getElementById(id);
const fields = {
  rounds: ["Vote rounds", 1, 5],
  lease: ["Lease", 80, 500],
  monitor: ["Watch period", 80, 1200],
  budget: ["Action budget", 5, 100],
  recovery: ["Recovery", 80, 500],
  capacity: ["Combined minimum", 0, 500000],
};

const rules = {
  before: ["Before", 0, 100000],
  after: ["After", 0, 100000],
  minimum: ["Min", 1, 100000],
  maximum: ["Max", 1, 100000],
  post: ["Post min", 1, 100000],
  loss: ["Loss / s", 0, 10000],
  error: ["Bias ≤", 0, 100000],
  weight: ["Add", 0, 1],
};

function input(item, k, [title, min, max], name) {
  const el = document.createElement("input");
  el.type = k === "weight" ? "checkbox" : "number";
  el.setAttribute("aria-label", name + " " + title);
  el.value = item[k];
  el.checked = item[k] === 1;
  el.min = min;
  el.max = max;
  el.required = k !== "weight";
  el.oninput = () =>
    (item[k] = k === "weight" ? Number(el.checked) : el.valueAsNumber);
  return el;
}

function validate(plan) {
  const limit = (n, a, b) => {
    if (!Number.isInteger(n) || n < a || n > b)
      throw Error("Invalid number. Expected " + a + " to " + b + ".");
  };
  const label = (s) => {
    if (typeof s !== "string" || !s.trim() || s.length > 36)
      throw Error("Invalid label.");
  };
  function verify(obj, fields) {
    for (const [k, [, a, b]] of Object.entries(fields)) limit(obj[k], a, b);
  }

  limit(plan.jobs.length, 1, 6);
  limit(plan.resources.length, 1, 16);
  plan.resources.forEach(label);
  for (const job of plan.jobs) {
    label(job.name);
    limit(job.mask, 1, (1 << plan.resources.length) - 1);
    verify(job, fields);
    limit(job.peers.length, 2, 5);

    for (const p of job.peers) {
      label(p.name);
      label(p.unit);
      verify(p, rules);
      if (Math.max(p.minimum, p.post) > p.maximum)
        throw Error("Minimum exceeds maximum for " + p.name);
    }
  }
}

export function editor(original, focus, download, apply) {
  let plan = structuredClone(original);
  const dialog = $("editor");
  function show() {
    const job = plan.jobs[focus];
    $("problem").textContent = "";
    $("which").textContent =
      job.name + " · reserve all selected resources at once";
    $("checks").replaceChildren(
      ...plan.resources.map((r, i) => {
        const el = document.createElement("label"),
          box = document.createElement("input");
        box.type = "checkbox";
        box.checked = !!(job.mask & (1 << i));
        box.onchange = () => (job.mask ^= 1 << i);
        el.append(box, r);
        return el;
      }),
    );
    $("limits").replaceChildren(
      ...Object.entries(fields).map(([k, f]) => {
        const label = document.createElement("label");
        label.append(f[0], input(job, k, f, job.name));
        return label;
      }),
    );
    const table = document.createElement("table"),
      head = table.insertRow();

    for (const text of [
      "Participant",
      ...Object.values(rules).map((r) => r[0]),
    ]) {
      const th = document.createElement("th");
      th.textContent = text;
      head.append(th);
    }

    for (const p of job.peers) {
      const row = table.insertRow();
      row.insertCell().textContent = p.name + " (" + p.unit + ")";
      for (const [k, f] of Object.entries(rules))
        row.insertCell().append(input(p, k, f, p.name));
    }

    $("bounds").replaceChildren(table);
  }
  function handle(fn) {
    try {
      validate(plan);
      fn();
    } catch (e) {
      $("problem").textContent = e.message;
    }
  }

  $("form").onsubmit = (e) => {
    e.preventDefault();
    handle(() => {
      apply(plan);
      dialog.close();
    });
  };
  $("export").onclick = () => handle(() => download(plan, "contract"));
  $("close").onclick = () => dialog.close();
  $("import").onclick = () => $("planfile").click();
  $("planfile").onchange = async (e) => {
    try {
      const obj = JSON.parse(await e.target.files[0].text());
      validate(obj);
      plan = obj;
      focus = 0;
      show();
    } catch {
      $("problem").textContent =
        "Invalid plan. Start from an exported contract.";
    } finally {
      e.target.value = "";
    }
  };
  show();
  dialog.showModal();
}
