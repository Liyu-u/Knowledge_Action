"""Entry point for relative placement on a dedicated Isaac worker."""
from .relative_session import preview_relative_resample, run_relative_session
from .relative_xy import interpret


def run_relative_job(job, session, model_bridge, calibration, feedback_tolerances, *, read_only=False):
    """Run one admitted job. The caller owns the Isaac world for the entire call."""
    if job.get("job_type") != "ISAAC_RELATIVE":
        raise ValueError("Not a relative placement job")
    instruction = job["instruction"]
    # Interpret once. Fresh-frame validation resolves the same intent again.
    model, request_id = interpret(instruction, model_bridge)
    if read_only:
        result = preview_relative_resample(session, instruction, model, calibration)
    else:
        result = run_relative_session(session, instruction, model, calibration, feedback_tolerances)
    return dict(id=job["run_id"], model_request_id=request_id, **result)
