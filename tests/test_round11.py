import json
from pathlib import Path

import numpy as np
import pytest

from experiments.goal_planning.depth_benchmark import frame
from integration.experimental.relative_execution import (
    execute_relative_locally, prepare_relative, simulate_relative,
)


@pytest.mark.parametrize("case,expected", [
    ("good","simulated"), ("stale","unverified"), ("grasp","failed"),
    ("immovable","blocked"), ("blind","unverified"),
    ("changed_after_planning","unverified"),
])
def test_relative_execution(case, expected):
    depth,camera,xy = frame()
    camera["observation_id"] = "frame-1" if case!="stale" else "frame-2"
    if case=="blind":
        depth[(abs(xy[:,:,0]+.10)<.08)&(abs(xy[:,:,1]+.07)<.06)] = np.nan
    objects = []
    for color,x,y in (("red",-.21,-.12),("blue",-.10,.02)):
        objects.append(dict(id=color,pose=dict(x=x,y=y,z=.025),
                            dimensions=dict(depth=.05,width=.05,height=.05),
                            orientation=dict(x=0,y=0,z=0,w=1),
                            attributes=dict(color=color,shape="cube"),
                            execution=dict(valid_destination=False,movable=case!="immovable",graspable=True)))
    observation = dict(quality=dict(status="READY",occluded_objects=[],observation_id="frame-1"),
                       objects=objects)
    instruction = json.loads(Path("evidence/round7/online.json").read_bytes())
    calibration = dict(axis=1,right_sign=1,depth=depth,camera=camera,surface_z=0,
                       grid_m=.012,tolerance_m=.006,margin=.002)
    args = (instruction["instruction"],instruction["model"],observation)
    if case == "changed_after_planning":
        prepared = prepare_relative(*args, **calibration)
        assert prepared["status"] == "ready"
        objects[1]["pose"]["y"] += .01
        result = execute_relative_locally(prepared, observation)
    else:
        result = simulate_relative(*args, **calibration,
                                   failures={"grasp":2} if case=="grasp" else None)
    assert result["status"] == expected
    if case=="good":
        assert result["placed"] == pytest.approx(dict(x=-.10,y=-.07,z=.025))
    elif case=="grasp":
        assert result["receipt"]["status"] == "SAFE_STOP"
    else:
        assert "receipt" not in result
