"""Read-only tabletop relations. World Y increases from left to right in this fixture."""
from math import isfinite


def world(observation):
    objects=observation["objects"]
    if len({o["id"] for o in objects})!=len(objects):
        raise ValueError("duplicate id")
    if observation.get("quality",{}).get("status")!="READY" or observation["quality"].get("occluded_objects"):
        raise ValueError("unverified observation")
    zones=[o for o in objects if o["execution"].get("valid_destination")]
    blocks=[o for o in objects if o not in zones]
    occupied={z["id"]:[] for z in zones}
    states={}
    for obj in blocks:
        inside=[]
        for zone in zones:
            overlap=contained=True
            for axis,dim in (("x","depth"),("y","width")):
                delta=abs(obj["pose"][axis]-zone["pose"][axis])
                w,v=obj["dimensions"][dim],zone["dimensions"][dim]
                if not all(map(isfinite,(delta,w,v))) or min(w,v)<=0:
                    raise ValueError("invalid geometry")
                overlap &= 2*delta <= v+w
                contained &= 2*delta+w <= v
            if overlap:
                occupied[zone["id"]].append(obj["id"])
            if contained:
                inside.append(zone["id"])
        states[obj["id"]]=dict(region=inside[0] if len(inside)==1 else None,
            color=obj["attributes"].get("color"),y=obj["pose"]["y"],
            movable=obj["execution"].get("movable") is True and obj["execution"].get("graspable") is True)
    return dict(blocks=states,occupied=occupied)
