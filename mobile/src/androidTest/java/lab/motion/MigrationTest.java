package lab.motion;

import android.app.Instrumentation;
import android.os.Bundle;
import java.io.*;
import org.json.JSONObject;
import com.chaquo.python.*;

public class MigrationTest extends Instrumentation {
    public void onCreate(Bundle b){ super.onCreate(b); start(); }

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

    public void onStart(){
        Bundle b=new Bundle();
        try{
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
