"""Authenticated TLS gateway. Isaac queue and opt-in model transport."""
import hmac,json,os,shutil,socketserver,ssl,threading,time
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
    queue = "relative-inbox" if kind == "ISAAC_RELATIVE" else "inbox"
    s.rename(tmp,f'{ROOT}/{queue}/{rid}.json')
    if kind in ("ISAAC_EXECUTE", "ISAAC_RELATIVE"):return
    for _ in range(260):
        time.sleep(.35)
        try:
            with s.open(f'{ROOT}/results/{rid}/complete.json') as f:c=json.load(f)
        except FileNotFoundError:continue
        if c.get('job_id')!=jid:continue
        if c['status']!='SUCCEEDED':raise ValueError(str(c)[:500])
        return
    raise TimeoutError('云端超时，请检查队列，勿重复提交')

# Only the last acknowledged scene is eligible. Restart invalidates recovery.
latest = None

def simulate(conn,f,smart=False):
    global latest
    if smart:
        from model_gateway import dispatch
        dispatch({"op":"models"})
    latest = None
    rid='run-'+uuid.uuid4().hex
    print('RGBD',rid)
    job(LocalFiles,rid,'ISAAC_PREPARE_AND_PERCEIVE')
    def read(key):
        return json.loads((Path(ROOT)/'results'/rid/(key+'.json')).read_bytes())
    p=read('perception')
    if p['provenance']['backend']!='isaac_camera_rgbd':
        raise ValueError('RGB-D unavailable')
    conn.sendall(json.dumps(dict(id=rid,perception=p)).encode()+b'\n')
    conn.settimeout(600 if smart else 25)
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
    if plan.get('previous') or plan.get('retry_count',0) or bool(plan.get('smart')) != smart:
        raise ValueError('Invalid first attempt')
    print('PHONE_PLAN',rid,digest(b))
    job(LocalFiles,rid,'ISAAC_EXECUTE',task=a,perception=p,perception_sha256=digest(p),
        strategy=b,strategy_sha256=digest(b),capabilities=DEFAULT_CAPABILITIES,repair_attempt=0)
    latest = plan
    return dict(queued=rid)


def resume(f):
    global latest
    from integration.strategy_policy import validate_patch
    from integration.adapters.tracecoder import _has_safety_violation
    plan=json.loads(f.readline(524288))
    previous=latest
    if not previous or not previous.get("smart") or plan.get("previous")!=previous["id"]:
        raise ValueError("Stale attempt")
    rid=plan["id"]
    if not re.fullmatch(r"run-[0-9a-f]{32}",rid) or (Path(ROOT)/"results"/rid).exists():
        raise ValueError("Invalid attempt")
    count=plan["retry_count"]
    if count!=previous["retry_count"]+1 or count>DEFAULT_CAPABILITIES["max_retries"]:
        raise ValueError("Retry limit")
    from io import BytesIO
    evidence=receipt(BytesIO(previous["id"].encode()))
    execution=evidence["execution"]
    after=evidence["after"]
    task=previous["task"]
    patch=plan["strategy"]
    if (not plan.get("smart") or not execution.get("steps")
            or after.get("quality",{}).get("status")!="READY"
            or execution["status"]!="FAILED" or _has_safety_violation(execution)
            or execution["input_strategy_sha256"]!=digest(previous["strategy"])
            or execution["input_perception_sha256"]!=previous["strategy"]["input_perception_sha256"]
            or execution["task_id"]!=task["task_id"] or plan["task"]!=task
            or any(x["action"]=="grasp" and x["status"]=="SUCCESS" for x in execution["steps"])
            or after.get("provenance",{}).get("backend")!="isaac_camera_rgbd"
            or patch.get("input_perception_sha256")!=digest(after) or patch.get("code") is not None
            or not validate_patch(patch,current_strategy=previous["strategy"],task=task,
                                  capabilities=DEFAULT_CAPABILITIES)["passed"]):
        raise ValueError("Unsafe or invalid patch")
    latest=None
    job(LocalFiles,rid,"ISAAC_EXECUTE",task=task,perception=after,perception_sha256=digest(after),
        strategy=patch,strategy_sha256=digest(patch),capabilities=DEFAULT_CAPABILITIES,repair_attempt=count)
    latest=plan
    return dict(queued=rid)

def submit_relative(f):
    if os.getenv("KA_RELATIVE") != "1":
        return {"error": "动态任务入口尚未启用"}
    line = f.readline(8192)
    if not line.endswith(b"\n"):
        return {"error": "动态任务请求不完整"}
    try:
        request = json.loads(line)
        rid, instruction = request["id"], request["instruction"]
        if (set(request) != {"id", "instruction"}
                or not re.fullmatch(r"run-[0-9a-f]{32}", rid)
                or not isinstance(instruction, str)
                or not 1 <= len(instruction.strip()) <= 512
                or any(ord(char) < 32 for char in instruction)):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return {"error": "动态任务请求无效"}

    # Reserve durably before queue admission. A replay can query the same run,
    # but cannot dispatch it again after the worker moves the inbox file.
    reservation = Path(ROOT) / ".mobile-stage" / (rid + ".relative")
    with lock:
        if reservation.exists():
            if reservation.read_text(encoding="utf-8") != digest(request):
                return {"error": "动态任务编号已被其他请求使用"}
            return {"queued": rid}
        if (Path(ROOT) / "results" / rid).exists() or any((Path(ROOT) / folder / path).exists() for folder, path in
               ((folder, rid + ".json") for folder in ("inbox", "active", "relative-inbox", "relative-active"))):
            return {"error": "任务编号已在使用"}
        with reservation.open("x", encoding="utf-8") as out:
            out.write(digest(request))
            out.flush()
            os.fsync(out.fileno())
    job(LocalFiles, rid, "ISAAC_RELATIVE", instruction=instruction.strip())
    return {"queued": rid}


def receipt(f):
    rid=f.readline(64).decode().strip()
    if not re.fullmatch(r'run-[0-9a-f]{32}',rid):raise ValueError("bad id")
    def read(key):
        return json.loads((Path(ROOT)/'results'/rid/(key+'.json')).read_bytes())
    try:
        done=read('complete')
    except FileNotFoundError:
        return dict(wait=True)
    if done['job_type'] == 'ISAAC_RELATIVE':
        if done['status'] != 'SUCCEEDED':
            return dict(error=done['status'])
        result = read('relative')
        if result.get('id') != rid:
            raise ValueError("动态任务回执编号不符")
        return result
    if done['job_type']!='ISAAC_EXECUTE':return dict(wait=True)
    if done['status']!='SUCCEEDED':return dict(error=done['status'])
    return dict(id=rid,execution=read('execution'),after=read('perception_after'),
                can_resume=os.getenv('KA_RESUME')=='1' and latest is not None and latest['id']==rid)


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

def finish_response(conn, data):
    # Signal TLS EOF before closing the underlying TCP connection.
    conn.sendall(data)
    conn.settimeout(2)
    try:
        conn.unwrap().close()
    except (OSError, ValueError):
        pass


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
                            finish_response(conn, img.read())
                    return
                if kind==b'receipt':
                    finish_response(conn, json.dumps(receipt(f)).encode()+b'\n')
                    return
                if kind==b'model':
                    from model_gateway import serve
                    finish_response(conn, json.dumps(serve(f)).encode()+b'\n')
                    return
                if kind == b'relative':
                    # A transport failure during admission must leave the phone
                    # tracking the original request instead of inviting a resend.
                    finish_response(conn, json.dumps(submit_relative(f), ensure_ascii=False).encode()+b'\n')
                    return
                if kind not in (b'sim4',b'sim5',b'resume'):return
                if kind==b'resume' and os.getenv('KA_RESUME')!='1':return
                try:
                    if not lock.acquire(False):raise ValueError("Simulator busy")
                    try:
                        result=resume(f) if kind==b'resume' else simulate(conn,f,kind==b'sim5')
                    finally:lock.release()
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    result={'error':str(e)[:240]}
                finish_response(conn, json.dumps(result,ensure_ascii=False).encode()+b'\n')
        except (OSError,ValueError):return

if __name__=='__main__':
    import pwd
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



