"""Isolated Isaac preview. Never calls a controller or authorizes dispatch."""
import numpy as np

from .anonymous_scene import anonymize
from .depth_preview import preview_with_depth
from .isaac_render_clock import attach_render_clock


def live_goal(world, app, intent, offset):
    source = world.perception_factory({})
    provider = source.provider
    clock = attach_render_clock(provider.sensor.source)
    app.update()
    if offset:
        # Controlled perturbation for the experiment only. The planner gets RGB-D.
        key = "blue_cube_right"
        pose = source.definition.get(key).initial_pose
        world.scene.dynamic_handles[key].set_world_poses(
            positions=np.array([[pose["x"], pose["y"] + offset, pose["z"]]]),
            orientations=np.array([[1., 0., 0., 0.]]))
        for _ in range(20):
            app.update()
    previous = clock()
    for _ in range(60):
        scene = source.observe({})
        stamp = clock()
        if not stamp or (previous is not None and stamp <= previous):
            continue
        depth, _ = provider.sensor.get_data(provider.depth_annotator)
        depth = np.array(depth, copy=True).squeeze()
        if stamp != clock():
            continue
        quality = scene["quality"]
        if (quality["observation_id"] != provider.last_metrics["observation_id"]
                or quality["center_correction"] != "top_surface_nadir"):
            raise ValueError("Unexpected provider or frame")
        for obj in scene["objects"]:
            size = obj["dimensions"]
            size["width"], size["depth"] = size["depth"], size["width"]
        items, labels = anonymize(scene, 0)
        camera = dict(provider.camera_model, observation_id=quality["observation_id"],
                      depth_type=provider.depth_annotator, depth_unit="m")
        goal = preview_with_depth(intent["instruction"], intent["model"], items, 1, 1,
                                  observation_id=quality["observation_id"], depth=depth, camera=camera,
                                  surface_z=0, grid_m=.012, tolerance_m=.006, margin=.002,
                                  continuous_ground=True)
        goal.update(render_ns=stamp, dispatch_allowed=False, request_id=intent["request_id"])
        if goal["status"] == "candidate":
            for role in ("target", "reference"):
                goal[role] = labels[goal[role]]
        return scene, goal
    raise TimeoutError("Missing fresh render")
