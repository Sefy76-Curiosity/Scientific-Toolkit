#!/bin/sh
# Make the app's permanent signing key, once. Android accepts an update only when it is signed with the same key, so the folder
# below must be kept for as long as the app exists. It is outside the repository on purpose and must never be committed.
set -eu
umask 077
dir="${1:-$HOME/.android-keys/scientific-toolkit}"
[ -e "$dir/release.jks" ] && { echo "A key already exists: $dir/release.jks  (nothing was changed)"; exit 0; }
keytool="${JAVA_HOME:+$JAVA_HOME/bin/}keytool"
mkdir -p "$dir"
chmod 700 "$dir"
PASS=$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c1-32)
export PASS
"$keytool" -genkeypair -keystore "$dir/release.jks" -storetype PKCS12 -alias toolkit -keyalg RSA -keysize 4096 -validity 18250 \
    -dname "CN=Scientific Toolkit" -storepass:env PASS -keypass:env PASS
printf 'storeFile=%s\nstorePassword=%s\nkeyAlias=toolkit\nkeyPassword=%s\n' "$dir/release.jks" "$PASS" "$PASS" > "$dir/keystore.properties"
echo "Made $dir/release.jks and keystore.properties. Copy that folder to a safe place now."
