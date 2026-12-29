#!/bin/sh
# Build the APK: ./build.sh            the signed phone app
#                ./build.sh debug      a separate test app;  add -Pabi=x86_64 for an emulator
# Tools are looked for in ~/Android (see README.md); JAVA_HOME, ANDROID_HOME and TOOLKIT_BUILD_PYTHON override that.
set -eu
cd "$(dirname "$0")"
export JAVA_HOME="${TOOLKIT_JAVA_HOME:-$HOME/Android/jdk17}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
export TOOLKIT_BUILD_PYTHON="${TOOLKIT_BUILD_PYTHON:-$HOME/Android/python3.10/bin/python3.10}"
kind=release
[ "${1:-}" = debug ] && { kind=debug; shift; }
case $kind in release) task=:app:assembleRelease ;; debug) task=:app:assembleDebug ;; esac
sh ./gradlew "$task" "$@"
version=$(sed -n 's/.*versionName[ =]*"\([^"]*\)".*/\1/p' app/build.gradle* | head -n 1)
suffix=""; [ "$kind" = debug ] && suffix="-debug"
out="ScientificToolkit-$version$suffix.apk"
cp "app/build/outputs/apk/$kind/"*.apk "$out"
ls -l "$PWD/$out"
