"""Read-only speech + image preview. Providers are injected by the caller."""
import re
from uuid import uuid4

from .adapter import _blocked, run


def preview(audio, image, *, transcribe, perceive):
    """transcribe(audio) -> list[str], perceive(image) -> perception.v1."""
    task_id = str(uuid4())

    def stop(reason, question=None):
        result = _blocked(task_id, [reason])
        if question:
            result["status"] = "NEEDS_CLARIFICATION"
            result["diagnostics"]["question"] = question
        return result

    if audio is None or image is None:
        return stop("MISSING_AUDIO_OR_IMAGE")
    try:
        candidates = transcribe(audio)
    except Exception:
        return stop("ASR_FAILED")
    if not isinstance(candidates, list) or not candidates or any(
        not isinstance(s, str) or not s.strip() for s in candidates
    ):
        return stop("NO_TRANSCRIPT", "没听清，请再说一次。")
    # Preserve negation, numbers and clause boundaries.
    choices = list(dict.fromkeys(s.strip().rstrip("。！？!?").strip() for s in candidates))
    if len(choices) != 1 or not choices[0]:
        return stop("ASR_UNCERTAIN", "请再说一次动作、物体和位置。")
    instruction = choices[0]
    try:
        scene = perceive(image)
    except Exception:
        return stop("VISION_FAILED")
    if not isinstance(scene, dict) or scene.get("schema_version") != "perception.v1":
        return stop("INVALID_IMAGE_OBSERVATION")
    if not isinstance(scene.get("quality"), dict):
        return stop("MISSING_IMAGE_QUALITY")
    if not isinstance(scene.get("objects"), list) or not scene["objects"]:
        return stop("NO_VISIBLE_OBJECTS")
    try:
        task = run(dict(task_id=task_id, instruction=instruction, perception=scene, engine="rule"))
    except Exception:
        return stop("INVALID_OBSERVATION")
    if task["status"] != "BLOCKED" and re.search("这个|那个|这[边里]|那[边里]|它", instruction):
        return stop("UNRESOLVED_REFERENCE", "请说出所指物体的颜色、名称或具体位置。")
    task.setdefault("diagnostics", {})["preview"] = {
        "transcript": instruction, "compiler_status": task["status"]
    }
    if task["status"] == "READY":
        task["status"] = "BLOCKED"
        task["blocking_reasons"].append("PREVIEW_ONLY")
    task["execution_allowed"] = False
    return task


def chinese_asr(model):
    """Wrap a loaded Qwen3ASRModel for a single Chinese utterance."""
    def transcribe(audio):
        results = model.transcribe(audio=audio, language="Chinese")
        if len(results) != 1:
            raise ValueError("Expected one utterance")
        return [results[0].text]

    return transcribe
