import contracts
import json,os
os.environ['CODEARTS_STRATEGY_MODE']='off'
from demo.runner import _run_demo,list_scenarios

def desk(scene='',instruction=''):
    return json.dumps(_run_demo(dict(scene_id=scene,instruction=instruction,engine='rule')) if scene else {'scenes':list_scenarios()},ensure_ascii=False)

def suite():
    count=0
    for s in list_scenarios():
        for cmd in [s]+s['commands']:
            r=json.loads(desk(s['id'],cmd['instruction']))
            if r['result']['status']!=cmd['expected']:raise ValueError((s['id'],r['result']['status'],cmd['expected']))
            count+=1
    return count


from integration.adapters import intent,strategy,tracecoder
from integration.strategy_policy import DEFAULT_CAPABILITIES
import hashlib
def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

from integration.pipeline import retry_stop_reason, run_pipeline
from types import SimpleNamespace
from integration.strategy_policy import validate_strategy
from integration.transfer_check import check_transfer
from pathlib import Path
from uuid import uuid4
if __package__:
    from .model_link import ModelLink
else:
    from model_link import ModelLink


def _single_only(cmd):
    import re
    parts = re.split(r"(?:[，,；;。]\s*(?:接着|然后|再)|再把|再将)", cmd)
    if sum(bool(re.search(r"放到|放入|移到|移至|搬到|挪到|移动到|移动|搬运", part))
           for part in parts) >= 2:
        raise ValueError("检测到多次搬运，单任务入口不会只执行第一步。请分开提交或使用双任务预览。")


def preview_pair(cmd, link):
    if __package__:
        from .paired_preview import preview
    else:
        from paired_preview import preview
    for row in json.loads(history()):
        if row.get("verified"):
            saved = json.loads(history(row["id"]))
            frame = saved["perception"]
            if frame.get("provenance", {}).get("backend") == "isaac_camera_rgbd":
                result = json.loads(preview(json.dumps({"perception":frame}),cmd,link))
                return json.dumps(dict(source=row["id"], goals=result["goals"],
                                       preview_only=True),ensure_ascii=False)
    raise ValueError("没有可用的历史仿真相机记录")


def plan(observation, cmd, link=None):
    _single_only(cmd)
    msg = json.loads(observation)
    if 'error' in msg:
        raise ValueError(msg['error'])
    p = msg['perception']
    bridge = ModelLink(link) if link is not None else None
    a = intent.run(dict(instruction=cmd, perception=p, engine='llm' if bridge else 'rule',
                        correlation_id=msg['id']), planner=bridge.planner() if bridge else None)
    if a['status'] != 'READY' or not a['execution_allowed']:
        raise ValueError(str(a.get('blocking_reasons')))
    b = strategy.run({**a, 'capabilities': DEFAULT_CAPABILITIES}, provider=bridge)
    if not b['success']:
        raise ValueError(b.get('message'))
    check = validate_strategy(b, task=a, capabilities=DEFAULT_CAPABILITIES)
    if not check['passed']:
        raise ValueError(str(check['errors']))
    check_transfer(p, a, b)
    b['input_perception_sha256'] = digest(p)
    return json.dumps(dict(id=msg['id'], task=a, strategy=b, smart=bool(bridge),
                           retry_count=0), ensure_ascii=False)


def _assess(observation, plan_data, execution, link=None, query_only=False):
    msg, ab, ex = map(json.loads, (observation, plan_data, execution))
    if 'error' in ex:
        raise ValueError(ex['error'])
    rid, p = msg['id'], msg['perception']
    a, b, c = ab['task'], ab['strategy'], ex['execution']
    after = ex.get('after') or {}
    if (ab.get('id', rid) != rid or ex['id'] != rid or c['task_id'] != a['task_id']
            or c['input_strategy_sha256'] != digest(b) or c['input_perception_sha256'] != digest(p)):
        raise ValueError('执行结果与本次计划不一致')
    count = ab.get('retry_count', 0)
    smart = ab.get('smart', False)
    payload = dict(task=a, strategy=b, execution=c, perception=p, perception_after=after,
                   run_id=rid, live_acceptance=True, capabilities=DEFAULT_CAPABILITIES,
                   tracecoder_profile=ab.get('profile'), retry_count=count, tracecoder_context=dict(retry_count=count))
    # A safety stop must remain reportable even when the provider is offline.
    needs_model = smart and c["status"] != "SAFE_STOP"
    d = tracecoder.run(payload, provider=ModelLink(link).feedback() if needs_model else None)
    reason = retry_stop_reason(c, d, b, a, DEFAULT_CAPABILITIES, count)
    stats = d.get("provenance", {}).get("llm_stats") or {}
    model_ok = not smart or (stats.get("ok_calls", 0) > 0 and not stats.get("fallback_calls"))
    if not model_ok and reason != "SAFETY_STOP":
        reason = "MODEL_FEEDBACK_UNVERIFIED"
    poses = {x['id']: x for x in after.get('objects', [])}
    target, dest = a['target_ids'][0], a['destination_id']
    inside = None
    try:
        obj, zone = poses[target], poses[dest]
        inside = all(abs(obj['pose'][k]-zone['pose'][k]) <=
                     (zone['dimensions'][dim]-obj['dimensions'][dim])/2
                     for k, dim in [('x','depth'),('y','width')])
    except (KeyError, TypeError):
        pass
    result = dict(id=rid, target=target, zone=dest, retry_count=count,
                  steps=[x['action']+' '+x['status'] for x in c['steps']],
                  status=c['status'], passed=d.get('final_passed'), inside=inside,
                  verified=bool(model_ok and d.get('final_passed') and inside), stop_reason=reason,
                  provider=d.get('provenance', {}))
    if not reason and (not smart or query_only or not ex.get("can_resume") or inside is None):
        result["stop_reason"] = "RESUME_UNAVAILABLE"
        d = dict(d, retryable=False)
    if not model_ok:
        d = dict(d, retryable=False)
    result.update(root_id=ab.get("root_id", rid), instruction=ab.get("instruction", ""),
                  mode=ab.get("mode", "llm" if smart else "rule"))
    folder = Path(os.environ['HOME'])/'runs'/rid
    folder.mkdir(parents=True, exist_ok=True)
    for key, value in dict(task=a, strategy=b, feedback=d, execution=c, perception=p,
                           after=after, plan=ab, decision=result).items():
        (folder/(key+'.json')).write_text(json.dumps(value,ensure_ascii=False),encoding='utf8')
    return result, d


def evaluate(observation, plan_data, execution, link=None, query_only=False):
    result, _ = _assess(observation, plan_data, execution, link, query_only)
    return json.dumps(result, ensure_ascii=False)


class RemoteRun:
    '''One transport session per task. All retry decisions belong to run_pipeline.'''

    def __init__(self, transport, observation, mode, policy, profile):
        self.policy, self.profile = policy, profile
        self.root_id = observation["id"]
        self.transport = transport
        self.observation = observation
        self.mode = mode
        self.link = ModelLink(transport) if mode != "rule" else None
        self.count = 0

    def understand(self, request):
        self.command = request["instruction"]
        self.task = intent.run(request, planner=self.link.planner() if self.link else None)
        if self.task.get("status") == "READY" and not self.task.get("execution_allowed"):
            raise ValueError("任务不允许执行")
        return self.task

    def generate(self, request):
        if self.link and self.policy != "default":
            self.link.policy = self.policy
        return strategy.run(request, provider=self.link)

    def run(self, current):
        if self.count:
            self.observation = dict(id="run-" + uuid4().hex, perception=self.receipt["after"])
        check_transfer(self.observation["perception"], self.task, current)
        current["input_perception_sha256"] = digest(self.observation["perception"])
        attempt = dict(id=self.observation["id"], task=self.task, strategy=current,
                       smart=bool(self.link), retry_count=self.count, mode=self.mode,
                       profile=self.profile, root_id=self.root_id, instruction=self.command)
        if self.count:
            attempt["previous"] = self.receipt["id"]
        self.raw_plan = json.dumps(attempt, ensure_ascii=False)
        self.raw_obs = json.dumps(self.observation, ensure_ascii=False)
        self.raw_receipt = str(self.transport.exchange(self.raw_obs, self.raw_plan))
        self.receipt = json.loads(self.raw_receipt)
        self.count += 1
        return self.receipt["execution"]

    def feedback(self, request):
        self.result, feedback = _assess(self.raw_obs, self.raw_plan, self.raw_receipt, self.transport)
        return feedback


def run_task(cmd, mode, transport, policy="default", profile="auto"):
    if policy not in ("default", "planner", "quality", "max") or profile not in ("auto","hard","expert"):
        raise ValueError("不支持的规划或复核配置")
    if mode not in ("rule", "llm", "hybrid"):
        raise ValueError("无效推理模式")
    saved = json.loads(str(transport.pending()))
    if saved:
        # Recovery never enters a submission path, even if D proposes a valid patch.
        return evaluate(saved["observation"], saved["plan"], str(transport.receipt()),
                        transport, query_only=True)
    _single_only(cmd)
    obs = json.loads(str(transport.observe(mode != "rule")))
    if "error" in obs:
        raise ValueError(obs["error"])
    session = RemoteRun(transport, obs, mode, policy, profile)
    adapters = dict(intent=SimpleNamespace(run=session.understand),
                    strategy=SimpleNamespace(run=session.generate),
                    executor=session, tracecoder=SimpleNamespace(run=session.feedback))
    outcome = run_pipeline(obs["perception"], cmd, adapters, engine=mode, request_id=obs["id"])
    if outcome["status"] == "BLOCKED":
        source = outcome.get("strategy") or outcome["task"]
        return json.dumps(dict(error=str(source.get("blocking_reasons") or source.get("message")
                                         or "任务未通过检查")), ensure_ascii=False)
    result = session.result
    result["root_id"] = obs["id"]
    result["attempts"] = [a["execution"]["status"] for a in outcome["attempts"]]
    result["stop_reason"] = result["stop_reason"] or outcome["stop_reason"]
    return json.dumps(result, ensure_ascii=False)

def history(run_id=""):
    root = Path(os.environ["HOME"])/"runs"
    if not run_id:
        items = []
        for path in sorted(root.glob("run-*/decision.json"), key=lambda p:p.stat().st_mtime, reverse=True):
            try:
                data = json.loads(path.read_bytes())
                items.append({key:data.get(key) for key in ("id","instruction","mode","status","verified","retry_count")})
            except (OSError, ValueError):
                continue
            if len(items) == 30:
                break
        return json.dumps(items, ensure_ascii=False)
    import re
    if not re.fullmatch("run-[0-9a-f]{32}", run_id):
        raise ValueError("任务编号无效")
    return json.dumps({key:json.loads((root/run_id/(key+".json")).read_bytes())
                       for key in ("task","strategy","execution","feedback","decision","perception","after")},
                      ensure_ascii=False)
