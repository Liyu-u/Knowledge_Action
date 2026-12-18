import json
from pathlib import Path
import pytest
from phone_src import engine
from integration.transfer_check import check_transfer
from phone_src.model_link import ModelLink


ROOT = Path(__file__).parents[1] / "evidence"
SAMPLE = next(ROOT.glob("run-8f95*"))


def read(folder, name):
    return json.loads((folder / (name + ".json")).read_bytes())


class Recorded:
    def request(self, line):
        op = json.loads(line)["op"]
        if op == "models":
            return json.dumps(dict(result=dict(intent="deepseek-flash", policy="quality")))
        assert op == "intent"
        text = Path(__file__).with_name("round4_candidate.json").read_text(encoding="utf8")
        choice = dict(message=dict(content=text), finish_reason="stop")
        return json.dumps(dict(result=dict(id="replay", choices=[choice])))


def test_recorded_online_response():
    planner = ModelLink(Recorded()).planner()
    task = engine.intent.run(dict(instruction="把左边的红色方块放到中间区域",
        engine="llm", correlation_id="replay", perception=read(SAMPLE, "perception")), planner=planner)
    assert task["status"] == "READY" and task["execution_allowed"]
    assert task["target_ids"] == ["red_cube_left"] and task["destination_id"] == "zone_center"
    assert not task["diagnostics"]["engine_trace"]["fallback_used"]


def test_before_and_after():
    for folder in ROOT.glob("run-*"):
        if (folder / "strategy.json").exists() and (folder / "perception.json").exists():
            check_transfer(*(read(folder, name) for name in ("perception", "task", "strategy")))
    task = read(SAMPLE, "task")
    plan = read(SAMPLE, "strategy")
    before = read(SAMPLE, "perception")
    after = read(SAMPLE, "after")
    task["target_ids"] = ["blue_cube_right"]
    check_transfer(before, task, plan)
    with pytest.raises(ValueError, match="DEST_OCCUPIED"):
        check_transfer(after, task, plan)


def test_phone_rejects_before_submission():
    obs = dict(id="case", perception=read(SAMPLE, "after"))
    with pytest.raises(ValueError, match="DEST_OCCUPIED"):
        engine.plan(json.dumps(obs), "把右边的蓝色方块放到中间区域")
    session = engine.RemoteRun(object(), dict(id="case", perception=read(SAMPLE, "perception")),
                               "llm", "quality", "auto")
    session.count = 1
    session.receipt = obs | dict(after=obs["perception"])
    session.task = dict(read(SAMPLE, "task"), target_ids=["blue_cube_right"])
    with pytest.raises(ValueError, match="DEST_OCCUPIED"):
        session.run(read(SAMPLE, "strategy"))
