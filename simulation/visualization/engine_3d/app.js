'use strict';

const $ = (id) => document.getElementById(id);
const paths = {
  activity: 'M2 12h5l4-9 4 18 3-9h4',
  sensor:
    'M12 9a3 3 0 1 0 .01 0 M7 6a8 8 0 0 0 0 12 M17 6a8 8 0 0 1 0 12 M4 3a12 12 0 0 0 0 18 M20 3a12 12 0 0 1 0 18',
  cut: 'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M8 10v6l4 2 M15 4l-9 5',
  cube: 'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10',
  layers: 'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  rpm: 'M4 19a10 10 0 1 1 16 0z M12 15l5-6 M4 12h1 M12 5v1 M6 8l1 1 M19 12h1',
  egt: 'M14 13.5A4.5 4.5 0 1 1 8 13.5V5a3 3 0 0 1 6 0z M11 10v7 M18 6h2 M18 10h2',
  right: 'M9 5l7 7-7 7',
  down: 'M6 9l6 6 6-6',
  close: 'M6 6l12 12M6 18L18 6',
  check: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M7.5 12l3 3 6-6',
  warn: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 7v6 M12 17v.2',
  wind: 'M3 8h9a3 3 0 1 0-3-3 M2 12h17a3 3 0 1 0-3-3 M5 16h9a3 3 0 1 1-3 3',
  fuel: 'M12 2C10 6 5 11 5 15a7 7 0 1 0 14 0c0-4-5-9-7-13z M9 15q0 2 2 3',
  pulse: 'M2 12h4l3-7 4 14 3-7h6 M18 3l4 4 M22 3l-4 4',
  download: 'M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 5 2l-2 2v.6 M12 17v.2',
  full: 'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6',
  fit: 'M3 8V4h4 M17 4h4v4 M21 16v4h-4 M7 20H3v-4 M7 9h10v6H7z',
  mouse: 'M5 10a7 7 0 0 1 14 0v5a7 7 0 0 1-14 0z M12 7v4',
  plus: 'M4 12h16 M12 4v16',
  minus: 'M4 12h16',
  power: 'M12 2v10 M6.5 5a9 9 0 1 0 11 0',
  pause: 'M6 4h3.5v16H6z M14.5 4H18v16h-3.5z',
  play: 'M6 3l14 9-14 9z',
  restart: 'M3 5v6h6 M3.5 11a9 9 0 1 1 2.4 8',
};
const icon = (name) => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[name] + '"/></svg>';
const channels = {
  rpm: { name: 'Drehzahl', unit: 'U/min', digits: 0, probe: 'Drehzahlaufnehmer am Verdichter' },
  egt: { name: 'Abgastemperatur', unit: '°C', digits: 1, probe: 'Thermoelement hinter der Turbine' },
};
const states = {
  OFF: 'Aus',
  CRANKING: 'Anlassen',
  IGNITION: 'Zündung',
  IDLE: 'Leerlauf',
  RUNNING: 'Betrieb',
  FAULT: 'Störung',
  SHUTDOWN: 'Auslauf',
};
const health = { VALID: 'Gültig', SUSPECT: 'Verdächtig', INVALID: 'Ungültig' };
const reasons = {
  'measurement unavailable': 'Messwert fehlt',
  'below physical range': 'Unter dem Messbereich',
  'above physical range': 'Über dem Messbereich',
  'stuck signal': 'Signal konstant',
  'rate threshold violation': 'Änderungsrate zu hoch',
  'valid signal recovering': 'Erholung des Signals',
};
const fmt = [0, 1, 2].map(
  (d) => new Intl.NumberFormat('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d }),
);
const format = (n, d = 0) => (n == null ? '–' : fmt[d].format(n));
const historyData = [];
let info,
  sample,
  viewer,
  dialogKey,
  playing = true,
  command = '',
  busy = false,
  restarting = false;
let injected = { rpm: 'none', egt: 'none' };
let budget = 0,
  previous = performance.now();

for (const [key, channel] of Object.entries(channels)) {
  const box = $('channel-template').content.firstElementChild.cloneNode(true);
  box.dataset.sensor = key;
  box.classList.add(key);
  box.querySelector('.name').innerHTML = '<i data-icon="' + key + '"></i>' + channel.name;
  box.querySelector('.unit').textContent = channel.unit;
  box.querySelector('linearGradient').id = 'gradient-' + key;
  box.querySelector('.area').setAttribute('fill', 'url(#gradient-' + key + ')');
  box.title = channel.probe + ' · Messwerte der letzten 20 s';
  channel.box = box;
  $('channels').append(box);
}
document.querySelectorAll('i[data-icon]').forEach((i) => (i.innerHTML = icon(i.dataset.icon)));
document.querySelectorAll('[data-sensor]').forEach((b) => (b.onclick = () => openDialog(b.dataset.sensor)));

function plot(key, box) {
  const line = box.querySelector('.line'),
    area = box.querySelector('.area');
  // Break the trace at missing readings. Never bridge dropouts or replace them with truth.
  const values = historyData.map((s) => s[key].raw).filter((v) => v != null);
  const span = key === 'rpm' ? info.maxRPM : info.maxEGT;
  const min = Math.min(...values, sample[key].raw ?? span) - 0.02 * span;
  const max = Math.max(min + 0.1 * span, ...values) + 0.04 * span;
  const seconds = Math.max(1, Math.min(20, sample.time));
  box.querySelector('.axis span').textContent = '−' + format(seconds, 1) + ' s';
  let path = '',
    fill = '',
    start = null,
    end = 0;
  let y = 0;
  for (const s of historyData) {
    const value = s[key].raw;
    if (value == null) {
      if (start != null) fill += ' L' + end + ' 65 H' + start + ' Z';
      start = null;
      continue;
    }
    end = (296 - ((sample.time - s.time) * 292) / seconds).toFixed(1);
    y = (59 - (54 * (value - min)) / (max - min)).toFixed(1);
    const step = (start == null ? 'M' : 'L') + end + ' ' + y;
    if (start == null) start = end;
    path += step;
    fill += step;
  }
  if (start != null) fill += ' L' + end + ' 65 H' + start + ' Z';
  line.setAttribute('d', path);
  area.setAttribute('d', fill);
  const dot = box.querySelector('circle');
  dot.style.display = start == null ? 'none' : '';
  dot.setAttribute('cx', end);
  dot.setAttribute('cy', y);
}
function display(s) {
  sample = s;
  historyData.push(s);
  while (historyData[0].time < s.time - 20) historyData.shift();
  const secs = Math.floor(s.time * 10);
  const pad = (x) => String(x).padStart(2, '0');
  $('clock').textContent =
    pad(Math.floor(secs / 600)) + ':' + pad(Math.floor(secs / 10) % 60) + ',' + (secs % 10);
  $('clock').dateTime = 'PT' + s.time + 'S';
  $('state').textContent = states[s.state];
  $('state').className =
    'badge ' + (s.state === 'FAULT' ? 'bad' : ['RUNNING', 'IDLE'].includes(s.state) ? 'good' : '');
  $('thrust').textContent = format(s.thrust, 1);
  $('flow').textContent = format(s.flow);
  for (const [key, { box, digits }] of Object.entries(channels)) {
    const signal = s[key];
    box.querySelector('strong').textContent = format(signal.raw, digits);
    box.querySelector('.compare span').textContent = format(signal.model, digits) + ' ' + channels[key].unit;
    const label = box.querySelector('.health');
    if (label.dataset.status !== signal.health) {
      label.dataset.status = signal.health;
      label.className = 'health ' + { VALID: 'good', SUSPECT: 'warn', INVALID: 'bad' }[signal.health];
      label.innerHTML =
        '<i>' + icon(signal.health === 'VALID' ? 'check' : 'warn') + '</i>' + health[signal.health];
      $('label-' + key).classList.toggle('is-bad', signal.health !== 'VALID');
    }
    plot(key, box);
  }
  const action = s.state === 'OFF' ? 'start' : s.state === 'FAULT' ? 'reset' : 'shutdown';
  const power = $('power');
  power.dataset.action = action;
  power.classList.toggle('start', action !== 'shutdown');
  power.querySelector('span').textContent = { start: 'Starten', shutdown: 'Abstellen', reset: 'Quittieren' }[
    action
  ];
  const blocked =
    s.state === 'FAULT' &&
    (s.rpm.validated == null ||
      s.rpm.validated > info.stoppedRPM ||
      s.egt.health !== 'VALID' ||
      s.rpm.health !== 'VALID');
  power.disabled = s.state === 'SHUTDOWN' || blocked;
  power.title = blocked ? 'Sensorfehler aufheben und Auslauf abwarten' : '';
  if (channels[dialogKey]) updateDetail();
}
function updateDetail() {
  const c = channels[dialogKey],
    s = sample[dialogKey];
  for (const key of ['model', 'raw', 'validated']) {
    $('detail-' + key).textContent = s[key] == null ? 'Fehlt' : format(s[key], c.digits) + ' ' + c.unit;
  }
  $('detail-health').textContent = health[s.health] + (s.held ? ' · Wert gehalten' : '');
  $('detail-period').textContent = format(s.period * 1000) + ' ms';
  $('detail-reason').textContent = [reasons[s.reason], s.fault !== 'none' ? 'Fehler aktiv' : '']
    .filter(Boolean)
    .join(' · ');
}
function openDialog(key) {
  dialogKey = key;
  const box = $('detail');
  const c = channels[key];
  if ((c || key === 'faults') && !info) {
    dialogKey = null;
    return;
  }
  if (c) {
    $('dialog-title').textContent = c.name;
    box.innerHTML =
      '<p>' +
      c.probe +
      '</p>' +
      Object.entries({
        model: 'Modellwert',
        raw: 'Rohmessung',
        validated: 'FADEC-Wert',
        health: 'Sensorstatus',
        period: 'Abtastperiode',
      })
        .map(([k, name]) => '<div class="row">' + name + '<strong id="detail-' + k + '"></strong></div>')
        .join('') +
      '<small id="detail-reason"></small><p>Die Kurve zeigt die Rohmessung der letzten 20 Sekunden. Bei einem Ausfall bleibt eine Lücke.</p>' +
      '<button class="primary" id="configure">Sensorfehler simulieren</button>';
    $('configure').onclick = () => openDialog('faults');
    updateDetail();
  } else if (key === 'faults') {
    $('dialog-title').textContent = 'Sensorfehler simulieren';
    box.innerHTML =
      '<p>Die Fehler wirken auf die Sensormessung. Die FADEC kann dadurch das simulierte Triebwerk abstellen.</p>' +
      Object.entries(channels)
        .map(
          ([k, c]) =>
            '<label class="faultRow">' +
            c.name +
            '<select id="fault-' +
            k +
            '">' +
            '<option value="none">Kein Fehler</option><option value="stuck">Wert einfrieren</option><option value="dropout">Signalausfall</option></select></label>',
        )
        .join('') +
      '<p>Nach einer Störung beide Fehler aufheben. Warte, bis die Drehzahl unter ' +
      format(info.stoppedRPM) +
      ' U/min liegt, und wähle „Quittieren“.</p>' +
      '<button id="apply" class="primary">Übernehmen und fortsetzen</button>';
    for (const k in channels) $('fault-' + k).value = injected[k];
    $('apply').onclick = () => {
      for (const k in channels) injected[k] = $('fault-' + k).value;
      updateFaultButton();
      $('dialog').close();
      playback(true);
    };
  } else {
    $('dialog-title').textContent = 'Modell und Bedienung';
    box.innerHTML =
      '<p><strong>JetCat P1000-PRO · PathSim</strong></p>' +
      '<p>Die Simulation startet mit 65 % Schubhebelstellung. Mit dem Kreispfeil setzt du sie auf Stillstand zurück. Über „Starten“ lässt sich der Hochlauf wiederholen.</p>' +
      '<p>Ziehe das Modell zum Drehen. Zoome mit Mausrad oder zwei Fingern. Klicke auf eine Messstelle oder eine Kurve, um das Signal mit dem Modellwert zu vergleichen.</p>' +
      '<p>Eine Welle verbindet Radialverdichter und Axialturbine. Die Rotation ist zur Ansicht stark verlangsamt. Die Leuchtstärke folgt der modellierten Verbrennung.</p>' +
      '<p>Das Lehrmodell übernimmt Länge und Durchmesser aus dem öffentlichen Profil. Die innere Geometrie und die Positionen der Sensoren sind schematisch. Der GLB-Export speichert die aktuelle 3D-Ansicht als statisches Modell.</p>' +
      '<small>Simulation ohne Hardwareanbindung · <a href="vendor/THREE-LICENSE.txt" target="_blank">Three.js</a> · <a href="vendor/INTER-LICENSE.txt" target="_blank">Inter</a></small>';
  }
  if (!$('dialog').open) $('dialog').showModal();
}
function updateFaultButton() {
  const active = Object.values(injected).some((v) => v !== 'none');
  $('faults').classList.toggle('active', active);
  $('faults').querySelector('span').textContent = active ? 'Sensorfehler aktiv' : 'Sensorfehler simulieren';
}
function playback(run) {
  playing = run;
  budget = 0;
  $('pause').title = run ? 'Pause' : 'Fortsetzen';
  $('pause').setAttribute('aria-label', $('pause').title);
  $('pause').firstElementChild.innerHTML = icon(run ? 'pause' : 'play');
  $('live').textContent = run ? 'Live' : 'Pausiert';
  $('live').className = 'badge ' + (run ? 'good' : 'warn');
}
$('dialog').onclose = () => (dialogKey = null);
$('close').onclick = () => $('dialog').close();
$('help').onclick = () => openDialog('help');
$('faults').onclick = () => openDialog('faults');
$('throttle').oninput = () => {
  const value = $('throttle').value;
  $('percent').textContent = value + ' %';
  $('throttle').style.setProperty('--percent', value + '%');
};
$('pause').onclick = () => playback(!playing);
$('power').onclick = () => {
  command = $('power').dataset.action;
  playback(true);
};
$('restart').onclick = () => {
  restarting = true;
  playback(false);
};
$('full').onclick = async () => {
  if (document.fullscreenElement) await document.exitFullscreen();
  else await $('stage').requestFullscreen();
};
if (!document.fullscreenEnabled) $('full').hidden = true;
document.onfullscreenchange = () => {
  const label = document.fullscreenElement ? 'Vollbild verlassen' : 'Vollbild';
  $('full').title = label;
  $('full').setAttribute('aria-label', label);
};
$('export').onclick = async () => {
  $('export').disabled = true;
  try {
    await viewer.saveModel(info.length);
  } catch (e) {
    console.error(e);
    alert('Das Modell konnte nicht exportiert werden.');
  } finally {
    $('export').disabled = false;
  }
};
async function request(payload) {
  const result = await fetch('api/simulation', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!result.ok) throw Error('HTTP ' + result.status);
  return result.json();
}
function failure(e) {
  console.error(e);
  playback(false);
  $('notice').textContent =
    'Simulation unterbrochen. Starte über den Kreispfeil eine neue Simulation oder lade die Seite neu.';
  $('notice').hidden = false;
  $('export').disabled = true;
  info = null;
}
async function initialize(autoStart) {
  busy = true;
  restarting = false;
  try {
    info = await request({ new: true });
    historyData.length = 0;
    injected = { rpm: 'none', egt: 'none' };
    updateFaultButton();
    $('throttle').value = autoStart ? 65 : 0;
    document.querySelector('h1').textContent = info.profile;
    $('throttle').oninput();
    command = autoStart ? 'start' : '';
    display(info.sample);
    $('export').disabled = !viewer;
    if (viewer) $('notice').hidden = true;
    playback(autoStart);
  } catch (e) {
    failure(e);
  } finally {
    busy = false;
  }
}
async function advance(steps) {
  busy = true;
  const requestCommand = command;
  command = '';
  try {
    const next = await request({
      id: info.id,
      steps,
      throttle: Number($('throttle').value),
      command: requestCommand,
      ...injected,
    });
    if (!restarting) display(next);
  } catch (e) {
    failure(e);
  } finally {
    busy = false;
  }
}
function simulate() {
  const now = performance.now();
  const dt = Math.max(0, Math.min(0.25, (now - previous) / 1000));
  previous = now;
  const speed = Number($('speed').value);
  if (restarting && !busy) initialize(false);
  if (playing && info && !document.hidden) {
    budget = Math.min(25, budget + (dt * speed) / info.timeStep);
    if (!busy && budget >= Math.max(1, Math.floor(speed * 6))) {
      const steps = Math.floor(budget);
      budget -= steps;
      advance(steps);
    }
  }
}
// Rendering must never determine the number of scheduler ticks.
let lastRender = 0;
function tick(now) {
  viewer?.draw(sample, playing, (now - lastRender) / 1000, Number($('speed').value));
  lastRender = now;
  requestAnimationFrame(tick);
}
try {
  viewer = createViewer(THREE, openDialog);
} catch (e) {
  console.error(e);
  $('markers').hidden = true;
  $('notice').textContent = 'Für das 3D-Modell ist WebGL 2 erforderlich. Die Telemetrie bleibt verfügbar.';
  $('notice').hidden = false;
}
initialize(true);
setInterval(simulate, 30);
requestAnimationFrame(tick);
