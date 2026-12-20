"""Discover visible tabletop regions using calibrated RGB-D pixels."""

import numpy as np

from modules.perception.isaac_camera import _color_name, _world_points
from .depth_table import measure_table


def discover_objects(rgb, depth, camera, *, surface_z, grid_m, tolerance_m):
    """Return frame-local candidates. Geometry describes visible points only."""
    image = np.asarray(rgb)
    depth = np.asarray(depth, dtype=float)
    if image.ndim != 3 or image.shape[:2] != depth.shape or image.shape[2] not in (3, 4):
        raise ValueError("彩色图与深度图未配准")
    if not camera.get("observation_id"):
        raise ValueError("缺少观测编号")
    surface = measure_table(depth, camera, surface_z=surface_z, grid_m=grid_m,
                            plane_tolerance_m=tolerance_m)
    if surface["status"] != "measured":
        return dict(surface, candidates=[])

    valid = np.isfinite(depth) & (depth > 0)
    points, pixels = _world_points(valid, depth, camera)
    bounds = np.asarray(surface["bounds"])
    above = points[:, 2] > surface_z + 2 * tolerance_m
    on_table = np.all((points[:, :2] > bounds[:, 0]) & (points[:, :2] < bounds[:, 1]), axis=1)
    points, pixels = points[above & on_table], pixels[above & on_table]
    lookup = np.full(depth.shape, -1, dtype=int)
    lookup[tuple(pixels.T)] = np.arange(len(pixels))
    regions = []
    for row, col in pixels:
        if lookup[row, col] < 0:
            continue
        group = [lookup[row, col]]
        lookup[row, col] = -1
        stack = [(row, col)]
        while stack:
            i, j = stack.pop()
            for ni, nj in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
                if 0 <= ni < depth.shape[0] and 0 <= nj < depth.shape[1] and lookup[ni, nj] >= 0:
                    group.append(lookup[ni, nj])
                    lookup[ni, nj] = -1
                    stack.append((ni, nj))
        if len(group) < 12:
            continue
        blob = points[group]
        mask = np.zeros(depth.shape, dtype=bool)
        mask[tuple(pixels[group].T)] = True
        color, _ = _color_name(image, mask, "unknown", camera.get("rgb_channel_order", "rgb"))
        if color == "unknown" and image.dtype == np.uint8:
            median = np.median(image[mask, :3], axis=0)
            if min(median) >= 190 and np.ptp(median) <= 25:
                color = "white"
        lo, hi = np.min(blob, axis=0), np.max(blob, axis=0)
        regions.append(dict(id=f"region-{len(regions)}", color=color, pixel_count=len(group),
                            observed_bounds=np.column_stack((lo, hi)).tolist(),
                            observed_height_m=float(hi[2] - surface_z)))
    return dict(status="measured", observation_id=camera["observation_id"], candidates=regions)

def track_regions(previous, current, *, max_motion_m, size_tolerance_m):
    """Carry identities only across unique, bidirectional 3D associations."""
    if (previous["status"] != "measured" or current["status"] != "measured"
            or previous["observation_id"] == current["observation_id"]
            or not np.isfinite([max_motion_m, size_tolerance_m]).all()
            or min(max_motion_m, size_tolerance_m) <= 0):
        raise ValueError("需要不同的有效观测和已标定的跟踪范围")

    def compatible(old, new):
        if old["color"] != new["color"]:
            return False
        a, b = (np.asarray(item["observed_bounds"]) for item in (old, new))
        return (np.linalg.norm(a.mean(axis=1) - b.mean(axis=1)) <= max_motion_m
                and np.max(abs(np.diff(a, axis=1) - np.diff(b, axis=1))) <= size_tolerance_m)

    candidates = [dict(item) for item in current["candidates"]]
    old_regions = previous["candidates"]
    for item in candidates:
        matches = [old for old in old_regions if compatible(old, item)]
        if len(matches) != 1 or sum(compatible(matches[0], new) for new in candidates) != 1:
            return dict(status="unverified", reason="目标出现、丢失或身份不唯一", dispatch_allowed=False)
        item["id"] = matches[0]["id"]
    if len(candidates) != len(old_regions):
        return dict(status="unverified", reason="目标数量发生变化", dispatch_allowed=False)
    return dict(current, candidates=candidates)


def preview_discovered_objects(text, model, rgb, depth, camera, *, axis, right_sign,
                               surface_z, grid_m, tolerance_m, margin, front_sign=None, max_opening_m=None,
                               previous=None, tracking=None):
    """Read-only anonymous placement proposal based on visible RGB-D extents."""
    from .depth_preview import preview_with_depth

    result = discover_objects(rgb, depth, camera, surface_z=surface_z, grid_m=grid_m,
                              tolerance_m=tolerance_m)
    if result["status"] != "measured":
        return dict(result, dispatch_allowed=False)
    if previous is not None:
        if not tracking:
            return dict(status="unverified", reason="缺少跟踪范围", dispatch_allowed=False)
        result = track_regions(previous, result, **tracking)
        if result["status"] != "measured":
            return result
    scene = {}
    for region in result["candidates"]:
        bounds = region["observed_bounds"][:2]
        scene[region["id"]] = dict(
            xy=[(lo + hi) / 2 for lo, hi in bounds],
            size=[hi - lo for lo, hi in bounds], color=region["color"],
            shape="unknown", visible=True, orientation=dict(x=0, y=0, z=0, w=1))
    proposal = preview_with_depth(text, model, scene, axis, right_sign,
                                  observation_id=result["observation_id"], depth=depth,
                                  camera=camera, surface_z=surface_z, grid_m=grid_m,
                                  tolerance_m=tolerance_m, margin=margin, front_sign=front_sign)
    if proposal["status"] == "candidate":
        from .relative_execution import grasp_candidate

        region = next(r for r in result["candidates"] if r["id"] == proposal["target"])
        target = scene[region["id"]]
        grasp = grasp_candidate(target["size"], region["observed_height_m"], margin, max_opening_m)
        if grasp is None:
            return dict(status="blocked", reason="候选开度超过夹爪范围", dispatch_allowed=False)
        proposal["grasp"] = dict(grasp, xy=target["xy"])
    return dict(proposal, dispatch_allowed=False, regions=result["candidates"])
