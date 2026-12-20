import os, shutil

# 1. Copy Java classes (MainActivity + KodaMediaService + KodaWidgetProvider)
java_dir = "android/app/src/main/java/com/koda/music"
os.makedirs(java_dir, exist_ok=True)
for jf in ["MainActivity.java", "KodaMediaService.java", "KodaWidgetProvider.java"]:
    shutil.copy(os.path.join("native/android", jf), os.path.join(java_dir, jf))


# 1b. Guarantee bundled offline HTML shell exists in Android assets/public
os.makedirs("android/app/src/main/assets/public", exist_ok=True)
if os.path.exists("www/app_offline.html"):
    shutil.copy("www/app_offline.html", "android/app/src/main/assets/public/app_offline.html")
if os.path.exists("www/index.html"):
    shutil.copy("www/index.html", "android/app/src/main/assets/public/index.html")

# 2. Copy OLED styles, shortcut strings, vector icons, widget layout & xml configs
for val_dir in ["android/app/src/main/res/values", "android/app/src/main/res/values-night", "android/app/src/main/res/values-v31"]:
    os.makedirs(val_dir, exist_ok=True)
    shutil.copy("native/android/res/values/styles.xml", os.path.join(val_dir, "styles.xml"))
shutil.copy("native/android/res/values/strings_shortcuts.xml", "android/app/src/main/res/values/strings_shortcuts.xml")

for sub in ["drawable", "layout", "xml"]:
    src_sub = os.path.join("native/android/res", sub)
    dst_sub = os.path.join("android/app/src/main/res", sub)
    os.makedirs(dst_sub, exist_ok=True)
    for fn in os.listdir(src_sub):
        shutil.copy(os.path.join(src_sub, fn), os.path.join(dst_sub, fn))

# 3. Add androidx.media:media:1.7.0 to android/app/build.gradle
gradle_p = "android/app/build.gradle"
g = open(gradle_p, "r", encoding="utf-8").read()
if "androidx.media:media:" not in g:
    g = g.replace("dependencies {", 'dependencies {\n    implementation "androidx.media:media:1.7.0"', 1)
    open(gradle_p, "w", encoding="utf-8").write(g)

# 4. Patch AndroidManifest.xml (portrait lock + permissions + App Shortcuts + KodaMediaService + KodaWidgetProvider)
man_p = "android/app/src/main/AndroidManifest.xml"
m = open(man_p, "r", encoding="utf-8").read()

perms = [
    "android.permission.WAKE_LOCK",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.ACCESS_NETWORK_STATE",
]
perm_lines = [f'    <uses-permission android:name="{perm}" />' for perm in perms if perm not in m]
if perm_lines:
    m = m.replace("<application", "\n".join(perm_lines) + "\n    <application", 1)

if 'android:screenOrientation=' not in m:
    m = m.replace(
        'android:name=".MainActivity"',
        'android:name=".MainActivity"\n            android:screenOrientation="portrait"',
        1
    )

# Attach Android App Shortcuts (long-press app icon menu!) to MainActivity
shortcut_meta = '            <meta-data android:name="android.app.shortcuts" android:resource="@xml/shortcuts" />\n        </activity>'
if "android.app.shortcuts" not in m and "</activity>" in m:
    m = m.replace("</activity>", shortcut_meta, 1)

components_xml = """
        <service
            android:name=".KodaMediaService"
            android:exported="false"
            android:foregroundServiceType="mediaPlayback">
            <intent-filter>
                <action android:name="android.intent.action.MEDIA_BUTTON" />
            </intent-filter>
        </service>
        <receiver
            android:name="androidx.media.session.MediaButtonReceiver"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MEDIA_BUTTON" />
            </intent-filter>
        </receiver>
        <receiver
            android:name=".KodaWidgetProvider"
            android:exported="true"
            android:label="KODA Music">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
            </intent-filter>
            <meta-data
                android:name="android.appwidget.provider"
                android:resource="@xml/koda_widget_info" />
        </receiver>
"""
if "KodaMediaService" not in m:
    m = m.replace("</application>", components_xml + "    </application>", 1)

open(man_p, "w", encoding="utf-8").write(m)
print("Android MediaService, Crossed-Heart, Home Widget, App Shortcuts & Back handler applied cleanly!")
