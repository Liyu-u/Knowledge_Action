package lab.motion;

import android.app.Instrumentation;
import android.os.Bundle;
import java.io.*;
import org.json.JSONObject;
import com.chaquo.python.*;

public class MigrationTest extends Instrumentation {
    private String live, preview;
    public void onCreate(Bundle b){
        super.onCreate(b);
        live=b==null?null:b.getString("isaac");
        preview=b==null?null:b.getString("pairPreview");
        start();
    }

    private String asset(String name) throws IOException {
        try(BufferedReader reader=new BufferedReader(new InputStreamReader(
                getContext().getAssets().open(name+".json"),"UTF-8"))){
            StringBuilder text=new StringBuilder();
            String line;
            while((line=reader.readLine())!=null)text.append(line);
            return text.toString();
        }
    }

    public final class Replay {
        private final String id="android-replay-"+java.util.UUID.randomUUID();
        private String saved="{}", response;
        private int submissions;
        public String pending(){return saved;}
        public String observe(boolean smart) throws Exception {
            if(smart)throw new AssertionError("unexpected online request");
            return "{\"id\":\""+id+"\",\"perception\":"+asset("perception")+"}";
        }
        public String exchange(String obs,String plan) throws Exception {
            if(++submissions!=1)throw new AssertionError("duplicate execution");
            saved=new JSONObject().put("observation",obs).put("plan",plan).toString();
            Python py=Python.getInstance();
            PyObject strategy=py.getModule("json").callAttr("loads",plan).asMap().get(PyObject.fromJava("strategy"));
            String hash=py.getModule("engine").callAttr("digest",strategy).toString();
            JSONObject execution=new JSONObject(asset("execution"));
            execution.put("task_id",new JSONObject(plan).getJSONObject("task").getString("task_id"));
            execution.put("input_strategy_sha256",hash);
            response=new JSONObject().put("id",id).put("execution",execution)
                .put("after",new JSONObject(asset("after"))).toString();
            return response;
        }
        public String receipt(){return response;}
    }

    // Test-only bridge. No credentials or execution channel on the device.
    public final class ModelOnly {
        int count;
        public String request(String payload) throws Exception {
            File base=new File(getTargetContext().getFilesDir(),preview+"-"+(++count));
            File tmp=new File(base+".tmp");
            try(FileOutputStream out=new FileOutputStream(tmp)){out.write(payload.getBytes("UTF-8"));}
            if(!tmp.renameTo(new File(base+".req")))throw new IOException("request");
            File answer=new File(base+".res");
            for(int i=0;i<600;i++){
                if(answer.isFile()){
                    try(BufferedReader r=new BufferedReader(new InputStreamReader(
                            new FileInputStream(answer),"UTF-8"))){return r.readLine();}
                }
                Thread.sleep(200);
            }
            throw new IOException("model relay timeout");
        }
    }

    public void onStart(){
        Bundle b=new Bundle();
        try{
            if(preview!=null){
                if(!preview.matches("pair[0-9a-f]{16}"))throw new AssertionError("bad relay id");
                JSONObject result=new JSONObject(Agent.call(getTargetContext(),"preview_pair",
                        "先把左边的红色方块放到中间区域，再把右边的蓝色方块放到右侧区域",new ModelOnly()));
                b.putString("preview",result.toString());
                finish(result.getBoolean("preview_only")?-1:0,b);return;
            }
            if(live!=null){
                if(!"red".equals(live) && !"blue".equals(live))throw new AssertionError("invalid case");
                if(getTargetContext().getSharedPreferences("pending",0).contains("plan"))
                    throw new AssertionError("pending execution; recover first");
                String cmd="red".equals(live)?"把左边的红色方块放到中间区域":"把右边的蓝色方块放到右侧区域";
                JSONObject r=Agent.run(getTargetContext(),cmd,"llm","quality","auto");
                for(String k:new String[]{"id","status","target","zone","verified","inside","error","stop_reason"})
                    if(r.has(k))b.putString(k,r.optString(k));
                finish(r.optBoolean("verified")?-1:0,b);
                return;
            }
            String suite=Agent.call(getTargetContext(),"suite");
            if(!"24".equals(suite))throw new AssertionError(suite);
            Replay replay=new Replay();
            for(int i=0;i<2;i++){
                JSONObject r=new JSONObject(Agent.call(getTargetContext(),"run_task",
                    "把左边的红色方块放到中间区域","rule",replay));
                if(!r.optBoolean("verified") || replay.submissions!=1)
                    throw new AssertionError(r.toString());
            }
            b.putString("result","24 offline, replay and recovery passed; submissions=1");
            finish(-1,b);
        }catch(Throwable t){
            b.putString("error",android.util.Log.getStackTraceString(t));finish(0,b);
        }
    }
}
