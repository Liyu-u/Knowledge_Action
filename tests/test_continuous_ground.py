import numpy as np
import pytest

from experiments.goal_planning.depth_benchmark import frame
from integration.experimental.surface_evidence import SurfaceEvidence


@pytest.mark.parametrize("pixel,expected", [(1., "clear"), (.93, "occupied"),
                                           (np.nan, "unverified"), (1.1, "unverified")])
def test_continuous_ground_requires_visible_footprint(pixel, expected):
    depth, camera, _ = frame()
    depth.fill(1.)
    depth[120, 120] = pixel
    settings = dict(surface_z=0, grid_m=.012, tolerance_m=.006)
    assert SurfaceEvidence(depth, camera, **settings).measurement["status"] == "unverified"
    surface = SurfaceEvidence(depth, camera, continuous_ground=True, **settings)
    assert surface.measurement["scope"] == "visible_ground_only"
    assert surface.inspect((0, 0), (.025, .025), .002) == expected
    assert surface.inspect((1., 0), (.025, .025), .002) == "unverified"
