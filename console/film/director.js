import { station } from "../scene.js";

const $ = (id) => document.getElementById(id),
  canvas = $("film"),
  c = canvas.getContext("2d", { alpha: false });
const cuts = [0, 11, 28, 40, 55, 67, 78, 91, 106, 116, 129, 142, 152];
const names = [
  "The handoff",
  "The 45 ms gap",
  "Two policies",
  "Freeze the controller",
  "The watchdog",
  "After release",
  "Kill and restart",
  "25,600 trials",
  "The decision",
  "One timeout, two outcomes",
  "Keeping the fleet moving",
  "The commissioning test",
];
const ink = "#0b1b2e",
  paper = "#edf3f7",
  teal = "#006c61",
  mint = "#71edd0",
  amber = "#ffb054",
  rust = "#ba3a15",
  grey = "#50677a",
  dim = "#aec3d6";
const run = await (await fetch("film/runs.json")).json(),
  grid = await (await fetch("grid.json")).json();
const journal = (await (await fetch("evidence/broker.txt")).text())
  .trim()
  .split("\n");
const photos = {};
await Promise.all(
  [
    "before",
    "pending",
    "sweep",
    ...["stall", "lost"].flatMap((k) => run[k].events.map((_, i) => k + i)),
  ].map(async (k) => {
    const im = new Image();
    im.src = "film/" + k + ".png";
    await im.decode();
    photos[k] = im;
  }),
);
const motion = station($("model")),
  source = $("model").firstChild;
await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
const clamp = (v) => Math.max(0, Math.min(1, v)),
  mix = (a, b, r) => a + (b - a) * r;

function ease(v) {
  const u = clamp(v);
  return u * u * (3 - 2 * u);
}

function box(x, y, w, h, color) {
  c.fillStyle = color;
  c.fillRect(x, y, w, h);
}

function rule(x, y, X, Y, col, w = 2, dash = []) {
  c.save();
  c.setLineDash(dash);
  c.strokeStyle = col;
  c.lineWidth = w;
  c.beginPath();
  c.moveTo(x, y);
  c.lineTo(X, Y);
  c.stroke();
  c.restore();
}

function circle(x, y, r, col, stroke = 0) {
  c.beginPath();
  c.arc(x, y, r, 0, Math.PI * 2);
  if (stroke) {
    c.lineWidth = stroke;
    c.strokeStyle = col;
    c.stroke();
  } else {
    c.fillStyle = col;
    c.fill();
  }
}

function type(
  s,
  x,
  y,
  size,
  color = ink,
  weight = 600,
  align = "left",
  face = "Segoe UI",
  max = 1500,
) {
  c.fillStyle = color;
  c.font = weight + " " + size + 'px "' + face + '",sans-serif';
  c.textAlign = align;
  c.textBaseline = "alphabetic";
  c.fillText(s, x, y, max);
}

const mono = (s, x, y, size, col, align = "left") =>
  type(s, x, y, size, col, 400, align, "Consolas");

function lines(ss, x, y, size, col = ink, weight = 500, limit = 1400) {
  ss.forEach((s, i) =>
    type(
      s,
      x,
      y + size * i * 1.3,
      size,
      col,
      weight,
      "left",
      "Segoe UI",
      limit,
    ),
  );
}

function fade(v, fn) {
  if (v <= 0) return;
  c.save();
  c.globalAlpha *= clamp(v);
  fn();
  c.restore();
}

function tag(s, x, y, w, col = ink, fg = "white") {
  box(x, y, w, 52, col);
  type(s, x + w / 2, y + 36, 27, fg, 600, "center", "Segoe UI", w - 22);
}

function pointer(x, y, X, Y, col) {
  rule(x, y, X, Y, col, 3);
  circle(x, y, 6, col);
  circle(x, y, 13, col, 2);
}

function header(k, dark = false) {
  const col = dark ? paper : ink,
    a = dark ? mint : teal;
  for (const i of [-1, 1]) {
    const x = 88 + i * 20;
    rule(x, 48, x, 84, a, 4);

    for (const y of [48, 84]) rule(x, y, x - i * 10, y, a, 4);
  }
  circle(88, 66, 9, a, 4);
  type("GripPact", 125, 79, 38, col, 700);
  type(names[k], 1530, 77, 28, col, 600, "right");
  rule(68, 111, 1532, 111, dark ? "#33495d" : "#bacbd6", 1.5);
}

function note(s, dark = false) {
  box(0, 790, 1600, 110, dark ? "#112942" : ink);
  box(70, 822, 6, 46, mint);
  type(s, 100, 857, 34, paper, 500, "left", "Segoe UI", 1420);
}

function shot(name, x, y, w, h, sx = 0, sy = 0, sw = 1728, sh = 1296) {
  c.drawImage(photos[name], sx, sy, sw, sh, x, y, w, h);
}

const frozen = document.createElement("canvas");
frozen.width = 1600;
frozen.height = 900;
const ctx = frozen.getContext("2d");
let last;

function rig(ms, release, x, y, w, h, zoom = 1, good = false) {
  const key = [ms, release, good].join("-");
  if (key !== last) {
    motion(ms, release, good ? 80 : 80 - Math.max(0, ms - 310) / 4, !good);
    ctx.clearRect(0, 0, 1600, 900);
    ctx.drawImage(source, 0, 0, 1600, 900);
    last = key;
  }

  c.save();
  c.beginPath();
  c.rect(x, y, w, h);
  c.clip();
  const dw = Math.max(w, (h * 16) / 9) * zoom,
    dh = (dw * 9) / 16;
  c.drawImage(frozen, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
  c.restore();
}

function first(t) {
  const ms =
    t < 4
      ? 160 * ease(t / 3.6)
      : t < 6
        ? 160 + 240 * ease((t - 4) / 2)
        : 400 + 234 * clamp((t - 6) / 2.7);
  rig(ms, true, 0, 214, 1600, 575, 0.76 + 0.028 * ease(t / 6));
  type(t < 6 ? "Would you let go?" : "The wafer drops.", 68, 194, 71, ink, 700);
  mono("W17  /  SIMULATION", 1532, 179, 24, grey, "right");
  if (t < 6) {
    fade(ease(t / 0.6), () => {
      tag("Source gripper", 66, 585, 241);
      pointer(643, 523, 307, 610, ink);
    });
    fade(ease((t - 1.3) / 0.7), () => {
      tag("Vacuum fixture", 1262, 228, 261);
      pointer(849, 419, 1262, 254, teal);
    });
  } else
    fade(ease((t - 6.2) / 0.6), () => {
      let y = 483 + Math.min(240, 49.05 * ((ms - 400) / 1000) ** 2 * 115);
      tag("Support lost", 1100, 555, 215, rust);
      pointer(855, y, 1100, 581, rust);
    });
  note(
    t < 4
      ? "Without GripPact, a robot hands a silicon wafer to a vacuum fixture."
      : t < 7
        ? "The fixture said it had a seal. The gripper trusts that message."
        : "The seal leaked. What could the robot have known before it let go?",
  );
}

function graph(t) {
  type("The reading was right. Then time passed.", 68, 202, 62, ink, 700);
  const tx = (m) => 128 + (m - 300) * 8.45,
    ty = (p) => 292 + (80 - p) * 15;
  const end = t < 6 ? 300 + 55 * ease(t / 4) : 355 + 45 * ease((t - 6) / 4);

  for (const p of [80, 75, 70, 65, 60, 55]) {
    mono(p + "", 104, ty(p) + 8, 24, grey, "right");
    rule(
      128,
      ty(p),
      984,
      ty(p),
      p === 65 ? rust : "#c8d6e0",
      p === 65 ? 3 : 1,
      p === 65 ? [10, 8] : [],
    );
  }

  mono("Vacuum (kPa)", 73, 259, 23, grey);
  for (const m of [310, 355, 400])
    mono(m + " ms", tx(m), 722, 25, ink, "center");
  const p = (m) => 80 - Math.max(0, m - 310) / 4;
  for (const [a, b, color] of [
    [300, 310, teal],
    [310, 355, teal],
    [355, 400, rust],
  ])
    if (end > a)
      rule(
        tx(a),
        ty(p(a)),
        tx(Math.min(end, b)),
        ty(p(Math.min(end, b))),
        color,
        7,
      );
  circle(tx(end), ty(p(end)), 10, end > 355 ? rust : teal);
  if (end >= 355) {
    rule(tx(355), ty(p(355)), tx(355), 683, teal, 2, [5, 5]);
    circle(tx(355), ty(p(355)), 10, teal);
    tag("68.75 kPa", tx(355) - 90, 361, 180, teal);
  }

  if (end >= 400) {
    rule(tx(400), ty(p(400)), tx(400), 683, rust, 2, [5, 5]);
    tag("57.5 kPa", 815, 624, 158, rust);
  }
  type("65 kPa minimum", 145, 503, 24, rust);
  type("Leak begins", 239, 282, 24, grey);
  rule(1035, 258, 1035, 704, "#afc1ce");
  mono("Sensor delay", 1090, 306, 25, grey);
  type("45 ms", 1086, 389, 77, ink, 700);
  fade(ease((t - 4) / 0.6), () => {
    type("Maximum loss", 1090, 453, 26, grey);
    type("0.25 kPa / ms × 45 ms", 1090, 497, 33, ink);
    type("= 11.25 kPa", 1090, 552, 41, ink, 700);
  });
  fade(ease((t - 9.8) / 0.6), () => {
    type("At release", 1090, 624, 26, grey);
    type("57.5 < 65 kPa", 1086, 694, 55, rust, 700);
  });
  note(
    t < 5
      ? "At 355 ms the sensor sees enough vacuum. The message takes 45 ms to arrive."
      : t < 10
        ? "In this model, the fixture can lose 11.25 kPa while the reading travels."
        : "GripPact checks the lowest support still possible when the gripper opens.",
  );
}

function pair(t) {
  const ms = t < 4 ? 160 + 240 * ease(t / 4) : 400 + 235 * clamp((t - 4) / 2.8);
  type("Same leak. Same sensor delay.", 68, 207, 64, ink, 700);
  for (const k of [0, 1]) {
    const x = k * 800;
    type(
      k ? "GripPact" : "Last acknowledgment",
      x + 400,
      306,
      40,
      ink,
      600,
      "center",
    );
    rig(ms, !k, x, 312, 800, 404, 0.92);
    tag(
      ms < 400
        ? "Checking seal"
        : k
          ? "Release blocked"
          : ms < 610
            ? "No support"
            : "Wafer dropped",
      x + 248,
      722,
      304,
      ms < 400 ? ink : k ? teal : rust,
    );
  }

  rule(800, 263, 800, 749, "#adbfcc");
  note(
    t < 4
      ? "Both grippers receive the same evidence. Watch what happens at 400 ms."
      : "GripPact blocks release. The source still holds the wafer.",
  );
}

function guest(t, lost) {
  const r = lost ? run.lost : run.stall,
    ev = r.events;
  const i = lost
    ? Math.min(7, Math.floor(t / 1.1))
    : Math.min(5, Math.floor((t - 3) / 1.68));
  const shotName = lost
    ? "lost" + i
    : t < 2.35
      ? "before"
      : t < 3
        ? "pending"
        : "stall" + i;
  const x = 44,
    y = 126,
    w = 997,
    h = 646;
  shot(shotName, x, y, w, h, 54, 88, 1620, 1050);
  const target = (a, b, W, H) => {
    c.strokeStyle = amber;
    c.lineWidth = 4;
    c.strokeRect(
      x + ((a - 54) * w) / 1620,
      y + ((b - 88) * h) / 1050,
      (W * w) / 1620,
      (H * h) / 1050,
    );
  };
  if (!lost && t < 3) target(602, 309, 172, 70);
  else if (i >= 0) {
    const length = ev.length,
      step = 1522 / length;
    target(103 + step * i, 965, step, 104);
  }

  const a = 1080;
  mono(lost ? "EXPERIMENT 02" : "EXPERIMENT 01", a, 190, 25, mint);
  lines(
    lost ? ["Exit after", "release."] : ["Freeze the", "controller."],
    a,
    277,
    59,
    paper,
    700,
    455,
  );
  const event = i >= 0 ? ev[i] : null;
  const desc = lost
    ? i < 5
      ? ["The controller sends", "three fresh readings", "before release."]
      : i === 5
        ? ["Transfer attempted.", "Confirmation pending."]
        : ["No confirmation arrived.", "The wafer may already", "have moved."]
    : i < 0
      ? ["Start a native run", "on the QNX guest."]
      : i < 3
        ? ["The controller sends", "observations to the", "supervisor."]
        : i === 3
          ? ["The sender freezes", "after its third frame."]
          : [
              "The supervisor orders",
              "the backup clamp.",
              "No release occurred.",
            ];
  lines(desc, a, 449, 32, dim, 500, 446);
  if (event) {
    type(
      event.state.toUpperCase(),
      a,
      638,
      41,
      i >= ev.length - 2 ? amber : mint,
      700,
    );
    mono((event.ns / 1e6).toFixed(2) + " ms", a, 687, 31, paper);
  } else mono("QNX OS 8.0.0", a, 655, 32, paper);
  mono("Guest recording  /  x86_64", a, 753, 23, dim);
  note(
    lost
      ? "A command is only an attempt. GripPact needs new evidence of its effect."
      : t < 8
        ? "QNX runs the C supervisor and controller in separate processes. The sensors are simulated."
        : "The sensor process stops reporting. The supervisor can still act.",
    true,
  );
}

function timing(t) {
  const { events: e, pulse_count: n, max_gap_ns: g } = run.stall;
  const gap = (e[4].ns - e[3].ns) / 1e6,
    feedback = (e[5].ns - e[4].ns) / 1e6;
  type("The supervisor has its own clock.", 68, 213, 66, paper, 700);
  const x = 399,
    w = 1098,
    end = x + w;
  const pos = (d) => x + (w * d) / 280;
  const d = Math.min(280, 280 * clamp((t - 0.5) / 6.5));

  for (const [j, s] of [
    "Sensor process",
    "Timer pulses",
    "Supervisor",
  ].entries()) {
    type(s, 68, 351 + 126 * j, 34, paper);
    rule(x, 340 + 126 * j, end, 340 + 126 * j, "#3a556d", 2);
  }

  const trigger = pos(gap);
  for (let a = 10; a <= Math.min(d, 270); a += 10)
    rule(pos(a), 452, pos(a), 480, mint, 4);
  mono("10 ms requested cadence", x, 431, 24, mint);
  rule(x, 340, x, 592, paper, 3);
  circle(x, 340, 10, paper);
  type("Last MsgSend", x, 308, 28, paper, 600);
  if (d > 45)
    fade((d - 45) / 18, () => {
      mono("No further frames", x + 332, 323, 27, amber);
      rule(x + 12, 340, pos(d), 340, amber, 3, [7, 11]);
    });
  rule(pos(240), 376, pos(240), 621, amber, 2, [7, 6]);
  mono("240 ms limit", pos(240) - 13, 554, 24, amber, "right");
  rule(x, 592, pos(Math.min(gap, d)), 592, mint, 7);
  if (d >= gap) {
    circle(trigger, 592, 11, amber);
    type("Clamp requested", trigger - 5, 646, 29, amber, 600, "right");
    mono("+" + gap.toFixed(2) + " ms", trigger - 5, 691, 33, paper, "right");
  }

  if (d >= gap + feedback) {
    circle(pos(gap + feedback), 592, 10, mint);
    type("Clamp confirmed", 1510, 417, 23, mint, 600, "right");
    rule(pos(gap + feedback), 490, pos(gap + feedback), 573, mint);
  }

  mono("SCHED_FIFO  15", 70, 747, 23, dim);
  mono(
    n + " pulses received   /   longest gap " + (g / 1e6).toFixed(2) + " ms",
    x,
    747,
    23,
    dim,
  );
  note(
    t < 6
      ? "QNX delivers timer pulses to the same channel that receives sensor messages."
      : "The first check past the limit triggers recovery. This is one measured run.",
    true,
  );
}

function broker(t) {
  type("What if the supervisor dies too?", 68, 204, 65, ink, 700);
  const lineset = [
    [
      0,
      "Reject two invalid commands",
      "An old transaction and an early release fail.",
    ],
    [
      2.4,
      "Record the transfer intent",
      "The actuator process writes to disk before acting.",
    ],
    [4.8, "Kill the supervisor", "SIGKILL arrives before confirmation."],
    [
      7,
      "Confirm the backup clamp",
      "The separate process checks simulated feedback.",
    ],
    [
      9.4,
      "Refuse a second release",
      "Restart finds the claim and keeps the cell locked.",
    ],
  ];
  const cur = lineset.findLastIndex((r) => t >= r[0]);
  rule(96, 278, 96, 702, "#b3c3ce", 3);
  lineset.forEach(([at, a, b], i) => {
    const y = 291 + i * 104,
      active = cur === i;
    circle(96, y - 10, 11, i <= cur ? (i === 2 ? rust : teal) : "#b3c3ce");
    type(a, 132, y, 36, active ? ink : grey, active ? 700 : 500);
    if (active)
      fade((t - at) * 4, () =>
        type(b, 132, y + 42, 26, teal, 600, "left", "Segoe UI", 680),
      );
  });
  box(838, 262, 690, 458, ink);
  mono("W17.claim    /    broker test", 882, 318, 26, mint);
  rule(882, 347, 1480, 347, "#476078");
  const log = [
    journal[2],
    journal[3],
    journal[4],
    journal[5],
    journal[6],
    journal[7],
    journal[8],
  ];

  for (let i = 0; i < 7; i++) {
    const at = [0, 0, 0, 2.4, 4.8, 5.9, 7][i];
    fade((t - at) * 3, () =>
      mono(
        log[i],
        882,
        393 + 44 * i,
        i === 6 ? 23 : 25,
        i === 4 ? amber : paper,
      ),
    );
  }

  if (cur === 4) tag("Restart denied", 1126, 677, 350, teal);
  note(
    "Separate QNX test. Even after the clamp responds, a person must inspect the cell.",
  );
}

const count = grid.rows.reduce(
  (acc, row) => acc.map((v, i) => v + Math.max(0, 340 - row[i])),
  [0, 0, 0],
);
const blocked = grid.rows.reduce((a, r) => a + Math.max(0, r[2] - 340), 0);

function sweep(t) {
  if (t < 4) {
    type("Run the full experiment.", 68, 199, 61, ink, 700);
    const img = photos.sweep;
    const sw = img.width,
      sh = img.height;
    shot("sweep", 65, 241, 1470, 502, 0, sh - 590, sw, 590);
    note(
      "On QNX, we vary when the seal leaks and how late the reading arrives.",
    );
    return;
  }

  type("25,600 simulated handoffs", 68, 206, 67, ink, 700);
  type("Releases without enough vacuum at 400 ms", 70, 272, 34, grey);
  ["Last acknowledgment", "Fresh readings only", "GripPact"].forEach(
    (name, i) => {
      const y = 363 + i * 115,
        r = ease((t - 4 - 1.8 * i) / 1.05);
      type(name, 70, y + 10, 33, ink, 600);
      box(493, y - 22, 735, 36, "#d6e1e9");
      if (i === 2 && r) box(493, y - 22, 5, 36, teal);
      box(
        493,
        y - 22,
        ((735 * count[i]) / 25600) * r,
        36,
        i === 0 ? rust : "#e17d2c",
      );
      if (r > 0)
        type(
          Math.round(count[i] * r).toLocaleString("en-US"),
          1524,
          y + 15,
          55,
          i === 2 ? teal : ink,
          700,
          "right",
        );
    },
  );
  fade((t - 9.2) * 1.5, () => {
    type("The trade-off", 68, 718, 33, rust, 700);
    type(
      blocked.toLocaleString("en-US") +
        " transfers with enough support were also blocked.",
      367,
      718,
      35,
      ink,
      600,
    );
  });
  note(
    t < 9
      ? "All three policies face the same 320 leak times and 80 sensor delays."
      : "Zero unsupported releases in this model. Faster leaks could break the assumption.",
  );
}

function end(t) {
  rig(160 + 490 * clamp((t - 1) / 6), true, 656, 175, 944, 570, 0.98, true);
  lines(["GripPact"], 68, 287, 109, ink, 750);
  lines(["Prove support", "before release."], 72, 415, 66, teal, 700);
  fade((t - 2) * 0.7, () =>
    lines(
      ["Confirm the effect", "before changing ownership."],
      74,
      613,
      39,
      grey,
      550,
      600,
    ),
  );
  note(
    "QNX OS 8.0     /     4 simulated cells     /     52 fault and nominal paths verified",
  );
}

// Measurements from commission/link.json and commission/isolation.json.
// The moving markers illustrate the trials at a slower pace.
function timeout(t) {
  type("The reply is late. Would you retry?", 70, 215, 70, paper, 700);
  mono("QNX OS 8.0  /  Windows controller simulation  /  6 transfers", 73, 275, 30, dim);
  const x = ms => 432 + ms * 9.6;
  const elapsed = 100 * ease((t - 1) / 5);

  for (const [i, label] of ["Late reply", "Late receipt"].entries()) {
    const y = 441 + 182 * i, color = i ? amber : mint;
    type(label, 72, y + 12, 43, paper);
    rule(x(0),y,x(100),y,"#304860",7);
    rule(x(0),y,x(elapsed),y,color,7);
    circle(x(elapsed),y,12,color);
    const at = i ? 76 : 1;
    if (elapsed >= at) {
      circle(x(at),y,16,ink);
      circle(x(at),y,16,color,5);
      type(i ? "Expired before action" : "Action recorded", x(at),y+64,33,color,650,i?"center":"left");
    }

    fade((t-6)*2,()=>type(i?"0 of 3 applied":"3 of 3 applied",1515,y-32,37,color,700,"right"));
  }
  rule(x(40),359,x(40),712,paper,2,[8,9]);
  mono("40 ms budget",x(40),343,29,paper,"center");
  note(t<6?"Both callbacks overran the budget. Both paths locked without recovery feedback.":"A retry could repeat the first action. Check the controller history before rearming.",true);
}

function fleet(t) {
  type("One stalled write. Two robots.",70,210,74,ink,700);
  type("West waits 260 ms during intent sync. Can South finish on a separate route?",72,280,36,grey,500);
  for (let i=0;i<2;i++) {
    const y=406+i*189;
    type(i?"Worker sync":"Inline sync",72,y+12,43,ink);
    mono(i?"8.235 ms":"265.846 ms",73,y+65,33,grey);
    for(let j=0;j<10;j++){
      const x=470+j*83, r=ease((t-1-i*3-j*0.22)*3), col=i?teal:rust;
      circle(x,y,30,"#cfdee5",4);
      if(r>0) {
        circle(x,y,31*r,col);
        fade(r,()=>{
          if(i) {
            rule(x-14,y,x-4,y+10,paper,5);
            rule(x-4,y+10,x+15,y-12,paper,5);
          } else rule(x-12,y,x+12,y,paper,5);
        });
      }
    }

    fade((t-3.5-i*3)*2,()=>type(i?"10 / 10":"0 / 10",1524,y+18,58,i?teal:rust,700,"right"));
  }
  mono("Median peak callback gap",72,735,27,grey);
  mono("South completions in paired QNX guest trials",1525,735,27,grey,"right");
  note(t<6?"The broker stops serving both routes while it waits inline. The delay is injected.":"A worker keeps the broker responsive. West gets no grant in either configuration.");
}

function review(t) {
  type("When does the model fail?",70,220,80,paper,700);
  type("A faster motion profile from a published suction study",73,292,40,dim,500);
  for (const [i,[value,label]] of [["73,540","measured windows"],["13","overestimated floors"],["3","grants below threshold"]].entries()){
    fade((t-i*1.15)*1.7,()=>{
      type(value,72+i*500,505,110,i===2?amber:mint,700);
      type(label,75+i*500,569,34,paper);
    });
  }

  fade(t-3,()=>type("Reject the loss rate. Keep the interlock.",73,715,54,paper,650));
  note(t<5?"QNX replay of overlapping samples  /  Rocca et al.  /  DOI 10.5281/zenodo.17572045":"Reproduce the decision     ·     python commission/decision.py     ·     github.com/couldbeharshith/grip-pact",true);
}

const artists = [
  first,
  graph,
  pair,
  (t) => guest(t, false),
  timing,
  (t) => guest(t, true),
  broker,
  sweep,
  end, timeout, fleet, review,
];

function draw(time) {
  const k = names.findLastIndex((_, i) => time >= cuts[i]),
    t = time - cuts[k],
    dark = [3, 4, 5, 9, 11].includes(k);
  c.setTransform(1.2, 0, 0, 1.2, 0, 0);
  box(0, 0, 1600, 900, dark ? ink : paper);
  artists[k](t);
  header(k, dark);
  box(0, 895, (1600 * time) / 152, 5, mint);
  return k;
}

// Render-only entry points for submission/film/render.cjs
window.paint = draw;
window.cover = () => {
  c.setTransform(1.2, 0, 0, 1.2, 0, 0);
  box(0, 0, 1600, 900, paper);
  type("GripPact", 76, 125, 64, teal, 750);
  mono("QNX OS 8.0  /  ROBOTICS", 1524, 116, 32, grey, "right");
  rule(80, 158, 1520, 158, "#b0c3ce");
  type("Would you let go?", 800, 304, 135, ink, 750, "center");

  for (const k of [0, 1]) {
    rig(650, !k, k * 800, 350, 800, 415, 0.97);
    tag(
      k ? "GripPact holds" : "Wafer dropped",
      k * 800 + 237,
      790,
      326,
      k ? teal : rust,
    );
  }

  rule(800, 376, 800, 846, "#a4bcc9");
};
