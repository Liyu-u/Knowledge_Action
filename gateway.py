"""Authenticated TLS gateway. Only the Isaac Sim file queue is accessible."""
import hmac,json,os,pwd,shutil,socketserver,ssl,threading,time
from pathlib import Path
import uuid,hashlib,re
from integration.contract_validation import assert_contract
from integration.strategy_policy import DEFAULT_CAPABILITIES,validate_strategy
ROOT='/data/stu_01/workspace/live-runtime'
lock=threading.Lock()
def digest(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def job(s,rid,kind,**fields):
    jid='job-'+uuid.uuid4().hex
    doc=dict(schema_version='cloud-job.v1',run_id=rid,job_id=jid,case_id='mobile-sim',job_type=kind,scene_id='complex_tabletop_v2',**fields)
    tmp=f'{ROOT}/.mobile-stage/{jid}.tmp'
    with s.open(tmp,'w') as f:f.write(json.dumps(doc))
    s.rename(tmp,f'{ROOT}/inbox/{rid}.json')
    if kind=="ISAAC_EXECUTE":return
    for _ in range(260):
        time.sleep(.35)
        try:
            with s.open(f'{ROOT}/results/{rid}/complete.json') as f:c=json.load(f)
        except FileNotFoundError:continue
        if c.get('job_id')!=jid:continue
        if c['status']!='SUCCEEDED':raise ValueError(str(c)[:500])
        return
    raise TimeoutError('云端超时，请检查队列，勿重复提交')

def simulate(conn,f):
    rid='run-'+uuid.uuid4().hex
    print('RGBD',rid)
    job(LocalFiles,rid,'ISAAC_PREPARE_AND_PERCEIVE')
    def read(key):
        return json.loads((Path(ROOT)/'results'/rid/(key+'.json')).read_bytes())
    p=read('perception')
    if p['provenance']['backend']!='isaac_camera_rgbd':
        raise ValueError('RGB-D unavailable')
    conn.sendall(json.dumps(dict(id=rid,perception=p)).encode()+b'\n')
    conn.settimeout(25)
    line=f.readline(524288)
    if not line.endswith(b'\n'):raise ValueError('No complete plan')
    plan=json.loads(line)
    a,b=plan['task'],plan['strategy']
    assert_contract(a,'task.v1')
    if (plan['id']!=rid or b.get('input_perception_sha256')!=digest(p)
        or a.get('status')!='READY' or not a.get('execution_allowed')
        or len(a['target_ids'])!=1 or a['destination_id'] not in ('zone_left','zone_center','zone_right')
        or a['task_id']!=b.get('task_id') or b.get('code') is not None
        or not validate_strategy(b,task=a,capabilities=DEFAULT_CAPABILITIES)['passed']):
        raise ValueError('Plan rejected')
    print('PHONE_PLAN',rid,digest(b))
    job(LocalFiles,rid,'ISAAC_EXECUTE',task=a,perception=p,perception_sha256=digest(p),
        strategy=b,strategy_sha256=digest(b),capabilities=DEFAULT_CAPABILITIES,repair_attempt=0)
    return dict(queued=rid)

def receipt(f):
    rid=f.readline(64).decode().strip()
    if not re.fullmatch(r'run-[0-9a-f]{32}',rid):raise ValueError("bad id")
    def read(key):
        return json.loads((Path(ROOT)/'results'/rid/(key+'.json')).read_bytes())
    done=read('complete')
    if done['job_type']!='ISAAC_EXECUTE':return dict(wait=True)
    if done['status']!='SUCCEEDED':return dict(error=done['status'])
    return dict(id=rid,execution=read('execution'),after=read('perception_after'))


class LocalFiles:
    open=staticmethod(open)
    rename=staticmethod(os.rename)
    get=staticmethod(shutil.copyfile)

class Gateway(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    slots=threading.BoundedSemaphore(18)
    def process_request(self,sock,addr):
        if self.slots.acquire(False):
            super().process_request(sock,addr)
        else:
            sock.close()
    def process_request_thread(self,sock,addr):
        try:super().process_request_thread(sock,addr)
        finally:self.slots.release()

class API(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(8)
        try:
            with ctx.wrap_socket(self.request,server_side=True) as conn, conn.makefile('rb') as f:
                if not hmac.compare_digest(f.readline(64).strip(),token):return
                conn.sendall(b'K')
                kind=f.readline(32).strip()
                if kind==b'frame':
                    with os.fdopen(os.open('current.jpg',os.O_RDONLY,dir_fd=cam),'rb') as img:
                        if time.time()-os.fstat(img.fileno()).st_mtime<5:
                            conn.sendall(img.read())
                    return
                if kind==b'receipt':
                    conn.sendall(json.dumps(receipt(f)).encode()+b'\n')
                    return
                if kind!=b'sim4':return
                try:
                    if not lock.acquire(False):raise ValueError("Simulator busy")
                    try:result=simulate(conn,f)
                    finally:lock.release()
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    result={'error':str(e)[:240]}
                conn.sendall(json.dumps(result,ensure_ascii=False).encode()+b'\n')
        except (OSError,ValueError):return

if __name__=='__main__':
    config=Path('/root/ka-mobile')
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(config/'mobile.crt',config/'mobile.key')
    token=(config/'access').read_bytes().strip()
    assert len(token)==32
    cam=os.open(config,os.O_DIRECTORY)
    user=pwd.getpwnam('kaapp')
    with Gateway(('0.0.0.0',443),API) as server:
        os.setgroups([])
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)
        print('Gateway ready',flush=True)
        server.serve_forever()



