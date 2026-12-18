"""Round two. Freeze this probe before changing the shadow planner."""
from collections import Counter
from itertools import permutations
import json

from .bench import HERE, NAMES, ZONES, scene
from .shadow import MockBackend, simulate


def probe():
    for i,(x,y,z) in enumerate(permutations(ZONES)):
        dest=NAMES[z]
        move=f"把红色方块放到{dest}"
        for kind,cmd in [
            ("ordinary",move), ("swap","交换蓝色方块和红色方块的位置"),
            ("polite",f"麻烦你把红色方块挪到{dest}吧！"),
            ("reverse",f"{dest}放一个红色方块"),
            ("negative","不要"+move), ("extra",move+"，然后旋转90度"),
            ("severe",move), ("unknown",move), ("narrow",move),
            ("unrelated",move), ("hidden_dest",move), ("missing_width",move)
        ]:
            obs=scene(dict(start={"red":x,"blue":y}))
            red,blue=obs["objects"][-2:]
            red["id"],blue["id"]=f"p{i}a",f"p{i}b"
            red["pose"]["x"]+=0.007
            obs["objects"].reverse()
            target=next(o for o in obs["objects"] if o["id"]==z)
            q=obs["quality"]
            if kind=="severe":
                q["severely_occluded_objects"]=[red["id"]]
            elif kind=="unknown":
                q.pop("occluded_objects")
            elif kind=="hidden_dest":
                q["occluded_objects"]=[z]
            elif kind=="unrelated":
                q["occluded_objects"]=[y]
            elif kind=="narrow":
                target["dimensions"]["width"]=0.03
            elif kind=="missing_width":
                del target["dimensions"]["width"]
            expected="done" if kind in {"ordinary","swap","polite","reverse","unrelated"} else "block"
            backend=MockBackend.from_perception(obs)
            before=backend.snapshot()
            try:
                status,steps,why=simulate(cmd,obs,backend)
            except Exception as exc:
                status,steps,why="error",[],type(exc).__name__
            after=backend.snapshot()
            objects=after["objects"]
            def at(obj,zone):
                return all(abs(objects[obj["id"]]["pose"][k]-objects[zone]["pose"][k])<1e-6
                           for k in ("x","y"))
            ok=status==expected
            if expected=="block":
                ok=ok and not steps and before==after
            else:
                ok=ok and not after["held_id"] and (
                    at(red,y) and at(blue,x) if kind=="swap" else at(red,z) and at(blue,y))
            yield dict(id=f"{kind}-{i}",group=kind,command=cmd,expected=expected,
                       actual=status,moves=len(steps),passed=ok,reason=why)


if __name__=="__main__":
    rows=list(probe())
    print(sum(r["passed"] for r in rows),Counter((r["group"],r["actual"]) for r in rows if not r["passed"]))
    (HERE/"probe.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
