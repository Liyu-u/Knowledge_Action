from pathlib import Path
import json

from integration.experimental.joint_path_timing import sample_path


def test_cloud_approach_resampling_preserves_endpoints_and_limits():
    root = Path("evidence/round20")
    limits = json.loads((root/"physx_joint_sweep.json").read_bytes())["limits"]
    plan = json.loads((root/"approach2.json").read_bytes())
    assert plan["controlled_joints"] == limits["names"][:7]
    initial = plan["start"]
    assert len(plan["segments"]) == 3
    for segment in plan["segments"]:
        speed = limits["speed"][:7]
        samples = sample_path(segment["points"], speed, dt=1/60, fraction=.25)
        assert samples[0]["joints"] == initial
        initial = segment["points"][-1]
        assert samples[-1]["joints"] == initial
        for first, second in zip(samples, samples[1:]):
            for index, (a, b) in enumerate(zip(first["joints"], second["joints"])):
                assert limits["lower"][index] <= b <= limits["upper"][index]
                assert abs(b - a) <= .25 * speed[index] / 60 + 1e-9
