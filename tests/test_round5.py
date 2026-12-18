import json
from pathlib import Path

import pytest
from phone_src import engine
from integration.paired_transfer import check_plan, verify_frame

ROOT = Path(__file__).parents[1] / "evidence"
RED = next(ROOT.glob("run-ba039*"))
BLUE = next(ROOT.glob("run-d844*"))


def read(folder, name):
    return json.loads((folder / (name+".json")).read_bytes())


def test_pair_evidence():
    frame = read(RED, "perception")
    result = read(ROOT/"round5", "r5-preview")
    assert result["preview_only"]
    assert [check_plan(frame, plan) for plan in result["plans"]] == [
        ("red_cube_left", "zone_center"), ("blue_cube_right", "zone_right")]
    assert check_plan(read(RED, "after"), read(ROOT/"round5", "r5-second")) == (
        "blue_cube_right", "zone_right")


def test_two_independent_runs_cannot_count_as_one():
    goals = read(ROOT/"round5", "r5-preview")["goals"]
    before = read(RED, "perception")
    first = dict(id=RED.name, execution=read(RED,"execution"), after=read(RED,"after"))
    verify_frame(before, first, goals[:1])
    with pytest.raises(ValueError):
        verify_frame(before, first, goals)
    with pytest.raises(ValueError):
        verify_frame(before, dict(first, after=before), goals[:1])
    other = dict(id=BLUE.name, execution=read(BLUE,"execution"), after=read(BLUE,"after"))
    with pytest.raises(ValueError):
        verify_frame(before, other, goals)


def test_single_entry_does_not_dispatch_half_a_command():
    class NoMotion:
        def pending(self):
            return "{}"
    commands = [r["command"] for r in read(ROOT/"round5", "r5-batch")]
    commands.append(read(ROOT/"round5", "r5-preview")["instruction"])
    for cmd in commands:
        with pytest.raises(ValueError, match="多次搬运"):
            engine.run_task(cmd, "llm", NoMotion())
    engine._single_only("把左边的红色方块放到中间区域")
