"""Independent layout cases for partial occlusion. No live execution."""
from itertools import permutations
from .bench import ZONES, NAMES, scene
from .shadow import simulate, MockBackend


def checks():
    for x,y,z in permutations(ZONES):
        move = f"把红色方块放到{NAMES[z]}"
        for kind, hidden, cmd in [
            ("other", y, move), ("source", x, move), ("dest", z, move),
            ("block", "block_blue", move), ("unknown", "missing", move),
            ("temporary", z, "交换红色方块和蓝色方块的位置"),
            ("condition", y, f"如果{NAMES[y]}为空，就{move}，否则不要移动"),
            ("severe", y, move),
        ]:
            obs = scene(dict(start={"red": x, "blue": y}))
            q = obs["quality"]
            q["occluded_objects"] = [hidden]
            if kind == "severe":
                q["severely_occluded_objects"] = [hidden]
            backend = MockBackend.from_perception(obs)
            before = backend.snapshot()
            status, steps, _ = simulate(cmd, obs, backend)
            after = backend.snapshot()
            objects = after["objects"]
            if kind == "other" and y != "zone_center":
                ok = status == "done" and len(steps) == 1 and not after["held_id"]
                ok &= all(objects["block_red"]["pose"][k] == objects[z]["pose"][k]
                          for k in ("x","y"))
                ok &= objects["block_blue"] == before["objects"]["block_blue"]
            else:
                ok = status == "block" and not steps and before == after
            yield kind, x, y, z, ok


if __name__ == "__main__":
    rows = list(checks())
    print(sum(row[-1] for row in rows), len(rows), [r for r in rows if not r[-1]][:5])
