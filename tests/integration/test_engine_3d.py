"""Contract checks for the JetCat PathSim viewer."""

import json
from dataclasses import replace
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from simulation.plants.types import PlantModelKind
from simulation.visualization.engine_3d.runtime import EngineSession, frame
from simulation.visualization.engine_3d.server import ASSETS, EngineServer


@pytest.fixture
def session():
    client = EngineSession()
    yield client
    client.close()


def test_jetcat_pathsim_viewer_drives_the_actual_plant(session):
    info = session.initial()
    assert info["backend"] == PlantModelKind.PATHSIM_GREYBOX_V1.value
    assert info["profile"] == "JetCat P1000-PRO"
    assert (info["maxRPM"], info["diameter"], info["length"]) == (61500, 234, 444)
    assert info["sample"]["state"] == "OFF"
    session.advance(25, 65, "start", "none", "none")
    for _ in range(10):
        sample = session.advance(25, 65, "", "none", "none")
    actual = session.service.get_latest_snapshot()
    assert sample["state"] == "RUNNING"
    assert sample["throttle"] == 0.65
    assert sample["rpm"]["model"] == actual.rotor_speed_rpm > 0
    assert sample["rpm"]["raw"] == actual.measured_rotor_speed_rpm
    assert sample["egt"]["raw"] == actual.measured_exhaust_temperature_c
    assert sample["combustion"] > 0
    assert sample["thrust"] == actual.estimated_thrust_n > 0
    assert sample["flow"] == actual.estimated_fuel_flow_ml_min > 0
    assert sample["time"] == actual.simulation_time_s
    assert session.advance(5, 0, "shutdown", "none", "none")["state"] == "SHUTDOWN"


@pytest.mark.parametrize("channel", ["rpm", "egt"])
def test_sensor_dropout_preserves_plant_truth_and_missing_readings(session, channel):
    session.advance(25, 0, "start", "none", "none")
    # Both channels are required after ignition, but only RPM during cranking.
    for _ in range(8):
        prior = session.advance(25, 0, "", "none", "none")
    assert prior["state"] == "IDLE"
    faults = {"rpm": "none", "egt": "none", channel: "dropout"}
    data = session.advance(10, 0, "", **faults)
    signal = data[channel]
    assert signal["raw"] is None
    assert signal["model"] is not None
    assert signal["fault"] == "dropout"
    assert signal["health"] == "INVALID"
    assert signal["held"] is True
    assert data["state"] == "FAULT"
    assert session.advance(15, 0, "", **faults)[channel]["validated"] is None
    assert session.advance(25, 0, "", "none", "none")[channel]["raw"] is not None


def test_repeated_frozen_input_does_not_recapture_measurement(session):
    session.advance(10, 0, "start", "none", "none")
    a = session.advance(5, 0, "", "stuck", "none")
    b = session.advance(5, 0, "", "stuck", "none")
    assert a["rpm"]["raw"] == b["rpm"]["raw"]
    assert a["rpm"]["model"] < b["rpm"]["model"]


def test_missing_feedback_and_zero_are_distinct(session):
    snapshot = replace(
        session.service.get_latest_snapshot(),
        measured_rotor_speed_rpm=0.0,
        validated_rotor_speed_rpm=None,
    )
    sample = frame(snapshot)
    assert sample["rpm"]["raw"] == 0.0
    assert sample["rpm"]["validated"] is None
    json.dumps(sample, allow_nan=False)


def test_server_only_exposes_viewer_and_isolates_tabs():
    with EngineServer(("127.0.0.1", 0)) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{server.server_port}"

        def post(data):
            request = Request(
                base + "/api/simulation",
                data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request, timeout=10) as response:
                return json.load(response)

        try:
            for path in ASSETS:
                with urlopen(base + path, timeout=5) as response:
                    assert response.read()
            with pytest.raises(HTTPError, match="404"):
                urlopen(base + "/../README.md", timeout=5)
            first, second = post({"new": True}), post({"new": True})
            assert first["id"] != second["id"]
            update = {
                "id": first["id"],
                "command": "start",
                "steps": 10,
                "throttle": 0,
                "rpm": "none",
                "egt": "none",
            }
            for invalid in [
                {"steps": 26},
                {"steps": True},
                {"throttle": -1},
                {"command": "unknown"},
                {"egt": "unknown"},
            ]:
                with pytest.raises(HTTPError, match="400"):
                    post(update | invalid)
            assert post(update)["state"] == "CRANKING"
            assert post(update | {"id": second["id"], "command": ""})["state"] == "OFF"
        finally:
            server.shutdown()
            worker.join()
