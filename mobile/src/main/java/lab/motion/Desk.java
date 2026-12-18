package lab.motion;

import android.app.*;
import android.content.Intent;
import android.os.Bundle;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;
import android.text.InputFilter;
import org.json.*;
import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;

public class Desk extends Activity {
    final int ink=0xff152942, muted=0xff506886, blue=0xff2056ca, paper=0xffeef3fa;
    LinearLayout root;
    ScrollView scroll;
    JSONArray scenes;
    int selected;
    boolean busy;
    String draft;
    final ExecutorService worker=Executors.newSingleThreadExecutor();
    int dp(float n){return Math.round(n*getResources().getDisplayMetrics().density);}
    void style(View v,int color,int padding){
        GradientDrawable bg=new GradientDrawable();
        bg.setColor(color);bg.setCornerRadius(dp(14));v.setBackground(bg);
        int p=dp(padding);v.setPadding(p,p,p,p);
    }
    void add(LinearLayout parent,View v,int gap){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);
        p.topMargin=dp(gap);parent.addView(v,p);
    }
    LinearLayout card(){
        LinearLayout box=new LinearLayout(this);box.setOrientation(1);
        style(box,Color.WHITE,15);add(root,box,12);return box;
    }
    TextView text(LinearLayout parent,String s,int size,int color){
        TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(color);
        if(size>=17)v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setLineSpacing(dp(2),1);add(parent,v,5);return v;
    }
    TextView action(LinearLayout parent,String s,boolean primary,Runnable run){
        TextView v=text(parent,s,16,primary?Color.WHITE:blue);
        style(v,primary?blue:paper,12);v.setGravity(Gravity.CENTER);v.setMinHeight(dp(48));
        v.setOnClickListener(x->run.run());return v;
    }
    void details(LinearLayout parent,String title,Object o){
        if(o==null||o==JSONObject.NULL)return;
        TextView toggle=text(parent,title+"  ＋",14,blue);
        toggle.setPadding(0,dp(10),0,dp(10));
        TextView raw=text(parent,"",12,muted);raw.setTextIsSelectable(true);raw.setVisibility(8);
        toggle.setOnClickListener(v->{
            boolean open=raw.getVisibility()!=0;
            try{if(open)raw.setText(o instanceof JSONObject?((JSONObject)o).toString(2):o.toString());}
            catch(Exception e){raw.setText(o.toString());}
            raw.setVisibility(open?0:8);toggle.setText(title+(open?"  −":"  ＋"));
        });
    }
    public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout shell=new LinearLayout(this);shell.setOrientation(1);shell.setBackgroundColor(paper);
        shell.setOnApplyWindowInsetsListener((v,i)->{v.setPadding(0,i.getSystemWindowInsetTop(),0,i.getSystemWindowInsetBottom());return i;});
        LinearLayout bar=new LinearLayout(this);bar.setBackgroundColor(ink);
        String[] labels={"工作台","运行记录","动作示教"};
        for(int i=0;i<3;i++){
            int tab=i;TextView b=new TextView(this);b.setText(labels[i]);b.setTextColor(Color.WHITE);
            b.setGravity(Gravity.CENTER);b.setTextSize(16);
            b.setOnClickListener(v->{if(tab==2)startActivity(new Intent(this,Main.class));
                else if(!busy){if(tab==0)home();else history();}});
            bar.addView(b,new LinearLayout.LayoutParams(0,dp(52),1));
        }
        shell.addView(bar);scroll=new ScrollView(this);root=new LinearLayout(this);root.setOrientation(1);
        root.setPadding(dp(16),dp(12),dp(16),dp(32));scroll.addView(root);
        shell.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));setContentView(shell);home();
    }
    void reset(){root.removeAllViews();scroll.scrollTo(0,0);}
    void diagram(LinearLayout parent,JSONArray objects){
        View board=new View(this){
            protected void onDraw(Canvas c){
                Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
                int w=getWidth(),h=getHeight();
                paint.setColor(0xffd7e3f2);
                for(int n=dp(16);n<w;n+=dp(16))
                    for(int m=dp(16);m<h;m+=dp(16))c.drawCircle(n,m,dp(1),paint);
                for(int layer=0;layer<2;layer++)for(int i=0;i<objects.length();i++){
                    JSONObject obj=objects.optJSONObject(i),pos=obj.optJSONObject("pose");
                    if(pos==null)continue;
                    String id=obj.optString("id");
                    boolean zone=id.contains("tray")||id.contains("zone");
                    if(zone!=(layer==0))continue;
                    float x=(float)(w*(.5+pos.optDouble("y",0)*1.6+(pos.optDouble("x",.25)-.28)*.72));
                    float y=(float)(h*(.62+(pos.optDouble("x",.25)-.28)*1.6)-dp(330)*(pos.optDouble("z",.04)-.04));
                    int r=dp(zone?22:12);
                    paint.setColor(zone?0xffb7cae4:id.contains("red")?0xffdb4851:id.contains("green")?0xff008762:blue);
                    c.drawRoundRect(x-r,y-r,x+r,y+r,dp(4),dp(4),paint);
                    paint.setColor(zone?ink:Color.WHITE);paint.setTextSize(dp(10));paint.setTextAlign(Paint.Align.CENTER);
                    c.drawText(zone?"目标":obj.optString("category","?").substring(0,1),x,y+dp(4),paint);
                }
            }
        };
        style(board,0xfff3f7fc,0);add(parent,board,8);board.getLayoutParams().height=dp(136);
    }
    void pair(){
        reset();
        text(root,"连接云端桌面",24,ink);
        text(root,"输入服务器配对码，保存到本机后通过 TLS 直连。",15,muted);
        EditText key=new EditText(this);key.setTextColor(ink);
        key.setInputType(129);add(root,key,12);
        action(root,"配对并连接",true,()->{
            String token=key.getText().toString().trim();
            if(!token.matches("[0-9a-f]{32}")){key.setError("请输入 32 位配对码");return;}
            try(FileWriter w=new FileWriter(Cloud.key(this))){w.write(token);}
            catch(IOException e){key.setError("保存失败");return;}
            scenes=null;home();
        });
    }
    void home(){
        reset();text(root,"言出必行",26,ink);
        action(root,"进入云端 Isaac Sim  →",true,()->{if(Cloud.key(this).exists())startActivity(new Intent(this,Live.class));else pair();});text(root,"手机端规则  /  Mock 桌面  ·  不连接真机",14,muted);
        if(scenes==null){send(null,null);return;}
        JSONObject s=scenes.optJSONObject(selected);
        LinearLayout box=card();
        text(box,"01    预设场景     ·     "+scenes.length()+" 个",14,muted);
        TextView choose=text(box,s.optString("name")+"   ▾",18,blue);
        choose.setPadding(0,dp(10),0,dp(10));
        choose.setOnClickListener(v->{
            if(busy)return;
            String[] names=new String[scenes.length()];
            for(int i=0;i<names.length;i++)names[i]=scenes.optJSONObject(i).optString("name");
            new AlertDialog.Builder(this).setTitle("切换场景").setItems(names,(d,i)->{selected=i;draft=null;home();}).show();
        });
        diagram(box,s.optJSONObject("scene").optJSONArray("objects"));
        text(box,s.optString("description"),14,muted);
        details(box,"感知对象与坐标",s.optJSONObject("scene"));
        LinearLayout entry=card();text(entry,"02    任务指令",14,muted);
        EditText edit=new EditText(this);edit.setTextColor(ink);edit.setTextSize(17);
        edit.setFilters(new InputFilter[]{new InputFilter.LengthFilter(500)});
        edit.setText(draft==null?s.optString("instruction"):draft);add(entry,edit,6);
        JSONArray cmds=s.optJSONArray("commands");
        if(cmds!=null&&cmds.length()>1)action(entry,"选择快捷指令",false,()->{
            String[] options=new String[cmds.length()];
            for(int i=0;i<options.length;i++)options[i]=cmds.optJSONObject(i).optString("instruction");
            new AlertDialog.Builder(this).setItems(options,(d,i)->edit.setText(options[i])).show();
        });
        action(entry,"▶   运行任务",true,()->{
            if(busy)return;
            draft=edit.getText().toString().trim();
            if(draft.isEmpty()){edit.setError("请输入操作指令");return;}
            getSystemService(android.view.inputmethod.InputMethodManager.class).hideSoftInputFromWindow(edit.getWindowToken(),0);
            reset();send(s.optString("id"),draft);
        });
        action(root,"离线自检 · 全部预设与快捷指令",false,this::checkAll);
        action(root,"仿真服务器配对",false,this::pair);
        text(root,"感知   →   意图   →   策略   →   执行   →   反馈",14,muted);
    }
    void checkAll(){
        if(busy)return;
        busy=true;
        worker.execute(()->{
            String text;
            try{text=Agent.call(this,"suite")+" 项离线用例通过";}
            catch(Exception e){text=e.toString();}
            String result=text;
            runOnUiThread(()->{busy=false;new AlertDialog.Builder(this).setMessage(result).setPositiveButton("确定",null).show();});
        });
    }
    void send(String id,String instruction){
        busy=true;
        text(root,id==null?"正在加载手机端智能体…":"正在执行 · "+instruction,17,ink);
        worker.execute(()->{
            try{
                JSONObject res=new JSONObject(Agent.call(this,"desk",id==null?"":id,instruction==null?"":instruction));
                if(res.has("error"))throw new Exception(res.getString("error"));
                if(id==null)res.getJSONArray("scenes");
                else{
                    res.getJSONObject("result");res.put("command",instruction);
                    res.put("date",new java.text.SimpleDateFormat("MM-dd HH:mm:ss",Locale.CHINA).format(new Date()));
                    JSONArray old=records(),next=new JSONArray().put(res);
                    for(int i=0;i<Math.min(9,old.length());i++)next.put(old.get(i));
                    getPreferences(0).edit().putString("log",next.toString()).apply();
                }
                runOnUiThread(()->{busy=false;if(isDestroyed())return;
                    if(id==null){scenes=res.optJSONArray("scenes");home();}else report(res);});
            }catch(Exception e){
                runOnUiThread(()->{busy=false;if(isDestroyed())return;reset();
                    text(root,"任务未完成",22,ink);text(root,"手机端执行异常\n"+e.getMessage(),15,muted);
                    scenes=null;action(root,"重新加载",true,this::home);action(root,"重新配对",false,this::pair);});
            }
        });
    }
    JSONArray records(){
        try{return new JSONArray(getPreferences(0).getString("log","[]"));}catch(Exception e){return new JSONArray();}
    }
    void cloudHistory(String id){
        if(busy)return;
        busy=true;
        worker.execute(()->{
            try{
                String raw=Agent.call(this,"history",id);
                Object data=id.isEmpty()?new JSONArray(raw):new JSONObject(raw);
                runOnUiThread(()->{
                    busy=false;reset();
                    action(root,"返回",false,()->{if(id.isEmpty())history();else cloudHistory("");});
                    if(data instanceof JSONArray){
                        JSONArray rows=(JSONArray)data;
                        text(root,"云端仿真 · 本机最近 30 次执行",19,ink);
                        if(rows.length()==0)text(root,"暂无新版仿真记录",15,muted);
                        for(int i=0;i<rows.length();i++){
                            JSONObject item=rows.optJSONObject(i);
                            LinearLayout row=card();
                            text(row,item.optString("instruction"),16,ink);
                            text(row,item.optString("status")+" · "+(item.optBoolean("verified")?"复核通过":"未通过复核")
                                +" · 修复 "+item.optInt("retry_count")+" 次",14,muted);
                            action(row,item.optString("id"),false,()->cloudHistory(item.optString("id")));
                        }
                    }else{
                        JSONObject r=(JSONObject)data;
                        text(root,id,14,muted);
                        for(String key:new String[]{"decision","task","strategy","execution","feedback","perception","after"})
                            details(root,key,r.opt(key));
                    }
                });
            }catch(Exception ex){
                runOnUiThread(()->{busy=false;Toast.makeText(this,ex.toString(),Toast.LENGTH_LONG).show();});
            }
        });
    }
    void history(){
        reset();text(root,"运行记录",24,ink);action(root,"查看云端仿真与修复记录",false,()->cloudHistory(""));text(root,"本机最近 10 次 · Mock",14,muted);
        JSONArray list=records();
        if(list.length()==0)text(root,"还没有运行记录",16,muted);
        for(int i=0;i<list.length();i++){
            JSONObject item=list.optJSONObject(i);LinearLayout box=card();
            text(box,item.optJSONObject("scenario").optString("name"),15,ink);
            text(box,item.optString("date")+"   "+item.optJSONObject("result").optString("status"),14,muted);
            action(box,item.optString("command"),false,()->report(item));
        }
        if(list.length()>0)action(root,"清空本机记录",false,()->new AlertDialog.Builder(this).setMessage("清空所有记录？")
            .setPositiveButton("清空",(d,i)->{getPreferences(0).edit().remove("log").apply();history();}).setNegativeButton("取消",null).show());
    }
    void report(JSONObject data){
        reset();JSONObject r=data.optJSONObject("result");String state=r.optString("status");
        boolean ok=state.equals("SUCCEEDED");
        text(root,ok?"执行成功":state.equals("BLOCKED")?"已阻断":state.equals("SAFE_STOP")?"安全停止":"执行未完成",25,ok?0xff007662:0xffa74a16);
        text(root,data.optString("command"),18,ink);
        text(root,"Mock  ·  "+data.optString("elapsed_ms")+" ms  ·  重试 "+r.optInt("retry_count")+" 次",14,muted);
        text(root,data.optJSONObject("scenario").optString("name")+"  /  "+state,13,muted);
        String[] keys={"scene","task","strategy","execution","feedback"};
        String[] titles={"环境感知","A    意图理解","B    策略生成","C    模拟执行","D    TraceCoder 反馈"};
        for(int i=0;i<keys.length;i++){
            JSONObject o=(i==0?data:r).optJSONObject(keys[i]);
            LinearLayout box=card();text(box,titles[i],17,ink);
            if(o==null){text(box,"未进入此环节",14,muted);continue;}
            if(i==0){
                JSONArray objs=o.optJSONArray("objects");StringJoiner names=new StringJoiner(" · ");
                for(int j=0;j<objs.length();j++)names.add(objs.optJSONObject(j).optString("category"));
                text(box,names.toString(),15,muted);
            }
            if(i==1)text(box,o.optString("action")+"  "+o.optString("status")+"\n"+o.optString("target_ids")+" → "+(o.isNull("destination_id")?"无指定区域":o.optString("destination_id"))
                +("NEEDS_CLARIFICATION".equals(o.optString("status"))?"\n请明确目标，例如补充颜色或左右位置。":o.optBoolean("execution_allowed")?"":"\n"+o.optString("blocking_reasons")),14,muted);
            if(i==2&&o.optBoolean("blocked"))text(box,o.optString("message")+" "+o.optString("blocking_reasons"),14,muted);
            if(i==2)text(box,"计划动作 "+o.optJSONArray("steps").length()+" 步",15,muted);
            if(i==3){
                JSONArray tries=r.optJSONArray("attempts");
                for(int j=0;j<tries.length();j++){
                    JSONObject ex=tries.optJSONObject(j).optJSONObject("execution");
                    if(ex==null)continue;
                    text(box,"第 "+(j+1)+" 次  ·  "+ex.optString("status"),15,blue);
                    JSONArray steps=ex.optJSONArray("steps");
                    for(int k=0;steps!=null&&k<steps.length();k++){
                        JSONObject row=steps.optJSONObject(k);
                        text(box,row.optString("action")+"   "+row.optString("status"),14,muted);
                    }
                    details(box,"本轮策略与诊断",tries.optJSONObject(j));
                }
            }
            if(i==4)text(box,(o.optBoolean("final_passed")?"验证通过":"未通过")+"   "+r.optString("stop_reason"),14,muted);
            details(box,"协议详情",o);
        }
        details(root,"桌面最终状态",r.optJSONObject("backend_snapshot"));
        action(root,"返回工作台",true,this::home);
    }
    protected void onDestroy(){worker.shutdownNow();super.onDestroy();}
}





