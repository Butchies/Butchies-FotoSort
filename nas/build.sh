#!/bin/sh
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R nas/FotoSort "$work/"
rm -rf "$work/FotoSort/__pycache__"
chmod +x "$work/FotoSort/"*.sh
curl -fsSL --retry 3 https://raw.githubusercontent.com/WDCommunity/wdpksrc/1b414413b5acec3e008cf6b6e29d9d6404379b7f/mksapkg-OS5 -o "$work/builder"
echo "62340b1d0eb0433fffa7ceb1a5b6d4886e69b93e6e60297b2f984f5f3557e67a  $work/builder"|sha256sum -c
chmod +x "$work/builder"
printf 'openssl_conf=i\n[i]\nproviders=p\n[p]\ndefault=d\nlegacy=l\n[d]\nactivate=1\n[l]\nactivate=1\n' > "$work/openssl.conf"
(cd "$work/FotoSort" && OPENSSL_CONF="$work/openssl.conf" "$work/builder" -E -s -m MyCloudEX2Ultra)
cp "$work"/MyCloudEX2Ultra_FotoSort_* FotoSort-MyCloudEX2Ultra-OS5.bin
