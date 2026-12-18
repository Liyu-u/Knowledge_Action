"""Reproducible rendered-depth fixtures with numerical ground truth."""
import json
from pathlib import Path
import numpy as np

from integration.experimental.depth_table import measure_table


def frame(angle=0, offset=(0,0)):
    c,s = np.cos(angle),np.sin(angle)
    transform=np.array([[c,-s,0,offset[0]],[s,c,0,offset[1]],[0,0,1,1],[0,0,0,1]])
    camera=dict(fx=145,fy=145,cx=119.5,cy=119.5,world_from_camera=transform.tolist(),
                depth_type="distance_to_image_plane",depth_unit="m")
    rows,cols=np.indices((240,240))
    rays=np.stack(((cols-camera["cx"])/145,(camera["cy"]-rows)/145),axis=-1)
    xy=rays @ transform[:2,:2].T + transform[:2,3]
    table=(abs(xy[:,:,0])<.30)&(abs(xy[:,:,1])<.21)
    return np.where(table,1.,1.20),camera,xy


def run():
    for name, expected in (
        ("aligned","measured"),("yaw_translation","measured"),
        ("center_occluded","measured"),("missing_edge","unverified"),
        ("no_lower_surface","unverified"),("wrong_height","unverified"),
        ("clipped_by_camera","unverified"),("invalid_rotation","invalid"),
        ("wrong_depth_type","invalid"),("wrong_unit","invalid"),
    ):
        angle, offset = (.37,(.045,.025)) if name=="yaw_translation" else (0,(0,0))
        if name=="clipped_by_camera":
            offset=(.65,0)
        depth,camera,xy=frame(angle,offset)
        if name=="center_occluded":
            depth[(abs(xy[:,:,0])<.08)&(abs(xy[:,:,1])<.06)] = .95
        if name=="missing_edge":
            depth[xy[:,:,0]>.265]=np.nan
        if name=="no_lower_surface":
            depth[depth>1]=np.nan
        if name=="invalid_rotation":
            camera["world_from_camera"][0][0]=1.1
        if name=="wrong_depth_type":
            camera["depth_type"]="distance_to_camera"
        if name=="wrong_unit":
            camera["depth_unit"]="mm"
        try:
            result=measure_table(depth,camera,surface_z=.06 if name=="wrong_height" else 0,
                                 grid_m=.012,plane_tolerance_m=.006)
        except ValueError as exc:
            result=dict(status="invalid",reason=str(exc))
        passed=result["status"]==expected
        if passed and expected=="measured":
            truth=np.array([[-.30,.30],[-.21,.21]])
            estimate=np.array(result["bounds"])
            error=abs(estimate-truth)
            result["max_boundary_inset_m"]=float(error.max())
            passed=bool((error<.04).all() and (estimate[:,0]>truth[:,0]).all()
                        and (estimate[:,1]<truth[:,1]).all())
        yield dict(id=name,result=result,expected=expected,passed=passed)


if __name__=="__main__":
    rows=list(run())
    path=Path("evidence/round8")
    path.mkdir(parents=True,exist_ok=True)
    (path/"depth.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(sum(r["passed"] for r in rows),len(rows))
    print([r for r in rows if not r["passed"]])
