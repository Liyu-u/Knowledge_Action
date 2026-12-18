import pytest
from modules.intent_understanding.multimodal import preview
from modules.perception.service import observe_scene
from tests.helpers.schema_validate import load_schema, validate

COMMAND = "把红色方块放到绿色方块上"


def check(words, quality="READY"):
    scene = observe_scene({"scene_id": "stacking_cubes"})
    scene["quality"] = {"status": quality}
    task = preview(b"audio", b"image", transcribe=lambda _: words, perceive=lambda _: scene)
    assert validate(task, load_schema("task.schema.json")) == []
    assert not task["execution_allowed"]
    return task


def test_grounding():
    task = check([COMMAND, COMMAND + "。"])
    assert task["target_ids"] == ["red_cube"]
    assert task["destination_id"] == "green_cube"
    assert task["status"] != "READY"


@pytest.mark.parametrize("words", [[], [COMMAND, "不要" + COMMAND], ["拿起这个"]])
def test_ask(words):
    assert check(words)["status"] == "NEEDS_CLARIFICATION"


def test_bad_frame():
    assert "PERCEPTION_QUALITY_DEGRADED" in check([COMMAND], "BAD")["blocking_reasons"]


def test_asr_single_utterance():
    from types import SimpleNamespace
    from modules.intent_understanding.multimodal import chinese_asr

    def transcribe(*, audio, language):
        assert language == "Chinese" and audio == "sample.wav"
        return [SimpleNamespace(text=COMMAND)]

    assert chinese_asr(SimpleNamespace(transcribe=transcribe))("sample.wav") == [COMMAND]


@pytest.mark.parametrize("bad", [{"schema_version": []}, {"quality": {"status": "BAD", "reasons": None}}])
def test_bad_sensor_metadata(bad):
    from modules.intent_understanding.adapter import run
    assert run({"instruction": COMMAND, "perception": bad})["status"] == "BLOCKED"
