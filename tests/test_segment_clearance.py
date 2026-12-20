from math import dist

import pytest

from integration.experimental.segment_clearance import check_segment


class Scene:
    def __init__(self, obstacle):
        self.obstacle = obstacle

    def collision_free(self, pose, radius):
        return dist(self.obstacle, [pose[k] for k in "xyz"]) > radius


def test_sweep_covers_between_samples():
    start = (0, 0, .2)
    end = (.1, 0, .2)
    scene = Scene((.055, 0, .2))
    assert check_segment(scene, start, start, .001)["clear"]
    assert check_segment(scene, end, end, .001)["clear"]
    assert not check_segment(scene, start, end, .001)["clear"]
    assert check_segment(Scene((.055, .03, .2)), start, end, .001)["clear"]


def test_bad_geometry_rejected():
    with pytest.raises(ValueError):
        check_segment(None, (0, 0, 0), (0, float("nan"), 0), .05)
