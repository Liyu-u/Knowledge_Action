"""Review exported Android runs against the original Isaac Sim receipts."""
import hashlib
import json
import sys
from pathlib import Path


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()


def verify(folder):
    def read(name):
        return json.loads((folder / (name+".json")).read_bytes())
    task, strategy, execution, feedback, before, after, decision = map(read,
        ["task","strategy","execution","feedback","perception","after","decision"])
    a = task["diagnostics"]["engine_trace"]
    b = strategy["provenance"]
    d = feedback["provenance"]["llm_stats"]
    assert task["task_id"] == strategy["task_id"] == execution["task_id"] == feedback["task_id"]
    assert execution["input_strategy_sha256"] == digest(strategy)
    assert execution["input_perception_sha256"] == digest(before)
    assert execution["provenance"]["run_id"] == folder.name == decision["id"]
    assert before["quality"]["observation_id"] != after["quality"]["observation_id"]
    assert after["quality"]["status"] == "READY"
    assert a["llm_call_succeeded"] and not a["fallback_used"]
    assert b["provider"] == "deepseek" and not b["fallback"]
    assert b["critics"] and all(x["status"] == "PASS" for x in b["critics"])
    assert d["ok_calls"] and not d["fallback_calls"]
    assert execution["status"] == "SUCCEEDED" and not execution["safety_events"]
    assert feedback["final_passed"] and decision["verified"]
    objects = {x["id"]:x for x in after["objects"]}
    obj,zone = objects[task["target_ids"][0]],objects[task["destination_id"]]
    for axis,dim in (("x","depth"),("y","width")):
        assert abs(obj["pose"][axis]-zone["pose"][axis])*2+obj["dimensions"][dim]<=zone["dimensions"][dim]
    print(folder.name, execution["provenance"]["backend"], execution["total_duration_ms"],
          "A effective",a.get("llm_effective"),"D calls",d["calls"],"D failed",d["failed_calls"],
          "attempts",decision.get("attempts"),"PASS")


if __name__=="__main__":
    for path in sys.argv[1:]:
        verify(Path(path))
