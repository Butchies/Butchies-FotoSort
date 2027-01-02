#!/bin/bash
set -euo pipefail
tool="$ANDROID_HOME/build-tools/35.0.0"
lib="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir -p out/classes out/dex
javac --release 8 -classpath "$lib" -encoding UTF-8 -d out/classes android/MainActivity.java
"$tool/d8" --min-api 26 --lib "$lib" --output out/dex out/classes/de/butchies/fotosort/*.class
"$tool/aapt" package -f -M android/AndroidManifest.xml -I "$lib" -F out/package.apk
(cd out/dex && zip ../package.apk classes.dex)
"$tool/zipalign" -f 4 out/package.apk out/aligned.apk
if [ -n "${FOTOSORT_KEYSTORE:-}" ];then
 printf %s "$FOTOSORT_KEYSTORE"|base64 -d >out/preview.jks
else
 export STOREPASS=$(openssl rand -hex 20)
 keytool -genkeypair -keystore out/preview.jks -alias fotosort -storepass:env STOREPASS -keypass:env STOREPASS -keyalg RSA -keysize 3072 -validity 3650 -dname "CN=FotoSort Preview"
fi
"$tool/apksigner" sign --ks out/preview.jks --ks-pass env:STOREPASS --out FotoSort-Android.apk out/aligned.apk
"$tool/apksigner" verify FotoSort-Android.apk
