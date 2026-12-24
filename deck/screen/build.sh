#!/bin/sh
# Builds astrid-screen.apk, the small app for the projector. Needs the Android SDK, its NDK and a JDK; the finished file lies beside this one, so normally there is no need to.
set -e; cd "$(dirname "$0")"; SDK=${ANDROID_HOME:-$HOME/Library/Android/sdk}; T=$(ls -d $SDK/build-tools/* | tail -1); J=$SDK/platforms/android-34/android.jar; N=$(ls -d $SDK/ndk/* | tail -1)/toolchains/llvm/prebuilt/darwin-x86_64/bin; export JAVA_HOME=${JAVA_HOME:-/opt/homebrew/opt/openjdk@17}; PATH=$JAVA_HOME/bin:$PATH
B=$(mktemp -d); mkdir -p $B/c $B/r $B/assets $B/lib/armeabi-v7a $B/lib/arm64-v8a
$N/armv7a-linux-androideabi28-clang -shared -fPIC -O2 -Wall -s -o $B/lib/armeabi-v7a/libusbcam.so usbcam.c & $N/aarch64-linux-android28-clang -shared -fPIC -O2 -Wall -s -o $B/lib/arm64-v8a/libusbcam.so usbcam.c & wait
cp ../fonts/SchibstedGrotesk.ttf $B/assets/; $T/aapt2 compile --dir res -o $B/res.zip; $T/aapt2 link -I $J --manifest AndroidManifest.xml --java $B/r -A $B/assets -o $B/a.apk $B/res.zip
javac -nowarn -source 11 -target 11 -classpath $J -d $B/c Main.java Home.java Space.java $B/r/astrid/screen/R.java 2>&1 | grep -v "^warning\|^Note\|^[0-9]* warning" || true; java -ea -cp $B/c:$J astrid.screen.Check; $T/d8 --release --min-api 28 --lib $J --output $B $(find $B/c -name '*.class'); (cd $B; zip -q a.apk classes.dex lib/*/*.so)
$T/zipalign -f -p 4 $B/a.apk $B/b.apk; $T/apksigner sign --ks $HOME/.android/debug.keystore --ks-pass pass:android --out astrid-screen.apk $B/b.apk; rm -rf $B astrid-screen.apk.idsig; ls -la astrid-screen.apk
