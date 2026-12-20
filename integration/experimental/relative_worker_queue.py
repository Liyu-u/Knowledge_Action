"""Queue hook invoked on the persistent Isaac simulation thread."""

import json
import logging
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from types import SimpleNamespace

from .relative_job import run_relative_job


class DeepSeekBridge:
    """Reuse the gateway's configured intent transport without sending secrets."""

    def request(self, op, **fields):
        from model_gateway import dispatch

        return dispatch(dict(op=op, **fields))

    def create(self, **kwargs):
        document = self.request("intent", payload=kwargs)
        return json.loads(json.dumps(document), object_hook=lambda item: SimpleNamespace(**item))


def _publish(path, value):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                            delete=False) as stream:
        stage = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            stage.replace(path)
        finally:
            stage.unlink(missing_ok=True)


def process_relative_once(root, session_factory, calibration, feedback_tolerances,
                          *, model_bridge=None, read_only=False):
    """Process at most one request. Never replay an interrupted active job."""
    root = Path(root)
    inbox, active = root / "relative-inbox", root / "relative-active"
    inbox.mkdir(exist_ok=True)
    active.mkdir(exist_ok=True)
    if next(active.glob("run-*.json"), None) is not None:
        raise RuntimeError("Interrupted relative job requires Isaac world and queue inspection")
    for pending in sorted(inbox.glob("run-*.json")):
        if re.fullmatch(r"run-[0-9a-f]{32}", pending.stem):
            break
    else:
        return False
    claimed = active / pending.name
    try:
        pending.rename(claimed)
    except FileNotFoundError:
        return False
    folder = root / "results" / pending.stem
    folder.mkdir(parents=True, exist_ok=True)
    job_id = None
    try:
        job = json.loads(claimed.read_bytes())
        job_id = job["job_id"]
        if (job["schema_version"] != "cloud-job.v1" or job["run_id"] != pending.stem
                or job["job_type"] != "ISAAC_RELATIVE"
                or not isinstance(job["instruction"], str) or not 1 <= len(job["instruction"]) <= 512):
            raise ValueError("Invalid Isaac relative job")
        session = session_factory(job)
        model = DeepSeekBridge() if model_bridge is None else model_bridge
        result = run_relative_job(job, session, model, calibration, feedback_tolerances,
                                  read_only=read_only)
        _publish(folder / "relative.json", result)
        status = "SUCCEEDED"
    except Exception:
        # A driver exception could have interrupted a trajectory mid-flight.
        # Keep the active file as a latch, so the host pauses further motion.
        logging.error("Relative job interrupted: %s", pending.stem)
        _publish(folder / "complete.json", dict(job_type="ISAAC_RELATIVE", job_id=job_id,
                                                 status="UNVERIFIED_WORKER_STATE"))
        raise
    _publish(folder / "complete.json", dict(job_type="ISAAC_RELATIVE", job_id=job_id, status=status))
    execution = result.get("receipt", {}).get("execution", {})
    if (execution.get("safety_events")
            or execution.get("status") in ("SAFE_STOP", "SAFE_STOP_NO_RETRY")):
        raise RuntimeError("Isaac relative job reached a safety stop; inspection required")
    claimed.unlink()
    return True
