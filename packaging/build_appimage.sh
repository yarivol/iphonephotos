#!/usr/bin/env bash
# Собирает AppImage и tar.gz из dist/iphone-to-linux (результат pyinstaller packaging/app.spec).
set -euo pipefail
cd "$(dirname "$0")/.."

TOOL_URL=https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
TOOL_SHA=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
RUNTIME_SHA=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

tar -C dist -czf dist/iPhoneToLinux-x86_64.tar.gz iphone-to-linux

work=build/appimage
rm -rf "$work"
mkdir -p "$work/AppDir/opt"
cp -a dist/iphone-to-linux "$work/AppDir/opt/"
cp packaging/iphone-to-linux.desktop "$work/AppDir/"
cp assets/icon.png "$work/AppDir/iphone-to-linux.png"
cat > "$work/AppDir/AppRun" <<'RUN'
#!/bin/sh
here="$(dirname "$(readlink -f "$0")")"
exec "$here/opt/iphone-to-linux/iphone-to-linux" "$@"
RUN
chmod +x "$work/AppDir/AppRun"

curl -fsSL "$TOOL_URL" -o "$work/appimagetool"
curl -fsSL "$RUNTIME_URL" -o "$work/runtime"
echo "$TOOL_SHA  $work/appimagetool" | sha256sum -c -
echo "$RUNTIME_SHA  $work/runtime" | sha256sum -c -
chmod +x "$work/appimagetool"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$work/appimagetool" --no-appstream \
    --runtime-file "$work/runtime" "$work/AppDir" dist/iPhoneToLinux-x86_64.AppImage
ls -la dist
