"""Score only the single-world, single-process Isaac transfer experiment."""
from copy import deepcopy
from math import dist

from .relative_feedback import verify_relative


def score_transfer(record):
    try:
        execution = deepcopy(record["execution"])
        if execution["status"] != "SUCCEEDED" or execution["safety_events"] != []:
            return dict(status="failed", reason=execution["status"])
        run = execution["provenance"]["run_id"]
        goal = record["fresh"]
        final = record["final"]
        if (not run or final["run_id"] != run or final["task_id"] != execution["task_id"]
                or final["object_id"] != goal["target"] or final["destination_id"] != "computed-"+run
                or execution["task_id"] != run or execution["provenance"]["backend"] != "isaac"):
            raise ValueError("Mismatched execution")
        old = record.get("replacement", record["initial"])
        if (old["status"] != "candidate" or goal["status"] != "candidate"
                or goal["render_ns"] <= old["render_ns"]
                or any(goal[k] != old[k] for k in ("request_id", "target", "reference", "relation"))
                or not dist(goal["xy"], old["xy"]) <= .002
                or not dist(goal["xy"], [record["destination"][k] for k in "xy"]) <= 1e-9
                or final["c_execution_status"] != execution["status"]
                or not final.get("post_perception_sha256")):
            raise ValueError("Missing or inconsistent goal evidence")
        steps = execution["steps"]
        if ([s["action"] for s in steps] != ["detect_object", "move_to_object", "grasp",
                                              "move_to_target", "release"]
                or any(s["status"] != "SUCCESS" for s in steps)
                or any(s["arguments"]["object_id"] != goal["target"] for s in steps[:3])
                or steps[3]["arguments"]["destination_id"] != final["destination_id"]
                or steps[4]["verification"]["verified"] is not True
                or execution["input_perception_sha256"] != final["pre_perception_sha256"]
                or execution["object_id"] != goal["target"]):
            raise ValueError("Incomplete or inconsistent motion receipt")
        frames = []
        for key in ("before", "after", "settled"):
            frame = deepcopy(record[key])
            if (frame["scene_id"] != final["provenance"]["scene_id"]
                    or frame["provenance"]["ground_truth_used_for_online_pose"] is not False):
                raise ValueError("Unknown camera source")
            # The stable provider places its capture timestamp in the observation ID.
            observation_id = frame["quality"]["observation_id"]
            if not isinstance(observation_id, str):
                raise ValueError("Invalid observation ID")
            prefix, stamp = observation_id.rsplit("-", 1)
            if prefix != "tabletop_rgbd":
                raise ValueError("Unexpected clock")
            frame.update(timestamp_ns=int(stamp), clock_domain=prefix)
            # The three fixed visual decals have no rigid body. Keep the
            # complete physical inventory and reject unknown/missing objects.
            zones = {"zone_left", "zone_center", "zone_right"}
            if (frame["scene_id"] != "complex_tabletop_v2"
                    or {o["id"] for o in frame["objects"]
                        if o["execution"].get("valid_destination") is True} != zones):
                raise ValueError("Unrecognized scene markers")
            frame["objects"] = [o for o in frame["objects"] if o["id"] not in zones]
            if len(frame["objects"]) != 6:
                raise ValueError("Missing physical objects")
            for field in ("occluded_objects", "severely_occluded_objects"):
                frame["quality"][field] = [k for k in frame["quality"][field] if k not in zones]
            if key != "before":
                for obj in frame["objects"]:
                    d = obj["dimensions"]
                    d["width"], d["depth"] = d["depth"], d["width"]
            frames.append(frame)
        # Each isolated process creates exactly one world for this run.
        for item in (*frames, execution):
            provenance = item["provenance"]
            if (provenance.setdefault("world_id", final["provenance"]["scene_id"]) != final["provenance"]["scene_id"]
                    or provenance.setdefault("worker_instance_id", run) != run):
                raise ValueError("Conflicting scene identity")
        bound = dict(goal, task_id=execution["task_id"], observation_id=frames[0]["quality"]["observation_id"])
        result = verify_relative(bound, *frames, dict(id=run, execution=execution), surface_z=0,
                                 gap_tolerance=.008, support_tolerance=.008, stability_tolerance=.005,
                                 incidental_tolerance=.008)
        actual = next(o["pose"] for o in frames[-1]["objects"] if o["id"] == goal["target"])
        result["landing_error_m"] = dist(goal["xy"], [actual["x"], actual["y"]])
        result["settled_pose"] = actual
        return result
    except (KeyError, TypeError, ValueError, StopIteration) as exc:
        return dict(status="unverified", reason=str(exc))
