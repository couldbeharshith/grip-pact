import * as T from "./vendor/three.module.js";

// Dimensions in decimetres. Only the unsupported fall uses a gravity model.
export function station(node) {
  const scene = new T.Scene(),
    camera = new T.OrthographicCamera(-5, 5, 3, -3, 0.1, 100);
  const gl = new T.WebGLRenderer({ antialias: true, alpha: true });
  node.append(gl.domElement);
  gl.setPixelRatio(Math.min(devicePixelRatio, 2));
  gl.shadowMap.enabled = true;
  gl.shadowMap.type = T.PCFShadowMap;
  camera.position.set(3, 6.4, 16);
  camera.lookAt(0, 2.1, 0);
  scene.add(new T.HemisphereLight(0xffffff, 0x899bad, 2));
  const sun = new T.DirectionalLight(0xfff9ed, 3.5);
  sun.position.set(-4, 9, 5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7 });
  scene.add(sun);
  const white = 0xf1f4f6,
    steel = 0x8196a9,
    ink = 0x203750,
    seal = 0x00796f,
    orange = 0xf39d32;
  function mesh(parent, geo, color, x, y, z) {
    const m = new T.Mesh(
      geo,
      new T.MeshStandardMaterial({ color, metalness: 0.23, roughness: 0.47 }),
    );
    m.position.set(x, y, z);
    m.castShadow = m.receiveShadow = true;
    parent.add(m);
    return m;
  }

  const box = (p, x, y, z, w, h, d, c) =>
    mesh(p, new T.BoxGeometry(w, h, d), c, x, y, z);
  const disk = (p, x, y, z, r, h, c) =>
    mesh(p, new T.CylinderGeometry(r, r, h, 64), c, x, y, z);
  box(scene, 0, -0.18, 0, 22, 0.28, 18, 0xd3dee7);
  const grid = new T.GridHelper(18, 24, 0xb4c3d2, 0xb4c3d2);
  grid.position.y = -0.03;
  scene.add(grid);

  for (const z of [-1.55, 1.55]) {
    box(scene, 0, 0, z, 10, 0.08, 0.16, steel);
    for (let x = -4; x <= 4; x++) disk(scene, x, 0.055, z, 0.037, 0.04, ink);
  }
  const rotor = new T.Group();
  scene.add(rotor);
  disk(rotor, -3.55, 0.17, 0, 0.88, 0.36, ink);
  disk(rotor, -3.55, 0.55, 0, 0.68, 0.46, white);
  disk(rotor, -3.55, 0.83, 0, 0.7, 0.13, orange);
  function joint(x, y, r) {
    for (const [z, k, c, h] of [
      [0, 1, ink, 0.87],
      [0.45, 0.76, steel, 0.08],
      [0.51, 0.52, white, 0.08],
      [0.56, 0.21, ink, 0.04],
    ])
      disk(rotor, x, y, z, r * k, h, c).rotation.x = Math.PI / 2;
  }

  function link(x, y, u, v, w) {
    const len = Math.hypot(u - x, v - y),
      angle = Math.atan2(v - y, u - x);
    box(rotor, (x + u) / 2, (y + v) / 2, 0, len, w, 0.74, white).rotation.z =
      angle;
    box(
      rotor,
      (x + u) / 2,
      (y + v) / 2,
      0.38,
      len * 0.62,
      0.09,
      0.025,
      steel,
    ).rotation.z = angle;
  }

  link(-3.55, 1, -2.9, 3.3, 0.85);
  link(-2.9, 3.3, -1.87, 2.17, 0.62);
  joint(-3.55, 1, 0.54);
  joint(-2.9, 3.3, 0.52);
  joint(-1.87, 2.17, 0.36);
  box(rotor, -1.69, 2.13, 0, 0.42, 0.35, 1.68, ink);
  const fingers = [];

  for (const sign of [-1, 1]) {
    const part = new T.Group();
    rotor.add(part);
    fingers.push(part);
    box(part, -1.08, 2.03, 0, 1.43, 0.105, 0.19, steel);
    box(part, -0.54, 2.11, 0, 0.33, 0.08, 0.19, orange);
  }

  box(scene, 3.48, 0.2, 0, 1.35, 0.38, 1.55, ink);
  box(scene, 3.48, 2.08, 0, 0.86, 3.7, 0.84, white);
  box(scene, 3.5, 2.1, 0.43, 0.5, 3.4, 0.07, steel);
  box(scene, 1.7, 3.94, 0, 4.35, 0.54, 0.88, ink);
  box(scene, 1.7, 3.97, 0.45, 4.15, 0.18, 0.03, steel);
  const head = new T.Group();
  scene.add(head);
  disk(head, 0, 3.56, 0, 0.28, 0.94, steel);
  disk(head, 0, 3.03, 0, 0.54, 0.68, white);
  const lamp = disk(head, 0, 2.8, 0, 0.56, 0.16, seal);
  disk(head, 0, 2.54, 0, 0.32, 0.33, ink);
  disk(head, 0, 2.34, 0, 0.56, 0.13, seal);
  const cable = new T.CatmullRomCurve3([
    new T.Vector3(0, 3.16, 0.28),
    new T.Vector3(0.9, 3.15, 0.4),
    new T.Vector3(2.7, 3.33, 0.39),
    new T.Vector3(3.07, 2.19, 0),
  ]);
  mesh(scene, new T.TubeGeometry(cable, 40, 0.055, 10, false), seal, 0, 0, 0);
  const wafer = new T.Group();
  scene.add(wafer);
  disk(wafer, 0, 0, 0, 1.46, 0.09, 0x263a6a);

  for (let i = -6; i <= 6; i++)
    for (let j = -6; j <= 6; j++)
      if (Math.hypot(Math.abs(i) + 0.5, Math.abs(j) + 0.5) < 6.9)
        box(
          wafer,
          0.21 * i,
          0.052,
          0.21 * j,
          0.197,
          0.016,
          0.197,
          [0x5086c7, 0x7a65bd, 0x269fa9, 0x445cad][(i + j + 16) % 4],
        );
  function render() {
    gl.render(scene, camera);
  }

  new ResizeObserver(() => {
    const w = node.clientWidth,
      h = node.clientHeight;
    if (!w || !h) return;
    const half = Math.max(5.1, (2.72 * w) / h);
    Object.assign(camera, {
      left: -half,
      right: half,
      top: (half * h) / w,
      bottom: (-half * h) / w,
    });
    camera.updateProjectionMatrix();
    gl.setSize(w, h, false);
    render();
  }).observe(node);
  return (t, release, pressure, unsupported) => {
    const progress = Math.max(0, Math.min(1, (t - 400) / 140));
    const retreat = release ? progress : 0;
    rotor.position.x = -0.4 * retreat;
    fingers.forEach(
      (part, i) =>
        (part.position.z =
          (i ? 1 : -1) * (0.77 + 0.8 * Math.min(1, retreat * 5))),
    );
    const lift = release && !unsupported ? 0.42 * progress : 0;
    head.position.y = Math.max(0, 1 - t / 160) * 0.66 + lift;
    lamp.material.color.setHex(pressure < 65 ? 0xe0542b : seal);
    const drop =
      release && unsupported
        ? Math.min(2.15, 49.05 * (Math.max(0, t - 400) / 1000) ** 2)
        : 0;
    wafer.position.y = 2.2 + lift - drop;
    render();
  };
}
