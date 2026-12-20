"""Opt-in read-only polling for the stable Isaac worker's main thread."""

from .relative_worker_queue import process_relative_once


def poll_with_relative_preview(worker, session_factory, calibration, *, model_bridge=None):
    """Preserve normal queue priority and never open a motion path for previews."""
    root = worker.layout.root
    if any((root / "relative-active").glob("run-*.json")):
        # The stable loop catches exceptions and keeps running. Return before
        # invoking the normal queue so an unresolved claim stays a hard stop.
        return {"status": "RELATIVE_INSPECTION_REQUIRED"}
    outcome = worker.process_once()
    if outcome.get("status") != "IDLE" or any((root / "active").iterdir()):
        return outcome
    processed = process_relative_once(root, session_factory, calibration, {},
                                      model_bridge=model_bridge, read_only=True)
    return {"status": "RELATIVE_PREVIEW"} if processed else outcome
