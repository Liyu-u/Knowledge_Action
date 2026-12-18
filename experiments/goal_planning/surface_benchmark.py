"""Compare bounds-only previews with same-frame footprint evidence."""
import json
from pathlib import Path

import numpy as np

from integration.experimental.depth_preview import preview_with_depth
from integration.experimental.relative_xy import preview
from .depth_benchmark import frame


def run():
    # Recorded DeepSeek output from round 6. Synthetic RGB-D figures model
    # candidates separately so historical scene IDs cannot leak into scoring.
    record=json.loads(Path("evidence/round6/results.json").read_bytes())[0]
    text=json.loads(Path("evidence/round6/cases.json").read_text(encoding="utf-8-sig"))[0]["text"]
    orient=dict(x=0,y=0,z=0,w=1)
    scene={
        "piece_01":dict(color="red",shape="cube",xy=[-.21,-.12],size=[.05,.05],orientation=orient,visible=True),
        "piece_02":dict(color="blue",shape="cube",xy=[-.10,-.08],size=[.05,.05],orientation=orient,visible=True),
    }
    old = preview(text,record["model"],scene,1,1,landing=dict(bounds=[[-.28,.28],[-.19,.19]],margin=.002))
    for kind, expected in (
        ("visible","candidate"),("rotated_camera","candidate"),("blind_spot","unverified"),
        ("untracked_high_surface","unverified"),("narrow_gap_in_depth","candidate"),
        ("different_observation","unverified"),("missing_border","unverified"),
        ("below_table","unverified"),("one_bad_pixel","candidate"),
    ):
        depth,camera,xy=frame(.37,(.045,.025)) if kind=="rotated_camera" else frame()
        camera["observation_id"]="camera-42" if kind!="different_observation" else "camera-41"
        x,y=old["xy"]
        near=(abs(xy[:,:,0]-x)<.058)&(abs(xy[:,:,1]-y)<.047)
        if kind=="blind_spot":
            depth[near]=np.nan
        if kind=="untracked_high_surface":
            depth[near]=.96
        if kind=="below_table":
            depth[near]=1.035
        if kind=="narrow_gap_in_depth":
            depth[(abs(xy[:,:,0]-(x+.025))<.006)&(abs(xy[:,:,1]-y)<.037)]=np.nan
        if kind=="one_bad_pixel":
            hits=np.argwhere((abs(xy[:,:,0]-(x+.024))<.004)&(abs(xy[:,:,1]-y)<.004))
            depth[tuple(hits[0])]=np.nan
        if kind=="missing_border":
            depth[xy[:,:,0]>.265]=np.nan
        result=preview_with_depth(text,record["model"],scene,1,1,observation_id="camera-42",
                                  depth=depth,camera=camera,surface_z=0,grid_m=.012,
                                  tolerance_m=.006,margin=.002)
        ok=result["status"]==expected
        if ok and expected=="candidate":
            np.testing.assert_allclose(result["xy"][1],y)
            if kind in ("narrow_gap_in_depth","one_bad_pixel"):
                ok=result["xy"][0]<x
            else:
                ok=result["xy"]==old["xy"]
        yield dict(id=kind,old=old,new=result,expected=expected,passed=bool(ok))


if __name__=="__main__":
    rows=list(run())
    directory=Path("evidence/round9")
    directory.mkdir(parents=True,exist_ok=True)
    (directory/"surface.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(sum(r["passed"] for r in rows),len(rows))
    print([r for r in rows if not r["passed"]])
