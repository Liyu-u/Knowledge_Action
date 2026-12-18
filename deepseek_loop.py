import json, os, uuid, sys
from pathlib import Path
from phone_src import engine
from modules.executor.mock_backend import MockBackend
from integration.adapters.executor import ExecutorAdapter
from model_gateway import dispatch


class LocalTransport:
    def __init__(self, scene, failures=None):
        self.scene = scene
        self.backend = MockBackend.from_perception(scene, failures=failures)
        self.executor = ExecutorAdapter(self.backend)
        self.calls = []

    def request(self, line):
        req = json.loads(line)
        data = dispatch(req)
        op = req["op"]
        self.calls.append([op,data.get("id") or data.get("trace",{}).get("request_id")])
        print(op, self.calls[-1][1], data.get("error"))
        return json.dumps(dict(result=data))

    def pending(self):
        return "{}"

    def observe(self, smart):
        return json.dumps(dict(id="run-"+uuid.uuid4().hex, perception=self.scene))

    def exchange(self, obs, plan):
        ab = json.loads(plan)
        strategy = ab["strategy"]
        c = self.executor.run(strategy)
        print("C Mock",c["status"])
        c.update(input_strategy_sha256=engine.digest(strategy),
                 input_perception_sha256=engine.digest(json.loads(obs)["perception"]))
        after = dict(self.scene, objects=list(self.backend.snapshot()["objects"].values()),
                     provenance={"backend":"mock"})
        return json.dumps(dict(id=ab["id"],execution=c,after=after,can_resume=True))


if __name__=="__main__":
    key = os.environ.pop("KA_KEY")
    root = Path("build/deepseek").resolve()
    root.mkdir(parents=True,exist_ok=True)
    os.environ.update(HOME=str(root), KA_MODELS="1", KA_STRATEGY_PROVIDER="deepseek",
        RIA_DEEPSEEK_API_KEY=key, TRACECODER_LLM_API_KEY=key,
        RIA_DEEPSEEK_BASE_URL="https://api.deepseek.com", TRACECODER_LLM_BASE_URL="https://api.deepseek.com",
        RIA_DEEPSEEK_MODEL="deepseek-flash", TRACECODER_LLM_MODEL="deepseek-flash")
    fault = "--fault" in sys.argv
    recover = "--recover" in sys.argv
    link=LocalTransport(json.loads(next(Path("evidence").glob("run-8f95*/perception.json")).read_bytes()), {"grasp":2} if fault else {"grasp":1} if recover else None)
    result=json.loads(engine.run_task("把左边的红色方块放到中间区域","llm",link,"quality"))
    result["calls"]=link.calls
    (root/("fault.json" if fault else "recovery.json" if recover else "summary.json")).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print({k:v for k,v in result.items() if k not in ("provider","calls")})
    if fault:
        assert result.get("status")=="SAFE_STOP" and result["retry_count"]==0 and not result["verified"]
    elif not result.get("verified"):
        raise SystemExit(1)
