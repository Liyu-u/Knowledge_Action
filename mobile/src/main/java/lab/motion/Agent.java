package lab.motion;
import android.content.Context;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.net.Socket;
import org.json.JSONObject;

final class Agent {
    static synchronized String call(Context context,String op,Object... args){
        if(!Python.isStarted())Python.start(new AndroidPlatform(context.getApplicationContext()));
        return Python.getInstance().getModule("engine").callAttr(op,args).toString();
    }
    static synchronized JSONObject run(Context context,String cmd) throws Exception{
        android.content.SharedPreferences pending=context.getSharedPreferences("pending",0);
        String observation=pending.getString("observation",null);
        String plan=pending.getString("plan",null);
        if(plan==null){
            try(Socket s=Cloud.connect(context,"sim4")){
                s.setSoTimeout(120000);
                BufferedReader input=new BufferedReader(new InputStreamReader(s.getInputStream(),"UTF-8"));
                observation=input.readLine();
                if(observation==null)throw new IOException("未收到仿真观测");
                plan=call(context,"plan",observation,cmd);
                if(!pending.edit().putString("observation",observation).putString("plan",plan).commit())
                    throw new IOException("无法保存本机计划");
                s.getOutputStream().write((plan+"\n").getBytes("UTF-8"));
                String ack=input.readLine();
                if(ack!=null && new JSONObject(ack).has("error")){
                    pending.edit().clear().commit();
                    throw new IOException(new JSONObject(ack).getString("error"));
                }
            }
        }
        String rid=new JSONObject(plan).getString("id");
        for(int i=0;i<70;i++){
            Thread.sleep(1800);
            try(Socket s=Cloud.connect(context,"receipt")){
                s.getOutputStream().write((rid+"\n").getBytes("UTF-8"));
                String line=new BufferedReader(new InputStreamReader(s.getInputStream(),"UTF-8")).readLine();
                if(line==null)continue;
                JSONObject receipt=new JSONObject(line);
                if(receipt.optBoolean("wait"))continue;
                if(receipt.has("error")){
                    pending.edit().clear().commit();
                    throw new IOException(receipt.getString("error"));
                }
                JSONObject result=new JSONObject(call(context,"evaluate",observation,plan,line));
                pending.edit().clear().commit();
                return result;
            }catch(java.net.SocketException | java.net.SocketTimeoutException e){continue;}
        }
        throw new IOException("等待超时，再次点击只查询原任务 "+rid);
    }
}
