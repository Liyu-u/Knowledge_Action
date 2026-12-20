"""Conservative swept-sphere veto for straight Cartesian segments."""
from math import ceil, dist, isfinite


def check_segment(driver, start, end, radius, *, spacing=.01):
    if (len(start) != 3 or len(end) != 3
            or not all(isfinite(x) for x in (*start, *end, radius, spacing))
            or radius <= 0 or not 0 < spacing <= .01):
        raise ValueError("Invalid sweep geometry")
    length = dist(start, end)
    count = max(1, ceil(length / spacing))
    # Every point on the segment lies within half a step of a query center.
    query_radius = radius + length / (2 * count)
    for i in range(count + 1):
        xyz = [a + (b - a) * i / count for a, b in zip(start, end)]
        pose = dict(zip("xyz", xyz))
        if driver.collision_free(pose, query_radius) is not True:
            return dict(clear=False, blocked_at=pose, queries=i + 1, radius=query_radius)
    return dict(clear=True, queries=count + 1, radius=query_radius)
