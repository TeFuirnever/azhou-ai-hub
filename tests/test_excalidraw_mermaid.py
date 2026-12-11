from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/super-excalidraw-diagram"
VENDOR = SKILL / "references/vendor"
BUILD = ROOT / "benchmarks/super-excalidraw-diagram/mermaid-converter"
CLI = SKILL / "scripts/mermaid-to-excalidraw.py"


class MermaidBundleTest(unittest.TestCase):
    def test_linear_origin_normalization_preserves_absolute_points(self):
        spec = importlib.util.spec_from_file_location("hub_mermaid_converter", CLI)
        self.assertIsNotNone(spec)
        converter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(converter)
        arrow = {
            "type": "arrow", "angle": 0, "x": 12.5, "y": 6, "points": [[0.5, -2], [8.5, 4]],
            "startBinding": {"elementId": "start"}, "endBinding": {"elementId": "end"},
        }
        rotated = {**arrow, "angle": 1}
        def locations(e):
            return [(e["x"] + x, e["y"] + y) for x, y in e["points"]]
        before = locations(arrow)
        binding = arrow["startBinding"]
        converter.normalize_linear_origins([arrow, rotated])
        self.assertEqual(before, locations(arrow))
        self.assertEqual([0, 0], arrow["points"][0])
        self.assertEqual([0.5, -2], rotated["points"][0])
        self.assertIs(binding, arrow["startBinding"])

    def test_packaged_converter_and_licenses_match_the_locked_build(self):
        receipt = json.loads((VENDOR / "mermaid-provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(
            {"mermaid.esm.js"} | {
                p.relative_to(VENDOR).as_posix() for p in (VENDOR / "mermaid-licenses").glob("*.txt")
            },
            set(receipt["artifacts"]),
        )
        self.assertEqual(5, len(receipt["artifacts"]))
        for path, digest in receipt["artifacts"].items():
            self.assertEqual(digest, hashlib.sha256((VENDOR / path).read_bytes()).hexdigest(), path)
        lock = json.loads((BUILD / "package-lock.json").read_text(encoding="utf-8"))["packages"]
        self.assertEqual(receipt["version"], receipt["npm"][receipt["package"]]["version"])
        self.assertEqual(4, len(receipt["npm"]))
        build = json.loads((BUILD / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["overrides"]["nanoid"]["resolved"], build["overrides"]["nanoid"])
        self.assertEqual(receipt["overrides"]["nanoid"]["resolved"], receipt["npm"]["nanoid"]["version"])
        parent = lock[f'node_modules/{receipt["package"]}']
        self.assertEqual(receipt["overrides"]["nanoid"]["upstream_declared"], parent["dependencies"]["nanoid"])
        for name, identity in receipt["npm"].items():
            entry = lock[f"node_modules/{name}"]
            self.assertEqual(identity, {key: entry[key] for key in ("version", "integrity")}, name)


@unittest.skipUnless(importlib.util.find_spec("playwright"), "locked Playwright runtime is not installed")
class MermaidBrowserTest(unittest.TestCase):
    def test_real_cli_emits_native_state_diagram_and_keeps_image_fallback(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            if not Path(p.chromium.executable_path).is_file():
                self.skipTest("locked Chromium is not installed")
            with p.chromium.launch(headless=True) as browser:
                self.assertTrue(browser.is_connected())
        examples = {
            "flow": ("flowchart LR\n A[请求] -->|approved| B{OK?}\n",
                     {"arrow", "rectangle", "diamond", "text"}),
            "state": ("stateDiagram-v2\n [*] --> Idle\n Idle --> Active: start\n Active --> [*]\n",
                      {"arrow", "ellipse", "rectangle", "text"}),
            "pie": ('pie title Usage\n "Docs" : 3\n "Code" : 5\n', {"image"}),
        }
        with tempfile.TemporaryDirectory(prefix="hub-mermaid-") as scratch:
            root = Path(scratch)
            src, out = root / "in.mmd", root / "out.excalidraw"
            for name, (source, expected) in examples.items():
                with self.subTest(name=name):
                    src.write_text(source, encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(CLI), str(src), str(out)], cwd=root, timeout=40,
                        capture_output=True, text=True, encoding="utf-8",
                    )
                    self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                    scene = json.loads(out.read_text(encoding="utf-8"))
                    self.assertEqual(("excalidraw", 2), (scene["type"], scene["version"]))
                    self.assertEqual(expected, {e["type"] for e in scene["elements"]})
                    for element in scene["elements"]:
                        if element["type"] in {"line", "arrow"}:
                            self.assertEqual([0, 0], element["points"][0])
                    if name == "flow":
                        self.assertTrue(any(e.get("text") == "请求" for e in scene["elements"]))
                        self.assertEqual({}, scene["files"])
                    elif name == "state":
                        self.assertEqual({"Idle", "Active", "start"}, {
                            e["text"] for e in scene["elements"] if e["type"] == "text"
                        })
                        self.assertEqual({}, scene["files"])
                    else:
                        asset = scene["files"][scene["elements"][0]["fileId"]]
                        self.assertTrue(asset["dataURL"].startswith("data:image/svg+xml"))
            old = out.read_bytes()
            src.write_text("flowchart LR\n A[unfinished\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(CLI), str(src), str(out)], cwd=root,
                                    timeout=40, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("mermaid conversion failed", result.stderr)
            self.assertEqual(old, out.read_bytes())
