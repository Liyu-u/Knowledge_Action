"""Read-only replay of paired stable-worker observations. No motion interface."""
import json
from pathlib import Path
import sys

import numpy as np

from modules.perception.observation_normalizer import normalize_observation
from integration.experimental.relative_execution import prepare_relative


def evaluate(root, index, intent, ground):
    record = json.loads((root / f"{index}.json").read_bytes())
    raw, metrics = record["raw"], record["metrics"]
    if (raw["scene_id"] != "complex_tabletop_v2" or metrics["center_correction"] != "top_surface_nadir"
            or raw["observation_id"] != metrics["observation_id"]):
        raise ValueError("Unrecognized scene or observation")
    scene = normalize_observation(raw)
    scene["quality"] = dict(metrics, status=metrics["quality_status"])
    for obj in scene["objects"]:
        obj["execution"] = record["capabilities"][obj["id"]]
        size = obj["dimensions"]
        size["width"], size["depth"] = size["depth"], size["width"]
    camera = dict(record["camera"], observation_id=raw["observation_id"],
                  depth_type=record["depth_type"], depth_unit="m")
    with np.load(root / f"{index}.npz") as frame:
        depth = frame["depth"].squeeze()
    plan = prepare_relative(intent["instruction"], intent["model"], scene, axis=1, right_sign=1,
                            camera=camera, depth=depth, surface_z=0, tolerance_m=.006,
                            grid_m=.012, margin=.002, continuous_ground=ground)
    result = dict(token=record["token"], observation_id=raw["observation_id"],
                  status=plan["status"], dispatch_allowed=False)
    if plan["status"] == "ready":
        goal = plan["goal"]
        ref = next(o for o in scene["objects"] if o["id"] == goal["reference"])
        result.update(target=goal["target"], reference=goal["reference"], reference_pose=ref["pose"],
                      source=plan["grasp"], landing=plan["support"]["pose"])
    else:
        result["reason"] = plan.get("reason")
    return result


if __name__ == "__main__":
    root = Path(sys.argv[1])
    intent = json.loads((root / "live-layout.json").read_bytes())
    output = dict(intent=intent)
    for mode in ("table", "ground"):
        output[mode] = [evaluate(root, i, intent, mode == "ground") for i in (29, 30)]
    print(json.dumps(output, ensure_ascii=False, indent=2))
