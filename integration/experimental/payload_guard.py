"""Additional carried-object envelope check for the isolated stable Franka controller."""
from math import dist, isfinite
from .relative_feedback import _geometry, _objects


def check_route(scene, fresh, goal, now):
    if (now["status"] != "candidate" or now["render_ns"] <= goal["render_ns"]
            or any(goal[k] != now[k] for k in ("target", "reference", "relation", "request_id"))
            or dist(goal["xy"], now["xy"]) > .002
            or scene["quality"]["observation_id"] == fresh["quality"]["observation_id"]):
        raise ValueError("Changed goal or stale capture")
    first, hidden = _objects(scene)
    objects, obscured = _objects(fresh)
    if first.keys() != objects.keys():
        raise ValueError("Object set changed")
    target = now["target"]
    source, size = _geometry(objects[target])
    if not all(objects[target]["execution"].get(k) is True for k in ("movable", "graspable")):
        raise ValueError("Target cannot be grasped")
    end = (*now["xy"], size[2]/2)
    if len(end) != 3 or not all(map(isfinite, end)) or max(size[:2])+.004 > .08:
        raise ValueError("Invalid destination or gripper aperture")
    # Stable driver grasps with its tool 10 cm above the object's center.
    travel = .20 - .10
    if max(source[2], end[2]) >= travel:
        raise ValueError("Insufficient lift")
    for key, item in objects.items():
        if item["execution"].get("valid_destination") is True:
            continue
        pos, dims = _geometry(item)
        old, old_dims = _geometry(first[key])
        if key in hidden | obscured or dist(pos, old) > .002 or dist(dims, old_dims) > .002:
            raise ValueError("Unstable object "+key)
        if key == target:
            continue
        # Conservative AABBs cover the entire vertical and horizontal legs.
        for a, b in ((source, (*source[:2], travel)), ((*source[:2], travel), (*end[:2], travel)),
                     ((*end[:2], travel), end)):
            if all(min(x,y)-(u+v)/2-.004 <= z <= max(x,y)+(u+v)/2+.004
                   for x,y,z,u,v in zip(a,b,pos,size,dims)):
                raise ValueError("Payload route obstructed by "+key)
    return dict(zip("xyz", end))


class ControlledLowering:
    """Optional stable Isaac backend mixin. Keep all original release checks."""
    precision = False

    def _release(self, arguments):
        if not self._held_id or not self._target_id or self._driver is None:
            return super()._release(arguments)
        pose = dict(self._placement_pose)
        try:
            hand = self._driver.read_end_effector_pose()
            held = self._driver.read_object_pose(self._held_id)
            _, size = _geometry(self._objects[self._held_id])
            self.telemetry.update(hand=hand, held=held)
            pose = checked_lowering(self._driver, self._held_id, hand, held, pose, size,
                                    clearance=.015 if self.precision else .025)
        except Exception as exc:
            return self._safety_failure("release", "PAYLOAD_UNVERIFIED", 0, str(exc))
        self.telemetry["command"] = pose
        if self.precision:
            previous = self._driver.POSITION_TOLERANCE_M
            try:
                self._driver.POSITION_TOLERANCE_M = min(previous, .002)
                motion = self._guarded_move_to(pose, "release", ignore_object_ids=(self._held_id,))
            finally:
                self._driver.POSITION_TOLERANCE_M = previous
        else:
            motion = self._guarded_move_to(pose, "release", ignore_object_ids=(self._held_id,))
        self.telemetry["status"] = motion["status"]
        if motion["status"] != "SUCCESS":
            return motion
        self._eef_pose = dict(motion["pose"])
        self.telemetry["actual"] = self._eef_pose
        if self.precision:
            try:
                # Let residual horizontal motion decay under the closed grip.
                for _ in range(12):
                    self._driver._app.update()
                held = self._driver.read_object_pose(self._held_id)
                self.telemetry["before_open"] = held
                residual = dist([held[k] for k in "xy"], [self._placement_pose[k] for k in "xy"])
                if (not 0 <= residual <= .008
                        or not .005 <= held["z"] - self._placement_pose["z"] <= .04):
                    raise ValueError("Payload outside release window")
            except Exception as exc:
                return self._safety_failure("release", "PAYLOAD_UNVERIFIED", 0, str(exc))
        released = super()._release(arguments)
        released["duration_ms"] += motion["duration_ms"]
        return released

def checked_lowering(driver, key, hand, held, destination, size, *, clearance=.025):
    """Sweep eight enclosing subvolumes along the measured payload center path."""
    from math import ceil, hypot
    point = lambda p: tuple(p[k] for k in "xyz")
    start = point(held)
    tool = point(hand)
    end = (*point(destination)[:2], destination["z"] + clearance)
    offset = [a-b for a,b in zip(tool, start)]
    if (not all(map(isfinite, (*start, *tool, *end, *size))) or min(size) <= 0
            or not .085 <= offset[2] <= .12 or hypot(*offset[:2]) > .012
            or not .01 < start[2]-end[2] < .09 or dist(start[:2], end[:2]) > .02):
        raise ValueError("Unconfirmed in-hand position")
    count = ceil(dist(start, end)/.004)
    from itertools import product
    # Each octant fits in its half-diagonal sphere, padded for sample spacing.
    radius = hypot(*size)/4 + dist(start, end)/(2*count) + .002
    for i in range(count+1):
        for signs in product((-1, 1), repeat=3):
            center = {k: a+(b-a)*i/count + sign*extent/4
                      for k,a,b,sign,extent in zip("xyz", start, end, signs, size)}
            if driver.collision_free(center, radius, excluded_paths=("/World/robot", "/World/"+key)) is not True:
                raise ValueError("Payload descent obstructed")
    return dict(zip("xyz", [b+d for b,d in zip(end, offset)]))

def reference_changed(scene, fresh, old, now):
    """Decide from camera evidence alone, independently of fault injection."""
    if (old["status"] != "candidate" or now["status"] != "candidate"
            or now["render_ns"] <= old["render_ns"]
            or any(now[k] != old[k] for k in ("target", "reference", "relation", "request_id"))):
        raise ValueError("Unstable binding")
    before, hidden = _objects(scene)
    after, obscured = _objects(fresh)
    if before.keys() != after.keys():
        raise ValueError("Unstable inventory")
    moved = False
    for key, obj in before.items():
        if obj["execution"].get("valid_destination") is True:
            continue
        pos, dims = _geometry(obj)
        new, new_dims = _geometry(after[key])
        if (key in hidden | obscured or dist(dims, new_dims) > .004
                or obj["execution"] != after[key]["execution"]
                or any(obj.get("attributes", {}).get(k) != after[key].get("attributes", {}).get(k)
                       for k in ("color", "shape"))):
            raise ValueError("Unstable identity")
        if dist(pos, new) > .002:
            if key != old["reference"] or abs(pos[2]-new[2]) > .002:
                raise ValueError("Unexpected motion")
            moved = True
    return moved
