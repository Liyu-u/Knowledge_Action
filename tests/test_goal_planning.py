from copy import deepcopy
import json
import pytest
from experiments.goal_planning.bench import cases, scene, SOURCE
from integration.experimental.world import world


def test_world():
    for case in cases():
        obs=scene(case)
        original=deepcopy(obs)
        state=world(obs)
        assert obs==original
        assert {o["color"]:o["region"] for o in state["blocks"].values()}==case["start"]


def test_partial_is_not_empty():
    obs=scene(next(cases()))
    obs["objects"][3]["pose"]["y"]+=0.07
    state=world(obs)
    assert state["blocks"]["block_red"]["region"] is None
    assert state["occupied"]["zone_left"]==["block_red"]
    obs["quality"]["status"]="INVALID"
    with pytest.raises(ValueError):
        world(obs)


def test_history_after():
    after=json.loads(SOURCE.with_name("after.json").read_bytes())
    assert world(after)["blocks"]["red_cube_left"]["region"]=="zone_center"


def test_uncertain_observation():
    from experiments.goal_planning.shadow import simulate
    from modules.executor.mock_backend import MockBackend
    obs=json.loads(SOURCE.read_bytes())
    assert obs["quality"]["occluded_objects"]
    for sample in (obs, dict(scene(next(cases())),quality={})):
        assert simulate("交换红色方块和蓝色方块的位置",sample,MockBackend.from_perception(sample))==(
            "block",[],"unverified observation")


def test_understanding():
    from integration.experimental.goals import understand
    for case in cases():
        state=world(scene(case))
        if case["status"]=="block":
            with pytest.raises(ValueError):
                understand(case["cmd"],state)
            continue
        goals=understand(case["cmd"],state)
        final=dict(case["start"])
        for group in goals:
            final.update({state["blocks"][k]["color"]:v for k,v in group.items()})
        assert final==case["goal"]
        if case["group"]=="multi":
            assert len(goals)==2
        assert bool(goals)==(case["status"]!="noop")


def test_all_mock_goals():
    from experiments.goal_planning.bench import benchmark
    from experiments.goal_planning.shadow import shadow
    rows=benchmark(shadow)
    assert len(rows)==100 and all(r["passed"] for r in rows)
    assert all(r["moves"]==3 for r in rows if r["group"]=="swap")


def test_unseen_permutations():
    from itertools import permutations
    from integration.experimental.planner import search
    from experiments.goal_planning.shadow import simulate
    from modules.executor.mock_backend import MockBackend
    for layout in permutations(range(3)):
        obs=scene(next(cases()))
        for index,block in enumerate(obs["objects"][3:]):
            block["id"]="piece_"+str(273-index*34)
            block["pose"]["y"]=obs["objects"][layout[index]]["pose"]["y"]
        obs["objects"].reverse()
        state=world(obs)
        ids=list(state["blocks"])
        start=[state["blocks"][k]["region"] for k in ids]
        backend=MockBackend.from_perception(obs)
        result,steps,_=simulate("交换蓝色方块和红色方块的位置",obs,backend)
        assert result=="done" and len(steps)==3
        end=world(dict(obs,objects=list(backend.snapshot()["objects"].values())))
        assert [end["blocks"][k]["region"] for k in ids]==start[::-1]
        assert search(state,[{ids[0]:start[0]}])==[]


def test_no_free_slot_or_fault():
    from experiments.goal_planning.shadow import simulate
    from modules.executor.mock_backend import MockBackend
    case=next(cases())
    obs=scene(case)
    cmd="交换红色方块和蓝色方块的位置"
    backend=MockBackend.from_perception(obs,failures={"grasp":2})
    status,steps,why=simulate(cmd,obs,backend)
    assert status=="failed" and why=="SAFE_STOP" and len(steps)==1
    third=deepcopy(obs["objects"][3])
    third["id"]="unrelated"
    third["attributes"]["color"]="green"
    third["pose"]["y"]=obs["objects"][2]["pose"]["y"]
    obs["objects"].append(third)
    backend=MockBackend.from_perception(obs)
    assert simulate(cmd,obs,backend)[:2]==("block",[])
    assert simulate("把红色方块放到左侧区域",obs,backend)[:2]==("noop",[])
    with pytest.raises(TypeError):
        simulate(cmd,obs,object())
