package com.koda.music;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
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

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.lang.ref.WeakReference;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

public class MainActivity extends BridgeActivity {
    private static final String REMOTE_BASE_URL = "https://koda-app-otv7.vercel.app/";
    private static WeakReference<MainActivity> activeRef = new WeakReference<>(null);
    private volatile String pendingShortcut = "";
    private volatile boolean offlineShellLoaded = false;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        activeRef = new WeakReference<>(this);
        captureShortcutIntent(getIntent(), false);

        getWindow().setBackgroundDrawable(new ColorDrawable(Color.BLACK));
        applySystemBarTheme(false);

        View contentView = findViewById(android.R.id.content);
        if (contentView != null) {
            contentView.setBackgroundColor(Color.BLACK);
            ViewCompat.setOnApplyWindowInsetsListener(contentView, (v, windowInsets) -> {
                Insets bars = windowInsets.getInsets(WindowInsetsCompat.Type.systemBars());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsetsCompat.CONSUMED;
            });
        }

        if (Build.VERSION.SDK_INT >= 33) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.POST_NOTIFICATIONS}, 101);
            }
        }

        boolean onlineNow = isNetworkAvailable();
        if (this.bridge != null && this.bridge.getWebView() != null) {
            WebView wv = this.bridge.getWebView();
            wv.setBackgroundColor(Color.BLACK);
            WebSettings ws = wv.getSettings();
            ws.setMediaPlaybackRequiresUserGesture(false);
            ws.setDomStorageEnabled(true);
            ws.setCacheMode(onlineNow ? WebSettings.LOAD_DEFAULT : WebSettings.LOAD_CACHE_ELSE_NETWORK);
            wv.addJavascriptInterface(new KodaMediaJsBridge(), "KodaAndroidMedia");
        }

        if (onlineNow) {
            refreshOfflineShellCacheAsync();
        } else {
            mainHandler.postDelayed(() -> checkAndBootOfflineShellIfNeeded(true), 600);
        }
        mainHandler.postDelayed(() -> checkAndBootOfflineShellIfNeeded(false), 1800);
        mainHandler.postDelayed(() -> checkAndBootOfflineShellIfNeeded(true), 3400);
        mainHandler.postDelayed(() -> checkAndBootOfflineShellIfNeeded(true), 5400);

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

    private boolean isNetworkAvailable() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return false;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                Network net = cm.getActiveNetwork();
                if (net == null) return false;
                NetworkCapabilities caps = cm.getNetworkCapabilities(net);
                return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
            }
            android.net.NetworkInfo info = cm.getActiveNetworkInfo();
            return info != null && info.isConnected();
        } catch (Exception e) {
            return false;
        }
    }

    private void refreshOfflineShellCacheAsync() {
        new Thread(() -> {
            HttpURLConnection conn = null;
            try {
                URL url = new URL(REMOTE_BASE_URL);
                conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(6000);
                conn.setReadTimeout(9000);
                conn.setRequestMethod("GET");
                if (conn.getResponseCode() == 200) {
                    byte[] data = readAllBytes(conn.getInputStream());
                    if (data != null && data.length > 100000) {
                        String html = new String(data, StandardCharsets.UTF_8);
                        if (html.contains("<audio") && html.contains("KODA")) {
                            File tmp = new File(getFilesDir(), "koda_app_shell.tmp");
                            File dst = new File(getFilesDir(), "koda_app_shell.html");
                            try (FileOutputStream fos = new FileOutputStream(tmp)) {
                                fos.write(data);
                            }
                            tmp.renameTo(dst);
                        }
                    }
                }
            } catch (Exception ignored) {
            } finally {
                if (conn != null) conn.disconnect();
            }
        }).start();
    }

    private byte[] readAllBytes(InputStream is) {
        if (is == null) return null;
        try (InputStream in = is; ByteArrayOutputStream bos = new ByteArrayOutputStream()) {
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) != -1) {
                bos.write(buf, 0, n);
            }
            return bos.toByteArray();
        } catch (Exception e) {
            return null;
        }
    }

    private String loadBestOfflineHtml() {
        try {
            File cached = new File(getFilesDir(), "koda_app_shell.html");
            if (cached.exists() && cached.length() > 100000) {
                byte[] b = readAllBytes(new FileInputStream(cached));
                if (b != null) return new String(b, StandardCharsets.UTF_8);
            }
        } catch (Exception ignored) {}
        try {
            byte[] b = readAllBytes(getAssets().open("public/app_offline.html"));
            if (b != null && b.length > 50000) return new String(b, StandardCharsets.UTF_8);
        } catch (Exception ignored) {}
        return null;
    }

    private void loadOfflineShellIntoWebView(final boolean force) {
        runOnUiThread(() -> {
            if (offlineShellLoaded && !force) return;
            if (this.bridge == null || this.bridge.getWebView() == null) return;
            String html = loadBestOfflineHtml();
            if (html == null || html.isEmpty()) return;
            String bootFlag = "<script>window.__kodaBootedOffline=true;</script>";
            int headIdx = html.indexOf("<head>");
            if (headIdx != -1) {
                html = html.substring(0, headIdx + 6) + bootFlag + html.substring(headIdx + 6);
            } else {
                html = bootFlag + html;
            }
            offlineShellLoaded = true;
            WebView wv = this.bridge.getWebView();
            wv.stopLoading();
            wv.loadDataWithBaseURL(REMOTE_BASE_URL, html, "text/html", "UTF-8", REMOTE_BASE_URL);
        });
    }

    private void checkAndBootOfflineShellIfNeeded(final boolean forceOnTimeout) {
        if (offlineShellLoaded || isFinishing()) return;
        if (this.bridge == null || this.bridge.getWebView() == null) return;
        boolean online = isNetworkAvailable();
        if (!online || forceOnTimeout) {
            this.bridge.getWebView().evaluateJavascript(
                "(function(){return Boolean(document.getElementById('app'));})()",
                val -> {
                    if (!"true".equals(val)) {
                        loadOfflineShellIntoWebView(false);
                    }
                }
            );
        }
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
        public void openOfflineShell() {
            loadOfflineShellIntoWebView(true);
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
