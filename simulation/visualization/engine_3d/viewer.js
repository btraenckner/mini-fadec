// A small, procedural HDR studio. Broad light boxes and dark strips give the
// machined surfaces legible edges even when the camera is inside a section.
function environment(T) {
  const w = 512,
    h = 256;
  const pixels = new Float32Array(w * h * 4);
  for (let j = 0; j < h; j++)
    for (let i = 0; i < w; i++) {
      const x = i / w,
        y = j / h;
      let value = 0.025 + 0.065 * y;
      if (y < 0.38) value = 0.28;
      if (y > 0.885 || (y > 0.64 && y < 0.79 && x < 0.75)) value = 2.2;
      if (y > 0.444 && y < 0.501) value = 0.038;
      if (
        ((x > 0.07 && x < 0.139) || (x > 0.37 && x < 0.437) || (x > 0.78 && x < 0.898)) &&
        y > 0.33 &&
        y < 0.82
      )
        value = 3.8;
      if (y > 0.58 && y < 0.602) value = 5.75;
      if (x > 0.559 && x < 0.646 && y > 0.39 && y < 0.81) value = 0.028;
      pixels.set([value * 0.94, value * 0.99, value * 1.07, 1], (j * w + i) * 4);
    }
  const map = new T.DataTexture(pixels, w, h, T.RGBAFormat, T.FloatType);
  map.mapping = T.EquirectangularReflectionMapping;
  map.needsUpdate = true;
  return map;
}

// Avoid the environment prefilter and per-pixel PBR on software-only WebGL.
// Use the original materials for GLB export in either rendering path.
function lightSoftwareModel(root) {
  root.traverse((obj) => {
    if (!obj.isMesh) return;
    obj.material.onBeforeCompile = (shader) => {
      shader.vertexShader = `
        varying vec3 vNormal;
        void main(){
          vNormal = normalMatrix * normal;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0);
        }`;
      shader.fragmentShader = `
        uniform vec3 diffuse, emissive;
        uniform float roughness;
        varying vec3 vNormal;
        void main(){
          vec3 n = normalize(vNormal) * (gl_FrontFacing ? 1.0 : -1.0);
          vec3 r = reflect(vec3(0.,0.,-1.),n);
          float panel = 1.-smoothstep(.07,.38,abs(r.y-.53));
          float edge = 1.-smoothstep(.04,.31,abs(r.x+.7));
          float soft = .18+.65*max(dot(n,vec3(-.4,.8,.44)),0.);
          float strips = (panel+edge)*1.6 + max(0.,-r.y-.72)*2.;
          vec3 rgb = diffuse * (soft + strips) + vec3(.034*strips) + emissive;
          gl_FragColor = vec4(sqrt(rgb/(.88+.52*rgb)),1.);
        }`;
    };
  });
}

function createViewer(T, onSensor) {
  const el = (id) => document.getElementById(id);
  const area = el('scene');
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(26, 1, 0.05, 110);
  const renderer = new T.WebGLRenderer({ canvas: el('engine'), antialias: true, alpha: true });
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.67;
  const gl = renderer.getContext();
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  const software = ext && /SwiftShader|llvmpipe|Software/i.test(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL));
  renderer.setPixelRatio(software ? 1 : Math.min(window.devicePixelRatio, 1.8));
  const engine = makeEngine(T);
  if (software) lightSoftwareModel(engine.root);
  else scene.environment = environment(T);
  scene.environmentIntensity = 0.62;
  scene.add(engine.root);
  scene.add(new T.AmbientLight(0xdbebff, 0.54));
  function light(color, power, x, y, z) {
    const key = new T.DirectionalLight(color, power);
    key.position.set(x, y, z);
    scene.add(key);
  }
  light(0xfff8ec, 2.05, -5, 7, 3);
  light(0xe4efff, 2.9, 2, 4, -5);
  light(0xc8dcff, 0.84, 0, -3, 2);

  const controls = new T.OrbitControls(camera, renderer.domElement);
  controls.enablePan = false;
  controls.enableDamping = true;
  controls.dampingFactor = 0.14;
  controls.rotateSpeed = 0.69;
  controls.zoomSpeed = 0.89;
  controls.minDistance = 4;
  controls.maxDistance = 36;
  let mode = 'cut',
    sep = 0,
    targetSep = 0,
    width,
    height,
    zoom = 1,
    distance;
  let needsDraw = true,
    lastTime = 0,
    angle = 0,
    markers = true;
  const direction = new T.Vector3(-0.63, 0.31, 1).normalize();
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function fit() {
    // Orthogonal extents include room for both probe labels.
    const span = Math.max(5.24 + sep * 0.48, (7.66 + sep * 5.45) / camera.aspect);
    distance = span / (2 * Math.tan((camera.fov * Math.PI) / 360));
    controls.maxDistance = distance * 2.35;
    camera.position.setLength(T.MathUtils.clamp(distance * zoom, 4, controls.maxDistance));
    needsDraw = true;
  }
  function home() {
    zoom = 1;
    camera.position.copy(direction);
    fit();
    controls.update();
  }
  function resize() {
    width = area.clientWidth;
    height = area.clientHeight;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    fit();
  }
  controls.addEventListener('change', () => {
    zoom = camera.position.length() / distance;
    needsDraw = true;
  });
  resize();
  home();
  new ResizeObserver(resize).observe(area);
  function magnify(ratio) {
    zoom = T.MathUtils.clamp(zoom * ratio, 4 / distance, 2.35);
    fit();
  }
  el('plus').onclick = () => magnify(0.82);
  el('minus').onclick = () => magnify(1 / 0.82);
  el('home').onclick = home;
  el('engine').addEventListener('keydown', (e) => {
    if (e.key === 'Home') home();
    else if (e.key === '+' || e.key === '=') magnify(0.82);
    else if (e.key === '-') magnify(1 / 0.82);
    else if (e.key.startsWith('Arrow')) {
      const axis =
        e.key === 'ArrowLeft' || e.key === 'ArrowRight'
          ? new T.Vector3(0, 1, 0)
          : new T.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
      camera.position.applyAxisAngle(axis, ['ArrowUp', 'ArrowLeft'].includes(e.key) ? -0.12 : 0.12);
    } else return;
    e.preventDefault();
  });
  document.querySelectorAll('[data-mode]').forEach((button) => {
    button.onclick = () => {
      mode = button.dataset.mode;
      document.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-pressed', b === button));
      targetSep = mode === 'explode' ? 0.92 : 0;
      engine.show(mode);
      zoom = 1;
      fit();
    };
  });
  el('labels').onclick = () => {
    markers = !markers;
    el('labels').setAttribute('aria-pressed', markers);
    el('markers').hidden = !markers;
    needsDraw = true;
  };
  for (const key of ['rpm', 'egt']) el('dot-' + key).onclick = () => onSensor(key);
  function projectLabels() {
    for (const key of ['rpm', 'egt']) {
      const p = engine.anchors[key].getWorldPosition(new T.Vector3()).project(camera);
      const x = ((1 + p.x) * width) / 2,
        y = ((1 - p.y) * height) / 2;
      const label = el('label-' + key);
      const w = label.offsetWidth,
        h = label.offsetHeight;
      const side = key === 'rpm' ? -1 : 1;
      const offset = Math.min(64, width * 0.07);
      const margin = width < 600 ? 12 : 26;
      const placeX = T.MathUtils.clamp(x + side * offset - w / 2, margin, width - margin - w);
      const placeY = T.MathUtils.clamp(
        y + side * Math.min(90, height * 0.144) - h / 2,
        margin,
        height - margin - h,
      );
      label.style.transform = 'translate(' + placeX + 'px,' + placeY + 'px)';
      const ex = placeX + w / 2,
        ey = placeY + h / 2;
      el('wire-' + key).setAttribute(
        'd',
        'M' + x + ' ' + y + ' L' + ex + ' ' + (y + (ey - y) * 0.57) + ' V' + ey,
      );
      el('dot-' + key).setAttribute('transform', 'translate(' + x + ',' + y + ')');
    }
  }

  function draw(sample, playing, dt, speed) {
    if (sep !== targetSep) {
      sep += (targetSep - sep) * Math.min(1, dt * 9);
      if (reduced || Math.abs(targetSep - sep) < 0.003) sep = targetSep;
      fit();
      engine.separate(sep);
    }
    controls.update();
    if (sample) {
      // Visually slow the complete spool by a common factor to avoid strobing.
      if (playing && sample.rpm.model > 0 && !reduced) {
        angle += ((Math.min(dt, 0.06) * sample.rpm.model * 2 * Math.PI) / 60 / 2600) * speed;
        needsDraw = true;
      }
      if (sample.time !== lastTime) needsDraw = true;
      lastTime = sample.time;
      engine.animate(angle, sample.combustion * Math.min(1, sample.fuel * 1.7));
    }
    if (!needsDraw) return;
    renderer.render(scene, camera);
    if (markers) projectLabels();
    needsDraw = false;
  }

  async function saveModel(length) {
    // glTF uses metres. Exclude UI, studio rig, and camera from the export.
    const copy = engine.root.clone();
    copy.scale.setScalar(length / 6000);
    // Keep probes, discard their screen-label anchors and empty rotor groups.
    function prune(node) {
      for (const child of [...node.children]) {
        prune(child);
        if (!child.visible || (!child.isMesh && child.children.length === 0)) node.remove(child);
      }
    }
    prune(copy);
    const binary = await new T.GLTFExporter().parseAsync(copy, { binary: true, onlyVisible: true });
    const url = URL.createObjectURL(new Blob([binary], { type: 'model/gltf-binary' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'Mini-FADEC-P1000-' + mode + '.glb';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }
  return { draw, saveModel };
}
