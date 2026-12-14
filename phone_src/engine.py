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

def plan(observation,cmd):
    msg=json.loads(observation)
    if 'error' in msg:raise ValueError(msg['error'])
    p=msg['perception']
    a=intent.run(dict(instruction=cmd,perception=p,engine='rule',correlation_id=msg['id']))
    if a['status']!='READY':raise ValueError(str(a.get('blocking_reasons')))
    b=strategy.run({**a,'capabilities':DEFAULT_CAPABILITIES})
    b['input_perception_sha256']=digest(p)
    if not b['success']:raise ValueError(b.get('message'))
    return json.dumps(dict(id=msg['id'],task=a,strategy=b),ensure_ascii=False)

def evaluate(observation,plan_data,execution):
    msg=json.loads(observation)
    ab=json.loads(plan_data)
    ex=json.loads(execution)
    if 'error' in ex:raise ValueError(ex['error'])
    p=msg['perception']
    a,b,c,after=ab['task'],ab['strategy'],ex['execution'],ex['after']
    if ex['id']!=msg['id'] or c['task_id']!=a['task_id'] or c['input_strategy_sha256']!=digest(b) or c['input_perception_sha256']!=digest(p):
        raise ValueError('执行结果与本次计划不一致')
    d=tracecoder.run(dict(task=a,strategy=b,execution=c,perception=p,perception_after=after,run_id=msg['id'],live_acceptance=True))
    poses={x['id']:x for x in after['objects']}
    obj=poses[a['target_ids'][0]];zone=poses[a['destination_id']]
    inside=all(abs(obj['pose'][k]-zone['pose'][k]) <= (zone['dimensions'][dim]-obj['dimensions'][dim])/2 for k,dim in [('x','depth'),('y','width')])
    from pathlib import Path
    folder=Path(os.environ['HOME'])/'runs'/msg['id']
    folder.mkdir(parents=True,exist_ok=True)
    for k,value in dict(task=a,strategy=b,feedback=d,execution=c,perception=p,after=after).items():
        (folder/(k+'.json')).write_text(json.dumps(value,ensure_ascii=False),encoding='utf8')
    return json.dumps(dict(id=msg['id'],target=obj['id'],zone=zone['id'],steps=[x['action']+' '+x['status'] for x in c['steps']],status=c['status'],passed=d.get('final_passed'),inside=inside))

