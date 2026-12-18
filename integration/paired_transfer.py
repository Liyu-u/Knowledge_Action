"""Two independent direct transfers. No reset, no implicit retries."""
from integration.transfer_check import check_transfer, _box
from integration.strategy_policy import DEFAULT_CAPABILITIES, validate_strategy


def goal(task):
    target, = task["target_ids"]
    if (task["action"] != "pick_and_place" or task["status"] != "READY"
            or task["execution_allowed"] is not True or task.get("constraints")
            or task["destination_id"] not in ("zone_left", "zone_right", "zone_center")):
        raise ValueError("需要两个明确、无附加条件的独立搬运任务")
    return target, task["destination_id"]


def check_plan(p, plan):
    task, strategy = plan["task"], plan["strategy"]
    trace = task["diagnostics"]["engine_trace"]
    provider = strategy["provenance"]
    if (not trace.get("llm_call_succeeded") or trace.get("fallback_used")
            or provider.get("provider") != "deepseek" or provider.get("fallback")
            or not provider.get("critics") or any(r["status"] != "PASS" for r in provider["critics"])
            or not strategy.get("success") or strategy.get("code") is not None
            or task["task_id"] != strategy["task_id"]
            or not validate_strategy(strategy, task=task, capabilities=DEFAULT_CAPABILITIES)["passed"]):
        raise ValueError("模型或策略没有通过复核")
    if p["provenance"]["backend"] != "isaac_camera_rgbd":
        raise ValueError("需要云端相机观测")
    pair = goal(task)
    check_transfer(p, task, strategy)
    return pair


def verify_frame(before, receipt, goals):
    after = receipt["after"]
    ex = receipt["execution"]
    if (ex["status"] != "SUCCEEDED" or ex.get("safety_events") != []
            or ex["provenance"]["backend"] != "isaac"
            or ex["provenance"]["run_id"] != receipt["id"]
            or after["quality"]["status"] != "READY"
            or after["quality"].get("severely_occluded_objects")
            or not after["quality"]["observation_id"]
            or after["quality"]["observation_id"] == before["quality"]["observation_id"]
            or after["provenance"]["backend"] != "isaac_camera_rgbd"):
        raise ValueError("执行或新观测未通过检查")
    for key in ("world_id", "worker_instance_id"):
        expected = before["provenance"][key]
        if not expected or any(x["provenance"][key] != expected for x in (after, ex)):
            raise ValueError("仿真场景已改变")
    objects = {o["id"]: o for o in after["objects"]}
    if len(objects) != len(after["objects"]):
        raise ValueError("观测编号重复")
    for target, dest in goals:
        xy, dims = _box(objects[target])
        center, size = _box(objects[dest])
        if (target in after["quality"]["occluded_objects"]
                or any(2*abs(a-b)+w > v for a,b,w,v in zip(xy, center, dims, size))):
            raise ValueError("最终目标未全部满足")
    return after
