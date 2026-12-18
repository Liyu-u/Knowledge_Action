"""Measured tabletop objects with temporary, non-semantic identifiers."""
from math import isfinite
from random import Random


def anonymize(observation, seed):
    quality = observation.get("quality", {})
    if quality.get("status") != "READY" or not isinstance(quality.get("occluded_objects"), list):
        raise ValueError("观测不可用")
    hidden = set(quality["occluded_objects"]) | set(quality.get("severely_occluded_objects", []))
    objects = observation["objects"]
    ids = {obj["id"] for obj in objects}
    if len(ids) != len(objects) or not hidden <= ids:
        raise ValueError("物体编号或遮挡记录异常")
    items = [obj for obj in objects if not obj["execution"]["valid_destination"]]
    Random(seed).shuffle(items)
    scene, labels = {}, {}
    for index, obj in enumerate(items):
        key = f"instance_{index}"
        xy = [obj["pose"][axis] for axis in ("x", "y")]
        size = [obj["dimensions"][axis] for axis in ("depth", "width")]
        if not all(map(isfinite, xy + size)) or min(size) <= 0:
            raise ValueError("物体几何异常")
        attrs = obj["attributes"]
        scene[key] = dict(color=attrs.get("color"), shape=attrs.get("shape"), xy=xy, size=size,
                          visible=obj["id"] not in hidden, orientation=dict(obj["orientation"]))
        labels[key] = obj["id"]
    return scene, labels
