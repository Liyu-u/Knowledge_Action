"""Local-only Android bridge to the desktop demo pipeline."""
import json
import os
import socketserver

os.environ["CODEARTS_STRATEGY_MODE"] = "off"
from demo.runner import _run_demo, list_scenarios


def dispatch(request):
    scenes = list_scenarios()
    if request.get("op") == "catalog":
        return {"scenes": scenes}
    instruction = request.get("instruction", "").strip()
    if request.get("op") != "run" or not 1 <= len(instruction) <= 500:
        raise ValueError("请输入 1 至 500 字指令")
    if request.get("scene_id") not in {s["id"] for s in scenes}:
        raise ValueError("请重新选择场景")
    return _run_demo(dict(scene_id=request["scene_id"], instruction=instruction, engine="rule"))


class Bridge(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        try:
            line = self.rfile.readline(8192)
            if not line.endswith(b"\n"):
                return
            response = dispatch(json.loads(line))
        except Exception as exc:
            response = {"error": str(exc)[:240]}
        self.wfile.write(json.dumps(response, ensure_ascii=False, allow_nan=False).encode()+b"\n")


if __name__ == "__main__":
    with socketserver.TCPServer(("127.0.0.1", 8766), Bridge) as server:
        print("Android / Mock · 127.0.0.1:8766", flush=True)
        server.serve_forever()
