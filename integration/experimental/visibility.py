"""Partial visibility exception for one direct transfer in the offline simulator."""
from .world import world
from .goals import understand, direct_request
from .planner import search


def separated(block, destination, zone):
    """Conservative XY bounding box of the block swept between centres."""
    for axis, dim in (("x", "depth"), ("y", "width")):
        a, b = block["pose"][axis], destination["pose"][axis]
        center = zone["pose"][axis]
        margin = (block["dimensions"][dim] + zone["dimensions"][dim]) / 2
        if center < min(a, b) - margin or center > max(a, b) + margin:
            return True
    return False


def prepare(command, obs):
    quality = obs.get("quality")
    hidden = quality.get("occluded_objects") if isinstance(quality, dict) else None
    if hidden is None or hidden == []:
        state = world(obs)
        goals = understand(command, state)
        return state, goals, search(state, goals)
    if (not isinstance(hidden, list) or not all(isinstance(k, str) for k in hidden)
            or not direct_request(command)):
        raise ValueError("unverified observation")
    # Keep the hidden zones in the geometry. No motion is returned before
    # checking the full proposed transfer against each one.
    state = world(obs, partial_zones=True)
    goals = understand(command, state)
    if len(goals) != 1 or len(goals[0]) != 1:
        raise ValueError("partial visibility requires a direct transfer")
    obj, dest = next(iter(goals[0].items()))
    moves = search(state, goals)
    if moves != [(obj, dest)]:
        raise ValueError("unverified transfer")
    objects = {o["id"]: o for o in obs["objects"]}
    for key in hidden:
        if (key not in state["occupied"] or key in (dest, state["blocks"][obj]["region"])
                or not separated(objects[obj], objects[dest], objects[key])):
            raise ValueError("unverified observation")
    return state, goals, moves
