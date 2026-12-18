"""Offline ABCD audit. Run with py audit_abcd.py from the repository."""
import json
import os
from pathlib import Path
import tempfile

from phone_src import engine

root = Path(__file__).resolve().parent / "evidence" / "run-8f95ac31b183499b8b700901e1a62f20"


def read(name):
    return json.loads((root / (name + ".json")).read_bytes())


def main():
    observation = json.dumps(dict(id=root.name, perception=read("perception")))
    for command in [
        "把左边的红色方块放到中间区域",
        "把左边的红色方块旋转45度后放到中间区域",
        "把左边的红色方块放到中间区域，不要碰蓝色方块",
        "先把左边的红色方块放到中间区域，再把蓝色方块放到右边区域",
        "把红色方块放到中间区域",
        "把左边的红色方块放到中间区域，如果中间有东西就不要动",
    ]:
        print(command)
        try:
            result = json.loads(engine.plan(observation, command))
        except ValueError as error:
            print("BLOCK", error)
            continue
        task = result["task"]
        print(task["target_ids"], task["destination_id"], task["constraints"],
              [step["action"] for step in result["strategy"]["steps"]])
    plan = json.dumps(dict(task=read("task"), strategy=read("strategy")))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["HOME"] = tmp
        for key in ("after", "perception"):
            receipt = json.dumps(dict(id=root.name, execution=read("execution"), after=read(key)))
            print("after source", key, engine.evaluate(observation, plan, receipt))


if __name__ == "__main__":
    main()
