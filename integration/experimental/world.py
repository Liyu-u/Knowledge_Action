"""Read-only tabletop relations. World Y increases from left to right in this fixture."""
from math import isfinite


def world(observation, *, partial_zones=False):
    try:
        return _read(observation, partial_zones)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid observation") from exc


def _read(observation, partial_zones):
    objects=observation["objects"]
    if len({o["id"] for o in objects})!=len(objects):
        raise ValueError("duplicate id")
    quality=observation.get("quality",{})
    hidden=quality.get("occluded_objects")
    if (quality.get("status")!="READY" or not isinstance(hidden,list)
            or (hidden and not partial_zones)
            or quality.get("severely_occluded_objects",[])!=[]):
        raise ValueError("unverified observation")
    zones=[o for o in objects if o["execution"].get("valid_destination")]
    blocks=[o for o in objects if o not in zones]
    occupied={z["id"]:[] for z in zones}
    if any(key not in occupied for key in hidden):
        raise ValueError("unverified observation")
    states={}
    for obj in blocks:
        inside=[]
        fits=[]
        for zone in zones:
            overlap=contained=fits_center=True
            for axis,dim in (("x","depth"),("y","width")):
                delta=abs(obj["pose"][axis]-zone["pose"][axis])
                w,v=obj["dimensions"][dim],zone["dimensions"][dim]
                if not all(map(isfinite,(delta,w,v))) or min(w,v)<=0:
                    raise ValueError("invalid geometry")
                overlap &= 2*delta <= v+w
                contained &= 2*delta+w <= v
                fits_center &= w <= v
            if fits_center:
                fits.append(zone["id"])
            if overlap:
                occupied[zone["id"]].append(obj["id"])
            if contained:
                inside.append(zone["id"])
        states[obj["id"]]=dict(region=inside[0] if len(inside)==1 else None, fits=fits,
            color=obj["attributes"].get("color"),y=obj["pose"]["y"],
            movable=obj["execution"].get("movable") is True and obj["execution"].get("graspable") is True)
    return dict(blocks=states,occupied=occupied)
