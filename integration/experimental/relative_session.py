"""Coordinate one relative placement on a single Isaac worker.

The session owns the scene for this call. Its path planner must produce the
checked trajectory that dispatch will execute.
"""
from .relative_execution import prepare_relative
from .relative_feedback import verify_relative


def _fresh_in_same_world(before, current):
    return (
        before.get("clock_domain") == current.get("clock_domain")
        and bool(before.get("clock_domain"))
        and type(current.get("timestamp_ns")) is int
        and type(before.get("timestamp_ns")) is int
        and current["timestamp_ns"] > before["timestamp_ns"]
        and current["quality"]["observation_id"] != before["quality"]["observation_id"]
        and all(before["provenance"].get(key)
                and before["provenance"][key] == current["provenance"].get(key)
                for key in ("backend", "world_id", "worker_instance_id"))
    )


def _scene_matches(before, current):
    def geometry(frame):
        return sorted(
            ((obj["id"], obj["pose"], obj["dimensions"], obj["orientation"], obj["execution"],
              obj["attributes"].get("color"), obj["attributes"].get("shape"))
             for obj in frame["objects"]), key=lambda item:item[0])

    return _fresh_in_same_world(before, current) and geometry(before) == geometry(current)


def preview_relative_resample(session, text, model, calibration):
    """Measure and compare plans without calling any motion interface."""
    def candidate(capture):
        return prepare_relative(text, model, capture["observation"], depth=capture["depth"],
                                camera=capture["camera"], **calibration)

    def evidence(frame, plan):
        item = dict(observation_id=frame["quality"]["observation_id"],
                    timestamp_ns=frame["timestamp_ns"], render_frame_id=frame.get("render_frame_id"),
                    status=plan["status"])
        if plan["status"] == "ready":
            goal = plan["goal"]
            item.update(target=goal["target"], reference=goal["reference"], relation=goal["relation"],
                        planned_pose=plan["support"]["pose"],
                        reference_pose=next(obj["pose"] for obj in frame["objects"]
                                            if obj["id"] == goal["reference"]))
        return item

    try:
        initial = session.capture_rgbd()
        before = initial["observation"]
        first = candidate(initial)
        initial_evidence = evidence(before, first)
        if first["status"] != "ready":
            return dict(status="unverified", reason=first.get("reason", first["status"]),
                        initial=initial_evidence, dispatch_allowed=False)
        fresh = session.capture_rgbd()
        current = fresh["observation"]
        if not _fresh_in_same_world(before, current):
            raise ValueError("重采观测已过期或来自不同场景")
        second = candidate(fresh)
        current_evidence = evidence(current, second)
        if second["status"] != "ready":
            status = "unverified"
        elif any(first["goal"][key] != second["goal"][key]
                 for key in ("target", "reference", "relation")):
            status = "identity_changed"
        elif _scene_matches(before, current) and first["support"]["pose"] == second["support"]["pose"]:
            status = "stable_preview"
        else:
            status = "replanned_preview"
        return dict(status=status, initial=initial_evidence, fresh=current_evidence,
                    dispatch_allowed=False)
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
        return dict(status="unverified", reason=str(exc), dispatch_allowed=False)


def _only_reference_moved(before, current, reference):
    from copy import deepcopy

    adjusted = deepcopy(current)
    old = next(obj for obj in before["objects"] if obj["id"] == reference)
    new = next((obj for obj in adjusted["objects"] if obj["id"] == reference), None)
    if new is None or new["pose"]["z"] != old["pose"]["z"]:
        return False
    if new["pose"] == old["pose"] or any(new["attributes"].get(k) != old["attributes"].get(k) for k in ("color", "shape")):
        return False
    # The reference footprint is remeasured at its new position during full replanning.
    new["dimensions"] = old["dimensions"]
    new["pose"] = old["pose"]
    return _scene_matches(before, adjusted)


def run_relative_session(session, text, model, calibration, feedback_tolerances,
                         *, _replacement=None, expected=None, preserve=None):
    """Capture, prepare, check the full trajectory, dispatch, and verify."""
    try:
        capture = session.capture_rgbd() if _replacement is None else _replacement
        before = capture["observation"]
        prepared = prepare_relative(text, model, before, depth=capture["depth"],
                                    camera=capture["camera"], **calibration)
    except (KeyError, ValueError, TypeError, TimeoutError, OSError, RuntimeError):
        return {"status": "unverified", "reason": "缺少可用的 Isaac 初始观测"}
    if prepared["status"] != "ready":
        return prepared

    if expected is not None:
        prior, target, reference = expected
        if (not _fresh_in_same_world(prior, before)
                or ("objects" in prior and not _scene_matches(prior, before)
                    and not (_replacement is not None and _only_reference_moved(prior, before, reference)))
                or prepared["goal"]["target"] != target or prepared["goal"]["reference"] != reference):
            return {"status": "unverified", "reason": "连续任务场景或目标身份变化"}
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

    try:
        fresh = session.capture_rgbd()
        current = fresh["observation"]
        if not _scene_matches(before, current):
            authorize = getattr(session, "discard_for_replan", None)
            if (_replacement is None and preserve is None and callable(authorize)
                    and _fresh_in_same_world(before, current)
                    and _only_reference_moved(before, current, prepared["goal"]["reference"])):
                alternative = prepare_relative(text, model, current, depth=fresh["depth"],
                                               camera=fresh["camera"], **calibration)
                if (alternative["status"] == "ready"
                        and all(alternative["goal"][k] == prepared["goal"][k]
                                for k in ("target", "reference", "relation"))
                        and authorize(trajectory) is True):
                    result = run_relative_session(session, text, model, calibration,
                                                  feedback_tolerances, _replacement=fresh,
                                                  expected=(before, target, reference) if expected else None)
                    return dict(result, replans=1, discarded_task=prepared["task"]["task_id"])
            return {"status": "unverified", "reason": "执行前场景已变化或重采帧过期"}
        refreshed = prepare_relative(text, model, current, depth=fresh["depth"],
                                     camera=fresh["camera"], **calibration)
        if (refreshed["status"] != "ready"
                or refreshed["support"]["pose"] != prepared["support"]["pose"]
                or any(refreshed["goal"][key] != prepared["goal"][key]
                       for key in ("target", "reference", "relation"))):
            return {"status": "unverified", "reason": "最新深度观测无法确认原落点"}
    except (KeyError, ValueError, TypeError, TimeoutError, OSError, RuntimeError):
        return {"status": "unverified", "reason": "执行前未取得有效的重采观测"}

    # The worker is responsible for holding the scene across snapshot
    # validation and trajectory submission. The trajectory is never rebuilt.
    receipt = session.execute_checked_trajectory(trajectory)
    execution = receipt.get("execution", {})
    if execution.get("status") == "BLOCKED" and execution.get("safety_events") == []:
        return {"status": "blocked", "reason": execution.get("reason", "无法派发已验证轨迹"),
                "receipt": receipt}
    if execution.get("status") != "SUCCEEDED" or execution.get("safety_events") != []:
        return {"status": "failed", "reason": "执行失败或发生安全事件", "receipt": receipt}

    try:
        after, settled = session.capture_after_release(receipt)
        if after["timestamp_ns"] <= current["timestamp_ns"]:
            return {"status": "unverified", "reason": "释放后观测早于执行前复核", "receipt": receipt}
    except (KeyError, TypeError, ValueError, TimeoutError, OSError, RuntimeError):
        return {"status": "unverified", "reason": "执行后未取得两份观测", "receipt": receipt}
    result = verify_relative(prepared["goal"], before, after, settled, receipt,
                             surface_z=calibration["surface_z"], preserve=preserve, **feedback_tolerances)
    if expected is not None and result["status"] == "verified":
        result["settled_frame"] = settled
        result["verified_goal"] = prepared["goal"]
    return dict(result, receipt=receipt, planned_pose=prepared["support"]["pose"],
                reference_pose=next(obj["pose"] for obj in before["objects"]
                                    if obj["id"] == prepared["goal"]["reference"]))
