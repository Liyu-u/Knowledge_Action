package lab.motion;
import android.content.Context;
import android.content.SharedPreferences;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.net.Socket;
import org.json.JSONObject;

public final class Agent {
    static synchronized String call(Context context,String op,Object... args){
        if(!Python.isStarted())Python.start(new AndroidPlatform(context.getApplicationContext()));
        return Python.getInstance().getModule("engine").callAttr(op,args).toString();
    }

    private static String read(Socket s) throws IOException {
        String line=new BufferedReader(new InputStreamReader(s.getInputStream(),"UTF-8")).readLine();
        if(line==null)throw new EOFException("连接已关闭，请核对网关版本与任务状态");
        return line;
    }

    private static void send(Socket s,String line) throws IOException {
        s.getOutputStream().write((line+"\n").getBytes("UTF-8"));
    }

    public static final class ModelLink implements AutoCloseable {
        private Socket channel;
        private final SharedPreferences state;
        private final Context context;
        ModelLink(Context ctx){context=ctx.getApplicationContext();state=context.getSharedPreferences("pending",0);}
        public String request(String json) throws IOException {
            try(Socket s=Cloud.connect(context,"model")){
                s.setSoTimeout(300000);
                send(s,json);
                return read(s);
            }
        }

        public String pending(){
            if(!state.contains("plan"))return "{}";
            return new JSONObject(state.getAll()).toString();
        }

        public String observe(boolean smart) throws IOException {
            channel=Cloud.connect(context,smart?"sim5":"sim4");
            channel.setSoTimeout(120000);
            return read(channel);
        }

        public String exchange(String obs,String plan) throws Exception {
            boolean retry=new JSONObject(plan).has("previous");
            if(retry!=(channel==null))throw new IOException("执行通道不匹配");
            try(Socket s=retry?Cloud.connect(context,"resume"):channel){
                submit(s,state,obs,plan);
            }
            channel=null;
            return receipt();
        }

        public String receipt() throws Exception {
            String plan=state.getString("plan",null);
            String rid=new JSONObject(plan).getString("id");
            String evidence=state.getString("receipt",null);
            for(int i=0;i<70 && evidence==null;i++){
                Thread.sleep(1800);
                try(Socket s=Cloud.connect(context,"receipt")){
                    send(s,rid);
                    String line=read(s);
                    JSONObject receipt=new JSONObject(line);
                    if(receipt.optBoolean("wait"))continue;
                    if(receipt.has("error")){
                        state.edit().clear().commit();
                        throw new IOException(receipt.getString("error"));
                    }
                    if(!rid.equals(receipt.getString("id")))throw new IOException("回执编号不符");
                    evidence=line;
                    state.edit().putString("receipt",line).commit();
                }catch(java.net.SocketException | java.net.SocketTimeoutException | EOFException
                        | org.json.JSONException e){
                    // Retry only the read-only receipt request, never the motion command.
                    continue;
                }
            }
            if(evidence==null)throw new IOException("等待超时，再次点击只查询原任务 "+rid);
            return evidence;
        }

        public void close() throws IOException {
            if(channel!=null)channel.close();
        }
    }

    private static void submit(Socket s,SharedPreferences pending,String obs,String plan) throws Exception {
        if(!pending.edit().remove("receipt").putString("observation",obs).putString("plan",plan).commit())
            throw new IOException("无法保存本机计划");
        send(s,plan);
        JSONObject ack=new JSONObject(read(s));
        if(ack.has("error")){
            pending.edit().clear().commit();
            throw new IOException(ack.getString("error"));
        }
        if(!new JSONObject(plan).getString("id").equals(ack.getString("queued")))
            throw new IOException("任务编号不符，保留计划供查询");
    }


    static boolean relativePending(Context context) {
        return context.getSharedPreferences("pending", 0).getBoolean("relative", false);
    }

    static synchronized JSONObject runRelative(Context context, String instruction) throws Exception {
        try (ModelLink link = new ModelLink(context)) {
            if (link.state.contains("plan") && !relativePending(context))
                throw new IOException("请先查询上次固定区域任务");
            if (!relativePending(context)) {
                JSONObject request = new JSONObject();
                request.put("id", "run-" + java.util.UUID.randomUUID().toString().replace("-", ""));
                request.put("instruction", instruction);
                try (Socket socket = Cloud.connect(context, "relative")) {
                    socket.setSoTimeout(15000);
                    if (!link.state.edit().putBoolean("relative", true)
                            .putString("plan", request.toString()).commit())
                        throw new IOException("无法保存动态任务编号");
                    submit(socket, link.state, "{}", request.toString());
                }
            }
            JSONObject result = new JSONObject(link.receipt());
            if (!link.state.edit().clear().commit())
                throw new IOException("未能清除已完成任务");
            return result;
        }
    }

    static synchronized JSONObject run(Context context,String cmd,String mode,String policy,String profile) throws Exception {
        try(ModelLink link=new ModelLink(context)){
            JSONObject result=new JSONObject(call(context,"run_task",cmd,mode,link,policy,profile));
            if(!link.state.edit().clear().commit())throw new IOException("未能清除已完成任务");
            return result;
        }
    }
}
