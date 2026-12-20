import io
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import gateway
from experiments.goal_planning.depth_benchmark import frame
from integration.experimental.isaac_relative_worker import COVERAGE, PHASES, IsaacRelativeSession
from integration.experimental.relative_worker_queue import process_relative_once
from modules.perception.isaac_camera import IsaacCameraObservationProvider


ONLINE = json.loads(Path("evidence/round7/online.json").read_bytes())
CALIBRATION = dict(axis=1, right_sign=1, surface_z=0, grid_m=.012,
                   tolerance_m=.006, margin=.002)
TOLERANCES = dict(gap_tolerance=.008, support_tolerance=.008,
                  stability_tolerance=.005, incidental_tolerance=.008)


@pytest.mark.parametrize("case", ["pair", "pair_replan", "pair_drift", "pair_stop", "pair_switch", "first_layout", "moved_reference", "cloud_center", "collision", "calibration_change", "occluded",
                                  "stale", "drift", "no_planner", "state_changed", "bad_start", "safe_stop",
                                  "replan_once", "replan_twice", "preview_stable", "preview_moved", "preview_stale", "preview_world_change"])
def test_worker_queue_uses_rgbd_and_checked_commands(tmp_path, monkeypatch, case):
    monkeypatch.setattr(gateway, "ROOT", str(tmp_path))
    monkeypatch.setenv("KA_RELATIVE", "1")
    for folder in (".mobile-stage", "relative-inbox"):
        (tmp_path / folder).mkdir()
    rid = "run-" + "b" * 32
    pair = case.startswith("pair")
    records = json.loads(Path("evidence/generalization/pair.json").read_bytes())
    instruction = "，然后".join(row["text"] for row in records) if pair else ONLINE["instruction"]
    request = dict(id=rid, instruction=instruction)
    assert gateway.submit_relative(io.BytesIO(json.dumps(request).encode() + b"\n")) == {"queued": rid}
    depth, camera, xy = frame()
    world = dict(token=0, red=[-.10, -.12],
                 blue=[-.10, .08 if case == "moved_reference" else .02], dispatched=0, state=0)
    colors = ("red", "blue", "green") if pair else ("red", "blue")
    world["green"] = [.15, .12]
    manifest = [dict(object_id=color, category="cube", color=color, shape="cube",
                     geometry_prior=dict(width=.04, depth=.04, height=.04),
                     segmentation_labels=[color], movable=True, graspable=True, flat_top=True)
                for color in colors]

    def tick():
        if case not in ("stale", "preview_stale") or world["token"] < 1:
            world["token"] += 1
        if case == "pair_replan" and world["token"] == 3:
            world["blue"][1] += .06
        if case == "replan_twice" and world["token"] == 3:
            world["blue"][1] -= .03
        if case in ("replan_once", "replan_twice", "preview_moved") and world["token"] == 2:
            world["blue"][1] += .06
        if case == "calibration_change" and world["token"] == 2:
            provider.camera_model["fx"] += .01
        if case == "state_changed" and world["token"] == 2:
            world["state"] = 1

    class Sensor:
        def get_data(self, name):
            rgb = np.zeros((*depth.shape, 3), dtype=np.uint8)
            segmentation = np.zeros(depth.shape, dtype=np.int32)
            current = depth.copy()
            for idx, color in enumerate(colors, 1):
                x, y = world[color]
                if case == "drift" and world["dispatched"] and world["token"] >= 5 and color == "red":
                    y += .02
                patch = (abs(xy[:, :, 0] * .96 - x) <= .02) & (abs(xy[:, :, 1] * .96 - y) <= .02)
                segmentation[patch] = idx
                current[patch] = .96
                rgb[patch] = [(255, 0, 0), (0, 0, 255), (0, 255, 0)][idx-1]
            return {"rgb": rgb, "distance_to_image_plane": current,
                    "instance_id_segmentation": (segmentation, {"idToLabels": {1: "red", 2: "blue", 3: "green"}})}[name]

    class Motion:
        def safe_to_replan_empty(self):
            return world["dispatched"] == 0

        def joint_positions(self):
            return [.1] * 9 if case == "bad_start" else [0.] * 9

        def joint_limits(self):
            return dict(lower=[-1] * 9, upper=[1] * 9, speed=[1] * 9)

        def state_token(self):
            return world["state"]

        def plan_joint_trajectory(self, plan):
            self.target = plan["goal"]["target"]
            assert 0 < plan["grasp"]["opening_m"] <= .08
            self.landing = plan["support"]["pose"]
            return [dict(phase=phase, samples=[dict(t_s=i, joints=[0.0] * 9)])
                    for i, phase in enumerate(PHASES)]

        def check_joint_trajectory(self, commands):
            self.checked = commands
            return {part: case != "collision" or part != "carried_object" for part in COVERAGE}

        def execute_joint_trajectory(self, commands, *, expected_state):
            assert commands is self.checked and expected_state == world["state"]
            world["dispatched"] += 1
            if case in ("safe_stop", "pair_stop"):
                return dict(status="SAFE_STOP", safety_events=["CONTACT"], steps=[])
            world[self.target] = [self.landing["x"], self.landing["y"]]
            if case == "pair_drift" and world["dispatched"] == 2:
                world["blue"][1] += .007
                world["red"][1] -= .007
                world["green"][1] -= .007
            return dict(status="SUCCEEDED", safety_events=[], steps=[dict(action="release", status="SUCCESS")])

    class ReplayBridge:
        def request(self, op):
            return {"intent": "replay"}

        def create(self, **kwargs):
            if pair:
                row = next(r for r in records if r["text"] == kwargs["messages"][-1]["content"])
                return SimpleNamespace(id=row["request_id"], choices=[SimpleNamespace(
                    finish_reason="stop", message=SimpleNamespace(content=json.dumps(row["model"])))])
            assert kwargs["messages"][-1]["content"] == ONLINE["instruction"]
            return SimpleNamespace(id="replay", choices=[SimpleNamespace(
                finish_reason="stop", message=SimpleNamespace(content=json.dumps(ONLINE["model"])))])

    provider = IsaacCameraObservationProvider(Sensor(), camera, manifest=manifest,
                                              clock=lambda: world["token"], min_visible_objects=2)
    if case == "occluded":
        original_capture = provider.observe_with_frame

        def occluded_capture():
            capture = original_capture()
            provider.last_metrics["occluded_objects"] = ["red"]
            return capture

        monkeypatch.setattr(provider, "observe_with_frame", occluded_capture)
    if case == "cloud_center":
        original_capture = provider.observe_with_frame

        def corrected_capture():
            observation, frame_data = original_capture()
            provider.last_metrics["center_correction"] = "top_surface_nadir"
            for obj in observation["objects"]:
                obj["pose"]["position"]["z"] -= obj["geometry"]["size"]["height"] / 2
            return observation, frame_data

        monkeypatch.setattr(provider, "observe_with_frame", corrected_capture)

    def build_session(job):
        return IsaacRelativeSession(
            run_id=job["run_id"], world_id="world", worker_id="worker", provider=provider,
            render_tick=tick, frame_token=lambda: world["token"], axis_aligned=lambda _: True,
            motion=None if case == "no_planner" else Motion(), settle_frames=2, max_top_span_m=.004)

    if case.startswith("preview_"):
        session = build_session(dict(run_id=rid))
        # Any accidental access to the motion API fails this test.
        session.motion = object()
        if case == "preview_world_change":
            original = session.capture_rgbd

            def world_switch():
                capture = original()
                if world["token"] > 1:
                    capture["observation"]["provenance"]["world_id"] = "another-world"
                return capture

            session.capture_rgbd = world_switch
        assert process_relative_once(tmp_path, lambda _: session, CALIBRATION, TOLERANCES,
                                     model_bridge=ReplayBridge(), read_only=True)
        result = gateway.receipt(io.BytesIO(rid.encode()))
        assert not result["dispatch_allowed"] and not world["dispatched"]
        if case == "preview_moved":
            assert result["status"] == "replanned_preview", result
            delta = result["fresh"]["planned_pose"]["y"] - result["initial"]["planned_pose"]["y"]
            assert delta == pytest.approx(.06, abs=.01)
        elif case == "preview_stable":
            assert result["status"] == "stable_preview", result
        else:
            assert result["status"] == "unverified", result
        return

    if pair and case != "pair_stop":
        session = build_session(dict(run_id=rid))
        original = session.capture_rgbd

        def capture():
            frame_data = original()
            if case == "pair_switch" and world["token"] >= 8:
                frame_data["observation"]["provenance"]["world_id"] = "different"
            return frame_data

        session.capture_rgbd = capture
        assert process_relative_once(tmp_path, lambda _: session, dict(CALIBRATION, front_sign=1),
                                     TOLERANCES, model_bridge=ReplayBridge())
        result = gateway.receipt(io.BytesIO(rid.encode()))
        if case == "pair_replan":
            assert result["steps"][0]["replans"] == 1
            assert world["red"][1] == pytest.approx(0, abs=.01)
        if case == "pair_drift":
            assert world["dispatched"] == 2
            assert result["status"] == "failed", result
            assert "第一步" in result["reason"]
        elif case == "pair_switch":
            assert result["status"] == "unverified" and world["dispatched"] == 1
        else:
            assert result["status"] == "verified", result
            assert world["dispatched"] == 2
            assert world["green"][1] == pytest.approx(world["red"][1], abs=.01)
        return

    if case in ("safe_stop", "pair_stop"):
        with pytest.raises(RuntimeError, match="safety stop"):
            process_relative_once(tmp_path, build_session, dict(CALIBRATION, front_sign=1), TOLERANCES,
                                  model_bridge=ReplayBridge())
        result = gateway.receipt(io.BytesIO(rid.encode()))
        assert result["receipt"]["execution"]["status"] == "SAFE_STOP"
        assert (tmp_path / "relative-active" / f"{rid}.json").is_file()
        assert world["dispatched"] == 1
        return

    assert process_relative_once(tmp_path, build_session, CALIBRATION, TOLERANCES,
                                 model_bridge=ReplayBridge())
    result = gateway.receipt(io.BytesIO(rid.encode()))
    if case.startswith("replan_"):
        assert result.get("replans") == 1, result
        assert result["status"] == ("verified" if case == "replan_once" else "unverified")
        assert world["dispatched"] == int(case == "replan_once")
        return
    if case in ("first_layout", "moved_reference", "cloud_center"):
        assert result["status"] == "verified", result
        assert result["reference_pose"]["y"] == pytest.approx(world["blue"][1], abs=.006)
        assert result["planned_pose"]["y"] == pytest.approx(world["blue"][1] - .08, abs=.014)
    elif case == "occluded":
        assert result["status"] == "clarify", result
    elif case == "drift":
        assert result["status"] == "failed", result
    elif case == "state_changed":
        assert result["status"] == "blocked", result
    else:
        assert result["status"] == "unverified", result
    assert world["dispatched"] == int(case in ("first_layout", "moved_reference", "cloud_center", "drift"))
    assert not process_relative_once(tmp_path, None, CALIBRATION, TOLERANCES)


def test_interrupted_claim_pauses_queue_on_next_tick(tmp_path, monkeypatch):
    monkeypatch.setattr(gateway, "ROOT", str(tmp_path))
    monkeypatch.setenv("KA_RELATIVE", "1")
    for folder in (".mobile-stage", "relative-inbox"):
        (tmp_path / folder).mkdir()
    rid = "run-" + "c" * 32
    request = dict(id=rid, instruction=ONLINE["instruction"])
    gateway.submit_relative(io.BytesIO(json.dumps(request).encode() + b"\n"))

    def unavailable(job):
        raise RuntimeError("Isaac world unavailable")

    with pytest.raises(RuntimeError, match="world unavailable"):
        process_relative_once(tmp_path, unavailable, CALIBRATION, TOLERANCES)
    assert gateway.receipt(io.BytesIO(rid.encode())) == {"error": "UNVERIFIED_WORKER_STATE"}
    assert (tmp_path / "relative-active" / f"{rid}.json").is_file()
    with pytest.raises(RuntimeError, match="inspection"):
        process_relative_once(tmp_path, None, CALIBRATION, TOLERANCES)
