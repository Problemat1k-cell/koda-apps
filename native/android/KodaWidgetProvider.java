package com.koda.music;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Build;
import android.widget.RemoteViews;

import java.io.File;

public class KodaWidgetProvider extends AppWidgetProvider {
    public static final String PREFS = "koda_widget_prefs";
    public static final String COVER_FILE = "koda_widget_cover.png";

    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        for (int widgetId : appWidgetIds) {
            updateSingleWidget(context, appWidgetManager, widgetId);
        }
    }

    public static void saveStateAndUpdate(Context ctx, String title, String artist, boolean playing, boolean liked, Bitmap coverBmp) {
        try {
            SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            sp.edit()
                .putString("title", title != null ? title : "KODA Music")
                .putString("artist", artist != null ? artist : "KODA")
                .putBoolean("playing", playing)
                .putBoolean("liked", liked)
                .putBoolean("has_track", title != null && !title.trim().isEmpty())
                .apply();
            if (coverBmp != null) {
                File out = new File(ctx.getCacheDir(), COVER_FILE);
                try (java.io.FileOutputStream fos = new java.io.FileOutputStream(out)) {
                    coverBmp.compress(Bitmap.CompressFormat.PNG, 90, fos);
                }
            }
        } catch (Exception ignored) {}
        updateAllWidgets(ctx);
    }

    public static void updateAllWidgets(Context context) {
        try {
            AppWidgetManager mgr = AppWidgetManager.getInstance(context);
            ComponentName cn = new ComponentName(context, KodaWidgetProvider.class);
            int[] ids = mgr.getAppWidgetIds(cn);
            if (ids != null && ids.length > 0) {
                for (int id : ids) {
                    updateSingleWidget(context, mgr, id);
                }
            }
        } catch (Exception ignored) {}
    }

    private static PendingIntent servicePi(Context ctx, String action, int reqCode) {
        Intent i = new Intent(ctx, KodaMediaService.class);
        i.setAction(action);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        return PendingIntent.getService(ctx, reqCode, i, flags);
    }

    private static PendingIntent openAppPi(Context ctx, String shortcut, int reqCode) {
        Intent i = new Intent(ctx, MainActivity.class);
        i.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_NEW_TASK);
        if (shortcut != null && !shortcut.isEmpty()) {
            i.putExtra("koda_shortcut", shortcut);
        }
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        return PendingIntent.getActivity(ctx, reqCode, i, flags);
    }

    private static void updateSingleWidget(Context ctx, AppWidgetManager mgr, int widgetId) {
        SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        boolean hasTrack = sp.getBoolean("has_track", false);
        String title = sp.getString("title", "KODA Music");
        String artist = sp.getString("artist", "Нажми, чтобы включить волну");
        boolean playing = sp.getBoolean("playing", false);
        boolean liked = sp.getBoolean("liked", false);

        RemoteViews views = new RemoteViews(ctx.getPackageName(), R.layout.koda_widget_layout);
        views.setTextViewText(R.id.widget_title, title);
        views.setTextViewText(R.id.widget_artist, artist);
        views.setImageViewResource(R.id.widget_btn_play, playing ? R.drawable.ic_koda_pause_dark : R.drawable.ic_koda_play_dark);
        views.setImageViewResource(R.id.widget_btn_like, liked ? R.drawable.ic_koda_like_filled : R.drawable.ic_koda_like_outline);

        Bitmap covBmp = null;
        if (hasTrack) {
            File cf = new File(ctx.getCacheDir(), COVER_FILE);
            if (cf.exists() && cf.length() > 500) {
                covBmp = BitmapFactory.decodeFile(cf.getAbsolutePath());
            }
        }
        if (covBmp != null) {
            views.setImageViewBitmap(R.id.widget_cover, covBmp);
        } else {
            views.setImageViewResource(R.id.widget_cover, R.drawable.koda_splash_icon);
        }

        PendingIntent openPi = openAppPi(ctx, hasTrack ? "" : "wave", 200);
        views.setOnClickPendingIntent(R.id.widget_cover, openPi);
        views.setOnClickPendingIntent(R.id.widget_meta, openPi);

        if (hasTrack) {
            views.setOnClickPendingIntent(R.id.widget_btn_prev, servicePi(ctx, KodaMediaService.CTRL_PREV, 201));
            views.setOnClickPendingIntent(R.id.widget_btn_play, servicePi(ctx, KodaMediaService.CTRL_PLAY_PAUSE, 202));
            views.setOnClickPendingIntent(R.id.widget_btn_next, servicePi(ctx, KodaMediaService.CTRL_NEXT, 203));
            views.setOnClickPendingIntent(R.id.widget_btn_like, servicePi(ctx, KodaMediaService.CTRL_LIKE, 204));
        } else {
            PendingIntent wavePi = openAppPi(ctx, "wave", 205);
            views.setOnClickPendingIntent(R.id.widget_btn_prev, wavePi);
            views.setOnClickPendingIntent(R.id.widget_btn_play, wavePi);
            views.setOnClickPendingIntent(R.id.widget_btn_next, wavePi);
            views.setOnClickPendingIntent(R.id.widget_btn_like, openAppPi(ctx, "likes", 206));
        }

        mgr.updateAppWidget(widgetId, views);
    }
}
