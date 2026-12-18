"""Acceptance fixtures for verifying a relative placement after execution."""
from copy import deepcopy
import json
from pathlib import Path

from integration.experimental.relative_feedback import bind_goal, verify_relative


def run():
    provenance=dict(backend="isaac_camera_rgbd",world_id="world-acceptance",worker_instance_id="worker-1")
    def obj(key,x,y):
        return dict(id=key,category="block",attributes={"color":key},
                    pose=dict(x=x,y=y,z=.025),dimensions=dict(depth=.05,width=.05,height=.05),
                    orientation=dict(x=0,y=0,z=0,w=1))
    def frame(timestamp,y):
        return dict(clock_domain="test_sensor",timestamp_ns=timestamp,provenance=deepcopy(provenance),
                    quality=dict(status="READY",observation_id=f"frame-{timestamp}",occluded_objects=[]),
                    objects=[obj("red",0,y),obj("blue",0,.1),obj("green",.15,.1)])
    candidate=dict(status="candidate",target="instance_8",reference="instance_5",
                   relation=dict(axis=1,sign=1,gap_m=.02))
    goal=bind_goal(candidate,{"instance_8":"red","instance_5":"blue"},"frame-1","task-1")
    for kind,expected in (
        ("correct","verified"),("wrong_side","failed"),("wrong_gap","failed"),
        ("drift","failed"),("object_disturbed","failed"),("reference_moved","failed"),
        ("floating","failed"),("stale","unverified"),("other_world","unverified"),
        ("occluded","unverified"),("wrong_receipt","unverified"),("no_release","unverified"),
        ("safe_stop","failed"),("identity_change","unverified"),("different_clock","unverified"),
    ):
        before,after,settled=frame(1,-.1),frame(2,.17),frame(3,.17)
        receipt=dict(id="run-a",execution=dict(status="SUCCEEDED",safety_events=[],
            task_id="task-1",provenance=dict(provenance,backend="isaac",run_id="run-a"),
            steps=[dict(action="release",status="SUCCESS")]))
        if kind in ("wrong_side","wrong_gap","drift","floating"):
            key,val={"wrong_side":("y",.03),"wrong_gap":("y",.19),"drift":("x",.008),
                     "floating":("z",.055)}[kind]
            settled["objects"][0]["pose"][key]=val
        if kind in ("object_disturbed","reference_moved"):
            settled["objects"][2 if kind=="object_disturbed" else 1]["pose"]["x"]+=.03
        if kind=="stale":
            settled=after
        if kind=="other_world":
            settled["provenance"]["world_id"]="different"
        if kind=="occluded":
            settled["quality"]["occluded_objects"]=["red"]
        if kind=="wrong_receipt":
            receipt["execution"]["task_id"]="task-2"
        if kind=="no_release":
            receipt["execution"]["steps"]=[]
        if kind=="safe_stop":
            receipt["execution"]["status"]="SAFE_STOP"
        if kind=="identity_change":
            settled["objects"][0]["attributes"]["color"]="white"
        if kind=="different_clock":
            settled["clock_domain"]="other"
        result=verify_relative(goal,before,after,settled,receipt,surface_z=0,gap_tolerance=.005,
                               support_tolerance=.005,stability_tolerance=.003,incidental_tolerance=.008)
        yield dict(id=kind,expected=expected,result=result,passed=result["status"]==expected)


if __name__=="__main__":
    rows=list(run())
    path=Path("evidence/round10")
    path.mkdir(parents=True,exist_ok=True)
    (path/"feedback.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(sum(row["passed"] for row in rows),len(rows))
    print([row for row in rows if not row["passed"]])
