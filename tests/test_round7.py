from collections import Counter
from experiments.goal_planning.landing_benchmark import run


def test_landing_against_replayed_model_and_rgbd():
    rows = list(run())
    assert len(rows) == 32
    assert all(row["old"]["status"] == "candidate" and row["passed"] for row in rows)
    assert Counter(row["new"]["status"] for row in rows) == {
        "candidate": 8, "blocked": 12, "unverified": 12,
    }
