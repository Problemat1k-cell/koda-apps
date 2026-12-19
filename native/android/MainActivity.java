package com.koda.music;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;

import androidx.activity.OnBackPressedCallback;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import com.getcapacitor.BridgeActivity;

import java.lang.ref.WeakReference;

public class MainActivity extends BridgeActivity {
    private static WeakReference<MainActivity> activeRef = new WeakReference<>(null);
    private volatile String pendingShortcut = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        activeRef = new WeakReference<>(this);
        captureShortcutIntent(getIntent(), false);

        // Pure OLED black window background prevents any grey dim flash on launch or resume from Recents!
        getWindow().setBackgroundDrawable(new ColorDrawable(Color.BLACK));
        applySystemBarTheme(false);

        // Clean system bar insets so status bar never overlaps KODA header on Android 15 / HyperOS
        View contentView = findViewById(android.R.id.content);
        if (contentView != null) {
            contentView.setBackgroundColor(Color.BLACK);
            ViewCompat.setOnApplyWindowInsetsListener(contentView, (v, windowInsets) -> {
                Insets bars = windowInsets.getInsets(WindowInsetsCompat.Type.systemBars());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsetsCompat.CONSUMED;
            });
        }

        // Request notification permission on Android 13+ so Lock Screen & Dynamic Island media controls show
        if (Build.VERSION.SDK_INT >= 33) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.POST_NOTIFICATIONS}, 101);
            }
        }

        if (this.bridge != null && this.bridge.getWebView() != null) {
            WebView wv = this.bridge.getWebView();
            wv.setBackgroundColor(Color.BLACK);
            WebSettings ws = wv.getSettings();
            ws.setMediaPlaybackRequiresUserGesture(false);
            ws.setDomStorageEnabled(true);
            wv.addJavascriptInterface(new KodaMediaJsBridge(), "KodaAndroidMedia");
        }

        // Hardware Back button closes Queue sheet / Lyrics / Full Player / Overlays before minimizing app
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (bridge != null && bridge.getWebView() != null) {
                    bridge.getWebView().evaluateJavascript(
                        "(function(){return window.__kodaHandleBack ? !!window.__kodaHandleBack() : false;})()",
                        val -> {
                            if (!"true".equals(val)) {
                                moveTaskToBack(true);
                            }
                        }
                    );
                } else {
                    moveTaskToBack(true);
                }
            }
        });
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        captureShortcutIntent(intent, true);
    }

    private void captureShortcutIntent(Intent intent, boolean dispatchNow) {
        if (intent == null) return;
        String sc = intent.getStringExtra("koda_shortcut");
        if (sc == null || sc.trim().isEmpty()) return;
        final String clean = sc.trim().replaceAll("[^a-z_]", "");
        if (clean.isEmpty()) return;
        pendingShortcut = clean;
        if (dispatchNow && this.bridge != null && this.bridge.getWebView() != null) {
            runOnUiThread(() -> {
                try {
                    bridge.getWebView().evaluateJavascript(
                        "window.__kodaAppShortcut && window.__kodaAppShortcut('" + clean + "');",
                        null
                    );
                    pendingShortcut = "";
                } catch (Exception ignored) {}
            });
        }
    }

    @Override
    public void onResume() {
        super.onResume();
        activeRef = new WeakReference<>(this);
    }

    private void applySystemBarTheme(final boolean isLight) {
        runOnUiThread(() -> {
            int bg = isLight ? Color.parseColor("#F4F5F7") : Color.BLACK;
            getWindow().setBackgroundDrawable(new ColorDrawable(bg));
            getWindow().setStatusBarColor(bg);
            getWindow().setNavigationBarColor(bg);
            View contentView = findViewById(android.R.id.content);
            if (contentView != null) contentView.setBackgroundColor(bg);
            if (this.bridge != null && this.bridge.getWebView() != null) {
                this.bridge.getWebView().setBackgroundColor(bg);
            }
            WindowInsetsControllerCompat ctrl = WindowCompat.getInsetsController(getWindow(), getWindow().getDecorView());
            if (ctrl != null) {
                ctrl.setAppearanceLightStatusBars(isLight);
                ctrl.setAppearanceLightNavigationBars(isLight);
            }
        });
    }

    public static void dispatchMediaAction(final String action, final long posMs) {
        MainActivity act = activeRef.get();
        if (act == null || act.isFinishing() || act.bridge == null || act.bridge.getWebView() == null) return;
        final String safeAct = action.replaceAll("[^a-z_]", "");
        act.runOnUiThread(() -> {
            try {
                act.bridge.getWebView().evaluateJavascript(
                    "window.__kodaNativeMediaAction && window.__kodaNativeMediaAction('" + safeAct + "'," + posMs + ");",
                    null
                );
            } catch (Exception ignored) {}
        });
    }

    private class KodaMediaJsBridge {
        @JavascriptInterface
        public void updateTrack(String title, String artist, String album, String coverUrl,
                                long durationMs, boolean isPlaying, long positionMs, boolean isLiked) {
            Intent i = new Intent(MainActivity.this, KodaMediaService.class);
            i.setAction(KodaMediaService.ACT_UPDATE_TRACK);
            i.putExtra("title", title);
            i.putExtra("artist", artist);
            i.putExtra("album", album);
            i.putExtra("coverUrl", coverUrl);
            i.putExtra("durationMs", durationMs);
            i.putExtra("isPlaying", isPlaying);
            i.putExtra("positionMs", positionMs);
            i.putExtra("isLiked", isLiked);
            startMediaServiceSafe(i);
        }

        @JavascriptInterface
        public void updateState(boolean isPlaying, long positionMs, long durationMs, float rate, boolean isLiked) {
            Intent i = new Intent(MainActivity.this, KodaMediaService.class);
            i.setAction(KodaMediaService.ACT_UPDATE_STATE);
            i.putExtra("isPlaying", isPlaying);
            i.putExtra("positionMs", positionMs);
            i.putExtra("durationMs", durationMs);
            i.putExtra("rate", rate);
            i.putExtra("isLiked", isLiked);
            startMediaServiceSafe(i);
        }

        @JavascriptInterface
        public String consumePendingShortcut() {
            String s = pendingShortcut;
            pendingShortcut = "";
            return s != null ? s : "";
        }

        @JavascriptInterface
        public void setTheme(boolean isLight) {
            applySystemBarTheme(isLight);
        }

        @JavascriptInterface
        public void stop() {
            Intent i = new Intent(MainActivity.this, KodaMediaService.class);
            i.setAction(KodaMediaService.ACT_STOP);
            try { startService(i); } catch (Exception ignored) {}
        }

        private void startMediaServiceSafe(Intent i) {
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    ContextCompat.startForegroundService(MainActivity.this, i);
                } else {
                    startService(i);
                }
            } catch (Exception ignored) {}
        }
    }
}
