import * as T from "../vendor/three.module.js";
import { station } from "../scene.js";

const clamp = (x) => Math.max(0, Math.min(1, x));
const ink = 0x193347,
  white = 0xeef5f7,
  teal = 0x009889,
  steel = 0x7f97a7,
  yellow = 0xffae21,
  red = 0xd55032;

export function model(node, mode) {
  if (mode === "wafer") {
    const draw = station(node);
    return ([s]) =>
      draw(
        s.sent ? 400 + 140 * s.motion : Math.min(260, s.ms * 4),
        s.sent,
        s.values[0] ?? 85,
        false,
      );
  }

  const bridge = mode === "bridge",
    scene = new T.Scene(),
    camera = new T.OrthographicCamera(-6, 6, 3, -3, 0.1, 120);
  const renderer = new T.WebGLRenderer({ alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  node.append(renderer.domElement);
  scene.add(new T.HemisphereLight(0xffffff, 0xc4d8e2, 1.85));
  const sun = new T.DirectionalLight(0xfff6dc, 3.4);
  sun.position.set(-4, 10, 4);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1536, 1536);
  Object.assign(sun.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9 });
  sun.shadow.bias = -0.0003;
  scene.add(sun);
  const cube = new T.BoxGeometry(),
    cylinder = new T.CylinderGeometry(1, 1, 1, 36);
  function part(o, x, y, z, w, h, d, c, g = cube) {
    const m = new T.Mesh(
      g,
      new T.MeshStandardMaterial({
        color: c,
        roughness: 0.55,
        metalness: c === steel ? 0.57 : 0.13,
      }),
    );
    m.scale.set(w, h, d);
    m.position.set(x, y, z);
    m.castShadow = m.receiveShadow = true;
    o.add(m);
    return m;
  }

  const box = (...a) => part(scene, ...a);
  const disk = (o, x, y, z, r, h, c) => part(o, x, y, z, r, h, r, c, cylinder);
  function group(x, y, z) {
    const o = new T.Group();
    o.position.set(x, y, z);
    scene.add(o);
    return o;
  }

  const pins = [];
  function pin(x, y, z) {
    const el = document.createElement("span");
    el.className = "pin";
    node.append(el);
    pins.push({ el, pos: new T.Vector3(x, y, z) });
    return el;
  }

  box(0, -0.13, 0, 42, 0.24, 42, 0xd7e3ea);
  const grid = new T.GridHelper(32, 32, 0xb9cbd5, 0xb9cbd5);
  scene.add(grid);
  let update;
  if (bridge) {
    // Modular truss, three telescoping support units and a clamped payload.
    const mounts = [];

    for (const x of [-3.25, 0, 3.25]) {
      const leg = group(x, 0, 0),
        c = x === 0 ? yellow : teal;
      for (const z of [-0.77, 0.77]) {
        part(leg, 0, 0.12, z, 1.32, 0.23, 0.61, ink);
        part(leg, 0, 0.29, z, 1.14, 0.12, 0.54, steel);
        disk(leg, 0, 0.55, z, 0.24, 0.56, ink);
        disk(leg, 0, 1.22, z, 0.168, 1.13, steel);
        disk(leg, 0, 1.6, z, 0.27, 0.32, c);
        disk(scene, x, 1.81, z, 0.29, 0.19, ink);

        for (const dx of [-0.48, 0.48])
          disk(leg, dx, 0.36, z, 0.054, 0.05, ink);
      }
      part(leg, 0, 0.52, 0, 0.7, 0.36, 1.4, c);
      box(x, 1.95, 0, 0.87, 0.25, 2.28, c);
      const lamp = box(x, 1.965, 1.15, 0.44, 0.082, 0.05, ink);
      mounts.push({ leg, lamp });
    }

    for (let i = -4; i <= 4; i++) {
      box(i, 2.18, 0, 0.97, 0.2, 2.45, white);
      box(i, 2.29, 0, 0.82, 0.03, 1.66, steel);
      for (const z of [-1.14, 1.14]) {
        box(i, 2.52, z, 0.08, 0.57, 0.1, ink);
        box(i + 0.245, 2.53, z, 0.67, 0.068, 0.068, steel).rotation.z = 0.79;
        box(i - 0.245, 2.53, z, 0.67, 0.068, 0.068, steel).rotation.z = -0.79;
        disk(scene, i, 2.85, z, 0.075, 0.04, steel);
      }
    }

    for (const z of [-1.14, 1.14]) {
      box(0, 2.81, z, 8.98, 0.094, 0.13, ink);
      box(0, 2.09, z, 8.98, 0.15, 0.16, ink);
      for (const side of [-1, 1])
        box(4.42 * side, 2.49, z, 0.12, 0.71, 0.16, yellow);
    }

    box(0, 2.44, 0, 2, 0.25, 1.5, ink);
    box(0, 2.91, 0, 1.85, 0.75, 1.36, yellow);
    box(0, 3.3, 0, 1.9, 0.12, 1.42, white);
    for (const x of [-0.58, 0.58]) box(x, 2.98, 0, 0.13, 0.83, 1.45, ink);
    for (let i = 0; i < 5; i++)
      box(-0.27 + 0.13 * i, 2.99, 0.689, 0.058, 0.23, 0.047, ink);
    const labels = [pin(-3.25, 3.25, 0), pin(3.25, 3.25, 0), pin(0, 3.63, 0)];
    update = ([s]) => {
      mounts[1].leg.scale.y = 1 - 0.76 * s.motion;
      mounts.forEach(({ lamp }, i) =>
        lamp.material.color.setHex(s.failed ? red : i === 1 ? yellow : teal),
      );
      labels[0].textContent = "W  " + (s.values[0] ?? "—") + " N";
      labels[1].textContent = "E  " + (s.values[1] ?? "—") + " N";
      labels[2].textContent = s.failed ? "HOLD" : s.sent ? "RETRACT" : "CENTER";
    };
  } else {
    // Shared junction, northern spur, separate southern loading lane.
    const routes = [
      [
        [-4, 0],
        [0, 0],
        [0, 1.05],
      ],
      [
        [0, -3],
        [0, -1.35],
        [0.04, 0],
      ],
      [
        [4, -1.5],
        [1.7, -1.5],
        [0, -1.5],
      ],
      [
        [-4, 2.35],
        [0, 2.35],
        [4, 2.35],
      ],
    ];

    for (const [x, z, w, d] of [
      [-2, 0, 5.5, 1.3],
      [0, -1, 1.3, 5.35],
      [2, -1.5, 5.45, 1.3],
      [0, 2.35, 9.55, 1.34],
    ]) {
      box(x, 0.03, z, w, 0.058, d, 0x859dab);

      for (const side of [-1, 1])
        box(
          x + (w < d ? side * 0.6 : 0),
          0.069,
          z + (w > d ? side * 0.6 : 0),
          w > d ? w : 0.048,
          0.014,
          w > d ? 0.048 : d,
          white,
        );
    }

    for (const [x, z] of [
      [0, 0],
      [0, -1.5],
      [4, 2.35],
      [-4, 2.35],
      [-4, 0],
      [4, -1.5],
    ]) {
      box(x, 0.081, z, 1.22, 0.03, 1.22, ink);

      for (let i = -2; i <= 2; i++)
        box(x + i * 0.216, 0.104, z, 0.068, 0.018, 1, yellow).rotation.y = 0.22;
    }
    for (const [x, z] of [
      [-3, -2.33],
      [2.9, 0.39],
      [4.32, 0.39],
    ]) {
      box(x, 0.095, z, 1.24, 0.15, 1, ink);

      for (const dx of [-0.3, 0.3])
        for (const dz of [-0.21, 0.21]) {
          box(x + dx, 0.49, z + dz, 0.56, 0.64, 0.39, 0xcc9154);
          box(x + dx, 0.82, z + dz, 0.1, 0.02, 0.39, white);
        }
    }

    const rovers = routes.map((route, i) => {
      const robot = group(0, 0, 0),
        c = [teal, yellow, 0x4965b0, 0x994f80][i];
      for (const x of [-0.33, 0.33])
        for (const z of [-0.29, 0.29])
          disk(robot, x, 0.24, z, 0.166, 0.16, ink).rotation.z = Math.PI / 2;
      part(robot, 0, 0.36, 0, 0.85, 0.25, 1.02, ink);
      part(robot, 0, 0.53, 0, 0.87, 0.19, 1.04, c);
      part(robot, 0, 0.705, 0, 0.74, 0.18, 0.8, white);
      disk(robot, 0, 0.85, 0, 0.23, 0.14, ink);
      const lamp = disk(robot, 0, 0.939, 0, 0.21, 0.063, c);
      part(robot, 0, 0.44, 0.527, 0.48, 0.08, 0.04, white);
      const label = pin(0, 0, 0);
      return (s) => {
        const v = (s?.motion ?? 0) * 2,
          k = v < 1 ? 0 : 1,
          [x, z] = route[k],
          [a, b] = route[k + 1];
        robot.position.set(x + (a - x) * (v - k), 0, z + (b - z) * (v - k));
        robot.rotation.y = Math.atan2(a - x, b - z);
        lamp.material.color.setHex(s?.failed ? red : c);
        label.textContent =
          "R" + (i + 1) + " · " + (s?.phase ?? "idle").toUpperCase();
        label.style.backgroundColor = s?.failed
          ? "#ac4123"
          : s?.sent
            ? "#006f65"
            : "#173242";
        pins[i].pos.copy(robot.position);
        pins[i].pos.y = 1.25;
      };
    });
    update = (states) => rovers.forEach((place, i) => place(states[i]));
  }

  let theta = bridge ? 0.41 : -0.23,
    tilt = bridge ? 0.4 : 0.8;
  function draw() {
    const w = node.clientWidth,
      h = node.clientHeight;
    if (!w || !h) return;
    const radius = 17 * Math.cos(tilt),
      center = bridge ? 1.55 : 0.44;
    camera.position.set(
      radius * Math.sin(theta),
      center + 17 * Math.sin(tilt),
      radius * Math.cos(theta),
    );
    camera.lookAt(0, center, 0);
    camera.updateMatrixWorld();
    renderer.render(scene, camera);

    for (const { el, pos } of pins) {
      const v = pos.clone().project(camera);
      el.style.left = ((1 + v.x) * w) / 2 + "px";
      el.style.top = ((1 - v.y) * h) / 2 + "px";
    }
  }

  node.onpointerdown = (e) => node.setPointerCapture(e.pointerId);
  node.onpointermove = (e) => {
    if (node.hasPointerCapture(e.pointerId)) {
      theta -= e.movementX * 0.009;
      tilt = Math.min(1.4, Math.max(0.17, tilt + e.movementY * 0.008));
      draw();
    }
  };
  new ResizeObserver(() => {
    const w = node.clientWidth,
      h = node.clientHeight;
    if (!w || !h) return;
    const half = Math.max(5.85, ((bridge ? 3.03 : 3.97) * w) / h);
    Object.assign(camera, {
      left: -half,
      right: half,
      top: (half * h) / w,
      bottom: (-half * h) / w,
    });
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    draw();
  }).observe(node);
  return (states) => {
    update(states);
    draw();
  };
}
