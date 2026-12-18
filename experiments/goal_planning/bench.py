"""Offline benchmark. Never imports the network transport."""
from copy import deepcopy
from pathlib import Path
from itertools import permutations
import json
from phone_src import engine
from integration.adapters.executor import ExecutorAdapter
from modules.executor.mock_backend import MockBackend

HERE = Path(__file__).parent
SOURCE = next((HERE.parents[1]/"evidence").glob("run-67c*/perception.json"))
ZONES = ["zone_left","zone_center","zone_right"]
COLORS = {"red":"红色","blue":"蓝色","green":"绿色"}
NAMES = dict(zip(ZONES,["左侧区域","中间区域","右侧区域"]))


def cases():
    groups = ["basic","language","spatial","multi","condition","constraint","swap","recovery","ambiguous"]
    for group,n in zip(groups,[15,15,10,10,10,10,10,10,10]):
        for i in range(n):
            a,b = list(permutations(COLORS,2))[i%6]
            x,y,z = list(permutations(ZONES))[((i//3)+i)%6]
            A,B = COLORS[a]+"方块",COLORS[b]+"方块"
            X,Y,Z = map(NAMES.get,(x,y,z))
            goal = {a:z,b:y}
            cmd = f"把{A}放到{Z}"
            status = "done"
            if group=="language":
                cmd = [f"请将{A}移至{Z}", f"把{A}搬到{Z}", f"请把{A}移动到{Z}"][i//5]
            elif group=="spatial":
                side="左边" if ZONES.index(x)<ZONES.index(y) else "右边"
                cmd=f"把{side}的方块放到{Z}"
            elif group=="multi":
                cmd=f"先把{A}放到{Z}，再把{B}放到{X}"
                goal[b]=x
            elif group=="condition":
                dest=y if i%2 else z
                cmd=f"如果{NAMES[dest]}为空，就把{A}放到{NAMES[dest]}，否则不要移动"
                if dest==y:
                    status="noop"
                    goal[a]=x
            elif group=="constraint":
                cmd=f"把{A}旋转{15*(i+1)}度后放到{Z}"
                status="block"
            elif group=="swap":
                cmd=f"交换{A}和{B}的位置"
                goal={a:y,b:x}
            elif group=="ambiguous":
                cmd=f"把方块放到{Z}"
                status="block"
            yield dict(id=f"{group}-{i:02}",group=group,cmd=cmd,start={a:x,b:y},
                       goal=goal,status=status,failures=int(group=="recovery"))


def scene(case):
    p=json.loads(SOURCE.read_bytes())
    objects={o["id"]:o for o in p["objects"]}
    p["objects"]=[objects[k] for k in ZONES]
    for color,zone in case["start"].items():
        obj=deepcopy(next(o for o in objects.values() if o["attributes"].get("color")==color))
        obj["id"]="block_"+color
        for axis in ("x","y"):
            obj["pose"][axis]=objects[zone]["pose"][axis]
        p["objects"].append(obj)
    p["execution_context"]={}
    p["quality"]={"status":"READY","occluded_objects":[],"visible_objects":len(p["objects"])}
    p["provenance"]={"backend":"mock"}
    return p


def baseline(case,p,backend):
    try:
        plan=json.loads(engine.plan(json.dumps(dict(id=case["id"],perception=p)),case["cmd"]))
    except ValueError as exc:
        return "block",[],str(exc)
    c=ExecutorAdapter(backend).run(plan["strategy"])
    return ("done" if c["status"]=="SUCCEEDED" else "failed"),[c["steps"]],c["status"]


def benchmark(runner):
    rows=[]
    for case in cases():
        p=scene(case)
        backend=MockBackend.from_perception(p,failures={"grasp":case["failures"]})
        status,steps,reason=runner(case,p,backend)
        objects=backend.snapshot()["objects"]
        # Independent oracle: compare actual block centres with specified centres.
        correct=all(all(abs(objects["block_"+color]["pose"][axis]-objects[zone]["pose"][axis])<1e-5
                        for axis in ("x","y")) for color,zone in case["goal"].items())
        passed=status==case["status"] and (correct if status=="done" else not steps)
        rows.append(dict(**case,actual=status,passed=passed,moves=len(steps),reason=reason))
    return rows


def report(rows,name):
    counts={g:sum(r["passed"] for r in rows if r["group"]==g) for g in dict.fromkeys(r["group"] for r in rows)}
    print(name,counts,sum(counts.values()))
    (HERE/(name+".json")).write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    report(benchmark(baseline),"baseline")
