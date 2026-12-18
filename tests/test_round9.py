import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from experiments.goal_planning.depth_benchmark import frame
from experiments.goal_planning.surface_benchmark import run
from modules.perception.frame_export import write_frame


def test_footprint_evidence_cases():
    rows=list(run())
    assert len(rows)==9 and all(row["passed"] for row in rows)
    assert sum(row["new"]["status"]=="candidate" for row in rows)==4


def test_replay_cli_reads_bundle_and_binds_observation(tmp_path):
    depth,camera,_=frame()
    camera["observation_id"]="camera-42"
    write_frame(tmp_path,np.zeros((*depth.shape,3),dtype=np.uint8),depth,camera)
    objects=[]
    for color,x,y in (("red",-.21,-.12),("blue",-.10,-.08)):
        objects.append(dict(id=color,pose=dict(x=x,y=y),dimensions=dict(depth=.05,width=.05),
                            orientation=dict(x=0,y=0,z=0,w=1),attributes=dict(color=color,shape="cube"),
                            execution=dict(valid_destination=False)))
    path=tmp_path/"obs.json"
    observation=dict(quality=dict(status="READY",occluded_objects=[],observation_id="camera-42"),
                     objects=objects)
    intent=Path("evidence/round7/online.json").resolve()
    args=[sys.executable,"-X","utf8","-m","experiments.goal_planning.preview_rgbd",
          str(tmp_path/"camera-42.npz"),str(path),str(intent),"--surface-z","0",
          "--right-axis","y","--right-sign","1"]
    path.write_text(json.dumps(observation),encoding="utf8")
    assert json.loads(subprocess.check_output(args))["status"]=="blocked"
    objects[1]["pose"]["y"]=.02
    path.write_text(json.dumps(observation),encoding="utf8")
    assert json.loads(subprocess.check_output(args))["status"]=="candidate"
    observation["quality"]["observation_id"]="camera-43"
    path.write_text(json.dumps(observation),encoding="utf8")
    assert json.loads(subprocess.check_output(args))["status"]=="unverified"
