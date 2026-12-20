"""Check the depth evidence under a proposed footprint on the robot XY plane."""
import numpy as np

from .depth_table import measure_table


class SurfaceEvidence:
    def __init__(self, depth, camera, *, surface_z, grid_m, tolerance_m, continuous_ground=False):
        self.depth = np.asarray(depth, dtype=float)
        self.measurement = measure_table(self.depth,camera,surface_z=surface_z,
                                         grid_m=grid_m,plane_tolerance_m=tolerance_m,
                                         continuous_ground=continuous_ground)
        self.grid_m = grid_m
        self.surface_z = surface_z
        self.tolerance = tolerance_m
        self.fx,self.fy,self.cx,self.cy = (float(camera[key]) for key in ("fx","fy","cx","cy"))
        transform = np.asarray(camera["world_from_camera"],dtype=float)
        self.rotation, self.origin = transform[:3,:3],transform[:3,3]

    def inspect(self, center, half, margin):
        if self.measurement["status"] != "measured":
            return "unverified"
        # Project the complete footprint, expanded by the requested margin.
        cx,cy = center
        hx,hy = np.asarray(half)+margin
        world = np.array([[cx+x,cy+y,self.surface_z] for x in (-hx,hx) for y in (-hy,hy)])
        local = (world-self.origin) @ self.rotation
        axial = -local[:,2]
        if np.any(axial<=0):
            return "unverified"
        u = self.cx+self.fx*local[:,0]/axial
        v = self.cy-self.fy*local[:,1]/axial
        left,right = int(np.floor(min(u))),int(np.ceil(max(u)))
        top,bottom = int(np.floor(min(v))),int(np.ceil(max(v)))
        if left<0 or top<0 or right>=self.depth.shape[1] or bottom>=self.depth.shape[0]:
            return "unverified"
        # Invert each included pixel's ray. Restrict analysis to rays that
        # cross the footprint before comparing observed height.
        yy,xx = np.mgrid[top:bottom+1,left:right+1]
        rays = np.stack(((xx-self.cx)/self.fx,(self.cy-yy)/self.fy,-np.ones_like(xx)),axis=-1)
        direction = rays @ self.rotation.T
        with np.errstate(divide="ignore",invalid="ignore"):
            plane_depth = (self.surface_z-self.origin[2])/direction[...,2]
            projected = self.origin+direction*plane_depth[...,None]
        inside = ((abs(projected[...,0]-cx)<=hx)&(abs(projected[...,1]-cy)<=hy)&(plane_depth>0))
        if np.count_nonzero(inside)<9:
            return "unverified"
        observed = self.depth[top:bottom+1,left:right+1][inside]
        vertical = direction[...,2][inside]
        valid = np.isfinite(observed)&(observed>0)
        height = self.origin[2]+observed[valid]*vertical[valid]
        if np.any(height > self.surface_z+self.tolerance):
            return "occupied"
        if not np.all(valid) or np.any(height < self.surface_z-self.tolerance):
            return "unverified"
        return "clear"
