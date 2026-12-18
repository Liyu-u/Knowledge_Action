"""Apply stored real model responses to camera measurements and controlled obstacles."""
import json
from copy import deepcopy
from pathlib import Path

from integration.experimental.anonymous_scene import anonymize
from integration.experimental.relative_xy import preview
from .relative_benchmark import FRAME, ROOT


def run():
    frame = json.loads(FRAME.read_bytes())
    cases = json.loads((ROOT/"cases.json").read_text(encoding="utf-8-sig"))
    results = json.loads((ROOT/"results.json").read_bytes())
    for idx,(case, record) in enumerate(zip(cases, results, strict=True)):
        if "target" not in case:
            continue
        observed, _ = anonymize(frame, 101)
        args = (case["text"], record["model"])
        reference = preview(*args, observed, 1, 1)
        x,y = reference["xy"]
        base_bounds = [[.30,.85],[-.40,.40]]
        for kind, expected in (
            ("unknown_bounds","unverified"), ("existing_layout","candidate"),
            ("small_obstacle","candidate"), ("large_obstacle","blocked"),
            ("edge","blocked"), ("hidden_obstacle","unverified"),
            ("wrong_side_only","blocked"), ("bad_bounds","unverified"),
        ):
            scene = deepcopy(observed)
            bounds = deepcopy(base_bounds)
            if kind in ("small_obstacle","large_obstacle","hidden_obstacle"):
                scene["anonymous_obstacle"] = dict(xy=[x+.020 if kind=="small_obstacle" else x,y],
                    size=[.008 if kind=="small_obstacle" else .30,.02],
                    visible=kind!="hidden_obstacle", orientation=dict(x=0,y=0,z=0,w=1))
            elif kind in ("edge","wrong_side_only"):
                bounds[1][1 if case["sign"]>0 else 0] = y - case["sign"] * (
                    .01 if kind=="edge" else .10)
            elif kind == "unknown_bounds":
                bounds = None
            elif kind == "bad_bounds":
                bounds[1].reverse()
            previous = preview(*args,scene,1,1)
            result = preview(*args,scene,1,1,landing=dict(bounds=bounds,margin=.002))
            ok = result["status"] == expected
            if ok and expected == "candidate":
                a,b = (scene[result[k]] for k in ("target","reference"))
                px,py = result["xy"]
                ok = abs((py-b["xy"][1])*case["sign"]-(a["size"][1]+b["size"][1])/2-case["gap"]) < 1e-9
                ok &= all(lo+w/2+.002-1e-9 <= v <= hi-w/2-.002+1e-9
                          for (lo,hi),v,w in zip(bounds,result["xy"],a["size"]))
                ok &= all(key==result["target"] or
                          any(abs(v-q)+1e-9 >= (w+s)/2+.002
                              for v,q,w,s in zip((px,py),o["xy"],a["size"],o["size"]))
                          for key,o in scene.items())
                if kind == "small_obstacle":
                    ok &= reference["xy"] != result["xy"]
            yield dict(id=f"{idx}-{kind}", expected=expected, old=previous, new=result,
                       passed=bool(ok))


if __name__=="__main__":
    rows=list(run())
    path=Path("evidence/round7/landing.json")
    path.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(sum(row["passed"] for row in rows),len(rows))
    print([row["id"] for row in rows if not row["passed"]])
