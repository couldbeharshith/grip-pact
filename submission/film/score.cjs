// Original instrumental score. All tones and foley are synthesized here.
const fs = require("node:fs");
const hz = 48000,
  n = 152 * hz,
  left = new Float32Array(n),
  right = new Float32Array(n);
const tau = 2 * Math.PI,
  sin = Math.sin,
  exp = Math.exp;
let seed = 157;

function noise() {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 2147483648 - 1;
}

function sound(at, duration, volume, pan, osc) {
  const start = Math.round(at * hz),
    stop = Math.min(n, start + Math.floor(duration * hz));
  for (let i = start; i < stop; i++) {
    const t = (i - start) / hz;
    const a = osc(t) * volume * Math.min(1, (stop - i) / 600);
    left[i] += a * (1 - pan);
    right[i] += a * (1 + pan);
  }
}

function note(at, key, d, gain, pan = 0, pad = false) {
  const f = 440 * 2 ** ((key - 69) / 12);
  sound(at, d, gain, pan, (t) => {
    const x = t * tau * f;
    return pad
      ? (sin(x) + 0.37 * sin(x * 1.004) + 0.15 * sin(x * 2.001)) *
          Math.min(1, t / 0.62) *
          Math.min(1, (d - t) / 1.4)
      : (sin(x + 0.18 * sin(x * 2) * exp(-9 * t)) +
          0.32 * sin(2.002 * x) * exp(-4 * t) +
          0.08 * sin(3 * x)) *
          exp((-4.7 * t) / d) *
          Math.min(1, t / 0.008);
  });
}

function tick(at, v = 0.045, f = 1450) {
  sound(
    at,
    0.11,
    v,
    0,
    (t) => (0.5 * noise() + sin(f * tau * t)) * exp(-84 * t),
  );
}

function low(at, v = 0.13) {
  sound(
    at,
    0.51,
    v,
    0,
    (t) =>
      sin(tau * (53 * t + 2.4 * (1 - exp(-48 * t)))) *
      exp(-10 * t) *
      Math.min(t * 350, 1),
  );
}

function glide(at, d) {
  let sm = 0;
  sound(at, d, 0.034, 0.15, (t) => {
    sm = 0.91 * sm + 0.09 * noise();
    return (
      sin((t * Math.PI) / d) *
      (sm * 2 + 0.25 * sin(tau * (160 * t + (90 * t * t) / d)))
    );
  });
}

const harmony = [
  [38, 50, 57, 64, 65, 69, 72],
  [34, 46, 53, 60, 62, 65, 69],
  [41, 48, 57, 60, 64, 67, 69],
  [36, 48, 55, 62, 64, 67, 72],
  [38, 50, 57, 60, 65, 69, 76],
  [34, 46, 53, 57, 62, 65, 72],
  [31, 43, 50, 58, 62, 65, 69],
  [36, 48, 55, 60, 62, 67, 76],
];
for (let bar = 0; bar < 37; bar++) {
  const a = bar * 4,
    notes = harmony[bar % 8],
    v = a < 12 ? 0.62 : a >= 40 && a < 80 ? 0.7 : 1;

  for (let i = 0; i < 5; i++)
    note(
      a + i * 0.052,
      notes[i],
      5.5,
      (i === 0 ? 0.081 : i === 1 ? 0.033 : 0.022) * v,
      [0, 0.1, -0.45, 0.3, -0.1][i],
      true,
    );
  const rhythm = bar % 2 ? [0, 1.5, 2.5, 3.25] : [0, 0.75, 1.25, 2, 3];

  for (const [j, beat] of rhythm.entries()) {
    const at = a + beat;
    if (
      (at < 11 && j > 1) ||
      (at >= 40 && at < 67 && j % 2) ||
      (at >= 77 && at < 91 && j > 2)
    )
      continue;
    const idx = [4, 5, 3, 6, 5, 4, 3, 5][(j + bar * 3) % 8];
    note(
      at,
      notes[idx],
      1.7,
      (j === 0 ? 0.09 : 0.058) * v,
      j % 2 ? 0.22 : -0.2,
    );
    note(at + 0.375, notes[idx], 1.25, 0.015 * v, j % 2 ? -0.55 : 0.55);
  }

  if (a >= 12 && a < 106) {
    low(a, 0.09 * v);
    low(a + 2, 0.074 * v);
    note(a + 1.5, notes[0] + 12, 0.77, 0.072 * v);
    if ((a >= 24 && a < 40) || a >= 88) {
      for (let s = 0; s < 16; s++) tick(a + s / 4, s % 2 ? 0.006 : 0.013, 2100);

      for (const b of [1, 3])
        sound(
          a + b,
          0.22,
          0.024,
          0,
          (t) => (noise() + sin(171 * tau * t)) * exp(-26 * t),
        );
    }
  }
}

for (let j = 0; j < 2; j++) {
  const hit = j ? 34.42 : 8.42;
  glide(hit - 2.6, 0.55);
  low(hit, 0.25);
  for (const f of [624, 971, 1541, 1872, 2734])
    sound(
      hit,
      0.65,
      0.052,
      j ? -0.4 : 0,
      (t) => sin(t * tau * f) * exp(-10 * t),
    );
  tick(hit, 0.15);
  tick(hit + 0.145, 0.054);
}

for (const t of [2, 6, 11, 17, 21, 28, 32, 40, 55, 67, 78, 91, 95, 106, 116, 129, 142]) {
  glide(t - 0.61, 0.61);
  tick(t, 0.046);
}

for (let i = 0; i < 25; i++) tick(55.5 + (i * 6.5) / 28, 0.032, 1150);
for (const t of [
  42.35, 49.72, 61.23, 72.5, 73.6, 80.4, 82.8, 85, 87.4, 95, 96.8, 98.6,
]) {
  tick(t, 0.086, 1040);
  low(t, 0.105);
}

for (const [i, k] of [38, 50, 57, 62, 65, 69, 76].entries())
  note(147.8 + i * 0.106, k, 4.1, 0.085, 0);
const out = Buffer.alloc(n * 4);
for (let i = 0; i < n; i++) {
  const fade = Math.min(1, i / 1800, (n - i) / (2.5 * hz));

  for (const [j, a] of [left, right].entries()) {
    a[i] +=
      (i > 15460 ? 0.14 * a[i - 15460] : 0) +
      (i > 23090 ? 0.09 * a[i - 23090] : 0);
    out.writeInt16LE(
      Math.round(30300 * fade * Math.tanh(1.7 * a[i])),
      i * 4 + j * 2,
    );
  }
}

fs.writeFileSync("build/score.pcm", out);
