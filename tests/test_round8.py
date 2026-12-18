from functools import partial
import json

import numpy as np
from experiments.goal_planning.depth_benchmark import frame, run
from integration.experimental.depth_table import measure_table
from modules.perception.frame_export import write_frame
from modules.perception.isaac_camera import IsaacCameraObservationProvider


def test_depth_benchmark():
    rows = list(run())
    assert len(rows) == 10 and all(row["passed"] for row in rows)


def test_provider_exports_the_observed_buffers(tmp_path):
    depth, camera, _ = frame()
    rgb = np.zeros((*depth.shape,3),dtype=np.uint8)

    class Sensor:
        def get_data(self, name):
            return {"rgb":rgb,"distance_to_image_plane":depth,
                    "instance_id_segmentation":np.zeros(depth.shape,dtype=np.int32)}[name]

    provider = IsaacCameraObservationProvider(Sensor(),camera,clock=lambda:123,
                                                min_visible_objects=0)
    provider.observe()
    assert list(tmp_path.iterdir()) == []
    provider.frame_sink = partial(write_frame,tmp_path)
    obs = provider.observe(allow_timestamp_reuse=True)
    files = list(tmp_path.iterdir())
    assert len(files) == 1 and files[0].suffix == ".npz"
    with np.load(files[0],allow_pickle=False) as bundle:
        meta = json.loads(bundle["metadata"].item())
        assert meta["observation_id"] == obs["observation_id"]
        assert np.array_equal(bundle["rgb"],rgb) and np.array_equal(bundle["depth"],depth)
        result=measure_table(bundle["depth"], meta, surface_z=0,grid_m=.012,
                             plane_tolerance_m=.006)
        assert result["status"]=="measured"
