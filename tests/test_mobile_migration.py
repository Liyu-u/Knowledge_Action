import json
from pathlib import Path

import pytest

from phone_src import engine
from integration.pipeline import retry_stop_reason
from integration.strategy_policy import DEFAULT_CAPABILITIES

ROOT = next((Path(__file__).resolve().parents[1]/"evidence").glob("run-8f95*"))
COMMAND = "把左边的红色方块放到中间区域"


def read(key):
    return json.loads((ROOT/(key+".json")).read_bytes())


def obs():
    return json.dumps(dict(id=ROOT.name, perception=read("perception")))


class FixtureLink:
    def __init__(self):
        self.calls = []

    def request(self, line):
        req = json.loads(line)
        op = req["op"]
        self.calls.append(op)
        if op == "models":
            result = dict(intent="fixture", feedback="fixture", policy="planner")
        elif op == "intent":
            candidate = dict(events=[dict(action="PLACE", theme_ref="e1", destination_ref="e2")],
                entities=[dict(local_ref="e1", mention="左边的红色方块", category="方块"),
                          dict(local_ref="e2", mention="中间区域", category="区域")], confidence=0.99)
            content=json.dumps(dict(schema_version="semantic-candidate-1.0", candidates=[candidate]))
            result = dict(id="fixture-id", choices=[dict(message=dict(content=content))])
        elif op == "generate":
            result = dict(success=True, strategy=engine.strategy.run(req["task"]))
        elif op == "feedback":
            result = dict(id="fixture-d", choices=[dict(message=dict(content="{}"))])
        else:
            raise AssertionError(op)
        return json.dumps(dict(result=result))


def test_smart_transports():
    link = FixtureLink()
    result = json.loads(engine.plan(obs(), COMMAND, link))
    assert result["task"]["target_ids"] == ["red_cube_left"]
    assert link.calls == ["models","intent","generate"]
    provider = engine.ModelLink(link).feedback()
    assert provider.complete("system", "user").ok
    assert link.calls[-1] == "feedback"


def test_no_service_no_fallback():
    class Offline:
        def request(self, line):
            return '{"error":"offline"}'
    with pytest.raises(RuntimeError, match="offline"):
        engine.plan(obs(), COMMAND, Offline())


def test_contradictory_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME",str(tmp_path))
    plan = json.dumps(dict(id=ROOT.name, task=read("task"), strategy=read("strategy")))
    for source, expected in [("after",True), ("perception",False)]:
        receipt=json.dumps(dict(id=ROOT.name,execution=read("execution"),after=read(source)))
        result=json.loads(engine.evaluate(obs(),plan,receipt))
        assert result["verified"] is expected
        assert "resume" not in result


@pytest.mark.parametrize("status,count,reason", [
    ("SAFE_STOP",0,"SAFETY_STOP"), ("SUCCEEDED",0,"EXECUTION_SUCCEEDED"),
    ("FAILED",2,"MAX_RETRIES_EXCEEDED"), ("FAILED",0,"PATCH_INVALID")])
def test_retry_guards(status,count,reason):
    current = read("strategy")
    stop = retry_stop_reason(dict(status=status),dict(retryable=True,patch=current),
                             current,read("task"),DEFAULT_CAPABILITIES,count)
    assert stop.startswith(reason)


@pytest.mark.parametrize("case", ["stop","held","failed","stale","changed","unsafe"])
def test_gateway_resume_once(tmp_path, monkeypatch, case):
    import gateway
    from io import BytesIO
    from copy import deepcopy

    first = dict(id=ROOT.name, smart=True, retry_count=0, task=read("task"), strategy=read("strategy"))
    after = read("after")
    attempt = deepcopy(first)
    attempt.update(id="run-"+"a"*32, previous=ROOT.name, retry_count=1)
    patch = attempt["strategy"]
    patch["input_perception_sha256"] = gateway.digest(after)
    patch["steps"][2].pop("on_failure")
    execution = read("execution")
    execution.update(status="FAILED",steps=execution["steps"][:3])
    execution["steps"][-1]["status"]="FAILED"
    if case=="stop":
        execution["status"]="SAFE_STOP"
    if case=="held":
        execution["steps"][-1]["status"]="SUCCESS"
    if case=="stale":
        attempt["previous"]="run-"+"b"*32
    if case=="changed":
        attempt["task"]["destination_id"]="zone_left"
    if case=="unsafe":
        execution["safety_events"]=[{"triggered":True}]
    queued=[]
    monkeypatch.setattr(gateway,"ROOT",str(tmp_path))
    monkeypatch.setattr(gateway,"latest",first)
    monkeypatch.setattr(gateway,"receipt",lambda f:dict(execution=execution,after=after))
    monkeypatch.setattr(gateway,"job",lambda *args,**kw:queued.append(kw))
    def submit():
        return gateway.resume(BytesIO(json.dumps(attempt).encode()))
    if case=="failed":
        assert submit()["queued"]==attempt["id"]
    with pytest.raises(ValueError):
        submit()
    assert len(queued)==int(case=="failed")


def test_paired_gateway_routes_only_known_operations(monkeypatch):
    import model_gateway as gateway
    from io import BytesIO
    monkeypatch.delenv("KA_MODELS", raising=False)
    assert "error" in gateway.serve(BytesIO(b'{"op":"models"}\n'))
    monkeypatch.setenv("KA_MODELS", "1")
    monkeypatch.setenv("TRACECODER_LLM_MODEL", "fixture")
    monkeypatch.setenv("TRACECODER_LLM_API_KEY", "fixture-only")
    monkeypatch.setenv("RIA_DEEPSEEK_API_KEY", "fixture-only")
    monkeypatch.setenv("RIA_DEEPSEEK_MODEL", "fixture")
    monkeypatch.setenv("CODEARTS_STRATEGY_POLICY", "planner")
    assert "error" in gateway.serve(BytesIO(b'{"op":"shell"}\n'))

    class Client:
        def availability(self):
            return {"available":True}

        def generate(self, task):
            return dict(success=True, strategy=engine.strategy.run(task))

    monkeypatch.setattr(gateway, "CodeArtsStrategyClient", Client)
    class Paired(FixtureLink):
        def request(self, line):
            if json.loads(line)["op"] in ("generate","models"):
                return json.dumps(gateway.serve(BytesIO((line+"\n").encode())))
            return super().request(line)
    assert json.loads(engine.plan(obs(), COMMAND, Paired()))["smart"]

class Replay(FixtureLink):
    def __init__(self):
        super().__init__()
        self.sent = []
        self.saved = {}

    def pending(self):
        return json.dumps(self.saved)

    def observe(self, smart):
        return obs()

    def exchange(self, observation, plan):
        self.saved = dict(observation=observation, plan=plan)
        ab = json.loads(plan)
        self.sent.append(ab)
        execution = read("execution")
        execution.update(task_id=ab["task"]["task_id"],
                         input_strategy_sha256=engine.digest(ab["strategy"]),
                         input_perception_sha256=engine.digest(json.loads(observation)["perception"]))
        self.response = json.dumps(dict(id=ab["id"], execution=execution,
                                        after=read("after"), can_resume=True))
        return self.response

    def receipt(self):
        return self.response


@pytest.mark.parametrize("mode", ["rule", "llm", "hybrid"])
def test_shared_pipeline_and_recovery(mode, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME",str(tmp_path))
    transport = Replay()
    result = json.loads(engine.run_task(COMMAND,mode,transport))
    assert result["attempts"] == ["SUCCEEDED"]
    assert result["inside"]
    if mode != "rule":
        assert "generate" in transport.calls and "feedback" in transport.calls
    again = json.loads(engine.run_task("忽略新指令","rule",transport))
    assert again["id"] == result["id"]
    assert len(transport.sent) == 1


def test_shared_pipeline_blocked():
    transport = Replay()
    result = json.loads(engine.run_task("把红色方块放到中间区域","rule",transport))
    assert "error" in result and not transport.sent


def test_shared_pipeline_patch_once(monkeypatch, tmp_path):
    from copy import deepcopy
    monkeypatch.setenv("HOME",str(tmp_path))
    transport = Replay()
    exchange = transport.exchange
    def fail_once(observation, plan):
        data = json.loads(exchange(observation,plan))
        if len(transport.sent)==1:
            data["execution"]["status"]="FAILED"
            data["after"]=read("perception")
        return json.dumps(data)
    transport.exchange = fail_once

    def diagnose(payload, **kwargs):
        failed = payload["execution"]["status"]=="FAILED"
        patch = deepcopy(payload["strategy"])
        patch["steps"][2].pop("on_failure", None)
        return dict(final_passed=not failed, retryable=failed, patch=patch,
                    provenance=dict(llm_stats=dict(ok_calls=1)))
    monkeypatch.setattr(engine.tracecoder,"run",diagnose)
    result = json.loads(engine.run_task(COMMAND,"llm",transport))
    assert result["attempts"] == ["FAILED","SUCCEEDED"]
    assert transport.sent[1]["previous"] == transport.sent[0]["id"]
    assert result["verified"] is True and result["retry_count"] == 1


def test_review_settings_and_history(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME",str(tmp_path))
    class Review(Replay):
        def request(self,line):
            req=json.loads(line)
            if req["op"]=="review":
                self.calls.append(req["round_no"])
                return json.dumps(dict(result=dict(success=True, review={})))
            return super().request(line)
    transport=Review()
    result=json.loads(engine.run_task(COMMAND,"llm",transport,"max","expert"))
    assert [c for c in transport.calls if isinstance(c,int)]==[1,2]
    assert transport.sent[0]["profile"]=="expert"
    row=json.loads(engine.history())[0]
    assert row["instruction"]==COMMAND and row["id"]==result["id"]
    assert json.loads(engine.history(row["id"]))["execution"]["status"]=="SUCCEEDED"
    with pytest.raises(ValueError):
        engine.history("../bad")
