"""Read-only planner integration check using a fresh copy of the stable scene."""
import json
from pathlib import Path
import sys
import traceback

from tools.run_live_isaac_worker_stable import (
    LiveWorldConfig, PersistentIsaacSession, _simulation_app_factory,
)


def main(output, intent=None, offset=0.):
    cfg = LiveWorldConfig(device="cpu", scene_id="complex_tabletop_v2", stream_view_mode="off")
    app = _simulation_app_factory({"headless": True}, experience=cfg.streaming_experience)
    result = {"status": "unverified"}
    try:
        world = PersistentIsaacSession.create(app, cfg)
        from isaacsim.core.utils.extensions import enable_extension
        enable_extension("isaacsim.robot_motion.cumotion")
        app.update()
        import isaacsim.robot_motion.cumotion as cu
        import isaacsim.robot_motion.experimental.motion_generation as mg
        result["source"] = "isolated Isaac scene"

        if intent:
            from experimental.isaac_ground_preview import live_goal
            observation, candidate = live_goal(world, app, intent, offset)
            result["candidate"] = candidate
            if candidate["status"] != "candidate":
                result["status"] = candidate["status"]
                return
            source = next(o for o in observation["objects"] if o["id"] == candidate["target"])
        robot = cu.load_cumotion_supported_robot("franka")
        paths = ["/World/" + key for key in world.scene.dynamic_handles]
        result["tracked"] = paths
        binding = mg.WorldBinding(world_interface=cu.CumotionWorldInterface(),
                                  obstacle_strategy=mg.ObstacleStrategy(), tracked_prims=paths,
                                  tracked_collision_api=mg.TrackableApi.PHYSICS_COLLISION)
        binding.initialize()
        app.update()
        planner = cu.GraphBasedMotionPlanner(cumotion_robot=robot,
                                            cumotion_world_interface=binding.get_world_interface())
        q = world.driver._joint_positions_np()[:7]
        result["start"] = q.tolist()
        result["controlled_joints"] = list(robot.controlled_joint_names)
        if not intent:
            observation = world.perception_factory({}).observe({})
            red = [obj for obj in observation["objects"] if obj["attributes"].get("color") == "red"]
            source = min(red, key=lambda obj: obj["pose"]["y"])
        result["observation_id"] = observation["quality"]["observation_id"]
        result["source_object"] = source["id"]
        if observation["quality"]["status"] != "READY" or source["id"] in observation["quality"]["occluded_objects"]:
            raise RuntimeError("Source cannot be localized reliably")
        orientation = list(world.driver._franka.get_downward_orientation())
        result["orientation"] = orientation
        from joint_path_timing import sample_path
        arm = world.driver._franka
        if list(arm.dof_names)[:7] != result["controlled_joints"]:
            raise ValueError("Franka joint order mismatch")
        speed = arm.get_dof_max_velocities().numpy()[0, :7].tolist()
        result["segments"] = []
        goals = [[source["pose"]["x"], source["pose"]["y"], h] for h in (.30, .20, .14)]
        if intent:
            # Empty-arm reachability only. No attached-object model or grasp.
            goals.extend([goals[1], goals[0], *[[*candidate["xy"], h] for h in (.30, .20, .14)]])
        for goal in goals:
            path = planner.plan_to_pose_target(q_initial=q, position=goal, orientation=orientation)
            if path is None:
                result["blocked_goal"] = goal
                break
            points = path.get_waypoints().numpy()
            samples = sample_path(points.tolist(), speed, dt=1/60, fraction=.25)
            result["segments"].append(dict(goal=goal, points=points.tolist(),
                                           duration=samples[-1]["t_s"], samples=len(samples)))
            q = points[-1]
        else:
            result["status"] = "empty_arm_preview" if intent else "approach_planned"
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        output.write_text(json.dumps(result, indent=2))
        app.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--intent", type=Path)
    parser.add_argument("--offset", type=float, choices=(-.06, 0., .06), default=0.)
    args = parser.parse_args()
    main(args.output, json.loads(args.intent.read_bytes()) if args.intent else None, args.offset)
