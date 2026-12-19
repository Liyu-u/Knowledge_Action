"""Run a depth-checked relative placement through the local executor."""
from math import dist
from copy import deepcopy
from uuid import uuid4

from integration.adapters import strategy
from integration.adapters.executor import ExecutorAdapter
from integration.strategy_policy import DEFAULT_CAPABILITIES, validate_strategy
from modules.executor.mock_backend import MockBackend

from .anonymous_scene import anonymize
from .depth_preview import preview_with_depth
from .relative_feedback import bind_goal, _geometry


def prepare_relative(text, model, observation, *, axis, right_sign, depth, camera,
                     surface_z, grid_m, tolerance_m, margin):
    observation_id = observation["quality"]["observation_id"]
    scene, labels = anonymize(observation, 0)
    candidate = preview_with_depth(
        text, model, scene, axis, right_sign, observation_id=observation_id,
        depth=depth, camera=camera, surface_z=surface_z, grid_m=grid_m,
        tolerance_m=tolerance_m, margin=margin)
    if candidate["status"] != "candidate":
        return candidate
    task_id = str(uuid4())
    goal = bind_goal(candidate, labels, observation_id, task_id)
    objects = {obj["id"]: obj for obj in observation["objects"]}
    source = objects[goal["target"]]
    if (source["execution"].get("movable") is not True
            or source["execution"].get("graspable") is not True):
        return {"status": "blocked", "reason": "物体不可搬运"}
    try:
        _, size = _geometry(source)
    except (KeyError, TypeError, ValueError):
        return {"status": "unverified", "reason": "物体高度或位姿不可验证"}
    destination = "computed-" + task_id
    x, y = candidate["xy"]
    pose = dict(x=x, y=y, z=surface_z + size[2]/2)
    support = dict(id=destination, pose=pose,
                   execution=dict(valid_destination=True, stackable_destination=False))
    task = dict(schema_version="task.v1", task_id=task_id, action="pick_and_place",
                target_ids=[goal["target"]], destination_id=destination,
                execution_allowed=True, status="READY", constraints=[], blocking_reasons=[])
    plan = strategy.run(dict(task, capabilities=DEFAULT_CAPABILITIES))
    if not plan.get("success") or not validate_strategy(
            plan, task=task, capabilities=DEFAULT_CAPABILITIES)["passed"]:
        return {"status": "blocked", "reason": "策略校验失败"}
    return dict(status="ready", goal=goal, candidate=candidate, support=support,
                task=task, plan=plan, observation=deepcopy(observation))


def simulate_relative(text, model, observation, *, failures=None, **calibration):
    prepared = prepare_relative(text, model, observation, **calibration)
    return execute_relative_locally(prepared, observation, failures=failures)


def execute_relative_locally(prepared, observation, *, failures=None):
    if prepared["status"] != "ready":
        return prepared
    if prepared["observation"] != observation:
        return {"status": "unverified", "reason": "执行前观测已变化，需重新规划"}
    goal, candidate, plan = (prepared[key] for key in ("goal", "candidate", "plan"))
    support = prepared["support"]
    pose = support["pose"]
    objects = {obj["id"]: obj for obj in observation["objects"]}
    if support["id"] in objects or not validate_strategy(
            plan, task=prepared["task"], capabilities=DEFAULT_CAPABILITIES)["passed"]:
        return {"status": "blocked", "reason": "执行前策略校验失败"}
    backend = MockBackend(dict(objects, **{support["id"]: support}), failures)
    receipt = ExecutorAdapter(backend).run(plan)
    state = backend.snapshot()
    placed = state["objects"][goal["target"]]["pose"]
    success = (receipt["status"] == "SUCCEEDED" and not state["safe_stopped"]
               and state["held_id"] is None
               and dist([placed[k] for k in ("x", "y", "z")],
                        [pose[k] for k in ("x", "y", "z")]) < 1e-9
               and all(state["objects"][key] == obj for key,obj in objects.items()
                       if key != goal["target"]))
    return dict(status="simulated" if success else "failed", goal=goal,
                candidate=candidate, placed=placed, receipt=receipt)
