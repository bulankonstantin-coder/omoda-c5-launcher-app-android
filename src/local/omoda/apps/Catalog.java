package local.omoda.apps;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.drawable.Drawable;
import java.text.Collator;
import java.util.*;

final class Catalog {
    static final LinkedHashMap<String,String> SUGGESTED = new LinkedHashMap<>();
    static {
        SUGGESTED.put("org.smarttube.stable", "SmartTube");
        SUGGESTED.put("mobi.zona", "Zona");
        SUGGESTED.put("com.vpn4tv.hiddify", "VPN4TV");
        SUGGESTED.put("ru.vk.store", "RuStore");
        SUGGESTED.put("ru.yandex.music", "Яндекс Музыка");
        SUGGESTED.put("ru.yandex.yandexnavi", "Яндекс Навигатор");
    }
    static final class App {
        final String pkg, label;
        final Intent intent;
        final Drawable icon;
        App(String pkg, String label, Intent intent, Drawable icon) {
            this.pkg=pkg; this.label=label; this.intent=intent; this.icon=icon;
        }
        boolean installed() { return intent != null; }
    }
    static LinkedHashMap<String,App> load(Context ctx) {
        PackageManager pm=ctx.getPackageManager();
        Map<String,App> found=new HashMap<>();
        for (String category : new String[]{Intent.CATEGORY_LAUNCHER, Intent.CATEGORY_LEANBACK_LAUNCHER}) {
            Intent query=new Intent(Intent.ACTION_MAIN).addCategory(category);
            for (ResolveInfo ri : pm.queryIntentActivities(query,0)) {
                if (ri.activityInfo==null || !ri.activityInfo.exported || !ri.activityInfo.enabled) continue;
                String pkg=ri.activityInfo.packageName;
                if (ctx.getPackageName().equals(pkg) || found.containsKey(pkg)) continue;
                Intent start=new Intent(Intent.ACTION_MAIN).addCategory(category)
                    .setComponent(new ComponentName(pkg,ri.activityInfo.name))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
                String label=SUGGESTED.containsKey(pkg) ? SUGGESTED.get(pkg) : ri.loadLabel(pm).toString();
                found.put(pkg,new App(pkg,label,start,ri.loadIcon(pm)));
            }
        }
        List<App> sorted=new ArrayList<>(found.values());
        Collator comparator=Collator.getInstance(new Locale("ru"));
        Collections.sort(sorted,(a,b)->comparator.compare(a.label,b.label));
        LinkedHashMap<String,App> result=new LinkedHashMap<>();
        for(App app:sorted) result.put(app.pkg,app);
        return result;
    }
    static LinkedHashSet<String> favorites(Context ctx) {
        Set<String> stored=ctx.getSharedPreferences("apps",0).getStringSet("favorites",null);
        LinkedHashSet<String> result=new LinkedHashSet<>();
        if(stored==null) result.addAll(SUGGESTED.keySet());
        else {
            for(String pkg:SUGGESTED.keySet()) if(stored.contains(pkg)) result.add(pkg);
            List<String> rest=new ArrayList<>(stored); Collections.sort(rest); result.addAll(rest);
        }
        return result;
    }
    static void favorite(Context ctx,String pkg,boolean enabled) {
        Set<String> values=favorites(ctx);
        if(enabled) values.add(pkg); else values.remove(pkg);
        ctx.getSharedPreferences("apps",0).edit().putStringSet("favorites",values).apply();
    }
    static List<App> visible(Context ctx,Map<String,App> all,boolean onlyFavorites) {
        if(!onlyFavorites) return new ArrayList<>(all.values());
        List<App> result=new ArrayList<>();
        for(String pkg:favorites(ctx)) {
            App app=all.get(pkg);
            if(app==null) app=new App(pkg,SUGGESTED.containsKey(pkg)?SUGGESTED.get(pkg):pkg,null,null);
            result.add(app);
        }
        return result;
    }
}
