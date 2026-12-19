import io
import json

import pytest

import gateway


RUN_ID = "run-" + "a" * 32


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(gateway, "ROOT", str(tmp_path))
    monkeypatch.setenv("KA_RELATIVE", "1")
    for folder in (".mobile-stage", "relative-inbox", "results"):
        (tmp_path / folder).mkdir()
    return tmp_path


def request(**extra):
    payload = dict(id=RUN_ID, instruction="把红色方块放到蓝色方块左边4厘米", **extra)
    return io.BytesIO(json.dumps(payload).encode() + b"\n")


def test_relative_queue_and_receipt(queue):
    assert gateway.submit_relative(request()) == {"queued": RUN_ID}
    queued = queue / "relative-inbox" / f"{RUN_ID}.json"
    job = json.loads(queued.read_bytes())
    assert job["job_type"] == "ISAAC_RELATIVE"
    assert job["instruction"] == "把红色方块放到蓝色方块左边4厘米"
    assert "task" not in job and "destination" not in job
    queued.unlink()  # Worker claimed the job.
    assert gateway.submit_relative(request()) == {"queued": RUN_ID}
    assert not queued.exists()
    different = io.BytesIO(json.dumps(dict(id=RUN_ID, instruction="其他任务")).encode() + b"\n")
    assert "error" in gateway.submit_relative(different)
    receipt = lambda: gateway.receipt(io.BytesIO(RUN_ID.encode() + b"\n"))
    assert receipt() == {"wait": True}
    folder = queue / "results" / RUN_ID
    folder.mkdir()
    result = dict(id=RUN_ID, status="verified")
    (folder / "relative.json").write_text(json.dumps(result), encoding="utf-8")
    (folder / "complete.json").write_text(
        json.dumps(dict(job_type="ISAAC_RELATIVE", status="SUCCEEDED")), encoding="utf-8")
    assert receipt() == result


def test_relative_gateway_rejects_coordinates_or_disabled_entry(queue, monkeypatch):
    assert "error" in gateway.submit_relative(request(destination=[0.1, 0.2]))
    monkeypatch.delenv("KA_RELATIVE")
    assert "error" in gateway.submit_relative(request())
    assert list((queue / "relative-inbox").iterdir()) == []
