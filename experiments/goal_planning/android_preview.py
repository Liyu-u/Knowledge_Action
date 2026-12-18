"""Android instrumentation only. Forward model calls over ADB without a simulator."""
import os
import json
from pathlib import Path

key = os.environ.pop("KA_KEY")
os.environ.update(KA_MODELS="1", KA_STRATEGY_PROVIDER="deepseek",
    RIA_DEEPSEEK_API_KEY=key, TRACECODER_LLM_API_KEY=key,
    RIA_DEEPSEEK_BASE_URL="https://api.deepseek.com", TRACECODER_LLM_BASE_URL="https://api.deepseek.com",
    RIA_DEEPSEEK_MODEL="deepseek-flash", TRACECODER_LLM_MODEL="deepseek-flash")
import subprocess as sp, time, secrets
from model_gateway import dispatch
adb=[str(Path(os.environ["LOCALAPPDATA"])/"Android/Sdk/platform-tools/adb.exe"),"-s","emulator-5554"]
prefix="pair"+secrets.token_hex(8)
proc=sp.Popen(adb+["shell","am","instrument","-w","-e","pairPreview",prefix,"lab.motion.test/lab.motion.MigrationTest"],stdout=sp.PIPE)
def invoke(*args,data=None):
 return sp.run(adb+["exec-out","run-as","lab.motion",*args],input=data,capture_output=True)
calls=[]
try:
 for i in range(1,16):
  stem="files/"+prefix+"-"+str(i)
  for _ in range(160):
   if proc.poll() is not None:break
   res=invoke("cat",stem+".req")
   if res.stdout.startswith(b'{'):break
   time.sleep(.2)
  if proc.poll() is not None:break
  req=json.loads(res.stdout)
  op=req["op"]
  assert op in ("models","intent","generate","review")
  value=dispatch(req)
  calls.append([op,value.get("id") or value.get("trace",{}).get("request_id")])
  print(calls[-1],flush=True)
  data=json.dumps(dict(result=value)).encode()
  sp.run(adb+["shell","-T","run-as lab.motion sh -c 'cat > "+stem+".tmp'"],input=data,check=True)
  assert not invoke("mv",stem+".tmp",stem+".res").stdout
 out=proc.communicate(timeout=10)[0].decode()
 print(out[:720])
 Path("build/r5-android.json").write_text(json.dumps(dict(calls=calls,result=out),indent=2),encoding="utf8")
finally:
 invoke("rm","-f",*["files/"+prefix+"-"+str(j)+"."+suffix for j in range(1,16) for suffix in ("req","res","tmp")])
if "INSTRUMENTATION_CODE: -1" not in out:
    raise SystemExit(1)
