"""Runtime-scoped transports. Agent.call serializes Android calls."""
import json
from types import SimpleNamespace

from modules.intent_understanding import adapter as intent
from modules.evaluator.tracecoder.llm_provider import LLMConfig, LLMProvider


class ModelLink:
    def __init__(self, link):
        self.link = link

    def request(self, op, **payload):
        data = json.loads(str(self.link.request(json.dumps(dict(op=op, **payload), ensure_ascii=False))))
        if "error" in data:
            raise RuntimeError(data["error"])
        return data["result"]

    def create(self, **kwargs):
        kwargs.pop("timeout", None)
        kwargs.update(kwargs.pop("extra_body", {}))
        data = self.request("intent", payload=kwargs)
        return json.loads(json.dumps(data), object_hook=lambda d: SimpleNamespace(**d))

    def generate(self, task):
        return self.request("generate", task=task)

    def review(self, task, strategy, *, round_no=1):
        return self.request("review", task=task, strategy=strategy, round_no=round_no)



    def planner(self):
        models = self.request("models")
        self.policy = models["policy"]
        planner = intent.LLMPlanner(api_key="paired", model=models["intent"])
        planner._client = SimpleNamespace(chat=SimpleNamespace(completions=self))
        return planner

    def feedback(self):
        return LLMProvider(LLMConfig(
            api_key="paired", model=self.request("models")["feedback"], mode="required",
            transport=lambda data: self.request("feedback", payload=data)))
