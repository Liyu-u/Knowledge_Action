"""Restricted Chinese goal parser for shadow evaluation. Unknown clauses block the whole request."""
import re

COLORS={"红":"red","蓝":"blue","绿":"green"}
AREAS={"左侧":"zone_left","中间":"zone_center","右侧":"zone_right"}
BLOCK=r"(?:[红蓝绿]色|左边的|右边的)?方块"
ZONE=r"(?:左侧|中间|右侧)区域"
PREFIX=r"(?:麻烦你|请你|请)?"
MOVE=rf"{PREFIX}(?:把|将)({BLOCK})(?:放到|搬到|移动到|移至|挪到|移到)({ZONE})"
DEST_FIRST=rf"{PREFIX}(?:在)?({ZONE})(?:放|放置|摆放)(?:一个|一块)({BLOCK})"


def normalize(text):
    return text.strip().rstrip("。！!").removesuffix("吧")


def direct_request(text):
    return any(re.fullmatch(pattern,normalize(text)) for pattern in (MOVE,DEST_FIRST))


def understand(text,state):
    blocks=state["blocks"]
    def resolve(name):
        matches=list(blocks)
        if name[0] in COLORS:
            matches=[k for k,v in blocks.items() if v["color"]==COLORS[name[0]]]
        elif name[0] in "左右":
            if not matches:
                raise ValueError("no blocks")
            edge=(min if name[0]=="左" else max)(v["y"] for v in blocks.values())
            matches=[k for k,v in blocks.items() if abs(v["y"]-edge)<0.001]
        if len(matches)!=1:
            raise ValueError("ambiguous or missing block")
        return matches[0]

    def zone(label):
        key=AREAS[label[:-2]]
        if key not in state["occupied"]:
            raise ValueError("unknown region")
        return key

    text=normalize(text)
    swap=re.fullmatch(rf"交换({BLOCK})和({BLOCK})的位置",text)
    if swap:
        a,b=map(resolve,swap.groups())
        if a==b or not all(blocks[k]["region"] for k in (a,b)):
            raise ValueError("unknown exchange endpoints")
        return [dict([(a,blocks[b]["region"]),(b,blocks[a]["region"])])]
    guard=re.fullmatch(rf"如果({ZONE})为空，就({MOVE})，否则不要移动",text)
    if guard:
        area,_,obj,dest=guard.groups()
        goal={resolve(obj):zone(dest)}
        return [] if state["occupied"][zone(area)] else [goal]
    clauses=text.removeprefix("先").split("，再")
    goals=[]
    for clause in clauses:
        move=re.fullmatch(MOVE,clause)
        if move:
            obj,dest=move.groups()
        else:
            reverse=re.fullmatch(DEST_FIRST,clause)
            if not reverse:
                raise ValueError("unsupported clause")
            dest,obj=reverse.groups()
        goals.append({resolve(obj):zone(dest)})
    if len(set().union(*goals))!=len(goals):
        raise ValueError("conflicting targets")
    return goals
