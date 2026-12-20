"""Verify the original relative goal against two post-action observations."""
from math import dist, isfinite


def bind_goal(candidate, labels, observation_id, task_id):
    """Keep the preview's chosen identities fixed for subsequent verification."""
    if candidate.get("status")!="candidate" or not observation_id or not task_id:
        raise ValueError("缺少验证通过的候选或任务编号")
    target,reference=(labels[candidate[key]] for key in ("target","reference"))
    if not target or not reference or target==reference:
        raise ValueError("目标与参照物身份不明确")
    return dict(target=target,reference=reference,observation_id=observation_id,
                task_id=task_id,relation=dict(candidate["relation"]))


def _objects(frame):
    quality = frame["quality"]
    hidden = quality["occluded_objects"]
    if (quality["status"] != "READY" or not quality["observation_id"]
            or not isinstance(hidden,list) or quality.get("severely_occluded_objects")):
        raise ValueError("观测质量不足")
    objects = {obj["id"]:obj for obj in frame["objects"]}
    if len(objects) != len(frame["objects"]):
        raise ValueError("物体编号不唯一")
    return objects,set(hidden)


def _geometry(item):
    pos = tuple(item["pose"][a] for a in ("x","y","z"))
    size = tuple(item["dimensions"][a] for a in ("depth","width","height"))
    q = item["orientation"]
    if (not all(isfinite(v) for v in (*pos,*size)) or min(size)<=0
            or abs(q["w"])!=1 or any(q[k]!=0 for k in ("x","y","z"))):
        raise ValueError("物体几何不可验证")
    return pos,size


def verify_relative(goal, before, after, settled, receipt, *, surface_z, gap_tolerance,
                    support_tolerance, stability_tolerance, incidental_tolerance, preserve=None):
    """The three observation timestamps are trusted capture metadata in one clock."""
    try:
        if (not all(isfinite(v) for v in (surface_z,gap_tolerance,support_tolerance,
                                          stability_tolerance,incidental_tolerance))
                or min(gap_tolerance,support_tolerance,stability_tolerance,incidental_tolerance)<=0):
            raise ValueError("未配置测量容差")
        target,reference=goal["target"],goal["reference"]
        axis,sign,gap=(goal["relation"][k] for k in ("axis","sign","gap_m"))
        if target==reference or axis not in (0,1) or sign not in (-1,1) or not isfinite(gap) or gap<0:
            raise ValueError("无效关系目标")
        execution=receipt["execution"]
        if execution["status"]!="SUCCEEDED" or execution["safety_events"]!=[]:
            return {"status":"failed","reason":"动作执行失败或发生安全事件"}
        if (execution["task_id"]!=goal["task_id"] or execution["provenance"]["run_id"]!=receipt["id"]
                or execution["provenance"]["backend"]!="isaac"
                or not any(s["action"]=="release" and s["status"]=="SUCCESS"
                           for s in execution["steps"])):
            raise ValueError("回执未与放置任务匹配")
        provenance = before["provenance"]
        frames=(before,after,settled)
        for key in ("world_id","worker_instance_id"):
            identity=provenance[key]
            if not identity or any(x["provenance"][key]!=identity for x in (*frames,execution)):
                raise ValueError("场景或执行实例不一致")
        clock=before["clock_domain"]
        if not clock or any(f["clock_domain"]!=clock or f["provenance"]["backend"]!="isaac_camera_rgbd"
                            for f in frames):
            raise ValueError("观测来源不一致")
        timestamps=[f["timestamp_ns"] for f in frames]
        if (not all(type(t) is int and t>=0 for t in timestamps)
                or not timestamps[0]<timestamps[1]<timestamps[2]
                or len({f["quality"]["observation_id"] for f in frames})!=3
                or before["quality"]["observation_id"]!=goal["observation_id"]):
            raise ValueError("缺少独立且有序的观测")
        initial,initial_hidden=_objects(before)
        first,first_hidden=_objects(after)
        final,final_hidden=_objects(settled)
        if initial.keys()!=first.keys() or initial.keys()!=final.keys():
            raise ValueError("物体身份集合发生变化")
        if target in initial_hidden or reference in initial_hidden or first_hidden or final_hidden:
            raise ValueError("相关位置或其他物体被遮挡")
        measured=[]
        for observed in (first,final):
            for key, obj in observed.items():
                pos,size=_geometry(obj)
                old_pos,old_size=_geometry(initial[key])
                if (initial[key]["category"]!=obj["category"]
                        or initial[key]["attributes"].get("color")!=obj["attributes"].get("color")
                        or dist(old_size,size)>incidental_tolerance):
                    raise ValueError("物体身份或尺寸发生变化")
                if key!=target and dist(old_pos,pos)>incidental_tolerance:
                    return {"status":"failed","reason":"其他物体或参照物发生移动"}
            for condition in ([preserve, goal] if preserve else [goal]):
                prefix = "第一步" if condition is preserve else ""
                relation = condition["relation"]
                axis, sign, gap = (relation[k] for k in ("axis", "sign", "gap_m"))
                a, sa = _geometry(observed[condition["target"]])
                b, sb = _geometry(observed[condition["reference"]])
                delta = (a[axis] - b[axis]) * sign
                edge_gap = delta - (sa[axis] + sb[axis]) / 2
                cross = 1 - axis
                if (delta <= 0 or abs(edge_gap-gap) > gap_tolerance
                        or abs(a[cross]-b[cross]) >= (sa[cross]+sb[cross])/2):
                    return dict(status="failed", reason=prefix+"实际方向或边缘间距不符合指令", gap_m=edge_gap)
                if abs(a[2]-sa[2]/2-surface_z) > support_tolerance:
                    return dict(status="failed", reason=prefix+"物体底面与桌面高度不符")
                if condition is goal:
                    measured.append(a)
        if dist(*measured)>stability_tolerance:
            return {"status":"failed","reason":"放置后的物体仍在移动"}
        return {"status":"verified","gap_m":edge_gap,"observations":[f["quality"]["observation_id"] for f in frames]}
    except (ValueError,KeyError,TypeError,IndexError,OverflowError) as exc:
        return {"status":"unverified","reason":str(exc)}
