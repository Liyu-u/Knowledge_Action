"""Shadow mode. No network, no live executor, no access to expected labels."""
from uuid import uuid4
from integration.experimental.world import world
from integration.experimental.visibility import prepare
from integration.experimental.planner import search
from integration.adapters.executor import ExecutorAdapter
from integration.adapters import strategy
from integration.strategy_policy import DEFAULT_CAPABILITIES, validate_strategy
from modules.executor.mock_backend import MockBackend
from .bench import benchmark,report


def simulate(command,obs,backend):
    if type(backend) is not MockBackend:
        raise TypeError("Mock only")
    initial=backend.snapshot()
    if initial["safe_stopped"] or initial["held_id"] is not None:
        return "block",[],"backend not ready"
    try:
        state,goals,moves=prepare(command,obs)
        if initial["objects"] != {o["id"]:o for o in obs["objects"]}:
            return "block",[],"stale observation"
    except ValueError as exc:
        return "block",[],str(exc)
    if not moves:
        return "noop",[],"no action required"
    executor=ExecutorAdapter(backend)
    history=[]
    executed=[]
    initial_zones=set(state["occupied"])
    budget=len(moves)+2
    while moves:
        if len(history)>=budget:
            return "failed",history,"replan budget exhausted"
        obj,dest=moves[0]
        if state["occupied"][dest]:
            return "failed",history,"destination occupied"
        task=dict(schema_version="task.v1",task_id=str(uuid4()),action="pick_and_place",
                  target_ids=[obj],destination_id=dest,execution_allowed=True,
                  status="READY",constraints=[],blocking_reasons=[])
        plan=strategy.run(dict(**task,capabilities=DEFAULT_CAPABILITIES))
        if not plan.get("success") or not validate_strategy(plan,task=task,capabilities=DEFAULT_CAPABILITIES)["passed"]:
            return "failed",history,"invalid plan"
        receipt=executor.run(plan)
        executed.append((obj,dest))
        history.append(receipt["steps"])
        if receipt["status"]!="SUCCEEDED":
            return "failed",history,receipt["status"]
        snapshot=backend.snapshot()
        if snapshot["safe_stopped"] or snapshot["held_id"] is not None:
            return "failed",history,"backend not ready"
        current=snapshot["objects"]
        if current.keys()!=initial["objects"].keys():
            return "failed",history,"object inventory changed"
        for key,old in initial["objects"].items():
            new=current[key]
            if (new.get("id")!=key or old.get("attributes")!=new.get("attributes")
                    or old.get("dimensions")!=new.get("dimensions")
                    or (key in state["occupied"] and old!=new)):
                return "failed",history,"object or zone changed"
        try:
            partial=bool(obs["quality"]["occluded_objects"])
            state=world(dict(obs,objects=list(current.values())),partial_zones=partial)
            if state["occupied"].keys()!=initial_zones:
                return "failed",history,"zone inventory changed"
            if (state["blocks"].get(obj,{}).get("region")!=dest
                    or state["occupied"].get(dest)!=[obj]):
                return "failed",history,"postcondition failed"
            # Keep the original identities and destinations even for swaps.
            # Parsing "swap" again would silently change the goal.
            moves=search(state,goals)
            if partial and moves:
                return "failed",history,"partial visibility forbids replanning"
        except ValueError as exc:
            return "failed",history,str(exc)
    if not all(state["blocks"][k]["region"]==v for goal in goals for k,v in goal.items()):
        return "failed",history,"goal incomplete"
    return "done",history,str(executed)


def shadow(case,obs,backend):
    return simulate(case["cmd"],obs,backend)


if __name__=="__main__":
    report(benchmark(shadow),"shadow")
