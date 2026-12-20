"""Recheck archived stable Isaac receipts without launching Kit."""
import gzip
import json
from pathlib import Path

import pytest

from integration.experimental.transfer_score import score_transfer


def record(name):
    data = Path("evidence/generalization/dynamic", name+".json.gz").read_bytes()
    return json.loads(gzip.decompress(data))


def test_release_success_is_not_goal_success():
    baseline = record("control")
    assert baseline["execution"]["status"] == "SUCCEEDED"
    assert score_transfer(baseline)["status"] == "failed"
    assert score_transfer(record("lower3"))["status"] == "verified"
    assert score_transfer(record("moved1"))["status"] == "failed"


@pytest.mark.parametrize("case", ["missing", "stale", "world", "receipt", "drift", "obstacle", "stop", "goal", "clock"])
def test_reject_bad_evidence(case):
    result = record("lower3")
    if case == "missing":
        result["settled"] = None
    elif case == "stale":
        result["settled"] = result["after"]
    elif case == "goal":
        result["fresh"]["target"] = "another"
    elif case == "clock":
        result["fresh"]["render_ns"] = result["initial"]["render_ns"]
    elif case == "world":
        result["after"]["provenance"]["worker_instance_id"] = "different"
    elif case == "receipt":
        result["execution"]["steps"][2]["arguments"]["object_id"] = "wrong"
    elif case == "drift":
        result["settled"]["objects"][0]["pose"]["y"] += .025
    elif case == "obstacle":
        result["settled"]["objects"][1]["pose"]["x"] += .02
    else:
        result["execution"]["status"] = "SAFE_STOP"
    assert score_transfer(result)["status"] != "verified"


def test_repeated_layouts_keep_fixed_intent_and_follow_reference():
    runs = [record(f"precise-{layout}{trial}") for trial in range(1, 4) for layout in "ab"]
    assert len({r["fresh"]["request_id"] for r in runs}) == 1
    assert len({r["execution"]["task_id"] for r in runs}) == 6
    scores = [score_transfer(r) for r in runs]
    assert all(s["status"] == "verified" for s in scores)
    for base, moved in zip(scores[::2], scores[1::2]):
        delta = moved["settled_pose"]["y"] - base["settled_pose"]["y"]
        assert delta == pytest.approx(.06, abs=.01)


def test_blocked_and_disturbed_cloud_runs():
    blocked = record("precise-D")
    assert blocked["initial"]["status"] == "blocked" and not blocked["attempted"]
    disturbed = record("precise-E")
    assert disturbed["execution"]["status"] == "SUCCEEDED"
    assert score_transfer(disturbed)["status"] == "failed"


def test_observation_driven_replacement():
    run = record("precise-C2")
    assert run["replacement"]["xy"][1] - run["discarded"]["xy"][1] == pytest.approx(.06, abs=.01)
    assert run["fresh"]["render_ns"] > run["replacement"]["render_ns"]
    assert score_transfer(run)["status"] == "verified"
