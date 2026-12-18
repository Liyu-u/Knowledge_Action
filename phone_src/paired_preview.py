"""Opt-in read-only planning. Never opens an execution transport."""
import json
from uuid import uuid4

from integration.paired_transfer import check_plan, verify_frame
from integration.strategy_policy import DEFAULT_CAPABILITIES
from integration.adapters import intent, strategy

if __package__:
    from .model_link import ModelLink
else:
    from model_link import ModelLink


def split(text, bridge):
    prompt = """只识别两个独立、有先后次序的物体搬运请求。每步必须明确物体和目的区域。
只返回 JSON 对象 {"steps":["第一步原文","第二步原文"]}。逐字复制两个子句，去掉连接词和分隔符，
不可改写、补词或丢失限制。否定、条件、指代、交换、额外动作或不确定时返回 {"steps":[]}。"""
    reply = bridge.create(model=bridge.request("models")["intent"], temperature=0,
                          response_format={"type":"json_object"}, max_tokens=512,
                          messages=[dict(role="system",content=prompt),dict(role="user",content=text)])
    choice = reply.choices[0]
    data = json.loads(choice.message.content)
    steps = data.get("steps") if isinstance(data, dict) else None
    if (choice.finish_reason != "stop" or not isinstance(steps, list) or len(steps) != 2
            or not all(isinstance(s, str) and s.strip() for s in steps)):
        raise ValueError("需要两条独立、明确的搬运指令")
    first, second = steps
    original = text.strip().removesuffix("。")
    if not any(original == prefix + first + sep + second
               for prefix in ("", "先", "请先", "首先")
               for sep in ("，再", "，然后", "，接着", "；然后", ",再", ",然后", "再")):
        raise ValueError("模型拆分与原指令不一致")
    return steps, reply.id


def compile_step(p, command, bridge):
    rid = "run-" + uuid4().hex
    task = intent.run(dict(instruction=command, perception=p, engine="llm", correlation_id=rid),
                      planner=bridge.planner())
    if task["status"] != "READY" or not task["execution_allowed"]:
        raise ValueError(str(task["blocking_reasons"]))
    bridge.policy = "quality"
    result = strategy.run(dict(task, capabilities=DEFAULT_CAPABILITIES), provider=bridge)
    if not result.get("success"):
        raise ValueError(result.get("message") or "策略生成失败")
    plan = dict(id=rid, task=task, strategy=result, instruction=command)
    check_plan(p, plan)
    return plan


def preview(observation, instruction, link):
    frame = json.loads(observation)["perception"]
    bridge = ModelLink(link)
    commands, request_id = split(instruction, bridge)
    plans = [compile_step(frame, cmd, bridge) for cmd in commands]
    goals = [check_plan(frame, plan) for plan in plans]
    if any(a == b for a,b in zip(*goals)):
        raise ValueError("物体或目的区域重复，请确认任务")
    return json.dumps(dict(preview_only=True, instruction=instruction, split_request=request_id,
                           goals=goals, plans=plans), ensure_ascii=False)

def refresh_second(before, receipt, preview_result, link):
    """Read-only. Never use a pre-motion strategy on a post-motion frame."""
    first, second = preview_result["plans"]
    goals = [check_plan(before, plan) for plan in (first, second)]
    if [list(g) for g in goals] != preview_result["goals"]:
        raise ValueError("预览目标不一致")
    latest = verify_frame(before, receipt, goals[:1])
    # Rebind the original instruction against fresh RGB-D, keeping the same IDs.
    new = compile_step(latest, second["instruction"], ModelLink(link))
    if check_plan(latest, new) != goals[1]:
        raise ValueError("第二步目标变化，需要重新确认")
    return new
