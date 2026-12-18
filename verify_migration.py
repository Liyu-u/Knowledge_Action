"""Compare a clean desktop subprocess and the exact Chaquopy source tree."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BASE = "a85e060fd203ee38a76696d1a389c66d6ca94fed"
PROBE = r"""
import json, re, os
if os.getenv("PROBE_PHONE"):
    import engine
    from demo.runner import list_scenarios, _run_demo
else:
    from demo.server import list_scenarios, _run_demo
out = {}
for scene in list_scenarios():
    for index,cmd in enumerate([scene]+scene["commands"]):
        label=str(index)+scene["id"]+" / "+cmd["instruction"]
        r=_run_demo(dict(scene_id=scene["id"], instruction=cmd["instruction"], engine="rule"))["result"]
        t=r["task"]
        def steps(attempt):
            return [[s.get(k) for k in ("action","arguments","on_failure","status")] for s in attempt.get("steps",[])]
        out[label]=[r.get(k) for k in ("status","stop_reason","retry_count")]+[
            [t.get(k) for k in ("status","action","target_ids","destination_id","constraints","blocking_reasons")],
            [[steps(a["strategy"]), steps(a["execution"]), (a.get("feedback") or {}).get("final_passed")] for a in r.get("attempts",[])]]
print("RESULT="+re.sub(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", "<uuid>",json.dumps(out)))
"""

def probe(folder, phone=False):
    env = dict(os.environ, PYTHONUTF8="1", CODEARTS_STRATEGY_MODE="off", TRACECODER_LLM_MODE="off",
               PROBE_PHONE="1" if phone else "")
    env.pop("PYTHONPATH", None)
    data = subprocess.check_output(["py", "-3.11" if phone else "-3.13", "-c", PROBE],
                                   cwd=folder, env=env, encoding="utf8")
    return json.loads(data.split("RESULT=")[-1])

if __name__ == "__main__":
    desktop = Path(sys.argv[1])
    if subprocess.check_output(["git","rev-parse","HEAD"],cwd=desktop,text=True).strip()!=BASE:
        raise SystemExit("Unexpected desktop revision")
    subprocess.run(["py","-3.11","prepare_phone.py"],cwd=ROOT,check=True)
    ref, mobile = probe(desktop), probe(ROOT/"mobile/build/phone", True)
    diff = {k:[ref.get(k),mobile.get(k)] for k in ref.keys() | mobile.keys() if ref.get(k)!=mobile.get(k)}
    (ROOT/"build").mkdir(exist_ok=True)
    (ROOT/"build/parity.json").write_text(json.dumps(dict(desktop=ref,phone=mobile,diff=diff),ensure_ascii=False,indent=2),encoding="utf8")
    print(len(ref),len(mobile),"differences:",len(diff))
    if diff or len(ref)!=24:
        raise SystemExit(1)

