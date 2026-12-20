"""Time a joint-space polyline for validation before any motion dispatch."""
from math import ceil, isfinite


def sample_path(points, speed, *, dt, fraction):
    """Use a quintic rest-to-rest time law on each linear joint segment."""
    if (not 0 < dt <= .05 or not 0 < fraction <= 1 or len(points) < 2
            or len(speed) != 7 or not all(isfinite(v) and v > 0 for v in speed)
            or any(len(q) != 7 or not all(map(isfinite, q)) for q in points)):
        raise ValueError("Invalid arm path or timing")
    samples = [dict(t_s=0., joints=list(points[0]))]
    for start, end in zip(points, points[1:]):
        # Peak derivative of 10u^3 - 15u^4 + 6u^5 is 1.875.
        seconds = 1.875 * max(abs(b-a)/v for a, b, v in zip(start, end, speed)) / fraction
        steps = max(1, ceil(seconds / dt))
        for index in range(1, steps + 1):
            u = index / steps
            weight = u**3 * (10 + u * (-15 + 6 * u))
            joints = list(end) if index == steps else [
                a + weight * (b-a) for a, b in zip(start, end)]
            samples.append(dict(t_s=len(samples) * dt, joints=joints))
    return samples
