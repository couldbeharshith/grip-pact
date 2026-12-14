// The graph derives every edge from the contract, including imported masks.
export function dependencyMap(node, plan, onSelect) {
  node.replaceChildren();
  const holder = document.createElement("div"),
    svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  holder.className = "wiring";
  holder.style.setProperty(
    "--n",
    Math.max(plan.resources.length, plan.jobs.length),
  );
  holder.style.height =
    Math.max(274, Math.max(plan.resources.length, plan.jobs.length) * 52) +
    "px";
  svg.setAttribute("viewBox", "0 0 1000 1000");
  svg.setAttribute("preserveAspectRatio", "none");
  holder.append(svg);
  node.append(holder);
  function block(name, index, n, right) {
    const b = document.createElement(right ? "div" : "button");
    const label = document.createElement("strong"),
      detail = document.createElement("span");
    label.textContent = name;
    label.title = name;
    b.append(label, detail);
    b.className = right ? "asset" : "task";
    const y = (index + 0.5) / n;
    b.style.top = 100 * y + "%";
    if (!right) b.onclick = () => onSelect(index);
    holder.append(b);
    return { b, y, detail };
  }

  const jobs = plan.jobs.map((j, i) =>
    block(j.name, i, plan.jobs.length, false),
  );
  const resources = plan.resources.map((name, i) =>
    block(name, i, plan.resources.length, true),
  );
  const links = [];

  for (const [i, job] of plan.jobs.entries())
    for (const [k, res] of resources.entries()) {
      if (!(job.mask & (1 << k))) continue;
      const line = document.createElementNS(svg.namespaceURI, "path"),
        a = jobs[i].y * 1000,
        b = res.y * 1000;
      line.setAttribute(
        "d",
        "M310 " + a + " C505 " + a + " 495 " + b + " 690 " + b,
      );
      line.setAttribute("vector-effect", "non-scaling-stroke");
      svg.append(line);
      links.push({ i, k, line });
    }

  let last;
  return (states, focus) => {
    const change = focus + states.map((s) => s.phase).join("/");
    if (last === change) return;
    last = change;

    for (const r of resources) {
      r.detail.textContent = "Free";
      r.b.dataset.mode = "free";
    }
    jobs.forEach((job, i) => {
      job.detail.textContent = "J" + (i + 1) + " · " + states[i].phase;
      job.b.classList.toggle("focus", i === focus);
    });

    for (const { i, k, line } of links) {
      const { phase, failed } = states[i],
        holds = !["idle", "done", "denied", "wait"].includes(phase);
      const mode = holds ? (failed ? "blocked" : "held") : "free";
      jobs[i].b.dataset.mode = mode;
      line.dataset.mode = mode;
      if (holds) {
        resources[k].detail.textContent =
          (failed ? "Locked" : "Held") + " · J" + (i + 1);
        resources[k].b.dataset.mode = mode;
      }
    }
  };
}
