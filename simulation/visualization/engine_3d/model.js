// Parametric teaching model. X is the rotor axis. Only the envelope is to scale.
// Sections and occluded parts are separate meshes so nothing needs a clipping shader.
function makeEngine(T) {
  const tau = Math.PI * 2;
  const root = new T.Group();
  root.name = 'Mini-FADEC – P1000-PRO (schematic)';
  const rotors = [],
    panels = [],
    sections = [],
    anchors = {};
  const v = (x, r, a) => new T.Vector3(x, r * Math.cos(a), r * Math.sin(a));

  function group(parent, name) {
    const g = new T.Group();
    g.name = name;
    parent.add(g);
    return g;
  }
  function stage(name, offset) {
    const g = group(root, name);
    g.userData.offset = offset;
    const spin = group(g, 'Rotor ' + name);
    const cover = group(g, 'Cover ' + name);
    const lip = group(g, 'Section ' + name);
    rotors.push(spin);
    panels.push(cover);
    sections.push(lip);
    return { g, spin, cover, lip };
  }

  const metal = (name, color, roughness = 0.29, metalness = 0.86) =>
    new T.MeshStandardMaterial({ name, color, roughness, metalness, side: T.DoubleSide });
  const aluminium = metal('Anodised aluminium', 0xa2b4c9, 0.3);
  const chrome = metal('Polished edge', 0xe7f0ff, 0.18, 0.94);
  const steel = metal('Stainless steel', 0x778698, 0.31);
  const titanium = metal('Titanium', 0x546176, 0.35);
  const dark = metal('Graphite', 0x222e43, 0.32, 0.62);
  const black = metal('Seal', 0x10192a, 0.45, 0.35);
  const brass = metal('Brass', 0xdeb064, 0.24);
  const bronze = metal('Liner', 0xb68657, 0.33);
  const copper = metal('Copper', 0xc37948, 0.24);
  const burn = metal('Hot gas', 0x412619, 0.54, 0.12);
  const glow = metal('Annular combustor', 0x452311, 0.42, 0.2);
  const core = metal('Flame front', 0xb56b1a, 0.45, 0.12);
  for (const [mat, color] of [
    [glow, 0xff5909],
    [core, 0xffbe47],
    [burn, 0xff5d07],
    [bronze, 0xee4700],
    [brass, 0xff5900],
  ]) {
    mat.emissive.setHex(color);
    mat.emissiveIntensity = 0;
  }
  const blue = metal('Speed pickup', 0x1260ed, 0.29, 0.28);
  const orange = metal('EGT probe', 0xff6a13, 0.32, 0.28);
  const section = metal('Cut face', 0x9cadbd, 0.37, 0.44);

  function mesh(parent, material, geometry) {
    const m = new T.Mesh(geometry, material);
    parent.add(m);
    return m;
  }
  const pos = (p) => p.toArray();
  function surface(points, faces) {
    const geo = new T.BufferGeometry();
    geo.setAttribute('position', new T.Float32BufferAttribute(points, 3));
    geo.setIndex(faces);
    geo.computeVertexNormals();
    return geo;
  }

  // Revolve an axial profile. Split vertices at the machined edges to retain facets.
  function lathe(g, mat, profile, start = 0, end = tau) {
    const points = [],
      faces = [];
    const count = Math.ceil((72 * (end - start)) / tau);
    for (let j = 1; j < profile.length; j++) {
      for (let i = 0; i <= count; i++) {
        const a = start + ((end - start) * i) / count;
        const k = points.length / 3;
        points.push(...pos(v(...profile[j - 1], a)), ...pos(v(...profile[j], a)));
        if (i) faces.push(k - 2, k, k + 1, k - 2, k + 1, k - 1);
      }
    }
    const geo = surface(points, faces);
    // End faces share a pole. Its coincident vertices need an axial normal.
    const normals = geo.attributes.normal;
    for (let j = 1; j < profile.length; j++) {
      if (profile[j - 1][1] && profile[j][1]) continue;
      const offset = (j - 1) * 2 * (count + 1) + (profile[j][1] ? 0 : 1);
      const sign = profile[j][1] ? -1 : 1;
      for (let i = 0; i <= count; i++) normals.setXYZ(offset + 2 * i, sign, 0, 0);
    }
    return mesh(g, mat, geo);
  }
  function ring(g, mat, x, end, r, inner = 0.001, bevel = 0.012) {
    const b = Math.min(bevel, (end - x) * 0.35, (r - inner) * 0.4);
    lathe(g, mat, [
      [x, inner],
      [x, r - b],
      [x + b, r],
      [end - b, r],
      [end, r - b],
      [end, inner],
      [x, inner],
    ]);
  }
  const low = 2.19,
    high = 5.93;
  function casing(stage, mat, x, end, r, back = r, thick = 0.055, a = low, b = high) {
    const t = Math.min(thick * 0.32, (end - x) / 4);
    const profile = [
      [x, r - thick],
      [x, r - t],
      [x + t, r],
      [end - t, back],
      [end, back - t],
      [end, back - thick],
      [x, r - thick],
    ];
    lathe(stage.g, mat, profile, a, b);
    lathe(stage.cover, mat, profile, b, a + tau);
    for (const angle of [a, b]) {
      const corners = profile.slice(0, -1).flatMap(([x, r]) => pos(v(x, r, angle)));
      mesh(stage.lip, section, surface(corners, [0, 1, 2, 0, 2, 3, 0, 3, 4, 0, 4, 5]));
    }
  }
  function cylinder(g, mat, base, tip, radius, sides = 12) {
    const diff = tip.clone().sub(base);
    const m = mesh(g, mat, new T.CylinderGeometry(radius, radius, diff.length(), sides));
    m.position.lerpVectors(base, tip, 0.5);
    m.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), diff.normalize());
    return m;
  }
  function repeat(n, build) {
    for (let i = 0; i < n; i++) build((tau * (i + 0.5)) / n, i);
  }
  function pipe(g, mat, coords, radius) {
    const curve = new T.CatmullRomCurve3(coords.map((p) => v(...p)));
    mesh(g, mat, new T.TubeGeometry(curve, coords.length * 5, radius, 8, false));
  }
  function bolts(stage, x, r, n, size = 0.042, complete = false) {
    repeat(n, (a) => {
      const g = complete || (a > low && a < high) ? stage.g : stage.cover;
      cylinder(g, dark, v(x - 0.009, r, a), v(x + 0.009, r, a), size * 1.25);
      cylinder(g, chrome, v(x - 0.037, r, a), v(x + 0.012, r, a), size, 6);
      cylinder(g, black, v(x - 0.039, r, a), v(x - 0.037, r, a), size * 0.48, 6);
    });
  }

  // Closed, twisted vanes swept from hub to shroud. Both sides follow the same camber.
  function vane(g, mat, angle, thickness, path) {
    const points = [],
      faces = [],
      sections = 6,
      profile = 10;
    for (let j = 0; j <= sections; j++) {
      for (let i = 0; i < profile; i++) {
        const k = points.length / 3;
        const phi = (tau * i) / profile;
        const [x, r, twist] = path((1 - Math.cos(phi)) / 2, j / sections);
        points.push(...pos(v(x, r, angle + twist + (thickness * Math.sin(phi)) / r)));
        const next = i === profile - 1 ? k + 1 - profile : k + 1;
        if (j) faces.push(k - profile, next - profile, next, k - profile, next, k);
      }
    }
    for (let i = 1; i < profile - 1; i++) {
      const k = profile * sections;
      faces.push(0, i + 1, i, k, k + i, k + i + 1);
    }
    mesh(g, mat, surface(points, faces));
  }
  function axial(g, mat, n, x, length, inner, outer, twist) {
    repeat(n, (a) =>
      vane(g, mat, a, 0.026, (u, t) => [
        x + length * u + 0.045 * t,
        inner + (outer - inner) * t,
        twist * ((u - 0.5) * (0.75 + 0.4 * t) + 0.32 * Math.sin(Math.PI * u) + 0.15 * t),
      ]),
    );
  }
  const inlet = stage('01 Inlet', -2);
  const comp = stage('02 Compressor', -1);
  const chamber = stage('03 Combustor', 0);
  const turb = stage('04 Turbine', 1);
  const tail = stage('05 Exhaust', 2);

  // Rolled bellmouth and starter-generator fairing.
  lathe(inlet.g, aluminium, [
    [-2.46, 1.187],
    [-2.65, 1.192],
    [-2.76, 1.212],
    [-2.85, 1.246],
    [-2.92, 1.3],
    [-2.97, 1.367],
    [-2.995, 1.428],
    [-3, 1.472],
    [-2.99, 1.51],
    [-2.96, 1.533],
    [-2.92, 1.535],
    [-2.88, 1.512],
    [-2.84, 1.456],
    [-2.78, 1.405],
    [-2.66, 1.37],
    [-2.46, 1.37],
    [-2.46, 1.187],
  ]);
  ring(inlet.g, titanium, -2.62, -2.465, 1.383, 1.364);
  ring(inlet.g, chrome, -2.585, -2.565, 1.392, 1.366);
  ring(inlet.g, dark, -2.47, -2.426, 1.393, 1.19);
  ring(inlet.g, aluminium, -2.43, -2.364, 1.456, 1.18);
  bolts(inlet, -2.43, 1.413, 28, 0.032, true);
  lathe(inlet.g, titanium, [
    [-2.96, 0],
    [-2.953, 0.1],
    [-2.924, 0.18],
    [-2.88, 0.254],
    [-2.83, 0.303],
    [-2.753, 0.349],
    [-2.656, 0.37],
    [-2.43, 0.37],
    [-2.43, 0],
  ]);
  ring(inlet.g, chrome, -2.694, -2.65, 0.376, 0.34);
  ring(inlet.g, dark, -2.605, -2.46, 0.375, 0.34);
  ring(inlet.g, chrome, -2.46, -2.42, 0.366);
  ring(inlet.g, black, -2.423, -2.383, 0.322);
  ring(inlet.g, steel, -2.97, -2.94, 0.104);
  ring(inlet.g, dark, -2.976, -2.966, 0.072);
  axial(inlet.g, steel, 4, -2.72, 0.23, 0.36, 1.225, 0.06);

  // Swept inducer, radial impeller, stationary diffuser and bearing.
  casing(comp, titanium, -2.36, -1.89, 1.42, 1.49, 0.18);
  casing(comp, aluminium, -1.89, -1.54, 1.49, 1.525, 0.08);
  casing(comp, chrome, -1.57, -1.505, 1.556, 1.556, 0.096);
  casing(comp, black, -1.514, -1.47, 1.539);
  lathe(comp.spin, steel, [
    [-2.39, 0],
    [-2.39, 0.353],
    [-2.19, 0.374],
    [-2.01, 0.421],
    [-1.85, 0.497],
    [-1.714, 0.656],
    [-1.64, 0.86],
    [-1.59, 1.25],
    [-1.5, 1.32],
    [-1.49, 0],
  ]);
  repeat(15, (a) => {
    vane(comp.spin, aluminium, a, 0.038, (u, t) => [
      -2.377 + 0.813 * u - 0.245 * t * u * u,
      0.346 + 0.967 * u ** 3 + t * (0.8 - 0.67 * u ** 2),
      0.56 * u + 0.11 * Math.sin(u * Math.PI) - t * (0.26 - 0.16 * u),
    ]);
    vane(comp.spin, steel, a + Math.PI / 15, 0.023, (u, t) => [
      -1.997 + 0.423 * u - 0.215 * t * u,
      0.475 + 0.807 * u * u + t * (0.727 - 0.566 * u),
      0.36 + 0.2 * u - 0.18 * t,
    ]);
  });
  ring(comp.g, titanium, -1.47, -1.37, 1.38, 0.29);
  ring(comp.g, aluminium, -1.38, -1.31, 1.414, 1.27);
  ring(comp.g, chrome, -1.372, -1.329, 1.215, 1.17);
  repeat(32, (a) =>
    vane(comp.g, aluminium, a, 0.026, (u, t) => [
      -1.374 + 0.195 * t,
      0.79 + 0.53 * u,
      0.31 * u - 0.066 * Math.sin(u * Math.PI),
    ]),
  );
  ring(comp.g, dark, -1.374, -1.19, 0.787, 0.29);
  ring(comp.g, chrome, -1.23, -1.17, 0.732, 0.495);
  ring(comp.g, brass, -1.214, -1.134, 0.473, 0.315);
  ring(comp.spin, steel, -1.52, -1.1, 0.312);
  casing(comp, steel, -1.47, -1.16, 1.526);
  casing(comp, chrome, -1.24, -1.16, 1.581, 1.581, 0.158);
  bolts(comp, -1.24, 1.506, 36, 0.045);

  // Single shaft, bearing housings and annular liner. A smaller cut in the liner
  // reveals the warm side while leaving the cooling-hole pattern readable.
  ring(chamber.spin, chrome, -1.13, 1.015, 0.208);
  ring(chamber.spin, titanium, -0.67, 0.65, 0.232);
  for (const x of [-0.61, -0.55, 0.47, 0.53]) ring(chamber.spin, chrome, x, x + 0.028, 0.24, 0.221);
  for (const x of [-1.12, 0.68]) {
    ring(chamber.g, steel, x, x + 0.306, 0.439, 0.251);
    ring(chamber.g, brass, x + 0.053, x + 0.117, 0.456, 0.397);
    ring(chamber.g, chrome, x + 0.17, x + 0.227, 0.477, 0.4);
  }
  casing(chamber, steel, -1.16, 0.975, 1.518, 1.518, 0.064);
  for (const x of [-1.15, -0.948, 0.688, 0.922]) {
    casing(chamber, chrome, x, x + 0.043, 1.543);
    casing(chamber, dark, x - 0.018, x, 1.527);
  }
  casing(chamber, bronze, -1.05, -0.85, 1.01, 1.283, 0.11, 2.0, 6.65);
  casing(chamber, bronze, -0.85, 0.569, 1.283, 1.283, 0.043, 2.0, 6.65);
  casing(chamber, bronze, 0.569, 0.966, 1.283, 1.13, 0.061, 2.0, 6.65);
  casing(chamber, steel, -1.05, 0.965, 0.643, 0.643, 0.057, 2.0, 6.65);
  // Overlapping flame zones, only visible inside the annular duct.
  for (const a of [2.16, 6.486]) {
    const sign = a > 3 ? -1 : 1;
    for (let i = 0; i < 5; i++) {
      const r = 0.73 + i * 0.099;
      const side = i % 2 === 0 ? burn : glow;
      const end = 0.92 - 0.09 * Math.abs(i - 2);
      pipe(
        chamber.g,
        side,
        [
          [-0.91, r, a],
          [-0.64, r + 0.02, a],
          [-0.36, r - 0.009, a],
          [0.128, r + 0.036, a],
          [end, r - 0.02, a],
        ],
        0.066,
      );
      pipe(
        chamber.g,
        core,
        [
          [-0.77, r, a - sign * 0.049],
          [-0.46, r + 0.014, a - sign * 0.057],
          [-0.13, r + 0.02, a - sign * 0.065],
          [end - 0.2, r - 0.02, a - sign * 0.042],
        ],
        0.019,
      );
    }
    for (const x of [-0.89, -0.71]) {
      cylinder(chamber.g, titanium, v(x, 0.69, a), v(x, 1.188, a), 0.078);
    }
  }
  lathe(
    chamber.g,
    glow,
    [
      [-0.9, 0.83],
      [0.9, 0.77],
      [0.9, 1.15],
      [-0.9, 1.15],
    ],
    2.18,
    6.47,
  );
  for (const x of [-0.82, -0.63, -0.25, 0.134, 0.514]) {
    casing(chamber, copper, x, x + 0.049, 1.324, 1.311, 0.062, 2.0, 6.65);
    casing(chamber, brass, x + 0.044, x + 0.057, 1.323, 1.323, 0.034, 2.0, 6.65);
    casing(chamber, chrome, x, x + 0.053, 0.684, 0.684, 0.068, 2.0, 6.65);
  }
  // Recesses with raised metal rims, in staggered rows.
  for (const [x, r, n] of [
    [-0.702, 0.041, 50],
    [-0.475, 0.09, 29],
    [-0.329, 0.033, 58],
    [-0.011, 0.108, 23],
    [0.294, 0.066, 36],
    [0.429, 0.043, 48],
  ]) {
    repeat(n, (a) => {
      const g = a > 2 || a < 6.65 - tau ? chamber.g : chamber.cover;
      cylinder(g, brass, v(x, 1.274, a), v(x, 1.299, a), r);
      cylinder(g, dark, v(x, 1.299, a), v(x, 1.304, a), r * 0.81);
      cylinder(g, burn, v(x, 1.305, a), v(x, 1.306, a), r * 0.62);
    });
  }
  repeat(16, (a) => {
    const g = a > 2 || a < 6.65 - tau ? chamber.g : chamber.cover;
    pipe(
      g,
      copper,
      [
        [-1.147, 0.66, a],
        [-1.116, 1.01, a],
        [-0.97, 1.217, a],
        [-0.8, 1.216, a],
      ],
      0.039,
    );
    pipe(
      g,
      brass,
      [
        [0.504, 1.323, a],
        [0.651, 1.314, a],
        [0.885, 1.191, a],
        [0.96, 1.155, a],
      ],
      0.022,
    );
  });

  // One turbine rotor surrounded by stationary nozzle guide vanes.
  casing(turb, steel, 0.975, 1.326, 1.515, 1.431, 0.09);
  casing(turb, titanium, 1.326, 1.84, 1.431, 1.344, 0.092);
  casing(turb, chrome, 0.974, 1.046, 1.581, 1.581, 0.119);
  casing(turb, dark, 1.051, 1.083, 1.523);
  ring(turb.g, aluminium, 1.737, 1.84, 1.434, 1.276);
  ring(turb.g, dark, 1.693, 1.737, 1.376, 1.263);
  bolts(turb, 0.974, 1.53, 32, 0.04);
  bolts(turb, 1.737, 1.389, 32, 0.035, true);
  ring(turb.g, titanium, 0.971, 1.308, 0.654, 0.23);
  axial(turb.g, brass, 35, 0.974, 0.282, 0.63, 1.258, -0.234);
  casing(turb, bronze, 0.985, 1.323, 1.299, 1.299, 0.047);
  ring(turb.spin, dark, 1.324, 1.696, 0.741);
  ring(turb.spin, chrome, 1.333, 1.39, 0.752, 0.664);
  ring(turb.spin, steel, 1.404, 1.628, 0.769, 0.731);
  axial(turb.spin, aluminium, 39, 1.336, 0.289, 0.736, 1.233, 0.273);
  ring(turb.spin, titanium, 1.673, 1.765, 0.665);
  ring(turb.g, dark, 1.782, 1.84, 0.681);
  // Tapered exit annulus and centre body.
  lathe(tail.g, steel, [
    [1.84, 0],
    [1.84, 0.682],
    [2.013, 0.65],
    [2.208, 0.563],
    [2.598, 0.311],
    [2.753, 0.163],
    [2.851, 0.039],
    [2.856, 0],
  ]);
  ring(tail.g, chrome, 1.879, 1.934, 0.68, 0.641);
  axial(tail.g, titanium, 7, 1.882, 0.222, 0.596, 1.267, -0.104);
  ring(tail.g, dark, 1.84, 1.89, 1.375, 1.27);
  lathe(tail.g, steel, [
    [1.89, 1.27],
    [1.89, 1.353],
    [2.263, 1.308],
    [2.263, 1.247],
    [1.89, 1.27],
  ]);
  ring(tail.g, chrome, 2.219, 2.285, 1.351, 1.247);
  ring(tail.g, titanium, 2.169, 2.207, 1.324, 1.304);
  lathe(tail.g, steel, [
    [2.282, 1.247],
    [2.282, 1.308],
    [2.93, 1.076],
    [2.93, 1.022],
    [2.282, 1.247],
  ]);
  ring(tail.g, chrome, 2.93, 3, 1.09, 1.015);
  repeat(24, (a) => {
    const g = tail.g;
    cylinder(g, steel, v(2.283, 1.308, a), v(2.931, 1.077, a), 0.014);
    cylinder(g, chrome, v(2.16, 1.311, a), v(2.16, 1.338, a), 0.032, 8);
  });

  // Probe locations are illustrative. Anchors share the parent of their pickup.
  function probe(stage, key, x, a, r, mat) {
    const g = group(stage.g, key === 'rpm' ? 'Speed pickup' : 'Thermocouple');
    const p = (d) => v(x, r + d, a);
    cylinder(g, titanium, p(-0.31), p(0.022), 0.041);
    cylinder(g, dark, p(-0.055), p(0.018), 0.136);
    cylinder(g, chrome, p(0.015), p(0.077), 0.109, 6);
    cylinder(g, brass, p(0.076), p(0.14), 0.075);
    cylinder(g, mat, p(0.136), p(0.224), 0.08);
    cylinder(g, chrome, p(0.215), p(0.244), 0.061);
    pipe(
      g,
      black,
      [
        [x, r + 0.239, a],
        [x + 0.026, r + 0.325, a],
        [x + 0.158, r + 0.34, a + 0.15],
        [x + 0.264, r + 0.155, a + 0.297],
        [x + 0.285, r - 0.03, a + 0.42],
      ],
      0.026,
    );
    const anchor = group(g, key);
    anchor.position.copy(p(0.18));
    anchors[key] = anchor;
  }
  probe(comp, 'rpm', -1.955, 5.84, 1.48, blue);
  probe(tail, 'egt', 2.021, 2.51, 1.344, orange);

  // Merge repeated hardware by material within each moving assembly. This keeps
  // draw calls and GLB node counts small without merging rotor and stator.
  function pack(g) {
    const buckets = new Map();
    for (const obj of [...g.children]) {
      if (!obj.isMesh) {
        pack(obj);
        continue;
      }
      obj.updateMatrix();
      const geo = obj.geometry;
      geo.deleteAttribute('uv');
      geo.applyMatrix4(obj.matrix);
      if (!buckets.has(obj.material)) buckets.set(obj.material, []);
      buckets.get(obj.material).push(geo);
      g.remove(obj);
    }
    for (const [mat, geos] of buckets) {
      mesh(g, mat, T.mergeGeometries(geos)).name = mat.name;
    }
  }
  pack(root);
  function show(mode) {
    panels.forEach((g) => (g.visible = mode === 'outer'));
    sections.forEach((g) => (g.visible = mode !== 'outer'));
  }
  function separate(distance) {
    for (const g of root.children) g.position.x = g.userData.offset * distance;
  }
  function animate(angle, heat) {
    for (const rotor of rotors) rotor.rotation.x = angle;
    glow.emissiveIntensity = heat * 2.35;
    core.emissiveIntensity = heat * 4.5;
    burn.emissiveIntensity = heat * 1.35;
    bronze.emissiveIntensity = heat * 0.13;
    brass.emissiveIntensity = heat * 0.055;
  }
  show('cut');
  return { root, anchors, show, separate, animate };
}
