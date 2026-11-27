package local.omoda.apps;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.*;
import android.widget.*;
import java.text.SimpleDateFormat;
import java.util.*;

public final class MainActivity extends Activity {
    static volatile boolean visible;
    private static final int BG=Color.rgb(12,20,33), CARD=Color.rgb(23,37,55),
        TEXT=Color.rgb(241,247,253), MUTED=Color.rgb(155,173,193), ACCENT=Color.rgb(102,224,182);
    private final Handler timer=new Handler(Looper.getMainLooper());
    private LinearLayout grid;
    private TextView clock, date, state, favoritesTab, allTab, count;
    private boolean onlyFavorites=true;
    private Map<String,Catalog.App> all=new LinkedHashMap<>();
    private final Runnable ticker=new Runnable(){public void run(){updateStatus();timer.postDelayed(this,15000);}};
    private final BroadcastReceiver packages=new BroadcastReceiver(){public void onReceive(Context c,Intent i){reload();}};

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        onlyFavorites=getSharedPreferences("apps",0).getBoolean("only_favorites",true);
        if(saved!=null) onlyFavorites=saved.getBoolean("favorites",onlyFavorites);
        build();
        IntentFilter f=new IntentFilter();
        f.addAction(Intent.ACTION_PACKAGE_ADDED);f.addAction(Intent.ACTION_PACKAGE_REMOVED);
        f.addAction(Intent.ACTION_PACKAGE_REPLACED);f.addAction(Intent.ACTION_PACKAGE_CHANGED);
        f.addDataScheme("package");registerReceiver(packages,f);
    }
    @Override protected void onSaveInstanceState(Bundle out){super.onSaveInstanceState(out);out.putBoolean("favorites",onlyFavorites);}
    @Override public void onResume(){super.onResume();visible=true;AppButtonService.refreshCurrent();reload();timer.removeCallbacks(ticker);timer.post(ticker);}
    @Override public void onPause(){visible=false;AppButtonService.refreshCurrent();timer.removeCallbacks(ticker);super.onPause();}
    @Override public void onDestroy(){timer.removeCallbacks(ticker);unregisterReceiver(packages);super.onDestroy();}
    private int dp(float value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private TextView text(String value,int size,int color){
        TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);
        t.setFontFeatureSettings("kern");return t;
    }
    private GradientDrawable bg(int color,int radius){GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;}
    private android.graphics.drawable.Drawable touchBackground(int color,int radius){
        StateListDrawable d=new StateListDrawable();
        GradientDrawable focused=bg(Color.rgb(31,67,70),radius);focused.setStroke(dp(2),ACCENT);
        d.addState(new int[]{android.R.attr.state_focused},focused);
        d.addState(new int[]{android.R.attr.state_pressed},bg(Color.rgb(39,68,81),radius));
        d.addState(new int[]{},bg(color,radius));return d;
    }
    private void touch(View v){v.setFocusable(true);v.setClickable(true);}
    private TextView button(String value){
        TextView t=text(value,16,TEXT);t.setGravity(Gravity.CENTER);t.setPadding(dp(18),dp(12),dp(18),dp(12));
        t.setMinHeight(dp(48));t.setBackground(touchBackground(CARD,14));touch(t);return t;
    }
    private LinearLayout row(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.HORIZONTAL);l.setGravity(Gravity.CENTER_VERTICAL);return l;}
    private LinearLayout column(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    private void build(){
        int inset=getResources().getConfiguration().screenWidthDp<700?20:32;
        LinearLayout root=column();root.setBackgroundColor(BG);root.setPadding(dp(inset),dp(20),dp(inset),dp(12));
        LinearLayout header=row();
        LinearLayout title=column();TextView overline=text("OMODA  /  APPS",13,ACCENT);overline.setLetterSpacing(.16f);title.addView(overline);
        TextView heading=text("Ваши приложения",30,TEXT);heading.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        title.addView(heading);header.addView(title,new LinearLayout.LayoutParams(0,-2,1));
        LinearLayout time=column();time.setGravity(Gravity.RIGHT);
        clock=text("",28,TEXT);clock.setTypeface(Typeface.create("sans-serif-light",0));
        date=text("",13,MUTED);time.addView(clock);time.addView(date);
        LinearLayout.LayoutParams timeParams=new LinearLayout.LayoutParams(-2,-2);timeParams.rightMargin=dp(22);header.addView(time,timeParams);
        TextView settings=button("Настроить");settings.setOnClickListener(v->settings());header.addView(settings);
        root.addView(header);
        LinearLayout tabs=row();LinearLayout.LayoutParams tabsParams=new LinearLayout.LayoutParams(-1,-2);tabsParams.topMargin=dp(20);tabsParams.bottomMargin=dp(16);
        favoritesTab=button("Избранное");allTab=button("Все приложения");
        favoritesTab.setOnClickListener(v->setTab(true));allTab.setOnClickListener(v->setTab(false));
        LinearLayout.LayoutParams tabParams=new LinearLayout.LayoutParams(-2,dp(48));tabParams.rightMargin=dp(10);tabs.addView(favoritesTab,tabParams);tabs.addView(allTab);
        count=text("",13,MUTED);count.setGravity(Gravity.RIGHT);tabs.addView(count,new LinearLayout.LayoutParams(0,-2,1));root.addView(tabs,tabsParams);
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(false);scroll.setClipToPadding(false);scroll.setPadding(0,0,0,dp(8));
        grid=column();scroll.addView(grid);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout footer=row();TextView hint=text("Удерживайте плитку, чтобы изменить избранное",12,MUTED);
        footer.addView(hint,new LinearLayout.LayoutParams(0,-2,1));
        state=button("");state.setTextSize(13);state.setOnClickListener(v->settings());footer.addView(state);root.addView(footer);
        setContentView(root);
    }
    private void setTab(boolean value){onlyFavorites=value;getSharedPreferences("apps",0).edit().putBoolean("only_favorites",value).apply();render();}
    private void reload(){all=Catalog.load(this);render();updateStatus();}
    private void render(){
        favoritesTab.setTextColor(onlyFavorites?ACCENT:TEXT);allTab.setTextColor(onlyFavorites?TEXT:ACCENT);
        int selected=Color.rgb(27,57,57);
        favoritesTab.setBackground(touchBackground(onlyFavorites?selected:CARD,14));allTab.setBackground(touchBackground(onlyFavorites?CARD:selected,14));
        count.setText("Доступно: "+all.size());grid.removeAllViews();
        List<Catalog.App> entries=Catalog.visible(this,all,onlyFavorites);
        int width=getResources().getConfiguration().screenWidthDp;
        int columns=width>=1100?4:width>=780?3:2;
        for(int start=0;start<entries.size();start+=columns){
            LinearLayout r=row();r.setGravity(Gravity.TOP);
            LinearLayout.LayoutParams rp=new LinearLayout.LayoutParams(-1,-2);rp.bottomMargin=dp(12);grid.addView(r,rp);
            for(int x=0;x<columns;x++){
                LinearLayout.LayoutParams cp=new LinearLayout.LayoutParams(0,-2,1);if(x<columns-1)cp.rightMargin=dp(12);
                if(start+x<entries.size())r.addView(card(entries.get(start+x)),cp);else r.addView(new View(this),cp);
            }
        }
        if(entries.isEmpty()){
            TextView empty=text(onlyFavorites?"Добавьте приложения в избранное из вкладки «Все приложения».":"После установки приложения появятся здесь автоматически.",20,MUTED);
            empty.setPadding(dp(20),dp(40),dp(20),dp(40));grid.addView(empty);
        }
    }
    private View card(Catalog.App app){
        LinearLayout c=column();int pad=dp(18);c.setPadding(pad,pad,pad,pad);
        c.setBackground(touchBackground(CARD,20));c.setMinimumHeight(dp(158));touch(c);
        ImageView icon=new ImageView(this);icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
        icon.setImageDrawable(app.icon!=null?app.icon:getDrawable(R.drawable.ic_apps));
        if(!app.installed())icon.setAlpha(.32f);
        c.addView(icon,new LinearLayout.LayoutParams(dp(46),dp(46)));
        TextView label=text(app.label,19,app.installed()?TEXT:MUTED);label.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        label.setSingleLine(true);label.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(14);c.addView(label,lp);
        TextView action=text(app.installed()?"Открыть  →":"Не установлено",13,app.installed()?ACCENT:MUTED);
        LinearLayout.LayoutParams ap=new LinearLayout.LayoutParams(-1,-2);ap.topMargin=dp(5);c.addView(action,ap);
        c.setContentDescription(app.label+(app.installed()?", открыть":", не установлено"));
        c.setOnClickListener(v->launch(app));c.setOnLongClickListener(v->{appMenu(app);return true;});return c;
    }
    private void launch(Catalog.App app){
        if(!app.installed()){Toast.makeText(this,"«"+app.label+"» появится после установки приложения",Toast.LENGTH_LONG).show();return;}
        try{startActivity(new Intent(app.intent));}
        catch(ActivityNotFoundException|SecurityException e){Toast.makeText(this,"Не удалось открыть «"+app.label+"». Обновите список или проверьте приложение.",Toast.LENGTH_LONG).show();reload();}
    }
    private void appMenu(Catalog.App app){
        boolean pinned=Catalog.favorites(this).contains(app.pkg);
        AlertDialog.Builder b=new AlertDialog.Builder(this).setTitle(app.label)
            .setPositiveButton(pinned?"Убрать из избранного":"В избранное",(d,w)->{Catalog.favorite(this,app.pkg,!pinned);render();})
            .setNegativeButton("Закрыть",null);
        if(app.installed())b.setNeutralButton("О приложении",(d,w)->openSettings(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+app.pkg))));
        b.show();
    }
    private void updateStatus(){
        if(clock==null)return;Date now=new Date();clock.setText(new SimpleDateFormat("HH:mm",new Locale("ru")).format(now));
        date.setText(new SimpleDateFormat("d MMMM",new Locale("ru")).format(now));
        boolean enabled=serviceEnabled()&&getSharedPreferences("apps",0).getBoolean("show_button",true);
        state.setText(enabled?"●  Кнопка приложений включена":"○  Включить кнопку приложений");state.setTextColor(enabled?ACCENT:MUTED);
    }
    private boolean serviceEnabled(){
        String list=Settings.Secure.getString(getContentResolver(),Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        ComponentName own=new ComponentName(this,AppButtonService.class);
        if(list!=null)for(String item:list.split(":"))if(own.equals(ComponentName.unflattenFromString(item)))return true;
        return false;
    }
    private void settings(){
        LinearLayout content=column();content.setPadding(dp(24),dp(10),dp(24),dp(8));
        TextView description=text("Плавающая кнопка открывает эту панель из других приложений. Её можно перетащить к удобному краю экрана.",16,TEXT);
        content.addView(description);
        Switch toggle=new Switch(this);toggle.setText("Показывать кнопку");toggle.setTextSize(16);toggle.setTextColor(TEXT);toggle.setMinHeight(dp(56));
        toggle.setChecked(getSharedPreferences("apps",0).getBoolean("show_button",true));content.addView(toggle);
        toggle.setOnCheckedChangeListener((v,on)->{getSharedPreferences("apps",0).edit().putBoolean("show_button",on).apply();AppButtonService.refreshCurrent();updateStatus();});
        TextView connection=button(serviceEnabled()?"Настройки кнопки в Android":"Включить службу кнопки");
        connection.setOnClickListener(v->openSettings(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));content.addView(connection);
        TextView note=text("В настройках Android выберите «Кнопка приложений Omoda Apps» и включите её. Служба использует только имя приложения и не читает текст окон.",13,MUTED);
        note.setPadding(0,dp(12),0,dp(12));content.addView(note);
        TextView refresh=button("Обновить список приложений");refresh.setOnClickListener(v->{reload();Toast.makeText(this,"Список обновлён",Toast.LENGTH_SHORT).show();});content.addView(refresh);
        new AlertDialog.Builder(this).setTitle("Omoda Apps 1.0").setView(content).setPositiveButton("Готово",(d,w)->updateStatus())
            .setNeutralButton("Вернуть избранное",(d,w)->{getSharedPreferences("apps",0).edit().remove("favorites").apply();reload();}).show();
    }
    private void openSettings(Intent i){try{startActivity(i);}catch(ActivityNotFoundException|SecurityException e){Toast.makeText(this,"Этот раздел недоступен на головном устройстве. Настроим при подключении компьютера.",Toast.LENGTH_LONG).show();}}
}
