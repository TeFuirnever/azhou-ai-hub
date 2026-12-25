#!/bin/sh
set -eu

package=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
bundle=$("$package/build-app.sh")
codesign --verify --strict "$bundle"
probe_dir=$(mktemp -d "$package/.build/azhou-locale-test.XXXXXX")
trap 'rm -rf "$probe_dir"' EXIT
probe="$probe_dir/Azhou Cursor Pendant.app"
mkdir -p "$probe/Contents/MacOS"
cp "$bundle/Contents/Info.plist" "$probe/Contents/Info.plist"
cp -R "$bundle/Contents/Resources" "$probe/Contents/Resources"
executable="$probe/Contents/MacOS/AzhouCursorPendant"
swiftc "$package/test-localization.swift" -o "$executable"
codesign --sign - --timestamp=none "$probe"
codesign --verify --strict "$probe"
"$executable" en -AppleLanguages '(en-US)'
"$executable" zh-Hans -AppleLanguages '(zh-CN)'
"$executable" en -AppleLanguages '(fr-FR)'
