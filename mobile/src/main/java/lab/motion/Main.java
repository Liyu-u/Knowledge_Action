package lab.motion;
import android.app.Activity;
import android.os.*;
import android.hardware.*;
import android.view.*;
import android.widget.*;
import java.net.*;
import java.io.*;
import java.util.*;

public class Main extends Activity implements SensorEventListener {
 SensorManager sm;
 Sensor sensor;
 TextView state,angles,clip;
 volatile String frame="stop", link="本地示教";
 volatile int generation;
 boolean held, recording,playing;
 long last,start;
 float[] base, q;
 ArrayList<String> frames=new ArrayList<>();
 int index;
 LinearLayout box;
 Handler timer=new Handler(Looper.getMainLooper());
 TextView label(String s,int size){
  TextView v=new TextView(this); v.setText(s);v.setTextSize(size);
  v.setTextColor(0xffc3e8eb);v.setPadding(8,22,8,22);box.addView(v);return v;
 }
 Button button(String s,Runnable f){
  Button b=new Button(this);b.setText(s);b.setOnClickListener(v->f.run());box.addView(b);return b;
 }
 public void onCreate(Bundle saved){
  super.onCreate(saved);
  sm=getSystemService(SensorManager.class);
  sensor=sm.getDefaultSensor(Sensor.TYPE_GAME_ROTATION_VECTOR);
  if(sensor==null)sensor=sm.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR);
  ScrollView scroll=new ScrollView(this);box=new LinearLayout(this);
  box.setOrientation(LinearLayout.VERTICAL);box.setPadding(44,120,44,120);
  scroll.setBackgroundColor(0xff102230);scroll.addView(box);setContentView(scroll);
  label("言出必行   /   动作实验室",24);
  state=label("",16);angles=label("等待姿态传感器",22);
  label("校准后录制旋转，回放仅在本机预览。",15);
  button("以当前姿态校准",()->{stop();if(q!=null)base=q.clone();});
  button("按住预览姿态",()->{}).setOnTouchListener((v,e)->{
   int a=e.getActionMasked();
   if(a==0&&!playing)held=true;
   if(a==1||a==3){held=false;frame="stop";}
   v.setPressed(held);return true;
  });
  clip=label("",16);
  button("录制新动作（最长 30 秒）",()->{
   if(q==null)return;stop();frames.clear();base=q.clone();recording=true;start=SystemClock.elapsedRealtime();
  });
  button("保存录制",this::stop);
  button("回放上次动作",()->{stop();if(!frames.isEmpty()){index=0;playing=true;start=SystemClock.elapsedRealtime();}});
  button("停止示教与回放",this::stop);
  String data=getPreferences(0).getString("motion","");
  if(!data.isEmpty())Collections.addAll(frames,data.split("\n"));
 }
 void stop(){
  held=playing=false;frame="stop";
  if(recording)getPreferences(0).edit().putString("motion",String.join("\n",frames)).apply();
  recording=false;
 }
 Runnable tick=new Runnable(){public void run(){
  long now=SystemClock.elapsedRealtime(),t=now-start;
  state.setText(link+"   ·   "+(playing?"回放中":held?"控制中":"待机"));
  if(playing){
   while(index<frames.size()){
    String[] pair=frames.get(index).split(" ",2);
    if(Long.parseLong(pair[0])>t)break;
    frame=pair[1];angles.setText("回放四元数 · w x y z\n"+frame);index++;
   }
   if(index==frames.size()&&t>Long.parseLong(frames.get(index-1).split(" ")[0])+60)stop();
  }else if(q!=null&&now-last<200){
   float w=base[0],x=-base[1],y=-base[2],z=-base[3],a=q[0],b=q[1],c=q[2],d=q[3];
   float[] r={w*a-x*b-y*c-z*d,w*b+x*a+y*d-z*c,w*c-x*d+y*a+z*b,w*d+x*c-y*b+z*a};
   String s=Arrays.toString(r);
   angles.setText(String.format(Locale.US,"相对旋转  %.1f°\nX %.2f   Y %.2f   Z %.2f",114.59156*Math.acos(Math.min(1,Math.abs(r[0]))),r[1],r[2],r[3]));
   if(held)frame=s;
   if(recording){frames.add(t+" "+s);if(t>=30000)stop();}
  }else {stop();angles.setText("无有效姿态数据");}
  clip.setText((recording?"正在录制":"本地动作")+" · "+frames.size()+" 帧");
  timer.postDelayed(this,40);
 }};
 protected void onResume(){
  super.onResume();if(sensor!=null)sm.registerListener(this,sensor,SensorManager.SENSOR_DELAY_GAME);
  timer.post(tick);
 }
 protected void onPause(){
  stop();generation++;timer.removeCallbacks(tick);sm.unregisterListener(this);base=q=null;super.onPause();
 }
 public void onSensorChanged(SensorEvent e){
  q=new float[4];SensorManager.getQuaternionFromVector(q,e.values);
  if(base==null)base=q.clone();last=SystemClock.elapsedRealtime();
 }
 public void onAccuracyChanged(Sensor s,int a){}
}




