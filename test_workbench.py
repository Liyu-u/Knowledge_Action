import pytest
from workbench import dispatch

@pytest.mark.parametrize("scene", dispatch({"op":"catalog"})["scenes"], ids=lambda s:s["id"])
def test_scenario(scene):
    for item in [{"instruction":scene["instruction"]}]+scene["commands"]:
        response = dispatch(dict(op="run",scene_id=scene["id"],instruction=item["instruction"]))
        r=response["result"]
        assert r["status"] == item.get("expected",scene["expected"])
        if r["status"]=="SUCCEEDED":
            assert all(r[k] for k in ("task","strategy","execution","feedback"))
        if scene["id"]=="tracecoder_repair":
            assert r["retry_count"]==1
        if r["status"]=="SAFE_STOP":
            assert r["backend_snapshot"]["safe_stopped"]

