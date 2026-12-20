"""Dynamic placement experiment for an isolated stable Isaac world only."""
import argparse
import json
from pathlib import Path
import time
import traceback
from uuid import uuid4

from tools.run_live_isaac_worker_stable import (
    LiveWorldConfig, PersistentIsaacSession, _simulation_app_factory,
)
from experimental.isaac_ground_preview import live_goal
from experimental.payload_guard import check_route, reference_changed


def run(app, cfg, args, result):
    from integration.adapters import strategy
    from integration.strategy_policy import validate_strategy
    world = PersistentIsaacSession.create(app, cfg)
    intent = json.loads(args.intent.read_bytes())
    scene, goal = live_goal(world, app, intent, args.offset)
    result["initial"] = goal
    if goal["status"] != "candidate":
        return
    uid = uuid4().hex
    task = dict(schema_version="task.v1", action="pick_and_place", task_id=uid,
                target_ids=[goal["target"]], destination_id="computed-"+uid,
                status="READY", constraints=[], blocking_reasons=[], execution_allowed=True)
    plan = strategy.run(task)
    if not plan.get("success") or not validate_strategy(plan, task=task)["passed"]:
        result["strategy_failure"] = plan
        return
    fresh, now = live_goal(world, app, intent, .06 if args.move_after_plan else 0.)
    if now["status"] != "candidate":
        result["fresh"] = now
        return
    if reference_changed(scene, fresh, goal, now):
        # Retain the same symbolic strategy, invalidate only the coordinates.
        result["discarded"] = goal
        scene, goal = fresh, now
        result["replacement"] = goal
        fresh, now = live_goal(world, app, intent, 0.)
    result["fresh"] = now
    destination = check_route(scene, fresh, goal, now)
    result["destination"] = destination
    result["before"] = fresh
    if not args.execute:
        return
    from copy import deepcopy
    execution_scene = deepcopy(fresh)
    execution_scene["objects"].append(dict(id=task["destination_id"], pose=destination,
        execution=dict(valid_destination=True, stackable_destination=False, movable=False, graspable=False)))
    if args.lower:
        from integration.adapters.executor import ExecutorAdapter
        from modules.executor.isaac_backend import IsaacSimBackend
        from experimental.payload_guard import ControlledLowering

        class LoweringBackend(ControlledLowering, IsaacSimBackend):
            precision = args.precision
            telemetry = result.setdefault("lowering", {})

        def make_adapter(profile, perception, driver):
            if profile.backend != "isaac":
                raise ValueError("Isolated Isaac only")
            return ExecutorAdapter(LoweringBackend.from_perception(
                perception, safety=profile.safety, driver=driver))

        world.adapter_factory = make_adapter
    result["attempted"] = True
    from tools.live_worker.perception_source import perception_digest
    artifacts = world.execute(dict(run_id=uid, scene_id=cfg.scene_id,
                                   task=task, strategy=plan, perception=execution_scene,
                                   strategy_sha256=perception_digest(plan),
                                   perception_sha256=perception_digest(execution_scene)))
    execution = artifacts["execution.json"]
    result["execution"] = {k:v for k,v in execution.items() if k != "trajectory"}
    result["final"] = artifacts["final_pose.json"]
    result["after"] = artifacts.get("perception_after.json")
    if args.disturb_after_release and execution["status"] == "SUCCEEDED":
        import numpy as np
        pose = result["final"]["pose"]
        world.scene.dynamic_handles[now["target"]].set_world_poses(
            positions=np.array([[pose["x"], pose["y"]-.025, pose["z"]]]),
            orientations=np.array([[1., 0., 0., 0.]]))
        result["injected_shift_m"] = -.025
    for _ in range(30):
        app.update()
    result["settled"] = world.capture_post_perception()
    from experimental.transfer_score import score_transfer
    result["review"] = score_transfer(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--intent", type=Path, required=True)
    parser.add_argument("--offset", type=float, choices=(-.06, 0., .06), default=0.)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--lower", action="store_true")
    parser.add_argument("--precision", action="store_true")
    faults = parser.add_mutually_exclusive_group()
    faults.add_argument("--move-after-plan", action="store_true")
    faults.add_argument("--disturb-after-release", action="store_true")
    args = parser.parse_args()
    if args.move_after_plan and args.offset:
        parser.error("Start the late-move test at the original layout")
    if args.precision and not args.lower:
        parser.error("--precision requires --lower")
    cfg = LiveWorldConfig(device="cpu", scene_id="complex_tabletop_v2", stream_view_mode="off")
    app = _simulation_app_factory({"headless": True}, experience=cfg.streaming_experience)
    result = dict(attempted=False)
    start = time.monotonic()
    try:
        run(app, cfg, args, result)
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        result["elapsed_s"] = time.monotonic()-start
        args.output.write_text(json.dumps(result, ensure_ascii=False, default=str, allow_nan=False))
        app.close()
