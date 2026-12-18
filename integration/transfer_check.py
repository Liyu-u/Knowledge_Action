"""Phone-side preflight for direct RGB-D tabletop transfers, including retries."""
from math import isfinite, hypot


def _number(value):
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError("invalid measurement")
    return value


def _box(item):
    pose, size = item["pose"], item["dimensions"]
    xy = tuple(_number(pose[k]) for k in ("x", "y"))
    dims = tuple(_number(size[k]) for k in ("depth", "width"))
    if min(dims) <= 0:
        raise ValueError("invalid dimensions")
    q = item["orientation"]
    if any(_number(q[k]) != 0 for k in ("x", "y", "z")) or abs(_number(q["w"])) != 1:
        # Bound unknown rotation conservatively in three dimensions.
        height = _number(size["height"])
        if height <= 0:
            raise ValueError("invalid height")
        dims = (hypot(*dims, height),) * 2
    return xy, dims


def check_transfer(perception, task, strategy):
    if (perception.get("provenance", {}).get("backend") != "isaac_camera_rgbd"
            or task.get("action") != "pick_and_place"):
        return
    try:
        _check(perception, task, strategy)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("RGBD_INVALID：落点观测不完整，请重新观测") from exc


def _check(p, task, strategy):
    target, = task["target_ids"]
    dest = task["destination_id"]
    objects = {o["id"]: o for o in p["objects"]}
    if len(objects) != len(p["objects"]):
        raise ValueError("RGBD_INVALID：物体编号重复")
    quality = p["quality"]
    if quality["status"] != "READY" or quality.get("severely_occluded_objects", []):
        raise ValueError("RGBD_INVALID：观测未就绪或有严重遮挡")
    block, zone = objects[target], objects[dest]
    if (not block["execution"]["movable"] or not block["execution"]["graspable"]
            or not zone["execution"]["valid_destination"] or target in quality["occluded_objects"]):
        raise ValueError("RGBD_INVALID：目标不可抓取、被遮挡或区域不可用")
    for step in strategy["steps"]:
        if step["action"] == "move_to_target":
            args = step["arguments"]
            if args["destination_id"] != dest or args.get("placement_mode", "direct") != "direct":
                raise ValueError("RGBD_INVALID：实际放置方式或目标与任务不符")
    center, capacity = _box(zone)
    if any(zone["orientation"][k] != 0 for k in ("x", "y", "z")):
        raise ValueError("RGBD_INVALID：暂不支持旋转区域")
    _, footprint = _box(block)
    if any(w > v for w, v in zip(footprint, capacity)):
        raise ValueError("DEST_TOO_SMALL：目标区域无法容纳物体")
    for key, item in objects.items():
        if key == target or item["execution"]["valid_destination"]:
            continue
        pos, dims = _box(item)
        if all(2 * abs(x - y) <= w + v for x,y,w,v in zip(pos,center,dims,footprint)):
            raise ValueError(f"DEST_OCCUPIED：{dest} 中心落点与 {key} 重叠，请更换区域或先移开物体")
