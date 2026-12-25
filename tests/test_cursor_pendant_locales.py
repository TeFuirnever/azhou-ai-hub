"""Keep the standalone macOS pendant's native localization catalogs complete."""

import json
import plistlib
import re
import unittest
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1] / "packages" / "azhou-cursor-pendant"


def read_strings(path):
    pattern = r'("(?:[^"\\]|\\.)*")\s*=\s*("(?:[^"\\]|\\.)*");'
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        pair = re.fullmatch(pattern, line.strip())
        if not pair:
            raise ValueError(f"Invalid localization entry in {path}: {line}")
        key, value = map(json.loads, pair.groups())
        if key in result:
            raise ValueError(f"Duplicate localization entry: {key}")
        result[key] = value
    return result


class CursorPendantLocalesTests(unittest.TestCase):
    def test_all_native_ui_keys_and_display_names_have_matching_locales(self):
        app = (PACKAGE / "Sources/AzhouCursorPendant/PendantApp.swift").read_text(encoding="utf-8")
        keys = set(re.findall(r'NSLocalizedString\("([^"\n]+)", comment: ""\)', app))
        self.assertGreaterEqual(keys, {
            "Azhou Cursor Pendant", "Pause Following", "Resume Following",
            "Quit Azhou Cursor Pendant", "Reduce Motion is enabled",
        })
        for locale in ("en", "zh-Hans"):
            with self.subTest(locale=locale):
                directory = PACKAGE / "Resources" / f"{locale}.lproj"
                strings = read_strings(directory / "Localizable.strings")
                info = read_strings(directory / "InfoPlist.strings")
                self.assertEqual(set(strings), keys)
                self.assertTrue(all(value.strip() for value in strings.values()))
                self.assertEqual(info["CFBundleDisplayName"], strings["Azhou Cursor Pendant"])
                if locale == "en":
                    self.assertTrue(all(key == value for key, value in strings.items()))
                else:
                    self.assertTrue(all(key != value for key, value in strings.items()))

    def test_development_locale_and_machine_identity(self):
        info = plistlib.loads((PACKAGE / "Info.plist").read_bytes())
        self.assertEqual(info["CFBundleDevelopmentRegion"], "en")
        self.assertEqual(info["CFBundleDisplayName"], "Azhou Cursor Pendant")
        self.assertEqual(info["CFBundleIdentifier"], "lab.azhou.cursor-pendant")
        self.assertEqual(info["CFBundleExecutable"], "AzhouCursorPendant")
