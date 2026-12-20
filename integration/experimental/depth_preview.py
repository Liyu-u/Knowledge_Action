"""Bind a relative-placement preview to matching RGB-D observation evidence."""
from .relative_xy import preview
from .surface_evidence import SurfaceEvidence


def preview_with_depth(text, model, scene, axis, right_sign, *, observation_id, depth,
                       camera, surface_z, grid_m, tolerance_m, margin, front_sign=None, continuous_ground=False):
    if not observation_id or camera.get("observation_id") != observation_id:
        return {"status":"unverified","reason":"物体列表和深度观测编号不一致"}
    try:
        surface = SurfaceEvidence(depth,camera,surface_z=surface_z,grid_m=grid_m,
                                  tolerance_m=tolerance_m, continuous_ground=continuous_ground)
    except (ValueError,KeyError,TypeError,OverflowError):
        return {"status":"unverified","reason":"深度或相机标定无效"}
    bounds=surface.measurement.get("bounds")
    if bounds is None:
        return surface.measurement
    return preview(text,model,scene,axis,right_sign,front_sign=front_sign,
                   landing=dict(bounds=bounds,margin=margin,surface=surface))
