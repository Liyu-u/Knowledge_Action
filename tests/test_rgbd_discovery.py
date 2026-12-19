import numpy as np
import pytest

from experiments.goal_planning.depth_benchmark import frame
from integration.experimental.rgbd_discovery import discover_objects
from modules.perception.isaac_camera import IsaacCameraObservationProvider


@pytest.mark.parametrize("position", [-.12, .10])
def test_rgbd_discovers_never_registered_regions(position):
    depth, camera, xy = frame()
    camera["observation_id"] = "raw-frame"
    image = np.zeros((*depth.shape, 3), dtype=np.uint8)
    for x, color, height in ((position, (255, 0, 0), .06), (.0, (0, 0, 255), .04)):
        patch = (abs(xy[:, :, 0] - x) < .035) & (abs(xy[:, :, 1]) < .045)
        depth[patch] = 1 - height
        image[patch] = color
    output = discover_objects(image, depth, camera, surface_z=0, grid_m=.012, tolerance_m=.006)
    regions = {candidate["color"]: candidate for candidate in output["candidates"]}
    assert output["observation_id"] == "raw-frame"
    assert len(output["candidates"]) == len(regions) == 2
    assert np.mean(regions["red"]["observed_bounds"][0]) == pytest.approx(position, abs=.01)
    assert regions["red"]["observed_height_m"] == pytest.approx(.06)
    assert regions["blue"]["observed_height_m"] == pytest.approx(.04)


def test_rgbd_rejects_misaligned_inputs():
    depth, camera, _ = frame()
    camera["observation_id"] = "raw-frame"
    with pytest.raises(ValueError, match="未配准"):
        discover_objects(np.zeros((8, 8, 3)), depth, camera,
                         surface_z=0, grid_m=.012, tolerance_m=.006)


def test_rgbd_discovery_from_provider_frame():
    depth, camera, xy = frame()
    rgb = np.zeros((*depth.shape, 3), dtype=np.uint8)
    patch = (abs(xy[:, :, 0] - .1) < .04) & (abs(xy[:, :, 1]) < .04)
    depth[patch], rgb[patch] = .94, (255, 0, 0)
    samples = {
        "rgb": rgb, "distance_to_image_plane": depth,
        "instance_id_segmentation": np.zeros(depth.shape, dtype=np.int32),
    }

    class Sensor:
        get_data = staticmethod(samples.__getitem__)

    provider = IsaacCameraObservationProvider(Sensor(), camera, clock=lambda: 123,
                                                min_visible_objects=0)
    observation, raw_frame = provider.observe_with_frame()
    assert observation["objects"] == []
    assert raw_frame["camera"]["observation_id"] == observation["observation_id"]
    depth.fill(0)
    rgb.fill(0)
    output = discover_objects(**raw_frame, surface_z=0, grid_m=.012, tolerance_m=.006)
    assert len(output["candidates"]) == 1
    assert output["candidates"][0]["color"] == "red"
    with pytest.raises(ValueError, match="timestamp must increase"):
        provider.observe_with_frame()
