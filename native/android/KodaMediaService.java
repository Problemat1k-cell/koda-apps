package com.koda.music;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Build;
import android.os.Bundle;
import android.os.IBinder;
import android.support.v4.media.MediaMetadataCompat;
import android.support.v4.media.session.MediaSessionCompat;
import android.support.v4.media.session.PlaybackStateCompat;
import android.util.Base64;
import android.util.LruCache;

import androidx.annotation.Nullable;
import androidx.core.app.NotificationCompat;
import androidx.media.app.NotificationCompat.MediaStyle;
import androidx.media.session.MediaButtonReceiver;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class KodaMediaService extends Service {
    public static final String CHANNEL_ID = "koda_music_playback";
    public static final int NOTIF_ID = 7071;

    public static final String ACT_UPDATE_TRACK = "com.koda.music.ACT_UPDATE_TRACK";
    public static final String ACT_UPDATE_STATE = "com.koda.music.ACT_UPDATE_STATE";
    public static final String ACT_STOP = "com.koda.music.ACT_STOP";

    public static final String CTRL_PLAY_PAUSE = "com.koda.music.CTRL_PLAY_PAUSE";
    public static final String CTRL_NEXT = "com.koda.music.CTRL_NEXT";
    public static final String CTRL_PREV = "com.koda.music.CTRL_PREV";
    public static final String CTRL_LIKE = "com.koda.music.CTRL_LIKE";
    public static final String CTRL_DISLIKE = "com.koda.music.CTRL_DISLIKE";

    private MediaSessionCompat mediaSession;
    private final ExecutorService imgExec = Executors.newSingleThreadExecutor();
    private final LruCache<String, Bitmap> coverCache = new LruCache<>(16);

    private String curTitle = "KODA Music";
    private String curArtist = "KODA";
    private String curAlbum = "KODA Music";
    private String curCoverUrl = "";
    private Bitmap curCoverBmp = null;
    private long curDurationMs = 0L;
    private long curPositionMs = 0L;
    private float curRate = 1.0f;
    private boolean curPlaying = false;
    private boolean curLiked = false;

    @Override
    public void onCreate() {
        super.onCreate();
        createChannel();
        mediaSession = new MediaSessionCompat(this, "KodaMusicSession");
        mediaSession.setFlags(
            MediaSessionCompat.FLAG_HANDLES_MEDIA_BUTTONS |
            MediaSessionCompat.FLAG_HANDLES_TRANSPORT_CONTROLS
        );
        mediaSession.setCallback(new MediaSessionCompat.Callback() {
            @Override public void onPlay() { MainActivity.dispatchMediaAction("play", 0L); }
            @Override public void onPause() { MainActivity.dispatchMediaAction("pause", 0L); }
            @Override public void onSkipToNext() { MainActivity.dispatchMediaAction("next", 0L); }
            @Override public void onSkipToPrevious() { MainActivity.dispatchMediaAction("prev", 0L); }
            @Override public void onSeekTo(long pos) {
                curPositionMs = pos;
                MainActivity.dispatchMediaAction("seek", pos);
                publishSessionAndNotification();
            }
            @Override public void onStop() {
                MainActivity.dispatchMediaAction("pause", 0L);
                stopSelf();
            }
            @Override public void onCustomAction(String action, Bundle extras) {
                if (CTRL_LIKE.equals(action)) MainActivity.dispatchMediaAction("like", 0L);
                else if (CTRL_DISLIKE.equals(action)) MainActivity.dispatchMediaAction("dislike", 0L);
            }
        });
        mediaSession.setActive(true);
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                CHANNEL_ID,
                "Плеер KODA Music",
                NotificationManager.IMPORTANCE_LOW
            );
            ch.setDescription("Управление воспроизведением на экране блокировки и в шторке");
            ch.setShowBadge(false);
            ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) return START_NOT_STICKY;
        String act = intent.getAction();

        if (Intent.ACTION_MEDIA_BUTTON.equals(act)) {
            MediaButtonReceiver.handleIntent(mediaSession, intent);
            return START_NOT_STICKY;
        }
        if (CTRL_PLAY_PAUSE.equals(act)) {
            MainActivity.dispatchMediaAction("toggle", 0L);
            return START_NOT_STICKY;
        }
        if (CTRL_NEXT.equals(act)) {
            MainActivity.dispatchMediaAction("next", 0L);
            return START_NOT_STICKY;
        }
        if (CTRL_PREV.equals(act)) {
            MainActivity.dispatchMediaAction("prev", 0L);
            return START_NOT_STICKY;
        }
        if (CTRL_LIKE.equals(act)) {
            MainActivity.dispatchMediaAction("like", 0L);
            return START_NOT_STICKY;
        }
        if (CTRL_DISLIKE.equals(act)) {
            MainActivity.dispatchMediaAction("dislike", 0L);
            return START_NOT_STICKY;
        }
        if (ACT_STOP.equals(act)) {
            try { stopForeground(true); } catch (Exception ignored) {}
            stopSelf();
            return START_NOT_STICKY;
        }

        if (ACT_UPDATE_TRACK.equals(act)) {
            curTitle = nonEmpty(intent.getStringExtra("title"), "KODA Music");
            curArtist = nonEmpty(intent.getStringExtra("artist"), "KODA");
            curAlbum = nonEmpty(intent.getStringExtra("album"), "KODA Music");
            String nextCover = intent.getStringExtra("coverUrl");
            if (nextCover == null) nextCover = "";
            curDurationMs = Math.max(0L, intent.getLongExtra("durationMs", 0L));
            curPositionMs = Math.max(0L, intent.getLongExtra("positionMs", 0L));
            curPlaying = intent.getBooleanExtra("isPlaying", false);
            curLiked = intent.getBooleanExtra("isLiked", false);

            if (!nextCover.equals(curCoverUrl)) {
                curCoverUrl = nextCover;
                Bitmap hit = coverCache.get(nextCover);
                if (hit != null) {
                    curCoverBmp = hit;
                } else {
                    curCoverBmp = null;
                    if (nextCover.startsWith("data:image/")) {
                        decodeDataUrlCover(nextCover);
                    } else if (nextCover.startsWith("http")) {
                        fetchCoverAsync(nextCover);
                    }
                }
            }
            publishSessionAndNotification();
        } else if (ACT_UPDATE_STATE.equals(act)) {
            curPlaying = intent.getBooleanExtra("isPlaying", curPlaying);
            curPositionMs = Math.max(0L, intent.getLongExtra("positionMs", curPositionMs));
            long dur = intent.getLongExtra("durationMs", -1L);
            if (dur >= 0L) curDurationMs = dur;
            curRate = intent.getFloatExtra("rate", 1.0f);
            curLiked = intent.getBooleanExtra("isLiked", curLiked);
            publishSessionAndNotification();
        }

        return START_NOT_STICKY;
    }

    private String nonEmpty(String s, String def) {
        return (s != null && !s.trim().isEmpty()) ? s.trim() : def;
    }

    private void decodeDataUrlCover(final String dataUrl) {
        imgExec.execute(() -> {
            try {
                int comma = dataUrl.indexOf(',');
                if (comma <= 0) return;
                byte[] raw = Base64.decode(dataUrl.substring(comma + 1), Base64.DEFAULT);
                Bitmap bmp = BitmapFactory.decodeByteArray(raw, 0, raw.length);
                if (bmp != null) {
                    if (bmp.getWidth() > 512 || bmp.getHeight() > 512) {
                        bmp = Bitmap.createScaledBitmap(bmp, 512, 512, true);
                    }
                    coverCache.put(dataUrl, bmp);
                    if (dataUrl.equals(curCoverUrl)) {
                        curCoverBmp = bmp;
                        publishSessionAndNotification();
                    }
                }
            } catch (Exception ignored) {}
        });
    }

    private void fetchCoverAsync(final String urlStr) {
        imgExec.execute(() -> {
            try {
                HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
                conn.setConnectTimeout(4500);
                conn.setReadTimeout(5500);
                conn.setInstanceFollowRedirects(true);
                conn.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36");
                try (InputStream is = conn.getInputStream()) {
                    Bitmap bmp = BitmapFactory.decodeStream(is);
                    if (bmp != null) {
                        if (bmp.getWidth() > 512 || bmp.getHeight() > 512) {
                            bmp = Bitmap.createScaledBitmap(bmp, 512, 512, true);
                        }
                        coverCache.put(urlStr, bmp);
                        if (urlStr.equals(curCoverUrl)) {
                            curCoverBmp = bmp;
                            publishSessionAndNotification();
                        }
                    }
                }
            } catch (Exception ignored) {}
        });
    }

    private PendingIntent ctrlPi(String action, int reqCode) {
        Intent i = new Intent(this, KodaMediaService.class);
        i.setAction(action);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        return PendingIntent.getService(this, reqCode, i, flags);
    }

    private void publishSessionAndNotification() {
        if (mediaSession == null) return;

        MediaMetadataCompat.Builder mb = new MediaMetadataCompat.Builder()
            .putString(MediaMetadataCompat.METADATA_KEY_TITLE, curTitle)
            .putString(MediaMetadataCompat.METADATA_KEY_ARTIST, curArtist)
            .putString(MediaMetadataCompat.METADATA_KEY_ALBUM, curAlbum);
        if (curDurationMs > 0L) {
            mb.putLong(MediaMetadataCompat.METADATA_KEY_DURATION, curDurationMs);
        }
        if (curCoverBmp != null) {
            mb.putBitmap(MediaMetadataCompat.METADATA_KEY_ALBUM_ART, curCoverBmp);
            mb.putBitmap(MediaMetadataCompat.METADATA_KEY_ART, curCoverBmp);
        }
        mediaSession.setMetadata(mb.build());

        long actions = PlaybackStateCompat.ACTION_PLAY
            | PlaybackStateCompat.ACTION_PAUSE
            | PlaybackStateCompat.ACTION_PLAY_PAUSE
            | PlaybackStateCompat.ACTION_SKIP_TO_NEXT
            | PlaybackStateCompat.ACTION_SKIP_TO_PREVIOUS
            | PlaybackStateCompat.ACTION_SEEK_TO
            | PlaybackStateCompat.ACTION_STOP;

        PlaybackStateCompat.Builder pb = new PlaybackStateCompat.Builder()
            .setActions(actions)
            .setState(
                curPlaying ? PlaybackStateCompat.STATE_PLAYING : PlaybackStateCompat.STATE_PAUSED,
                curPositionMs,
                curPlaying ? curRate : 0f
            )
            .addCustomAction(new PlaybackStateCompat.CustomAction.Builder(
                CTRL_DISLIKE, "Мимо", R.drawable.ic_koda_dislike
            ).build())
            .addCustomAction(new PlaybackStateCompat.CustomAction.Builder(
                CTRL_LIKE,
                curLiked ? "Убрать лайк" : "Нравится",
                curLiked ? R.drawable.ic_koda_like_filled : R.drawable.ic_koda_like_outline
            ).build());
        mediaSession.setPlaybackState(pb.build());

        Intent openIntent = new Intent(this, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent contentPi = PendingIntent.getActivity(this, 100, openIntent, piFlags);

        NotificationCompat.Builder nb = new NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(curTitle)
            .setContentText(curArtist)
            .setSubText("KODA Music")
            .setSmallIcon(R.drawable.ic_koda_notif)
            .setContentIntent(contentPi)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setOnlyAlertOnce(true)
            .setOngoing(curPlaying)
            .setShowWhen(false)
            .addAction(R.drawable.ic_koda_dislike, "Мимо", ctrlPi(CTRL_DISLIKE, 1))
            .addAction(R.drawable.ic_koda_prev, "Назад", ctrlPi(CTRL_PREV, 2))
            .addAction(
                curPlaying ? R.drawable.ic_koda_pause : R.drawable.ic_koda_play,
                curPlaying ? "Пауза" : "Играть",
                ctrlPi(CTRL_PLAY_PAUSE, 3)
            )
            .addAction(R.drawable.ic_koda_next, "Вперёд", ctrlPi(CTRL_NEXT, 4))
            .addAction(
                curLiked ? R.drawable.ic_koda_like_filled : R.drawable.ic_koda_like_outline,
                "Нравится",
                ctrlPi(CTRL_LIKE, 5)
            )
            .setStyle(new MediaStyle()
                .setMediaSession(mediaSession.getSessionToken())
                .setShowActionsInCompactView(1, 2, 3));

        if (curCoverBmp != null) {
            nb.setLargeIcon(curCoverBmp);
        }

        Notification notif = nb.build();
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
            } else {
                startForeground(NOTIF_ID, notif);
            }
        } catch (Exception e) {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NOTIF_ID, notif);
        }
        KodaWidgetProvider.saveStateAndUpdate(this, curTitle, curArtist, curPlaying, curLiked, curCoverBmp);
    }

    @Override
    public void onDestroy() {
        try {
            if (mediaSession != null) {
                mediaSession.setActive(false);
                mediaSession.release();
            }
        } catch (Exception ignored) {}
        imgExec.shutdownNow();
        super.onDestroy();
    }

    @Nullable
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
