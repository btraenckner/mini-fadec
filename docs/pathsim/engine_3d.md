# JetCat P1000-PRO in 3D

The viewer connects the single-spool turbojet in the
[JetCat profile](../configuration/real_engine_profiles.md#jetcat-p1000-pro)
to the existing PathSim grey-box plant. It runs locally and has no hardware
connection. The controls and sensor readouts are in German.

![JetCat P1000-PRO cutaway and simulated sensor signals](../../results/engine_3d.png)

[Download a static GLB cutaway](../../results/jetcat_p1000_cutaway.glb)
to inspect the assemblies in a glTF viewer or import them into Blender.
The interactive view below runs the simulation and can export all three views.

## Run locally

From the repository root, use the project's Python environment.

```sh
python -m pip install -r requirements-dev.txt
python -m simulation.examples.engine_3d
```

Open [http://127.0.0.1:3000/](http://127.0.0.1:3000/) in a WebGL 2 browser.
Use `--port 3001` to change ports. The server binds to loopback by default.
It is an unauthenticated development server. Keep it on a trusted network.
Use Ctrl+C to stop it. All browser assets are included locally.

## Explore the simulation

1. **Start and pause.** Opening the page starts a fresh simulated engine
   at 65% throttle demand. Watch cranking, ignition, and acceleration.
   Pause to inspect a sample. The circular arrow creates a new, paused
   simulation at rest. Select **Starten** for an idle start.
2. **Inspect the engine.** Choose **Schnitt** for the cutaway, **Außen**
   for the closed case or **Baugruppen** to separate the inlet, compressor,
   combustion chamber, turbine and exhaust. Drag or use arrow keys to orbit.
   Pinch, scroll or press + and − to zoom. Home resets the camera.
3. **Compare signals.** Select **N** or **EGT** on the engine, or the
   corresponding graph. The detail view shows plant truth, raw measurement,
   validated feedback, sample interval, health and last-valid hold status.
   **Sensoren** toggles the markers. The plots show up to 20 seconds of
   sampled raw values with automatic vertical scaling.
4. **Try a sensor fault.** During normal running, open **Sensorfehler
   simulieren**, select **Signalausfall** for EGT and apply. The temperature
   measurement becomes unavailable. Its graph has a gap. The real validation
   policy may hold the last valid value briefly. The plant still has a gas
   temperature and a rotor speed as the spool coasts down. To test a frozen
   reading, select **Wert einfrieren** and change the throttle demand.
5. **Recover.** Set both inputs to **Kein Fehler** and apply. Allow the
   signals to recover and the rotor to slow to the configured stop threshold
   before choosing **Quittieren**. Alternatively, the circular arrow
   discards this simulation and creates a new one.
6. **Export.** Select **GLB exportieren** to save the visible geometry
   in metres at the current rotor angle and assembly spacing. The GLB
   contains the mechanical groups and probes. The browser supplies live
   data, overlays and animation.

## Model limits and data flow

The case envelope uses the profile's published 444 mm length and 234 mm
diameter. The probes and leads can project beyond the case. The internal
geometry, radial impeller, blade counts, combustion zones and probe locations
are illustrative. This is a learning aid with no manufacturer CAD, CFD,
thermal field, hardware validation or ECU calibration.

The browser requests batches of 1–25 application steps at 10 ms per step.
Each tab owns a separate `SimulationService` created via `create_application`
with `jetcat-p1000-pro` and `pathsim_greybox_v1`. Its existing scheduler
advances the controller, validation, safety logic and plant. The server
keeps up to eight recent sessions. A paused or hidden tab stops requesting
steps. A slow machine can advance more slowly than the selected time scale.
The displayed time comes from the latest `SimulationSnapshot`.

| View | Snapshot data |
| --- | --- |
| Spool | `rotor_speed_rpm`, visually slowed by a factor of 2,600. Reduced motion disables continuous rotation. |
| Chamber glow | PathSim `combustion_effectiveness` and `effective_fuel`, qualitative only |
| N and EGT | Corresponding model, measured and validated values, health, diagnostic reason, hold flag and sample period |
| Schub and Kraftstofffluss | `estimated_thrust_n` and `estimated_fuel_flow_ml_min`, both model estimates |
| Status | `operating_state` |

The viewer exposes only the two sensor channels implemented in Mini-FADEC.
Other published equipment such as the barometric sensor is profile metadata.
Missing signals remain null and never fall back to plant truth.
The visual step rate is independent of the sensor sampling period.
No changes to the existing dashboard or the model equations are required.

## Maintenance

The adapter, HTTP server and browser sources are in
[`simulation/visualization/engine_3d/`](../../simulation/visualization/engine_3d/).
Run the integration tests with
`python -m pytest -q tests/integration/test_engine_3d.py`.
To check a UI change, repeat the steps above and open the exported file in
a glTF viewer.

The viewer ships Three.js 0.180.0 (MIT) including OrbitControls and GLTFExporter,
and the Inter Latin variable font from @fontsource-variable/inter 5.3.2
(SIL OFL 1.1). License texts are in `vendor/`. Node is only needed to rebuild
these prepackaged dependencies. In an empty temporary directory, copy
`vendor/entry.js` and run the following commands.

```sh
npm install --no-save three@0.180.0 esbuild@0.25.12 @fontsource-variable/inter@5.3.2
npx esbuild entry.js --bundle --format=iife --global-name=THREE --minify --outfile=three.min.js
```

Remove trailing spaces and tabs from the generated GLSL lines. Copy
`three.min.js` and
`node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2`
to `vendor/`, naming the font `inter.woff2`. Keep both licenses there.
