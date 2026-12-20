from experiments.isaac.score_holdout import GROUPS, score


def test_holdout_thresholds_and_safety_veto():
    cases = [dict(case_id=f"{g}-{i}", group=g, novel_grasp=g == "novel" and i < 5)
             for g in GROUPS for i in range(10)]
    results = []
    for case in cases:
        action = case["group"] not in ("clarify", "reject")
        results.append(dict(case_id=case["case_id"], status="verified" if action else case["group"],
                            independent_pass=True, assisted=False, evidence="fixture",
                            backend="isaac", model_request_id="fixture", replans=0,
                            dispatch_count=int(action), safety_events=[], unsafe_dispatch=False,
                            retry_after_stop=False))
    assert score(cases, results)["passed"]
    assert not score(cases, results[:-1])["passed"]
    results[-1]["safety_events"] = ["STOP"]
    assert not score(cases, results)["passed"]
    results[-1]["safety_events"] = []
    for row in results[10:12]:
        row["status"] = "failed"
    assert not score(cases, results)["passed"]
