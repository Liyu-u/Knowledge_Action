"""Collect RGB-D frame evidence in a separate Isaac process, with no job queue."""
import json
from pathlib import Path
import sys

import numpy as np

from tools.run_live_isaac_worker_stable import (
    LiveWorldConfig, PersistentIsaacSession, _simulation_app_factory,
)
from isaac_render_clock import attach_render_clock


def main(output, offset=-.06, save_pair=False):
    cfg = LiveWorldConfig(device="cpu", scene_id="complex_tabletop_v2", stream_view_mode="off")
    app = _simulation_app_factory({"headless": True}, experience=cfg.streaming_experience)
    try:
        world = PersistentIsaacSession.create(app, cfg)
        source = world.perception_factory({})
        provider = source.provider
        wrapper = provider.sensor
        clock = attach_render_clock(wrapper.source)
        previous = None
        records = []
        attempts = 0
        moved = False
        while len(records) < 40 and attempts < 360:
            if len(records) == 30 and not moved:
                object_id = "blue_cube_right"
                pose = cfg.definition.get(object_id).initial_pose
                world.scene.dynamic_handles[object_id].set_world_poses(
                    positions=np.array([[pose["x"], pose["y"] + offset, pose["z"]]]),
                    orientations=np.array([[1., 0., 0., 0.]]))
                for _ in range(20):
                    app.update()
                moved = True
            attempts += 1
            app.update()
            stamp = clock()
            if not stamp or (previous is not None and stamp <= previous):
                continue
            rgb, _ = wrapper.get_data("rgb")
            depth, _ = wrapper.get_data(provider.depth_annotator)
            if rgb is None or depth is None:
                continue
            rgb, depth = np.array(rgb, copy=True), np.array(depth, copy=True)
            try:
                obs = provider.observe()
            except (ValueError, RuntimeError, KeyError):
                continue
            if clock() != stamp:
                continue
            if save_pair and len(records) in (29, 30):
                stem = output.parent / str(len(records))
                np.savez_compressed(str(stem)+".npz",rgb=rgb,depth=depth)
                stem.with_suffix(".json").write_text(json.dumps(dict(raw=obs,token=stamp,
                    metrics=provider.last_metrics,manifest=provider.manifest,camera=provider.camera_model,
                    capabilities=cfg.definition.execution_capabilities(),depth_type=provider.depth_annotator),
                    default=lambda value:value.tolist() if hasattr(value,"tolist") else str(value)))
            previous = stamp
            objects = {o["object_id"]: o["pose"]["position"] for o in obs["objects"]}
            records.append(dict(layout="moved" if moved else "baseline",
                                objects_geometry={o["object_id"]: o["geometry"]["size"]
                                                  for o in obs["objects"]},
                                render_ns=stamp, observation_id=obs["observation_id"],
                                quality=provider.last_metrics.get("quality_status"),
                                rgb_shape=rgb.shape, depth_shape=depth.shape,
                                depth_valid=float(np.mean(np.isfinite(depth) & (depth > 0))),
                                objects=objects))
        output.write_text(json.dumps(dict(attempts=attempts, frames=records), indent=2))
    finally:
        app.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--offset", type=float, choices=(-.06, .06), default=-.06)
    parser.add_argument("--save-pair", action="store_true")
    args = parser.parse_args()
    main(args.output, args.offset, args.save_pair)
