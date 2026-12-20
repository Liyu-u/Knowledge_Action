"""Entry point for relative placement on a dedicated Isaac worker."""
from .relative_session import preview_relative_resample, run_relative_session
from .relative_xy import interpret, preview
from .anonymous_scene import anonymize


def _run_pair(session, clauses, bridge, calibration, tolerances, read_only):
    """Bind both identities before starting. Reobserve and solve each step independently."""
    intents = [interpret(clause, bridge) for clause in clauses]
    result = dict(status="unverified", steps=[], model_request_ids=[item[1] for item in intents])
    try:
        initial = session.capture_rgbd()["observation"]
        scene, labels = anonymize(initial, 0)
    except (KeyError, TypeError, ValueError, RuntimeError, OSError):
        return dict(result, reason="连续任务初始观测不可用")
    identities = []
    for clause, (model, _) in zip(clauses, intents):
        goal = preview(clause, model, scene, calibration["axis"], calibration["right_sign"],
                       front_sign=calibration.get("front_sign"))
        if goal["status"] != "candidate":
            return dict(result, status=goal["status"], reason=goal.get("reason", "子任务不明确"))
        identities.append((labels[goal["target"]], labels[goal["reference"]]))
    if identities[0][0] == identities[1][0] or identities[1][0] == identities[0][1]:
        return dict(result, status="clarify", reason="第二步会移动第一步的目标或参照物")
    if read_only:
        return dict(result, status="sequence_preview", identities=identities, dispatch_allowed=False)
    prior = initial
    preserve = None
    for clause, (model, _), (target, reference) in zip(clauses, intents, identities):
        step = run_relative_session(session, clause, model, calibration, tolerances,
                                    expected=(prior, target, reference), preserve=preserve)
        result["steps"].append(step)
        if step["status"] != "verified":
            return dict(result, status=step["status"], reason=step.get("reason", "子任务未通过"),
                        receipt=step.get("receipt", {}))
        preserve = step["verified_goal"]
        prior = step.pop("settled_frame")
    return dict(result, status="verified")



def run_relative_job(job, session, model_bridge, calibration, feedback_tolerances, *, read_only=False):
    """Run one admitted job. The caller owns the Isaac world for the entire call."""
    if job.get("job_type") != "ISAAC_RELATIVE":
        raise ValueError("Not a relative placement job")
    instruction = job["instruction"]
    if "然后" in instruction:
        parts = instruction.split("然后")
        if len(parts) != 2 or not all(part.strip(" ，,。") for part in parts):
            return dict(id=job["run_id"], status="clarify", reason="需要两条完整的放置指令")
        clauses = [part.strip(" ，,。") for part in parts]
        return dict(id=job["run_id"], **_run_pair(session, clauses, model_bridge, calibration,
                                                 feedback_tolerances, read_only))
    # Interpret once. Fresh-frame validation resolves the same intent again.
    model, request_id = interpret(instruction, model_bridge)
    if read_only:
        result = preview_relative_resample(session, instruction, model, calibration)
    else:
        result = run_relative_session(session, instruction, model, calibration, feedback_tolerances)
    return dict(id=job["run_id"], model_request_id=request_id, **result)
