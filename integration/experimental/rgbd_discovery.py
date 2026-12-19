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
        lo, hi = np.min(blob, axis=0), np.max(blob, axis=0)
        regions.append(dict(id=f"region-{len(regions)}", color=color, pixel_count=len(group),
                            observed_bounds=np.column_stack((lo, hi)).tolist(),
                            observed_height_m=float(hi[2] - surface_z)))
    return dict(status="measured", observation_id=camera["observation_id"], candidates=regions)
