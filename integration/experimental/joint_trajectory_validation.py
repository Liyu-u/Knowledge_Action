"""Structural and joint-limit checks for time-parameterized arm trajectories."""

from math import isfinite


def valid_joint_trajectory(commands, phases, limits):
    """Validate every scheduled arm and gripper sample before collision checks."""
    if not isinstance(commands, list) or len(commands) != len(phases):
        return False
    try:
        lower, upper, speed = (limits[key] for key in ("lower", "upper", "speed"))
        if len(lower) != 9 or len(upper) != 9 or len(speed) != 9:
            return False
        if not all(isfinite(a) and isfinite(b) and isfinite(v) and a < b and v > 0
                   for a, b, v in zip(lower, upper, speed)):
            return False
        # The coupled Panda fingers can report different actor speed limits.
        # Apply the stricter measured bound to both sides.
        names = limits.get("names")
        if names is not None:
            expected = [f"panda_joint{i}" for i in range(1, 8)]
            expected.extend(["panda_finger_joint1", "panda_finger_joint2"])
            if list(names) != expected:
                return False
        speed = list(speed[:7]) + [min(speed[7:])] * 2
        previous_time = None
        previous_joints = None
        for phase, command in zip(phases, commands):
            if command["phase"] != phase or not isinstance(command["samples"], list) or not command["samples"]:
                return False
            for sample in command["samples"]:
                stamp, joints = sample["t_s"], sample["joints"]
                if (type(stamp) not in (int, float) or not isfinite(stamp)
                        or len(joints) != 9
                        or not all(type(q) in (int, float) and isfinite(q) and a <= q <= b
                                   for q, a, b in zip(joints, lower, upper))):
                    return False
                if previous_time is None:
                    if stamp != 0:
                        return False
                else:
                    elapsed = stamp - previous_time
                    if elapsed <= 0 or any(abs(q - p) > v * elapsed + 1e-9
                                           for q, p, v in zip(joints, previous_joints, speed)):
                        return False
                previous_time, previous_joints = stamp, joints
        return True
    except (TypeError, KeyError, ValueError, OverflowError):
        return False
