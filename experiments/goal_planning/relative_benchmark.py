"""Compare the original A module and anonymous relative-placement preview using DeepSeek."""
import json
from pathlib import Path
from copy import deepcopy
from math import isclose

from integration.adapters import intent
from integration.experimental.anonymous_scene import anonymize
from integration.experimental.relative_xy import interpret, preview
from model_gateway import dispatch
from phone_src.model_link import ModelLink

ROOT = Path("evidence/round6")
FRAME = Path("evidence/run-ba03979290a64e41ad7faa80e1d2234d/perception.json")


class Bridge:
    def request(self, raw):
        request = json.loads(raw)
        if request["op"] not in ("models", "intent"):
            raise ValueError("read-only benchmark")
        return json.dumps({"result":dispatch(request)})


def evaluate(case, candidate, frame, seed, shift=0, extra_size=0, *, translate_all=False):
    modified = deepcopy(frame)
    if shift or extra_size:
        for obj in modified["objects"]:
            if translate_all or obj["id"] == case.get("reference"):
                obj["pose"]["y"] += shift
            if obj["id"] == case.get("reference"):
                obj["dimensions"]["width"] += extra_size
        modified["objects"].reverse()
    scene, labels = anonymize(modified, seed)
    result = preview(case["text"], candidate, scene, 1, 1)
    if "status" in case:
        return dict(result=result, passed=result["status"] == case["status"])
    if result["status"] != "candidate":
        return dict(result=result, passed=False)
    by_id = {obj["id"]:obj for obj in frame["objects"]}
    ref = by_id[case["reference"]]
    obj = by_id[case["target"]]
    expected = ref["pose"]["y"] + shift + case["sign"] * (
        (obj["dimensions"]["width"] + ref["dimensions"]["width"] + extra_size)/2 + case["gap"])
    target, reference = (labels[result[k]] for k in ("target","reference"))
    passed = (target == case["target"] and reference == case["reference"]
              and isclose(result["xy"][0], ref["pose"]["x"])
              and isclose(result["xy"][1], expected))
    return dict(result=result, scored_target=target, scored_reference=reference,
                expected_y=expected, passed=passed)


def main():
    frame = json.loads(FRAME.read_bytes())
    rows = []
    for case in json.loads((ROOT/"cases.json").read_text(encoding="utf-8-sig")):
        row = {"id":case["id"]}
        try:
            bridge = ModelLink(Bridge())
            task = intent.run(dict(instruction=case["text"], perception=frame, engine="llm",
                                   correlation_id="round6-"+case["id"]), planner=bridge.planner())
            row["legacy"] = {k:task[k] for k in ("status","target_ids","destination_id","blocking_reasons")}
            trace = task["diagnostics"]["engine_trace"]
            row["legacy"]["model_request"] = trace.get("llm_request_id")
            row["legacy"]["fallback"] = trace.get("fallback_used")
        except Exception as exc:
            row["legacy_error"] = type(exc).__name__
        try:
            candidate, request_id = interpret(case["text"], ModelLink(Bridge()))
            row.update(request_id=request_id, model=candidate,
                       initial=evaluate(case,candidate,frame,101),
                       changed=evaluate(case,candidate,frame,204,.03,.02,translate_all=True),
                       reference_moved=evaluate(case,candidate,frame,976,.03,.02))
        except Exception as exc:
            row["error"] = type(exc).__name__
        rows.append(row)
        (ROOT/"results.json").write_text(json.dumps(rows, ensure_ascii=False,indent=2)+"\n",encoding="utf8")
        print(row["id"],row.get("initial",{}).get("passed"),row.get("changed",{}).get("passed"),row.get("error"),flush=True)


if __name__ == "__main__":
    main()
