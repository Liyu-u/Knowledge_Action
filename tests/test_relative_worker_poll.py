import json
from types import SimpleNamespace

from integration.experimental.relative_worker_poll import poll_with_relative_preview


def test_read_only_poll_yields_to_existing_jobs_and_latches_interruption(tmp_path, monkeypatch):
    import integration.experimental.relative_worker_poll as poll

    for name in ("active", "relative-active"):
        (tmp_path / name).mkdir()
    state = {"status": "SUCCEEDED", "legacy_calls": 0}
    relative_calls = []

    def process_existing():
        state["legacy_calls"] += 1
        return {"status": state["status"]}

    def process_relative(*args, **kwargs):
        relative_calls.append(kwargs["read_only"])
        return True

    worker = SimpleNamespace(layout=SimpleNamespace(root=tmp_path), process_once=process_existing)
    monkeypatch.setattr(poll, "process_relative_once", process_relative)
    assert poll_with_relative_preview(worker, None, {})["status"] == "SUCCEEDED"
    assert relative_calls == []
    state["status"] = "IDLE"
    legacy_active = tmp_path / "active/run-legacy.json"
    legacy_active.write_text(json.dumps({"status": "unresolved"}))
    assert poll_with_relative_preview(worker, None, {})["status"] == "IDLE"
    assert relative_calls == []
    legacy_active.unlink()
    assert poll_with_relative_preview(worker, None, {})["status"] == "RELATIVE_PREVIEW"
    assert relative_calls == [True]
    (tmp_path / "relative-active/run-relative.json").touch()
    assert poll_with_relative_preview(worker, None, {})["status"] == "RELATIVE_INSPECTION_REQUIRED"
    assert state["legacy_calls"] == 3

def test_render_clock_attaches_to_existing_camera_product():
    import numpy as np

    from integration.experimental.isaac_render_clock import attach_render_clock

    class Annotator:
        def attach(self, product):
            assert product == "/Render/MyRgbd"

        def get_data(self):
            return self.value

    annotator = Annotator()

    def get_annotator(name):
        assert name == "IsaacReadSimulationTime"
        return annotator

    sensor = SimpleNamespace(_hydra_texture=SimpleNamespace(path="/Render/MyRgbd"))
    clock = attach_render_clock(sensor, registry=SimpleNamespace(get_annotator=get_annotator))
    for sample, expected in (({}, None), ({"data": np.array([1.25])}, 1_250_000_000),
                             ({"simulationTime": 1.5}, 1_500_000_000), (np.nan, None)):
        annotator.value = sample
        assert clock() == expected
