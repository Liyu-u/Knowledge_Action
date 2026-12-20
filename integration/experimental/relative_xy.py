"""Read-only candidates in a calibrated, axis-aligned tabletop projection."""
import re
from math import isfinite


def propose(obj, ref, axis, sign, gap):
    xy = list(ref["xy"])
    a, b = obj["size"], ref["size"]
    if (axis not in (0, 1) or sign not in (-1, 1)
            or any(len(v) != 2 for v in (xy, a, b))
            or not all(isfinite(n) for n in (*xy, *a, *b, gap))
            or gap < 0 or min(*a, *b) <= 0):
        raise ValueError("unverified geometry")
    xy[axis] += sign * ((a[axis] + b[axis]) / 2 + gap)
    return xy


PROMPT = """解析一条桌面搬运指令，仅返回 JSON。范围为把一个物体放到另一个物体左边、右边、前方或后方，
且明确给出两个物体边缘间距（米或厘米）。不得遗漏条件、否定、指代或多步动作。
这些情况返回 {"status":"unsupported"}；仅缺间距返回 {"status":"clarify"}。
支持时返回如下结构。span 和 gap_span 必须逐字摘录原文。
{"status":"goal","target":{"span":"最左边的红色方块","color":"red","rank":"leftmost"},
"reference":{"span":"最右边的蓝色方块","color":"blue","rank":"rightmost"},
"direction_span":"右侧","gap_span":"2厘米"}。
物体可按颜色和可见占地面积描述。最大和最小分别用 largest 和 smallest。rank 可取 leftmost、rightmost、largest、smallest、any，其中 any 表示原文未指定最左或最右。颜色用英文。"""


def interpret(text, bridge):
    import json
    reply = bridge.create(model=bridge.request("models")["intent"], temperature=0,
                          response_format={"type":"json_object"}, max_tokens=512,
                          messages=[dict(role="system", content=PROMPT),
                                    dict(role="user", content=text)])
    choice = reply.choices[0]
    if choice.finish_reason != "stop":
        raise ValueError("模型回复不完整")
    value = json.loads(choice.message.content)
    if not isinstance(value, dict):
        raise ValueError("模型回复格式异常")
    return value, reply.id


def _resolve(selector, scene, axis, right_sign):
    colors = dict(zip("红蓝绿黄白黑", ("red","blue","green","yellow","white","black")))
    span = selector["span"]
    present = {value for char, value in colors.items() if char in span}
    generic = any(word in span for word in ("物体", "东西", "物件"))
    if present != {selector["color"]} or not (generic or any(word in span for word in ("方块", "积木"))):
        raise ValueError("物体描述超出当前范围")
    rank = selector["rank"]
    expected = ("leftmost" if re.search(r"最(?:靠)?左", span) else
                "rightmost" if re.search(r"最(?:靠)?右", span) else "any")
    if "最大" in span or "最小" in span:
        if expected != "any" or ("最大" in span and "最小" in span):
            raise ValueError("多个排序条件需要澄清")
        expected = "largest" if "最大" in span else "smallest"
    if rank != expected:
        raise ValueError("方位描述不一致")
    matches = [(key, obj) for key,obj in scene.items()
               if obj.get("color") == selector["color"] and (generic or obj.get("shape") in ("cube", "cuboid"))]
    if matches and rank in ("largest", "smallest"):
        if any(not obj["visible"] for _, obj in matches):
            raise ValueError("存在遮挡，无法可靠比较占地面积")
        def area(pair):
            x, y = pair[1]["size"]
            if not all(isfinite(v) and v > 0 for v in (x, y)):
                raise ValueError("尺寸不可用")
            return x * y
        matches.sort(key=area, reverse=rank == "largest")
        if len(matches) > 1 and abs(area(matches[0]) - area(matches[1])) <= .1 * max(
                area(matches[0]), area(matches[1])):
            raise ValueError("物体尺寸接近，需要确认")
        matches = matches[:1]
    elif matches and rank != "any":
        ordered = sorted(matches, key=lambda item:item[1]["xy"][axis]*right_sign)
        matches = ordered if rank == "leftmost" else ordered[::-1]
        if len(matches) < 2 or abs(matches[0][1]["xy"][axis] - matches[1][1]["xy"][axis]) > .005:
            matches = matches[:1]
    if len(matches) != 1 or not matches[0][1]["visible"]:
        raise ValueError("物体缺失、被遮挡或存在歧义")
    return matches[0]


def preview(text, model, scene, axis, right_sign, *, landing=None, front_sign=None):
    if re.search(r"不要|不许|禁止|然后|接着|否则|如果|除非|再把|再将|搬回来", text):
        return {"status":"unsupported"}
    status = model.get("status")
    if status in ("unsupported", "clarify"):
        return {"status":status}
    if status != "goal":
        return {"status":"clarify", "reason":"未知模型输出"}
    try:
        spans = [model[k]["span"] for k in ("target", "reference")]
        direction, distance = model["direction_span"], model["gap_span"]
        if not all(span and span in text for span in (*spans, direction, distance)):
            raise ValueError("缺少原文证据")
        if direction not in ("左侧","左边","右侧","右边","前方","后方","前面","后面","前侧","后侧"):
            raise ValueError("不支持该方向")
        cleaned = text
        for span in (*spans, direction, distance):
            cleaned = cleaned.replace(span, "", 1)
        if re.search(r"[左右上下前后]|[0-9]|保持|不能|别|同时|只|转|叠", cleaned):
            raise ValueError("存在未核对的方向或限制")
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(厘米|米)", distance)
        if not match or not re.search(r"边缘|边到边",text):
            raise ValueError("需要明确边缘间距")
        gap = float(match[1]) * (.01 if match[2] == "厘米" else 1)
        a,obj = _resolve(model["target"], scene, axis, right_sign)
        b,ref = _resolve(model["reference"], scene, axis, right_sign)
        if a == b:
            raise ValueError("目标和参照物相同")
        for item in (obj, ref):
            q = item["orientation"]
            if abs(q["w"]) != 1 or any(q[k] != 0 for k in ("x","y","z")):
                raise ValueError("当前只支持轴对齐物体")
        if direction[0] in "前后":
            if front_sign not in (-1, 1):
                raise ValueError("前后方向尚未标定")
            axis = 1 - axis
            sign = front_sign if direction[0] == "前" else -front_sign
        else:
            sign = right_sign if direction[0] == "右" else -right_sign
        if landing is not None:
            from .landing_xy import assess_landing
            result = assess_landing(scene, a, b, axis, sign, gap, **landing)
            if result["status"] == "candidate":
                result.update(target=a, reference=b,
                              relation=dict(axis=axis, sign=sign, gap_m=gap))
            return result
        xy = propose(obj, ref, axis, sign, gap)
        return {"status":"candidate", "target":a, "reference":b, "xy":xy}
    except (KeyError, TypeError, IndexError, ValueError) as exc:
        return {"status":"clarify", "reason":str(exc)}
