import json
import pytest

from experiments.goal_planning.bench import scene, cases
from experiments.goal_planning.model_check import compare
from experiments.goal_planning.probe import probe
from experiments.goal_planning.shadow import simulate, MockBackend
from phone_src.model_link import ModelLink


def test_round_two():
    rows = list(probe())
    assert len(rows) == 72
    assert all(r["passed"] for r in rows if r["group"] != "unrelated")
    assert all(r["moves"] == 0 for r in rows if r["actual"] == "block")


@pytest.mark.parametrize("text,expected", [
    ("请你将红色方块移到右侧区域！", "done"),
    ("请在右侧区域摆放一块蓝色方块。", "done"),
    ("别在右侧区域摆放一块蓝色方块", "block"),
    ("请把红色方块挪到右侧区域，蓝色的也一样", "block"),
    ("在右侧区域摆放一个方块", "block"),
    ("右侧区域放一个红色方块？", "block"),
])
def test_other_phrases(text, expected):
    obs = scene(next(cases()))
    status, steps, _ = simulate(text, obs, MockBackend.from_perception(obs))
    assert status == expected and len(steps) == int(expected == "done")


class Reply:
    def __init__(self, answer):
        self.answer = answer

    def request(self, raw):
        request = json.loads(raw)
        if request["op"] == "models":
            return json.dumps({"result": {"intent": "test"}})
        assert request["op"] == "intent"
        if self.answer == "offline":
            return json.dumps({"error": "offline"})
        msg = dict(content=json.dumps(self.answer))
        return json.dumps({"result": {"choices": [dict(message=msg, finish_reason="stop")]}})


RED = "把红色方块放到右侧区域"


@pytest.mark.parametrize("text,reply,status", [
    (RED, {"command": RED}, "agree"),
    (RED, {"command": "把蓝色方块放到右侧区域"}, "disagree"),
    ("不要" + RED, {"command": RED}, "needs_review"),
    ("把红的搁右边", {"command": RED}, "needs_review"),
    (RED, {"command": None}, "abstain"),
    (RED, {"command": RED, "execute": True}, "invalid"),
    (RED, {"command": "把红色方块放到中间区域"}, "invalid"),
    (RED, "offline", "unavailable"),
])
def test_read_only_comparison(text, reply, status):
    obs = scene(next(cases()))
    assert compare(text, obs, ModelLink(Reply(reply)))[0] == status
    obs["quality"]["occluded_objects"] = ["zone_left"]
    assert compare(text, obs, None) == ("unverified", None)
