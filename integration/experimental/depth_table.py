"""Measure a rectangular tabletop from an Isaac axial-depth frame."""
import numpy as np

from modules.perception.isaac_camera import _world_points


def measure_table(depth, camera, *, surface_z, grid_m, plane_tolerance_m, continuous_ground=False):
    """Return conservative XY bounds when all four edge transitions are visible.

    surface_z is the independently calibrated height in robot coordinates.
    The result describes support geometry, without claiming free space.
    """
    depth = np.asarray(depth, dtype=float)
    if depth.ndim != 2 or min(depth.shape) < 8:
        raise ValueError("无效深度画面")
    if not np.isfinite([surface_z,grid_m,plane_tolerance_m]).all() or not (
            .002 <= grid_m <= .05 and 0 < plane_tolerance_m < .04):
        raise ValueError("无效测量参数")
    if camera.get("depth_type") != "distance_to_image_plane" or camera.get("depth_unit") != "m":
        raise ValueError("深度必须为以米计的光轴距离")
    intrinsics = np.asarray([camera[k] for k in ("fx","fy","cx","cy")], dtype=float)
    transform = np.asarray(camera["world_from_camera"], dtype=float)
    if (not np.isfinite(intrinsics).all() or min(intrinsics[:2]) <= 0
            or not (0 <= intrinsics[2] < depth.shape[1] and 0 <= intrinsics[3] < depth.shape[0])
            or transform.shape != (4,4) or not np.isfinite(transform).all()
            or not np.allclose(transform[3], [0,0,0,1])
            or not np.allclose(transform[:3,:3].T @ transform[:3,:3],np.eye(3),atol=1e-4)
            or not np.isclose(np.linalg.det(transform[:3,:3]),1,atol=1e-4)):
        raise ValueError("相机标定不可用")
    points,_ = _world_points(np.isfinite(depth) & (depth>0),depth,camera)
    planar = points[abs(points[:,2]-surface_z) <= plane_tolerance_m,:2]
    lower_hits = points[points[:,2] < surface_z-2*plane_tolerance_m]
    camera_origin = transform[:3,3]
    if camera_origin[2] <= surface_z:
        return {"status":"unverified","reason":"相机位于支撑平面下方"}
    fraction = (surface_z-camera_origin[2]) / (lower_hits[:,2]-camera_origin[2])
    below = camera_origin[:2] + fraction[:,None]*(lower_hits[:,:2]-camera_origin[:2])
    # A confirmed Isaac ground plane has no physical edge. Restrict search
    # to the camera's measured plane envelope. SurfaceEvidence must still
    # verify every proposed footprint, including the margin, pixel by pixel.
    if continuous_ground is True and len(planar) >= 100:
        low, high = np.quantile(planar, [.005, .995], axis=0)
        if np.all(high-low > 10*grid_m):
            bounds = np.column_stack((low+2*grid_m, high-2*grid_m))
            return dict(status="measured", bounds=bounds.tolist(), surface_z=surface_z,
                        plane_points=len(planar), scope="visible_ground_only")
    if len(planar)<100 or len(below)<100:
        return {"status":"unverified","reason":"支撑平面或边缘外证据不足"}

    # Robust envelopes limit isolated depth spikes. Require evidence both
    # inside and outside each edge across most of its length.
    minimum, maximum = np.quantile(planar,[.005,.995],axis=0)
    if np.any(maximum-minimum < 10*grid_m):
        return {"status":"unverified","reason":"有效平面范围过小"}
    for axis in (0,1):
        cross = 1-axis
        bins = np.linspace(minimum[cross],maximum[cross],11)
        for edge,sign in ((minimum[axis],-1),(maximum[axis],1)):
            inner = (planar[:,axis]-edge)*sign
            outer = (below[:,axis]-edge)*sign
            near = planar[(inner>=-2*grid_m)&(inner<=grid_m),cross]
            outside = below[(outer>=0)&(outer<=4*grid_m),cross]
            covered = (np.histogram(near,bins)[0]>0)&(np.histogram(outside,bins)[0]>0)
            if np.count_nonzero(covered)<8:
                return {"status":"unverified","reason":"桌面边缘缺少连续观测",
                        "edge_axis":axis,"edge_side":sign}
    bounds = np.column_stack((minimum+2*grid_m,maximum-2*grid_m))
    return {"status":"measured","bounds":bounds.tolist(),"surface_z":surface_z,
            "plane_points":len(planar),"edge_inset_m":2*grid_m}
