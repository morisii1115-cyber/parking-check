#!/usr/bin/env bash
# 試験用の Android 端末(エミュレーター)にアプリを入れて、起動・同意・無料期間・判定の流れを点検する
set -u
PKG=com.denkikoujinote.parkingcheck
OUT=appcheck; mkdir -p $OUT
shot(){ adb exec-out screencap -p > "$OUT/$1.png"; }
adb install -r app.apk || exit 1
for p in ACCESS_FINE_LOCATION ACCESS_COARSE_LOCATION POST_NOTIFICATIONS CAMERA; do adb shell pm grant $PKG android.permission.$p 2>/dev/null; done
adb emu geo fix 139.76390 35.68680          # 大手町(経度 緯度)
adb logcat -c
adb shell am start -n $PKG/.MainActivity
sleep 25; shot 01_start
SOCK=$(adb shell cat /proc/net/unix | grep -o 'webview_devtools_remote_[0-9]*' | head -1)
echo "devtools: $SOCK"
if [ -n "$SOCK" ]; then
  adb forward tcp:9222 localabstract:$SOCK
  node tools/app_check.mjs 2>&1 | tee $OUT/steps.txt
else
  echo "WebView の点検用の口が見つかりません" | tee $OUT/steps.txt
fi
shot 99_end
adb logcat -d | grep -E "Capacitor|chromium|AndroidRuntime|FATAL|ActivityManager|ActivityTaskManager|WindowManager|parkingcheck" | tail -500 > $OUT/logcat.txt
exit 0
