from copy import deepcopy

import pytest

from integration.experimental.isaac_relative_worker import PHASES
from integration.experimental.joint_trajectory_validation import valid_joint_trajectory


@pytest.mark.parametrize("fault", ["none", "joint_limit", "speed", "time", "nan", "missing_gripper"])
def test_trajectory_schedule_checks_between_phases(fault):
    limits = dict(lower=[-1] * 9, upper=[1] * 9, speed=[1] * 9)
    commands = [dict(phase=phase, samples=[dict(t_s=i, joints=[0] * 9)])
                for i, phase in enumerate(PHASES)]
    sample = deepcopy(commands[3]["samples"][0])
    if fault == "joint_limit":
        sample["joints"][3] = 1.5
    elif fault == "speed":
        sample["joints"][8] = .5
        sample["t_s"] = 2.01
    elif fault == "time":
        sample["t_s"] = 2
    elif fault == "nan":
        sample["joints"][2] = float("nan")
    elif fault == "missing_gripper":
        sample["joints"] = [0] * 7
    commands[3]["samples"][0] = sample
    assert valid_joint_trajectory(commands, PHASES, limits) == (fault == "none")


def test_coupled_fingers_use_stricter_cloud_limit():
    import json
    from pathlib import Path

    limits = json.loads(Path("evidence/round20/physx_joint_sweep.json").read_bytes())["limits"]
    home = [0., 0., 0., -1., 0., 1., 0., 0., 0.]
    commands = [dict(phase=phase, samples=[dict(t_s=i * .05, joints=home.copy())])
                for i, phase in enumerate(PHASES)]
    assert valid_joint_trajectory(commands, PHASES, limits)
    commands[1]["samples"][0]["joints"][8] = .03
    assert not valid_joint_trajectory(commands, PHASES, limits)
