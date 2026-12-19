import os, re, shutil

# 1. Copy Java classes (MainActivity + KodaMediaService)
java_dir = "android/app/src/main/java/com/koda/music"
os.makedirs(java_dir, exist_ok=True)
shutil.copy("native/android/MainActivity.java", os.path.join(java_dir, "MainActivity.java"))
shutil.copy("native/android/KodaMediaService.java", os.path.join(java_dir, "KodaMediaService.java"))

# 2. Copy crisp OLED styles & vector icons (values, values-night, values-v31)
for val_dir in ["android/app/src/main/res/values", "android/app/src/main/res/values-night", "android/app/src/main/res/values-v31"]:
    os.makedirs(val_dir, exist_ok=True)
    shutil.copy("native/android/res/values/styles.xml", os.path.join(val_dir, "styles.xml"))

draw_dir = "android/app/src/main/res/drawable"
os.makedirs(draw_dir, exist_ok=True)
for fn in os.listdir("native/android/res/drawable"):
    shutil.copy(os.path.join("native/android/res/drawable", fn), os.path.join(draw_dir, fn))

# 3. Add androidx.media:media:1.7.0 to android/app/build.gradle
gradle_p = "android/app/build.gradle"
g = open(gradle_p, "r", encoding="utf-8").read()
if "androidx.media:media:" not in g:
    g = g.replace("dependencies {", 'dependencies {\n    implementation "androidx.media:media:1.7.0"', 1)
    open(gradle_p, "w", encoding="utf-8").write(g)

# 4. Patch AndroidManifest.xml (portrait lock + background media permissions + KodaMediaService + MediaButtonReceiver)
man_p = "android/app/src/main/AndroidManifest.xml"
m = open(man_p, "r", encoding="utf-8").read()

perms = [
    "android.permission.WAKE_LOCK",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    "android.permission.POST_NOTIFICATIONS",
]
perm_lines = []
for perm in perms:
    if perm not in m:
        perm_lines.append(f'    <uses-permission android:name="{perm}" />')
if perm_lines:
    m = m.replace("<application", "\n".join(perm_lines) + "\n    <application", 1)

# Lock MainActivity to portrait so rotating the phone never breaks layout
if 'android:screenOrientation=' not in m:
    m = m.replace(
        'android:name=".MainActivity"',
        'android:name=".MainActivity"\n            android:screenOrientation="portrait"',
        1
    )

service_xml = """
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
"""
if "KodaMediaService" not in m:
    m = m.replace("</application>", service_xml + "    </application>", 1)

open(man_p, "w", encoding="utf-8").write(m)
print("Android native media, pure-OLED splash & portrait lock applied cleanly!")
