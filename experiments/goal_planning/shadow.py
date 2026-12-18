"""Shadow mode. No network, no live executor, no access to expected labels."""
from uuid import uuid4
from integration.experimental.world import world
from integration.experimental.goals import understand
from integration.experimental.planner import search
from integration.adapters.executor import ExecutorAdapter
from integration.adapters import strategy
from integration.strategy_policy import DEFAULT_CAPABILITIES, validate_strategy
from modules.executor.mock_backend import MockBackend
from .bench import benchmark,report


def simulate(command,obs,backend):
    if type(backend) is not MockBackend:
        raise TypeError("Mock only")
    try:
        state=world(obs)
        goals=understand(command,state)
        moves=search(state,goals)
    except ValueError as exc:
        return "block",[],str(exc)
    if not moves:
        return "noop",[],"no action required"
    executor=ExecutorAdapter(backend)
    history=[]
    for obj,dest in moves:
        if state["occupied"][dest]:
            return "failed",history,"destination occupied"
        task=dict(schema_version="task.v1",task_id=str(uuid4()),action="pick_and_place",
                  target_ids=[obj],destination_id=dest,execution_allowed=True,
                  status="READY",constraints=[],blocking_reasons=[])
        plan=strategy.run(dict(**task,capabilities=DEFAULT_CAPABILITIES))
        if not plan.get("success") or not validate_strategy(plan,task=task,capabilities=DEFAULT_CAPABILITIES)["passed"]:
            return "failed",history,"invalid plan"
        receipt=executor.run(plan)
        history.append(receipt["steps"])
        if receipt["status"]!="SUCCEEDED":
            return "failed",history,receipt["status"]
        snapshot=backend.snapshot()
        state=world(dict(obs,objects=list(snapshot["objects"].values())))
        if snapshot["held_id"] or state["blocks"][obj]["region"]!=dest:
            return "failed",history,"postcondition failed"
    if not all(state["blocks"][k]["region"]==v for goal in goals for k,v in goal.items()):
        return "failed",history,"goal incomplete"
    return "done",history,str(moves)


def shadow(case,obs,backend):
    return simulate(case["cmd"],obs,backend)


if __name__=="__main__":
    report(benchmark(shadow),"shadow")
