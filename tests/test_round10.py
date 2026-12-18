from experiments.goal_planning.relative_feedback_benchmark import run


def test_relative_feedback_acceptance():
    rows=list(run())
    assert len(rows)==15 and all(row["passed"] for row in rows)
    assert [row["id"] for row in rows if row["result"]["status"]=="verified"]==["correct"]
