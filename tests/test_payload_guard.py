from copy import deepcopy

import pytest

from integration.experimental.payload_guard import ControlledLowering, check_route


def item(key, x, z=.025):
    return dict(id=key, pose=dict(x=x, y=0., z=z), dimensions=dict(width=.05, depth=.05, height=.05),
                orientation=dict(w=1, x=0, y=0, z=0), execution=dict(movable=True, graspable=True))


def route():
    before = dict(quality=dict(status="READY", observation_id="a", occluded_objects=[]),
                  objects=[item("a", 0.), item("b", .29), item("c", .1)])
    fresh = deepcopy(before)
    fresh["quality"]["observation_id"] = "b"
    goal = dict(status="candidate", target="a", reference="b", render_ns=1, xy=[.2, 0.],
                request_id="intent", relation=dict(axis=0, sign=-1, gap_m=.04))
    return before, fresh, goal, dict(goal, render_ns=2)


def test_midpath_payload_and_stale_frames():
    before, fresh, goal, now = route()
    assert check_route(before, fresh, goal, now)["z"] == .025
    with pytest.raises(ValueError):
        check_route(before, fresh, goal, goal)
    for scene in (before, fresh):
        scene["objects"][2]["pose"]["z"] = .08
    with pytest.raises(ValueError, match="obstructed"):
        check_route(before, fresh, goal, now)


@pytest.mark.parametrize("status", ["SUCCESS", "FAILED"])
def test_guarded_lower_before_open(status):
    calls = []

    class Base:
        def _release(self, args):
            calls.append("open")
            return dict(status="SUCCESS", duration_ms=12)

    class Driver:
        def read_end_effector_pose(self):
            return dict(x=.5, y=0, z=.2)

        def read_object_pose(self, key):
            return dict(x=.5, y=0, z=.1)

        def collision_free(self, center, radius, excluded_paths):
            assert excluded_paths == ("/World/robot", "/World/cube")
            return True

    class Backend(ControlledLowering, Base):
        _objects = {"cube": item("cube", .5)}
        _held_id, _target_id, _driver = "cube", "computed", Driver()
        _placement_pose = dict(x=.5, y=0, z=.025)
        telemetry = {}

        def _guarded_move_to(self, pose, action, ignore_object_ids):
            calls.append("lower")
            assert pose["z"] == pytest.approx(.15)
            return dict(status=status, pose=pose, duration_ms=5)

    result = Backend()._release({})
    assert calls == (["lower", "open"] if status == "SUCCESS" else ["lower"])
    assert result["duration_ms"] == (17 if status == "SUCCESS" else 5)


def test_payload_obstruction_stops_descent():
    from integration.experimental.payload_guard import checked_lowering
    from types import SimpleNamespace
    driver = SimpleNamespace(collision_free=lambda p, r, excluded_paths: abs(p["z"]-.075) > .004)
    with pytest.raises(ValueError, match="obstructed"):
        checked_lowering(driver, "cube", dict(x=.5, y=0, z=.2), dict(x=.5, y=0, z=.1),
                         dict(x=.5, y=0, z=.025), (.05, .05, .05))

@pytest.mark.parametrize("deviation", [.001, .012])
def test_precision_restores_original_tolerance_and_vetoes_drift(deviation):
    class Driver:
        from types import SimpleNamespace
        _app = SimpleNamespace(update=lambda: None)
        POSITION_TOLERANCE_M = .01
        reads = 0

        def read_end_effector_pose(self):
            return dict(x=.5, y=0, z=.2)

        def read_object_pose(self, key):
            self.reads += 1
            if self.reads == 1:
                return dict(x=.5, y=0, z=.1)
            return dict(x=.5 + deviation, y=0, z=.05)

        def collision_free(self, *args, **kwargs):
            return True

    class Base:
        def _release(self, args):
            assert deviation < .008
            return dict(status="SUCCESS", duration_ms=12)

    class Backend(ControlledLowering, Base):
        _objects = {"cube": item("cube", .5)}
        _held_id, _target_id, _driver = "cube", "computed", Driver()
        _placement_pose = dict(x=.5, y=0, z=.025)
        telemetry = {}
        precision = True

        def _guarded_move_to(self, pose, action, ignore_object_ids):
            assert self._driver.POSITION_TOLERANCE_M == .002
            return dict(status="SUCCESS", pose=pose, duration_ms=5)

        def _safety_failure(self, *args):
            return dict(status="SAFE_STOP")

    backend = Backend()
    assert backend._release({})["status"] == ("SUCCESS" if deviation < .008 else "SAFE_STOP")
    assert backend._driver.POSITION_TOLERANCE_M == .01


def test_replan_decision_depends_on_observation():
    from integration.experimental.payload_guard import reference_changed
    before, fresh, goal, now = route()
    assert not reference_changed(before, fresh, goal, now)
    fresh["objects"][1]["pose"]["x"] += .06
    now["xy"] = [.26, 0]
    assert reference_changed(before, fresh, goal, now)
    fresh["objects"][2]["pose"]["x"] += .02
    with pytest.raises(ValueError, match="Unexpected motion"):
        reference_changed(before, fresh, goal, now)
