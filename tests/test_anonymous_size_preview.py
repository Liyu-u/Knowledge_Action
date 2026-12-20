import json
from pathlib import Path

import numpy as np
import pytest

from experiments.goal_planning.depth_benchmark import frame
from integration.experimental.rgbd_discovery import preview_discovered_objects


@pytest.mark.parametrize("widths", [(.03, .07), (.07, .03), (.05, .05)])
def test_size_intent_with_unregistered_pixels(widths):
    record = json.loads(Path("evidence/round22/size_intent.json").read_bytes())
    depth, camera, xy = frame()
    camera["observation_id"] = "sample"
    rgb = np.zeros((*depth.shape, 3), dtype=np.uint8)
    for x, width, color in [(-.17, widths[0], [235]*3), (-.03, widths[1], [230]*3),
                            (.16, .05, [0, 0, 255])]:
        mask = (abs(xy[:, :, 0] - x) < width/2) & (abs(xy[:, :, 1]) < .03)
        rgb[mask] = color
        depth[mask] = .95
    answer = preview_discovered_objects(record["instruction"], record["model"], rgb, depth, camera,
                                        axis=1, right_sign=1, surface_z=0, grid_m=.012,
                                        tolerance_m=.006, margin=.002)
    assert answer["dispatch_allowed"] is False
    if widths[0] == widths[1]:
        assert answer["status"] == "clarify", answer
    else:
        assert answer["status"] == "candidate", answer
        selected = next(r for r in answer["regions"] if r["id"] == answer["target"])
        expected_x = -.17 if widths[0] > widths[1] else -.03
        assert np.mean(selected["observed_bounds"][0]) == pytest.approx(expected_x, abs=.015)

def test_tracking_with_reordered_regions_and_ambiguous_motion():
    from integration.experimental.rgbd_discovery import track_regions

    def region(key, x):
        return dict(id=key, color="red", observed_bounds=[[x, x+.03], [0,.04], [.04,.04]])

    previous = dict(status="measured", observation_id="a", candidates=[region("a", 0), region("b", .15)])
    new = dict(status="measured", observation_id="b", candidates=[region("1", .14), region("2", .02)])
    tracked = track_regions(previous, new, max_motion_m=.03, size_tolerance_m=.005)
    assert [r["id"] for r in tracked["candidates"]] == ["b", "a"]
    ambiguous = track_regions(previous, new, max_motion_m=.2, size_tolerance_m=.005)
    assert ambiguous["status"] == "unverified"


def test_dynamic_gripper_rejects_oversize():
    from integration.experimental.relative_execution import grasp_candidate

    assert grasp_candidate((.09,.085), .04, .002, .08) is None
    grasp = grasp_candidate((.07,.03), .05, .002, .08)
    assert grasp["closing_axis"] == 1
    assert grasp["opening_m"] == pytest.approx(.034)
