"""Bind a relative placement to a persistent Isaac scene on its simulation thread."""

from hashlib import sha256
import json
from math import isfinite

from modules.perception.observation_normalizer import normalize_observation


from .joint_trajectory_validation import valid_joint_trajectory


PHASES = ("approach", "grasp", "lift", "transfer", "lower", "release", "retreat")
COVERAGE = {"robot_links", "gripper", "carried_object", "self_collision", "joint_limits"}


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode()).hexdigest()


class IsaacRelativeSession:
    """Camera and motion operations for one run, owned by one Isaac world.

    render_tick returns after pumping Isaac. frame_token reads actual render
    metadata (not the application frame counter). The motion service is the
    native joint trajectory planner/checker/controller for this same world.
    """

    def __init__(self, *, run_id, world_id, worker_id, provider, render_tick,
                 frame_token, axis_aligned, motion, settle_frames, max_top_span_m):
        if not all((run_id, world_id, worker_id)) or type(settle_frames) is not int or settle_frames < 1:
            raise ValueError("Isaac world identity or settling configuration is missing")
        self.run_id = run_id
        self.identity = dict(world_id=world_id, worker_instance_id=worker_id)
        self.provider = provider
        self.render_tick = render_tick
        self.frame_token = frame_token
        self.axis_aligned = axis_aligned
        self.motion = motion
        if not isfinite(max_top_span_m) or max_top_span_m <= 0:
            raise ValueError("Camera top-surface tolerance is missing")
        self.max_top_span_m = max_top_span_m
        self.settle_frames = settle_frames
        self.last_token = None
        self.calibration = None
        self.protected_plan = None
        self.receipt = None

    def capture_rgbd(self):
        previous = self.frame_token()
        if self.last_token is not None and (type(previous) is not int or previous < self.last_token):
            previous = self.last_token
        for _ in range(60):
            self.render_tick()
            token = self.frame_token()
            if type(token) is int and token >= 0 and (type(previous) is not int or token > previous):
                break
        else:
            raise TimeoutError("Isaac RGB-D render product did not publish a new frame")
        raw, frame = self.provider.observe_with_frame()
        if self.frame_token() != token or raw["observation_id"] != frame["camera"]["observation_id"]:
            raise ValueError("Isaac rendered frame changed during capture")
        stamp = raw["timestamp"]
        camera = frame["camera"]
        calibration = _digest({key: camera[key] for key in (
            "fx", "fy", "cx", "cy", "world_from_camera", "depth_type", "depth_unit")})
        if self.calibration is not None and self.calibration != calibration:
            raise ValueError("Camera calibration changed during the job")
        if type(stamp) is not int or stamp <= 0 or stamp != camera.get("timestamp_ns"):
            raise ValueError("Isaac observation timestamp unavailable")
        scene = normalize_observation(raw)
        by_id = {entry["object_id"]: entry for entry in self.provider.manifest}
        hidden = sorted(by_id.keys() - {obj["id"] for obj in scene["objects"]})
        metrics = self.provider.last_metrics
        for key in ("occluded_objects", "severely_occluded_objects"):
            hidden.extend(metrics.get(key, []))
        for obj in scene["objects"]:
            entry = by_id[obj["id"]]
            if entry.get("valid_destination") is True:
                obj["execution"] = dict(valid_destination=True, movable=False, graspable=False)
                continue
            obj["execution"] = dict(valid_destination=False,
                                    movable=entry.get("movable") is True,
                                    graspable=entry.get("graspable") is True)
            # The camera reports width along world X, whereas the relative
            # geometry module uses depth along world X.
            size = obj["dimensions"]
            size["width"], size["depth"] = size["depth"], size["width"]
            # The RTX provider reports the median visible point. Only a
            # calibrated overhead view of an upright, flat top supports this
            # conversion to the object's center.
            debug = self.provider.last_metrics["objects"][obj["id"]]
            if (self.axis_aligned(obj["id"]) is not True
                    or entry.get("flat_top") is not True
                    or not 0 <= debug["observed_z_span_m"] <= self.max_top_span_m):
                hidden.append(obj["id"])
            else:
                correction = self.provider.last_metrics.get("center_correction", "none")
                if correction == "none":
                    obj["pose"]["z"] -= size["height"] / 2
                elif correction != "top_surface_nadir":
                    raise ValueError("Unknown camera center correction")
        scene.update(timestamp_ns=stamp, render_frame_id=token, clock_domain="isaac_sim",
                     provenance=dict(self.identity, backend="isaac_camera_rgbd"),
                     quality=dict(status=self.provider.last_metrics["quality_status"],
                                  observation_id=raw["observation_id"], occluded_objects=hidden,
                                  severely_occluded_objects=hidden))
        self.calibration = calibration
        self.last_token = token
        return dict(observation=scene, rgb=frame["rgb"], depth=frame["depth"], camera=frame["camera"])

    def plan_full_trajectory(self, prepared):
        self.protected_plan = None
        if self.motion is None:
            return None
        state = self.motion.state_token()
        if state is None:
            return None
        limits = getattr(self.motion, "joint_limits", None)
        if not callable(limits):
            return None
        bounds = limits()
        if not bounds or len(bounds.get("upper", [])) != 9:
            return None
        if prepared["grasp"]["opening_m"] > 2 * min(bounds["upper"][7:9]):
            return None
        commands = self.motion.plan_joint_trajectory(prepared)
        if not valid_joint_trajectory(commands, PHASES, bounds):
            return None
        read_positions = getattr(self.motion, "joint_positions", None)
        if not callable(read_positions):
            return None
        start = commands[0]["samples"][0]["joints"]
        if tuple(start) != tuple(read_positions()):
            return None
        command_hash = _digest(commands)
        coverage = self.motion.check_joint_trajectory(commands)
        if (not isinstance(coverage, dict)
                or any(coverage.get(part) is not True for part in COVERAGE)
                or _digest(commands) != command_hash or self.motion.state_token() != state):
            return None
        ticket = dict(phases=PHASES, collision_free=True, reachable=True,
                      task_id=prepared["task"]["task_id"],
                      observation_id=prepared["goal"]["observation_id"],
                      command_sha256=command_hash)
        self.protected_plan = (ticket, commands, command_hash, state, _digest(ticket))
        return ticket

    def discard_for_replan(self, ticket):
        """Invalidate an unexecuted ticket before a single scene-driven replan."""
        plan = self.protected_plan
        self.protected_plan = None
        can_replan = getattr(self.motion, "safe_to_replan_empty", None)
        return (plan is not None and plan[0] is ticket and _digest(ticket) == plan[4]
                and self.receipt is None and callable(can_replan) and can_replan() is True)

    def execute_checked_trajectory(self, ticket):
        plan = self.protected_plan
        self.protected_plan = None
        if (plan is None or ticket is not plan[0] or _digest(ticket) != plan[4]
                or _digest(plan[1]) != plan[2] or self.motion.state_token() != plan[3]
                or tuple(self.motion.joint_positions()) != tuple(plan[1][0]["samples"][0]["joints"])):
            return {"id": self.run_id, "execution": dict(status="BLOCKED", safety_events=[],
                     reason="Isaac start state or checked trajectory changed")}
        # The simulation thread stays in this method through dispatch. The
        # controller accepts the checked joint samples, never a Cartesian goal.
        execution = self.motion.execute_joint_trajectory(plan[1], expected_state=plan[3])
        execution = dict(execution, task_id=ticket["task_id"],
                         provenance=dict(self.identity, backend="isaac", run_id=self.run_id))
        self.receipt = dict(id=self.run_id, execution=execution)
        return self.receipt

    def capture_after_release(self, receipt):
        if (receipt is not self.receipt
                or not any(step.get("action") == "release" and step.get("status") == "SUCCESS"
                           for step in receipt["execution"].get("steps", []))):
            raise ValueError("Isaac release evidence is missing")
        first = self.capture_rgbd()["observation"]
        for _ in range(self.settle_frames):
            self.render_tick()
        settled = self.capture_rgbd()["observation"]
        return first, settled
