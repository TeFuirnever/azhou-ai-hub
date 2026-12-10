#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="OverlayPanel"
SWIFT_SOURCE="${APP_NAME}.swift"
APP_DIR="build/${APP_NAME}.app"
CONTENTS_DIR="${APP_DIR}/Contents"
MACOS_DIR="${CONTENTS_DIR}/MacOS"

if ! command -v swiftc >/dev/null 2>&1; then
    echo "[build-macos] 错误:未找到 swiftc,请先安装 Xcode Command Line Tools(xcode-select --install)" >&2
    exit 1
fi
if [ ! -f "$SWIFT_SOURCE" ]; then
    echo "[build-macos] 错误:缺少源码文件 ${SWIFT_SOURCE}" >&2
    exit 1
fi

rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR"

ARCH="$(uname -m)"
echo "[build-macos] swiftc 编译 ${SWIFT_SOURCE}(-swift-version 6, ${ARCH})……"
swiftc \
    -swift-version 6 \
    -parse-as-library \
    -target "${ARCH}-apple-macos12.0" \
    -O \
    -o "${MACOS_DIR}/${APP_NAME}" \
    "$SWIFT_SOURCE"

echo "[build-macos] 生成 Info.plist……"
cat > "${CONTENTS_DIR}/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>zh_CN</string>
    <key>CFBundleExecutable</key>
    <string>OverlayPanel</string>
    <key>CFBundleIdentifier</key>
    <string>com.zcode.tps.overlay-panel</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>OverlayPanel</string>
    <key>CFBundleDisplayName</key>
    <string>ZCode TPS Overlay</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>0.1.0</string>
    <key>CFBundleVersion</key>
    <string>1</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <!-- 附件型应用:无 Dock 图标、无菜单栏(代码中另有 setActivationPolicy(.accessory) 双保险) -->
    <key>LSUIElement</key>
    <true/>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSPrincipalClass</key>
    <string>NSApplication</string>
    <!-- 悬浮窗服务仅为本机回环地址,显式放行本地网络 -->
    <key>NSAppTransportSecurity</key>
    <dict>
        <key>NSAllowsLocalNetworking</key>
        <true/>
    </dict>
</dict>
</plist>
PLIST

# ---- 3) 校验产物完整性 ----
if [ ! -x "${MACOS_DIR}/${APP_NAME}" ] || [ ! -f "${CONTENTS_DIR}/Info.plist" ]; then
    echo "[build-macos] 错误:产物校验失败(缺二进制或 Info.plist)" >&2
    exit 1
fi

echo "[build-macos] 完成:${APP_DIR}"
