package lab.motion;
import android.app.Activity;
import android.os.Bundle;
import android.widget.*;
import android.graphics.*;
import java.io.*;
import java.net.*;
import org.json.*;

public class Live extends Activity {
    volatile boolean active;
    Socket connect(String cmd) throws Exception{
        Socket s=Cloud.connect(this,"frame");
        
        s.setSoTimeout(cmd.equals("frame")?4000:180000);
        
        return s;
    }
    LinearLayout box;
    TextView line(String msg,int size){
        TextView v=new TextView(this);v.setText(msg);v.setTextSize(size);v.setTextColor(0xffd3e8ff);
        v.setPadding(8,26,8,26);box.addView(v);return v;
    }
    ImageView image;
    TextView status;
    protected void onCreate(Bundle state){
        super.onCreate(state);
        ScrollView sc=new ScrollView(this);box=new LinearLayout(this);box.setOrientation(1);
        box.setBackgroundColor(0xff102238);box.setPadding(32,100,32,120);sc.addView(box);setContentView(sc);
        line("云端桌面   /   Isaac Sim",23);
        status=line("连接云端相机…",14);
        image=new ImageView(this);image.setAdjustViewBounds(true);box.addView(image,-1,-2);
        line("RGB-D 感知   ·   手机规划与验证   ·   Franka",14);
        EditText edit=new EditText(this);edit.setText("把左边的红色方块放到中间区域");box.addView(edit);
        Button run=new Button(this);run.setText(getSharedPreferences("pending",0).contains("plan")?"查询上次任务":"运行云端仿真");box.addView(run);
        TextView result=line("等待提交",16);result.setTextIsSelectable(true);
        run.setOnClickListener(v->{
            String cmd=edit.getText().toString().trim();
            if(cmd.isEmpty()||cmd.contains("\n")||cmd.equals("frame"))return;
            run.setEnabled(false);edit.setEnabled(false);result.setText("已提交 · 等待云端观测、执行与复核");
            new Thread(()->{
                String msg;
                try{
                    JSONObject r=Agent.run(this,cmd);
                    msg=r.has("error")?"未完成  "+r.getString("error"):
                       r.getString("status")+"   ·   TraceCoder "+r.getString("passed")+"\n"+r.getString("target")+" → "+r.getString("zone")+
                       "\nRGB-D 平面落区检查  "+r.getBoolean("inside")+"\n\n"+r.getJSONArray("steps").join("\n").replace("\"","")+"\n\n"+r.getString("id");
                }catch(Exception e){msg="任务未完成，重试前请核对状态  "+e.getMessage();}
                String text=msg;runOnUiThread(()->{result.setText(text);run.setText(getSharedPreferences("pending",0).contains("plan")?"查询上次任务":"运行云端仿真");run.setEnabled(true);edit.setEnabled(true);});
            }).start();
        });
    }
    protected void onResume(){
        super.onResume();active=true;
        new Thread(()->{
            while(active){
                try(Socket s=connect("frame")){
                    Bitmap bmp=BitmapFactory.decodeStream(s.getInputStream());
                    if(bmp==null)throw new IOException();
                    runOnUiThread(()->{image.setImageBitmap(bmp);status.setText("云端相机  /  低帧率预览");});
                }catch(Exception ex){runOnUiThread(()->status.setText("画面未连接 · 检查云端相机"));}
                android.os.SystemClock.sleep(400);
            }
        }).start();
    }
    protected void onPause(){active=false;super.onPause();}
}




