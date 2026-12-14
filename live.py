import getpass,hashlib,json,os,socketserver,threading,time,uuid
from pathlib import Path

from integration.adapters import intent,strategy,tracecoder
from integration.strategy_policy import DEFAULT_CAPABILITIES
os.environ['CODEARTS_STRATEGY_MODE']='off'
ROOT='/data/stu_01/workspace/live-runtime'
lock=threading.Lock()
frame=b''
def digest(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def job(s,rid,kind,**fields):
    jid='job-'+uuid.uuid4().hex
    doc=dict(schema_version='cloud-job.v1',run_id=rid,job_id=jid,case_id='mobile-green',job_type=kind,scene_id='complex_tabletop_v2',**fields)
    tmp=f'{ROOT}/.mobile-stage/{jid}.tmp'
    with s.open(tmp,'w') as f:f.write(json.dumps(doc))
    s.rename(tmp,f'{ROOT}/inbox/{rid}.json')
    for _ in range(260):
        time.sleep(.35)
        try:
            with s.open(f'{ROOT}/results/{rid}/complete.json') as f:c=json.load(f)
        except FileNotFoundError:continue
        if c.get('job_id')!=jid:continue
        if c['status']!='SUCCEEDED':raise ValueError(str(c)[:500])
        return
    raise TimeoutError('云端超时，请检查队列，勿重复提交')

def run(s,cmd,probe=False):
    rid='run-'+uuid.uuid4().hex
    dest=Path('evidence')/rid
    dest.mkdir(parents=True)
    def read(key):
        file=dest/(key+'.json')
        s.get(f'{ROOT}/results/{rid}/{key}.json',str(file))
        return json.loads(file.read_bytes())
    def save(key,obj):
        (dest/(key+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
    print(rid,cmd,flush=True)
    job(s,rid,'ISAAC_PREPARE_AND_PERCEIVE',)
    p=read('perception')
    if p['provenance']['backend']!='isaac_camera_rgbd':raise ValueError('未得到 RGB-D')
    a=intent.run(dict(instruction=cmd,perception=p,engine='rule',correlation_id=rid))
    save('task',a)
    if a['status']!='READY':raise ValueError(str(a.get('blocking_reasons')))
    b=strategy.run({**a,'capabilities':DEFAULT_CAPABILITIES})
    b['input_perception_sha256']=digest(p)
    save('strategy',b)
    print(a['target_ids'],a['destination_id'],b['success'],flush=True)
    if probe:return
    if not b['success'] or len(a['target_ids'])!=1 or a['destination_id'] not in ['zone_left','zone_right','zone_center']:raise ValueError('仅支持单方块搬运至指定区域')
    job(s,rid,'ISAAC_EXECUTE',task=a,perception=p,perception_sha256=digest(p),strategy=b,strategy_sha256=digest(b),capabilities=DEFAULT_CAPABILITIES,repair_attempt=0)
    c=read('execution')
    final=read('final_pose')
    after=read('perception_after')
    return verify(dest,rid,a,b,c,p,after)
    
def verify(dest,rid,a,b,c,p,after):
    def save(key,obj):
        (dest/(key+".json")).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
    d=tracecoder.run(dict(task=a,strategy=b,execution=c,perception=p,perception_after=after,run_id=rid,live_acceptance=True))
    save('feedback',d)
    poses={x['id']:x for x in after['objects']}
    obj=poses[a['target_ids'][0]];zone=poses[a['destination_id']]
    inside=all(abs(obj['pose'][k]-zone['pose'][k]) <= (zone['dimensions'][dim]-obj['dimensions'][dim])/2 for k,dim in [('x','depth'),('y','width')])
    summary=dict(id=rid,target=obj['id'],zone=zone['id'],steps=[x['action']+' '+x['status'] for x in c['steps']],status=c['status'],passed=d.get('final_passed'),inside=inside,pose=obj['pose'])
    save('summary',summary)
    return summary

def video():
    global frame
    with ssh.open_sftp() as stream:
        while True:
            try:
                with stream.open('/root/ka-mobile/current.jpg') as f:
                    f.prefetch()
                    data=f.read()
                if data.endswith(b'\xff\xd9'):frame=data
            except OSError:frame=b''
            time.sleep(.18)

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        cmd=self.rfile.readline(2048).decode().strip()
        if cmd=='frame':
            self.wfile.write(frame)
            return
        try:
            if not lock.acquire(False):raise ValueError('任务进行中')
            try:
                with ssh.open_sftp() as s:out=run(s,cmd)
            finally:lock.release()
        except Exception as e:
            import traceback
            traceback.print_exc()
            out={'error':str(e)[:450]}
        self.wfile.write(json.dumps(out).encode()+b'\n')

if __name__=='__main__':
    import sys
    sys.stdout=sys.stderr=open('cloud-session.log','a',encoding='utf8',buffering=1)
    import paramiko
    ssh=paramiko.SSHClient()
    ssh.load_host_keys(str(Path.home()/'.ssh/known_hosts'))
    ssh.connect('117.50.85.216',23,'root',(input() if '--pipe' in __import__('sys').argv else getpass.getpass()),look_for_keys=False,allow_agent=False)
    ssh.get_transport().set_keepalive(20)
    threading.Thread(target=video,daemon=True).start()
    with socketserver.ThreadingTCPServer(('127.0.0.1',8767),Handler) as server:
        print('ready',flush=True)
        server.serve_forever()




