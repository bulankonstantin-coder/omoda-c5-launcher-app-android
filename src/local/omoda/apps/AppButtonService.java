package local.omoda.apps;

import android.accessibilityservice.AccessibilityService;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.PixelFormat;
import android.os.*;
import android.util.DisplayMetrics;
import android.view.*;
import android.view.accessibility.AccessibilityEvent;
import android.widget.ImageView;
import java.util.Locale;

public final class AppButtonService extends AccessibilityService {
    private static AppButtonService current;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private WindowManager windows;
    private ImageView button;
    private WindowManager.LayoutParams params;
    private String foreground="";
    private float downX,downY;
    private int oldX,oldY;
    private boolean dragged;
    private int screenW,screenH;

    static void refreshCurrent(){AppButtonService s=current;if(s!=null)s.handler.post(s::refresh);}
    private int dp(float value){return Math.round(value*getResources().getDisplayMetrics().density);}
    @Override protected void onServiceConnected(){current=this;windows=(WindowManager)getSystemService(WINDOW_SERVICE);attach();}
    private void attach(){
        if(button!=null)return;
        DisplayMetrics dm=new DisplayMetrics();windows.getDefaultDisplay().getRealMetrics(dm);screenW=dm.widthPixels;screenH=dm.heightPixels;
        int size=dp(52);
        params=new WindowManager.LayoutParams(size,size,WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT);
        params.gravity=Gravity.TOP|Gravity.LEFT;
        android.content.SharedPreferences prefs=getSharedPreferences("apps",0);
        params.x=Math.max(0,Math.min(screenW-size,Math.round((screenW-size)*prefs.getFloat("button_x",.97f))));
        params.y=Math.max(0,Math.min(screenH-size,Math.round((screenH-size)*prefs.getFloat("button_y",.55f))));
        button=new ImageView(this);button.setImageResource(R.drawable.ic_apps);button.setElevation(dp(6));
        button.setAlpha(.92f);button.setContentDescription("Открыть приложения Omoda Apps");button.setClickable(true);button.setFocusable(false);
        button.setOnClickListener(v->openPanel());
        button.setOnTouchListener((v,event)->{
            switch(event.getActionMasked()){
                case MotionEvent.ACTION_DOWN:downX=event.getRawX();downY=event.getRawY();oldX=params.x;oldY=params.y;dragged=false;return true;
                case MotionEvent.ACTION_MOVE:
                    float dx=event.getRawX()-downX,dy=event.getRawY()-downY;
                    if(Math.abs(dx)>dp(7)||Math.abs(dy)>dp(7))dragged=true;
                    if(dragged){params.x=Math.max(0,Math.min(screenW-size,oldX+(int)dx));params.y=Math.max(0,Math.min(screenH-size,oldY+(int)dy));windows.updateViewLayout(button,params);}return true;
                case MotionEvent.ACTION_UP:
                    if(!dragged)v.performClick();else getSharedPreferences("apps",0).edit()
                        .putFloat("button_x",params.x/(float)Math.max(1,screenW-size))
                        .putFloat("button_y",params.y/(float)Math.max(1,screenH-size)).apply();return true;
                case MotionEvent.ACTION_CANCEL:return true;
                default:return false;
            }
        });
        try{windows.addView(button,params);refresh();}catch(RuntimeException e){button=null;}
    }
    private void openPanel(){
        try{startActivity(new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP));}
        catch(RuntimeException ignored){}
    }
    @Override public void onAccessibilityEvent(AccessibilityEvent event){
        if(event.getEventType()!=AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED||event.getPackageName()==null)return;
        String pkg=event.getPackageName().toString();
        // Only a package identifier is inspected. No nodes, window text or gestures are used.
        if(!pkg.equals(getPackageName()))foreground=pkg;
        refresh();
    }
    private boolean temporaryScreen(){
        String p=foreground.toLowerCase(Locale.ROOT);
        return p.equals("com.android.systemui")||p.contains("permissioncontroller")||p.contains("packageinstaller")
            ||p.contains("camera")||p.contains("aroundview")||p.contains("rearview")||p.contains("reverse")
            ||p.contains(".avm")||p.contains(".parking")||p.endsWith(".apa");
    }
    private void refresh(){
        if(button==null)return;
        boolean show=getSharedPreferences("apps",0).getBoolean("show_button",true)&&!MainActivity.visible&&!temporaryScreen();
        button.setVisibility(show?View.VISIBLE:View.GONE);
    }
    private void detach(){if(button!=null){try{windows.removeView(button);}catch(RuntimeException ignored){}button=null;}}
    @Override public void onConfigurationChanged(Configuration c){super.onConfigurationChanged(c);detach();attach();}
    @Override public void onInterrupt(){}
    @Override public void onDestroy(){detach();if(current==this)current=null;handler.removeCallbacksAndMessages(null);super.onDestroy();}
}
