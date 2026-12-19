"""Coordinate one relative placement on a single Isaac worker.

The session owns the scene for this call. Its path planner must produce the
checked trajectory that dispatch will execute.
"""
from .relative_execution import prepare_relative
from .relative_feedback import verify_relative


def run_relative_session(session, text, model, calibration, feedback_tolerances):
    """Capture, prepare, check the full trajectory, dispatch, and verify."""
    capture = session.capture_rgbd()
    before = capture["observation"]
    prepared = prepare_relative(text, model, before, depth=capture["depth"],
                                camera=capture["camera"], **calibration)
    if prepared["status"] != "ready":
        return prepared

    trajectory = session.plan_full_trajectory(prepared)
    if trajectory is None:
        return {"status": "unverified", "reason": "缺少完整轨迹的可行性证明"}
    required = ("approach", "grasp", "lift", "transfer", "lower", "release", "retreat")
    if (tuple(trajectory.get("phases", ())) != required
            or trajectory.get("collision_free") is not True
            or trajectory.get("reachable") is not True
            or trajectory.get("task_id") != prepared["task"]["task_id"]
            or trajectory.get("observation_id") != before["quality"]["observation_id"]):
        return {"status": "blocked", "reason": "完整轨迹检查未通过"}

    # The worker is responsible for holding the scene across snapshot
    # validation and trajectory submission. The trajectory is never rebuilt.
    receipt = session.execute_checked_trajectory(trajectory)
    execution = receipt.get("execution", {})
    if execution.get("status") != "SUCCEEDED" or execution.get("safety_events") != []:
        return {"status": "failed", "reason": "执行失败或发生安全事件", "receipt": receipt}

    try:
        after, settled = session.capture_after_release(receipt)
    except (ValueError, TimeoutError, OSError):
        return {"status": "unverified", "reason": "执行后未取得两份观测", "receipt": receipt}
    result = verify_relative(prepared["goal"], before, after, settled, receipt,
                             surface_z=calibration["surface_z"], **feedback_tolerances)
    return dict(result, receipt=receipt)
