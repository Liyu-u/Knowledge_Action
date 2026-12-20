"""Isolated PhysX obstacle test. No arm command is issued."""
import json
from pathlib import Path
import sys

import numpy as np

from tools.run_live_isaac_worker_stable import (
    LiveWorldConfig, PersistentIsaacSession, _simulation_app_factory,
)
from segment_clearance import check_segment


def main(output):
    cfg = LiveWorldConfig(device="cpu", scene_id="complex_tabletop_v2", stream_view_mode="off")
    app = _simulation_app_factory({"headless": True}, experience=cfg.streaming_experience)
    try:
        world = PersistentIsaacSession.create(app, cfg)
        start, end = (.78, -.13, .08), (.78, .13, .08)

        def inspect():
            return dict(start=check_segment(world.driver, start, start, .05),
                        end=check_segment(world.driver, end, end, .05),
                        sweep=check_segment(world.driver, start, end, .05))

        arm = world.driver._franka
        lower, upper = arm.get_dof_limits()
        speed = arm.get_dof_max_velocities()
        limits = dict(lower=lower.numpy()[0].tolist(), upper=upper.numpy()[0].tolist(),
                      speed=speed.numpy()[0].tolist(), names=list(arm.dof_names))
        baseline = inspect()
        handle = world.scene.dynamic_handles["green_cube_far"]
        handle.set_world_poses(positions=np.array([[.78, 0., .026]]),
                               orientations=np.array([[1., 0., 0., 0.]]))
        for _ in range(25):
            app.update()
        obstructed = inspect()
        output.write_text(json.dumps(dict(start=start, end=end, limits=limits, baseline=baseline,
                                          obstructed=obstructed), indent=2))
    finally:
        app.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
