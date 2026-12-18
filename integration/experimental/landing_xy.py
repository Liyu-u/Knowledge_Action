"""Read-only flat tabletop landing checks for an explicit edge-to-edge gap."""
from math import isfinite
from .relative_xy import propose


def _half_size(item, *, obstacle=False):
    size = item["size"]
    if len(size) != 2 or not all(isfinite(v) and v > 0 for v in size):
        raise ValueError("无效物体尺寸")
    q = item["orientation"]
    if abs(q["w"]) == 1 and all(q[k] == 0 for k in ("x","y","z")):
        return tuple(v/2 for v in size)
    if not obstacle:
        raise ValueError("待放置物体或参照物的朝向未验证")
    raise ValueError("障碍物的投影范围未验证")


def assess_landing(scene, target, reference, axis, sign, gap, *, bounds, margin, surface=None):
    """Return a geometric candidate. Bounds must be independently measured."""
    if bounds is None:
        return {"status":"unverified","reason":"缺少桌面边界"}
    try:
        if axis not in (0,1) or sign not in (-1,1) or not isfinite(margin) or margin < 0:
            raise ValueError("无效方向或间隙")
        if target == reference:
            raise ValueError("目标与参照物相同")
        if len(bounds) != 2 or any(len(span)!=2 or not all(map(isfinite,span))
                                   or span[0]>=span[1] for span in bounds):
            raise ValueError("桌面边界无效")
        if any(not item["visible"] for item in scene.values()):
            return {"status":"unverified","reason":"存在位置未验证的遮挡物"}
        if any(len(item["xy"])!=2 or not all(map(isfinite,item["xy"])) for item in scene.values()):
            raise ValueError("无效物体位置")
        obj, ref = scene[target], scene[reference]
        half, ref_half = _half_size(obj), _half_size(ref)
        if gap < margin:
            return {"status":"blocked","reason":"指定间隙小于预留距离"}
        point = propose(obj,ref,axis,sign,gap)
        cross = 1-axis
        # Keep the box projections overlapping along the perpendicular axis.
        lateral = half[cross] + ref_half[cross]
        low = max(bounds[cross][0]+half[cross]+margin, point[cross]-lateral/2)
        high = min(bounds[cross][1]-half[cross]-margin, point[cross]+lateral/2)
        if (low>high or point[axis]-half[axis]-margin<bounds[axis][0]
                or point[axis]+half[axis]+margin>bounds[axis][1]):
            return {"status":"blocked","reason":"指定方向或间距超出桌面"}
        intervals = [(low, high)]
        for key,item in scene.items():
            if key in (target, reference):
                continue
            obstacle = _half_size(item, obstacle=True)
            if abs(point[axis]-item["xy"][axis]) >= half[axis]+obstacle[axis]+margin:
                continue
            ext = half[cross]+obstacle[cross]+margin
            # Use a list of intervals since removing one forbidden range can
            # split the remaining space into two valid choices.
            forbidden = (item["xy"][cross]-ext, item["xy"][cross]+ext)
            intervals = _subtract(intervals, forbidden)
        if not intervals:
            return {"status":"blocked","reason":"指定落点周围空间不足"}
        center = point[cross]
        candidates = {min(max(center,a),b) for a,b in intervals}
        if surface is not None:
            from math import ceil
            for a,b in intervals:
                steps = max(1,ceil((b-a)/(surface.grid_m/2)))
                candidates.update(a+(b-a)*i/steps for i in range(steps+1))
        for value in sorted(candidates,key=lambda v:(abs(v-center),v)):
            point[cross] = value
            if surface is None or surface.inspect(point,half,margin) == "clear":
                return {"status":"candidate","xy":point,"lateral_shift":abs(value-center)}
        return {"status":"unverified","reason":"候选落点缺少连续可见的桌面证据"}
    except (ValueError, TypeError, KeyError, IndexError):
        return {"status":"unverified","reason":"观测或几何信息不完整"}


def _subtract(intervals, forbidden):
    start,end = forbidden
    remaining = []
    for left,right in intervals:
        if start >= right or end <= left:
            remaining.append((left,right))
        else:
            if left <= start:
                remaining.append((left,start))
            if end <= right:
                remaining.append((end,right))
    return remaining
