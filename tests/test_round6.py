import json
from pathlib import Path

from integration.experimental.anonymous_scene import anonymize
from integration.experimental.relative_xy import preview
from experiments.goal_planning.relative_benchmark import evaluate, FRAME, ROOT


def test_anonymous_rgbd():
    frame = json.loads(FRAME.read_bytes())
    scene, labels = anonymize(frame, 101)
    other, other_labels = anonymize(dict(frame, objects=frame["objects"][::-1]), 204)
    assert len(scene) == 6 and labels != other_labels
    assert all(label not in json.dumps(scene) for label in labels.values())
    assert {labels[k]: v for k,v in scene.items()} == {other_labels[k]: v for k,v in other.items()}


def test_recorded_model_goals_and_moving_reference():
    cases = json.loads((ROOT/"cases.json").read_text(encoding="utf-8-sig"))
    rows = json.loads((ROOT/"results.json").read_bytes())
    frame = json.loads(FRAME.read_bytes())
    for case, row in zip(cases, rows, strict=True):
        assert case["id"] == row["id"]
        assert evaluate(case, row["model"],frame,101)["passed"]
        result = evaluate(case,row["model"],frame,976,.03,.02)
        assert result["passed"]
        if result["result"]["status"] == "candidate":
            expected_shift = .03 + case["sign"] * .01
            assert abs(result["result"]["xy"][1] - row["initial"]["result"]["xy"][1] - expected_shift) < 1e-9


def test_bad_model_evidence():
    frame = json.loads(FRAME.read_bytes())
    scene, _ = anonymize(frame, 101)
    row = json.loads((ROOT/"results.json").read_bytes())[0]
    text = json.loads((ROOT/"cases.json").read_text(encoding="utf-8-sig"))[0]["text"]
    output = dict(row["model"], gap_span="100厘米")
    assert preview(text, output, scene, 1, 1)["status"] == "clarify"
    assert preview("不要"+text, row["model"], scene, 1, 1)["status"] == "unsupported"
