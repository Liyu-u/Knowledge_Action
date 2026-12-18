"""Bounded breadth-first search over discrete, single-occupancy tabletop slots."""
from collections import deque


def search(state, goals, limit=2000):
    blocks=state["blocks"]
    slots=tuple(sorted(state["occupied"]))
    names=tuple(sorted(blocks))
    start=tuple(blocks[k]["region"] for k in names)
    if None in start or any(len(ids)>1 for ids in state["occupied"].values()):
        raise ValueError("unknown or shared source slot")
    targets={}
    for group in goals:
        for obj,slot in group.items():
            if obj not in blocks or slot not in slots or obj in targets:
                raise ValueError("invalid goal")
            targets[obj]=slot
    if len(set(targets.values()))!=len(targets):
        raise ValueError("conflicting destinations")
    queue=deque([(start,0,[])])
    seen=set()
    while queue:
        layout,index,path=queue.popleft()
        positions=dict(zip(names,layout))
        while index<len(goals) and all(positions[k]==v for k,v in goals[index].items()):
            index+=1
        if index==len(goals):
            return path
        if (layout,index) in seen:
            continue
        seen.add((layout,index))
        if len(seen)>limit:
            raise ValueError("search budget exhausted")
        for obj in goals[index]:
            if not blocks[obj]["movable"]:
                continue
            for dest in slots:
                if dest in layout or dest not in blocks[obj]["fits"]:
                    continue
                updated=tuple(dest if name==obj else positions[name] for name in names)
                queue.append((updated,index,path+[(obj,dest)]))
    raise ValueError("no legal plan")
