"""Optional, paired model transport. No client-supplied executable or URL."""
import json
import os
import urllib.request
from integration.contract_validation import assert_contract
from integration.strategy_policy import DEFAULT_CAPABILITIES, validate_strategy
from modules.strategy_generation.codearts_agent import CodeArtsStrategyClient


def dispatch(req):
    if os.getenv("KA_MODELS") != "1":
        raise ValueError("模型通道尚未启用")
    op = req["op"]
    models = dict(intent=os.getenv("RIA_DEEPSEEK_MODEL", "deepseek-flash"),
                  feedback=os.environ["TRACECODER_LLM_MODEL"],
                  policy=os.getenv("CODEARTS_STRATEGY_POLICY", "planner"))
    if models["policy"] not in ("planner", "quality", "max"):
        raise ValueError("策略配置错误")
    use_ds = os.getenv("KA_STRATEGY_PROVIDER") == "deepseek"
    if op == "models":
        if not all(os.getenv(name) for name in ("RIA_DEEPSEEK_API_KEY", "TRACECODER_LLM_API_KEY")):
            raise ValueError("模型凭据未配置")
        if not use_ds and not CodeArtsStrategyClient().availability()["available"]:
            raise ValueError("CodeArts CLI 不可用")
        return models
    if op in ("intent", "feedback"):
        payload = req["payload"]
        prefix = "RIA_DEEPSEEK" if op == "intent" else "TRACECODER_LLM"
        url = os.getenv(prefix+"_BASE_URL", "https://api.deepseek.com").rstrip("/")
        if not url.startswith("https://") or payload.get("model") != models[op]:
            raise ValueError("模型配置不匹配")
        allowed = {"model","messages","temperature","max_tokens","response_format","thinking","reasoning_effort"}
        if set(payload)-allowed or not 1 <= payload["max_tokens"] <= 16384:
            raise ValueError("模型参数无效")
        request = urllib.request.Request(url+"/chat/completions", json.dumps(payload).encode(),
            {"Content-Type":"application/json","Authorization":"Bearer "+os.environ[prefix+"_API_KEY"]})
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read(2097152))
    if op not in ("generate", "review"):
        raise ValueError("未知模型请求")
    task = dict(req["task"])
    task.pop("capabilities", None)
    assert_contract(task, "task.v1")
    if task["status"] != "READY" or not task["execution_allowed"]:
        raise ValueError("任务未就绪")
    task["capabilities"] = DEFAULT_CAPABILITIES
    client = CodeArtsStrategyClient()
    if op == "generate":
        return deepseek_strategy(task) if use_ds else client.generate(task)
    if req["round_no"] not in (1,2) or not validate_strategy(
            req["strategy"], task=task, capabilities=DEFAULT_CAPABILITIES)["passed"]:
        raise ValueError("审查请求无效")
    if use_ds:
        return deepseek_strategy(task, req["strategy"], req["round_no"])
    return client.review(task, req["strategy"], round_no=req["round_no"])


def serve(stream):
    try:
        line = stream.readline(524288)
        if line.endswith(b"\n"):
            return {"result": dispatch(json.loads(line))}
    except Exception:
        # Provider exceptions may contain credentials or private workspace paths.
        pass
    return {"error":"模型通道不可用，请核对服务配置或请求格式"}


def deepseek_strategy(task, candidate=None, round_no=1):
    """Use the original constrained B contract and local validator."""
    from modules.strategy_generation import codearts_agent as b
    prompt = (b._build_prompt(task) if candidate is None else
              b._build_review_prompt(task, candidate, round_no))
    model = os.environ.get("RIA_DEEPSEEK_MODEL", "deepseek-flash")
    payload = dict(model=model, messages=[dict(role="user", content=prompt+
        " 请直接输出 JSON 对象，省略包裹标记。")], temperature=0, max_tokens=4096,
        thinking={"type":"disabled"}, response_format={"type":"json_object"})
    response = dispatch(dict(op="intent",payload=payload))
    trace = dict(provider="deepseek", model=model, request_id=response["id"], fallback=False)
    value = json.loads(response["choices"][0]["message"]["content"])
    if candidate is not None:
        errors = b.validate_review(value)
        if not errors and value["status"] != "PASS":
            errors = ["REVIEW_REJECTED"]
        return dict(success=not errors, error=str(errors) if errors else None, review=value, trace=trace)
    errors = b.validate_strategy(value,task)
    if not errors:
        value = b._ensure_bounded_grasp_recovery(value)
        errors = b.validate_strategy(value,task)
    if errors:
        return dict(success=False, error=str(errors), trace=trace)
    value.update(success=True, blocked=False, mode="deepseek", provenance=trace,
                 validation=dict(passed=True,errors=[]))
    return dict(success=True, strategy=value, trace=trace)

