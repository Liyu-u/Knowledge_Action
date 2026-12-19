from copy import deepcopy
import json
from pathlib import Path

import pytest

from experiments.goal_planning.depth_benchmark import frame
from types import SimpleNamespace

from integration.experimental.relative_job import run_relative_job


@pytest.mark.parametrize("case,status,calls", [
    ("ok","verified",["capture","plan","capture","execute","feedback"]),
    ("stale","unverified",["capture"]),
    ("no_planner","unverified",["capture","plan"]),
    ("partial","blocked",["capture","plan"]),
    ("collision","blocked",["capture","plan"]),
    ("stop","failed",["capture","plan","capture","execute"]),
    ("missing_feedback","unverified",["capture","plan","capture","execute","feedback"]),
    ("changed","unverified",["capture","plan","capture"]),
    ("reused","unverified",["capture","plan","capture"]),
    ("drift","failed",["capture","plan","capture","execute","feedback"]),
])
def test_relative_session(case,status,calls):
    depth,camera,_ = frame()
    camera["observation_id"] = "frame-0" if case=="stale" else "frame-1"
    provenance = dict(backend="isaac_camera_rgbd",world_id="world",worker_instance_id="worker")
    before = dict(quality=dict(status="READY",observation_id="frame-1",occluded_objects=[]),
                  provenance=provenance,clock_domain="test",timestamp_ns=1,objects=[])
    for color,x,y in (("red",-.21,-.12),("blue",-.10,.02)):
        before["objects"].append(dict(id=color,category="cube",attributes=dict(color=color,shape="cube"),
             pose=dict(x=x,y=y,z=.025), dimensions=dict(depth=.05,width=.05,height=.05),
             orientation=dict(x=0,y=0,z=0,w=1),
             execution=dict(valid_destination=False,movable=True,graspable=True)))
    visited=[]
    class Session:
        def capture_rgbd(self):
            visited.append("capture")
            if visited == ["capture"] or case=="reused":
                return dict(observation=before,depth=depth,camera=camera)
            latest=deepcopy(before)
            latest["timestamp_ns"]=2
            latest["quality"]["observation_id"]="frame-2"
            if case=="changed":
                latest["objects"][1]["pose"]["x"]+=.01
            return dict(observation=latest,depth=depth,camera=dict(camera,observation_id="frame-2"))

        def plan_full_trajectory(self, prepared):
            visited.append("plan")
            self.prepared=prepared
            if case=="no_planner":
                return None
            phases="approach grasp lift transfer lower release retreat".split()
            self.trajectory=dict(phases=phases[:-1] if case=="partial" else phases,
                collision_free=case!="collision",reachable=True,task_id=prepared["task"]["task_id"],
                observation_id="frame-1")
            return self.trajectory

        def execute_checked_trajectory(self, trajectory):
            visited.append("execute")
            assert trajectory is self.trajectory
            return dict(id="run",execution=dict(task_id=trajectory["task_id"],
                provenance=dict(provenance,backend="isaac",run_id="run"),
                status="SAFE_STOP" if case=="stop" else "SUCCEEDED",
                safety_events=[],steps=[dict(action="release",status="SUCCESS")]))

        def capture_after_release(self, receipt):
            visited.append("feedback")
            if case=="missing_feedback":
                raise TimeoutError
            frames=[]
            for i in (3,4):
                obs=deepcopy(before)
                obs.update(timestamp_ns=i)
                obs["quality"]["observation_id"]=f"frame-{i}"
                obs["objects"][0]["pose"]=dict(self.prepared["support"]["pose"])
                if case=="drift" and i==4:
                    obs["objects"][0]["pose"]["x"]+=.008
                frames.append(obs)
            return frames

    record=json.loads(Path("evidence/round7/online.json").read_bytes())
    class ModelBridge:
        def __init__(self):
            self.calls = 0

        def request(self, op):
            assert op == "models"
            return {"intent": "test"}

        def create(self, **kwargs):
            self.calls += 1
            assert kwargs["messages"][-1]["content"] == record["instruction"]
            choice = SimpleNamespace(finish_reason="stop",
                                     message=SimpleNamespace(content=json.dumps(record["model"])))
            return SimpleNamespace(choices=[choice], id="test-model-request")

    bridge = ModelBridge()
    job = dict(job_type="ISAAC_RELATIVE", run_id="run", instruction=record["instruction"])
    result=run_relative_job(job,Session(),bridge,
        dict(axis=1,right_sign=1,surface_z=0,grid_m=.012,tolerance_m=.006,margin=.002),
        dict(gap_tolerance=.005,support_tolerance=.005,stability_tolerance=.003,incidental_tolerance=.008))
    assert result["id"] == "run" and result["model_request_id"] == "test-model-request"
    assert bridge.calls == 1
    assert result["status"]==status
    assert visited==calls
