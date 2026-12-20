"""Rescore archived isolated Isaac runs and emit a compact evidence table."""
import gzip
import json
from math import dist
from pathlib import Path

from integration.experimental.transfer_score import score_transfer


def summarize(folder):
    rows = []
    for path in sorted(folder.glob("*.json.gz")):
        data = json.loads(gzip.decompress(path.read_bytes()))
        execution = data.get("execution", {})
        review = score_transfer(data)
        if (data.get("attempted") is False and "execution" not in data
                and data.get("initial", {}).get("status") == "blocked"):
            review = dict(status="blocked", reason=data["initial"].get("reason"))
        row = dict(run=path.name.split(".")[0], task=execution.get("task_id"),
                   intent=data.get("initial", {}).get("request_id"),
                   elapsed_s=round(data["elapsed_s"], 2),
                   execution=execution.get("status", "missing"), **review)
        if "discarded" in data:
            row["discarded_y"] = data["discarded"]["xy"][1]
            row["replacement_y"] = data["replacement"]["xy"][1]
        if "injected_shift_m" in data:
            row["injected_shift_m"] = data["injected_shift_m"]
        if execution.get("safety_events"):
            row["stop"] = execution["safety_events"][0]
        if data.get("error"):
            row["error"] = data["error"].splitlines()[-1]
        if data.get("before"):
            objects = {o["id"]:o for o in data["before"]["objects"]}
            row["reference_y"] = objects[data["fresh"]["reference"]]["pose"]["y"]
            row["planned_y"] = data["destination"]["y"]
        if data.get("settled"):
            final = {o["id"]:o for o in data["settled"]["objects"]}
            row["max_other_shift_m"] = max(
                dist([o["pose"][k] for k in "xyz"], [final[key]["pose"][k] for k in "xyz"])
                for key, o in objects.items()
                if key != data["fresh"]["target"] and not o["execution"]["valid_destination"])
        rows.append(row)
    return rows


if __name__ == "__main__":
    folder = Path("evidence/generalization/dynamic")
    rows = summarize(folder)
    (folder / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    for row in rows:
        print(row["run"], row["execution"], row["status"], row.get("gap_m"), row["elapsed_s"])
