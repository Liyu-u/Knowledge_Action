package lab.motion;
import android.app.Activity;
import android.view.View;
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
        Spinner smart=choice("mode","规则规划 · 原网关","智能规划 · 云端模型","混合规划 · 规则与云端模型","动态相对放置 · 试用");
        Spinner policy=choice("policy","策略审查 · 跟随服务器","仅生成计划","独立审查一次","独立审查两次");
        Spinner profile=choice("profile","结果复核 · 自动","复杂任务复核","专家复核");
        smart.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){
            public void onNothingSelected(AdapterView<?> parent){}
            public void onItemSelected(AdapterView<?> parent,View view,int index,long id){
                policy.setVisibility(index==1 || index==2 ? View.VISIBLE : View.GONE);
                profile.setVisibility(index==1 || index==2 ? View.VISIBLE : View.GONE);
            }
        });
        Button run=new Button(this);run.setText(getSharedPreferences("pending",0).contains("plan")?"查询上次任务":"运行云端仿真");box.addView(run);
        Button preview=new Button(this);
        preview.setText("双任务预览 · 历史场景 + 云端模型（不执行）");
        box.addView(preview);
        TextView result=line("等待提交",16);result.setTextIsSelectable(true);
        preview.setOnClickListener(v->{
            if(!run.isEnabled() || getSharedPreferences("pending",0).contains("plan")){
                result.setText("请先完成或查询当前任务");return;
            }
            String cmd=edit.getText().toString().trim();
            if(cmd.isEmpty())return;
            run.setEnabled(false);preview.setEnabled(false);edit.setEnabled(false);
            result.setText("正在用历史初始画面规划两个目标，不会发送动作");
            new Thread(()->{
                String message;
                try(Agent.ModelLink link=new Agent.ModelLink(this)){
                    JSONObject data=new JSONObject(Agent.call(this,"preview_pair",cmd,link));
                    JSONArray goals=data.getJSONArray("goals");
                    StringBuilder lines=new StringBuilder("历史初始画面 · 只读预览");
                    for(int i=0;i<goals.length();i++){
                        JSONArray goal=goals.getJSONArray(i);
                        lines.append("\n").append(i+1).append(". ").append(goal.getString(0))
                             .append(" → ").append(goal.getString(1));
                    }
                    message=lines.append("\n来源 ").append(data.getString("source")).toString();
                }catch(Exception e){message="预览未完成，未发送动作  "+e.getMessage();}
                String text=message;
                runOnUiThread(()->{result.setText(text);run.setEnabled(true);
                    edit.setEnabled(true);preview.setEnabled(true);});
            }).start();
        });
        run.setOnClickListener(v->{
            String cmd=edit.getText().toString().trim();
            boolean pending = getSharedPreferences("pending", 0).contains("plan");
            boolean relative = pending ? Agent.relativePending(this) : smart.getSelectedItemPosition() == 3;
            if(!pending && (cmd.isEmpty()||cmd.contains("\n")||cmd.equals("frame")))return;
            preview.setEnabled(false);
            String review=new String[]{"default","planner","quality","max"}[policy.getSelectedItemPosition()];
            String diagnosis=new String[]{"auto","hard","expert"}[profile.getSelectedItemPosition()];
            getPreferences(0).edit().putInt("mode",smart.getSelectedItemPosition())
                    .putInt("policy",policy.getSelectedItemPosition()).putInt("profile",profile.getSelectedItemPosition()).apply();
            policy.setEnabled(false);profile.setEnabled(false);
            String online=new String[]{"rule","llm","hybrid","llm"}[smart.getSelectedItemPosition()];smart.setEnabled(false);run.setEnabled(false);edit.setEnabled(false);result.setText("已提交 · 等待云端观测、执行与复核");
            new Thread(()->{
                String msg;
                try{
                    if (relative) {
                        JSONObject r = Agent.runRelative(this, cmd);
                        msg = ("verified".equals(r.getString("status")) ? "动态放置已验证" : r.getString("status"))
                                + "\n" + r.optString("reason", "") + "\n" + r.getString("id");
                    } else {
                    JSONObject r=Agent.run(this,cmd,online,review,diagnosis);
                    msg=r.has("error")?"未完成  "+r.getString("error"):
                       r.getString("status")+"   ·   TraceCoder "+r.getString("passed")+"\n"+r.getString("target")+" → "+r.getString("zone")+
                       "\nRGB-D 平面落区检查  "+r.optString("inside","无法验证")+"\n综合通过 "+r.getBoolean("verified")+" · 修复 "+r.getInt("retry_count")+" 次\n"+r.optString("stop_reason")+"\n\n"+r.getJSONArray("steps").join("\n").replace("\"","")+"\n\n"+r.getString("id");
                    }
                }catch(Exception e){msg="任务未完成，重试前请核对状态  "+e.getMessage();}
                String text=msg;runOnUiThread(()->{result.setText(text);run.setText(getSharedPreferences("pending",0).contains("plan")?"查询上次任务":"运行云端仿真");smart.setEnabled(true);profile.setEnabled(true);policy.setEnabled(true);run.setEnabled(true);edit.setEnabled(true);preview.setEnabled(true);});
            }).start();
        });
    }
    Spinner choice(String name,String... options){
        Spinner v=new Spinner(this);
        v.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,options));
        v.setSelection(getPreferences(0).getInt(name,0));
        box.addView(v);
        return v;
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
