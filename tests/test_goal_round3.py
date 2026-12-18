from copy import deepcopy
import pytest

from experiments.goal_planning.bench import scene, cases
from experiments.goal_planning.visibility import checks
from experiments.goal_planning.shadow import simulate, MockBackend, ExecutorAdapter


def test_visibility_matrix():
    rows = list(checks())
    assert len(rows) == 48 and all(row[-1] for row in rows)


@pytest.mark.parametrize("change", ["arrived", "missing", "locked", "stop", "occupied",
                                    "identity", "zone", "repeat"])
def test_change_between_moves(monkeypatch, change):
    obs = scene(next(cases()))
    backend = MockBackend.from_perception(obs)
    original = ExecutorAdapter.run
    calls = []

    def disturb(executor, plan):
        receipt = original(executor, plan)
        calls.append(receipt["status"])
        if change == "repeat":
            objects = backend._objects
            obj = "block_red" if len(calls)%2 == 0 else "block_blue"
            if len(calls) >= 3:
                for axis in ("x", "y"):
                    objects[obj]["pose"][axis] = objects["zone_right"]["pose"][axis]
        elif len(calls) == 1:
            objects = backend._objects
            blue = objects["block_blue"]
            if change == "arrived":
                for axis in ("x", "y"):
                    blue["pose"][axis] = objects["zone_left"]["pose"][axis]
            elif change == "missing":
                del objects["block_blue"]
            elif change == "locked":
                blue["execution"]["movable"] = False
            elif change == "stop":
                backend._safe_stopped = True
            elif change == "identity":
                blue["attributes"]["color"] = "green"
            elif change == "zone":
                objects["zone_left"]["pose"]["x"] += 0.2
            else:
                extra = deepcopy(blue)
                extra["id"] = "unexpected"
                for axis in ("x", "y"):
                    extra["pose"][axis] = objects["zone_left"]["pose"][axis]
                objects["unexpected"] = extra
        return receipt

    monkeypatch.setattr(ExecutorAdapter, "run", disturb)
    result, moves, reason = simulate("交换红色方块和蓝色方块的位置", obs, backend)
    if change == "arrived":
        assert result == "done" and len(calls) == len(moves) == 2
    elif change == "repeat":
        assert result == "failed" and len(calls) == 5 and reason == "replan budget exhausted"
    else:
        assert result == "failed" and len(calls) == len(moves) == 1
