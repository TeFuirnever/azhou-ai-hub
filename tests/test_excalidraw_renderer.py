from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "skills" / "super-excalidraw-diagram" / "references" / "render_excalidraw.py"
SPEC = importlib.util.spec_from_file_location("azhou_render_excalidraw", RENDERER)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class OfficialDeliveryTest(unittest.TestCase):
    def setUp(self) -> None:
        script = ROOT / "skills" / "super-excalidraw-diagram" / "scripts" / "export-official-svg.py"
        spec = importlib.util.spec_from_file_location("official_svg_export", script)
        assert spec and spec.loader
        self.exporter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.exporter)

    def test_delivery_preserves_existing_files_on_failure_and_passes_png(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src, dst, png = root / "scene.excalidraw", root / "out.svg", root / "out.png"
            unrelated = root / "out.candidate.svg"
            src.write_text(json.dumps({"elements": [{"id": "box", "type": "rectangle", "roughness": 0}]}))
            dst.write_text("old svg")
            png.write_text("old png")
            unrelated.write_text("unrelated")
            def render(_src, svg, image, _subset):
                svg.write_text("<svg/>")
                self.assertIsNotNone(image)
                image.write_text("new png")
            with mock.patch.object(self.exporter, "export", side_effect=render):
                with self.assertRaises(SystemExit):
                    self.exporter.deliver(src, dst, None, png_dst=png)
                self.assertEqual("old svg", dst.read_text())
                self.assertEqual("old png", png.read_text())
                self.assertEqual("unrelated", unrelated.read_text())
                src.write_text(json.dumps({"elements": [{"id": "box", "type": "rectangle", "roughness": 1}]}))
                self.exporter.deliver(src, dst, None, png_dst=png)
            self.assertEqual("<svg/>", dst.read_text())
            self.assertEqual("new png", png.read_text())
            self.assertEqual("unrelated", unrelated.read_text())

    def test_delivery_rejects_aliases_before_rendering(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "scene.excalidraw"
            src.write_text('{"elements": []}')
            alias = Path(directory) / "alias.svg"
            alias.symlink_to(src)
            with mock.patch.object(self.exporter, "export") as render:
                with self.assertRaises((ValueError, SystemExit)):
                    self.exporter.deliver(src, alias, None)
                render.assert_not_called()
            self.assertEqual('{"elements": []}', src.read_text())

class SceneHygieneTest(unittest.TestCase):
    def test_documented_arrowheads_and_json_output_for_multiple_scenes(self) -> None:
        skill = ROOT / "skills" / "super-excalidraw-diagram"
        reference = (skill / "references" / "element-types.md").read_text(encoding="utf-8")
        documented = reference.split("Arrowheads (official enum):", 1)[1].split("Arrow constants:", 1)[0]
        arrowheads = re.findall(r"`([^`]+)`", documented)
        self.assertEqual(18, len(arrowheads))
        elements = [
            {"id": f"arrow-{i}", "seed": i + 1, "type": "arrow", "points": [[0, 0], [10, 10]],
             "startArrowhead": arrowhead, "endArrowhead": arrowhead}
            for i, arrowhead in enumerate([None, *arrowheads])
        ]
        with tempfile.TemporaryDirectory() as directory:
            scene = Path(directory) / "arrows.excalidraw"
            empty = Path(directory) / "empty.excalidraw"
            scene.write_text(json.dumps({"elements": elements}), encoding="utf-8")
            empty.write_text(json.dumps({"elements": []}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(skill / "scripts" / "check-scene-hygiene.py"), str(scene), str(empty), "--json"],
                text=True, encoding="utf-8", capture_output=True, check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr + result.stdout)
            report = json.loads(result.stdout)
            self.assertEqual(0, report["total"])
            self.assertEqual([[], []], [item["diagnostics"] for item in report["scenes"]])
            elements[0]["endArrowhead"] = "invalid-arrowhead"
            scene.write_text(json.dumps({"elements": elements}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(skill / "scripts" / "check-scene-hygiene.py"), str(scene), "--json"],
                text=True, encoding="utf-8", capture_output=True, check=False,
            )
            self.assertEqual(1, result.returncode)
            report = json.loads(result.stdout)
            self.assertEqual(1, report["total"])
            self.assertEqual("H-ARROWHEAD", report["scenes"][0]["diagnostics"][0]["code"])
class ExcalidrawRendererTest(unittest.TestCase):
    def test_scene_extent_includes_relative_arrow_points(self) -> None:
        extent = MODULE.scene_extent(
            [
                {"type": "rectangle", "x": 10, "y": 20, "width": 100, "height": 50},
                {"type": "arrow", "x": 110, "y": 45, "points": [[0, 0], [90, 30]]},
            ]
        )
        self.assertEqual((10.0, 20.0, 200.0, 75.0), extent)

    def test_load_scene_requires_visible_elements(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.excalidraw"
            path.write_text(
                json.dumps({"type": "excalidraw", "elements": [{"isDeleted": True}]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(MODULE.RenderError, "no visible elements"):
                MODULE.load_scene(path)

    def test_viewport_caps_width_but_keeps_content_height(self) -> None:
        scene = {
            "elements": [
                {"type": "rectangle", "x": 0, "y": 0, "width": 4000, "height": 1200}
            ]
        }
        self.assertEqual((1000, 1360), MODULE.viewport_for(scene, 1000))

    def test_emoji_alone_is_not_treated_as_cjk_in_style_subset_or_export(self) -> None:
        scripts = ROOT / "skills" / "super-excalidraw-diagram" / "scripts"
        style_spec = importlib.util.spec_from_file_location("excalidraw_style_check", scripts / "check-handdrawn-style.py")
        assert style_spec and style_spec.loader
        style_mod = importlib.util.module_from_spec(style_spec)
        style_spec.loader.exec_module(style_mod)

        export_spec = importlib.util.spec_from_file_location("official_svg_export_cjk", scripts / "export-official-svg.py")
        assert export_spec and export_spec.loader
        export_mod = importlib.util.module_from_spec(export_spec)
        export_spec.loader.exec_module(export_mod)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            emoji_scene = root / "emoji.excalidraw"
            emoji_scene.write_text(
                json.dumps({
                    "elements": [
                        {"id": "t1", "type": "text", "text": "Deploy 🚀 🦊", "fontFamily": 1},
                    ]
                }),
                encoding="utf-8",
            )
            cjk_scene = root / "cjk.excalidraw"
            cjk_scene.write_text(
                json.dumps({
                    "elements": [
                        {"id": "t2", "type": "text", "text": "部署 🚀", "fontFamily": 1},
                    ]
                }),
                encoding="utf-8",
            )
            issues_emoji, has_cjk_emoji, has_text_emoji = style_mod.check_scene(emoji_scene)
            self.assertEqual([], issues_emoji)
            self.assertTrue(has_text_emoji)
            self.assertFalse(has_cjk_emoji)

            issues_cjk, has_cjk_cn, _ = style_mod.check_scene(cjk_scene)
            self.assertEqual([], issues_cjk)
            self.assertTrue(has_cjk_cn)

            subset_res = subprocess.run(
                [sys.executable, str(scripts / "subset-xiaolai.py"), str(emoji_scene)],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(0, subset_res.returncode, subset_res.stdout + subset_res.stderr)
            self.assertIn("subset not needed", subset_res.stdout)

            with mock.patch.object(sys, "argv", ["export-official-svg.py", str(emoji_scene), str(root / "out.svg")]), \
                 mock.patch.object(export_mod, "export") as mock_export, \
                 mock.patch.object(export_mod.subprocess, "run") as mock_run:
                export_mod.main()
            mock_run.assert_not_called()
            mock_export.assert_called_once()
            self.assertIsNone(mock_export.call_args.args[3])

    def test_audit_overlaps_handles_deleted_equal_area_straddle_and_prefix(self) -> None:
        audit_script = ROOT / "skills" / "super-excalidraw-diagram" / "scripts" / "audit-overlaps.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def run_audit(name: str, elements: list[dict]) -> subprocess.CompletedProcess[str]:
                scene = root / name
                scene.write_text(json.dumps({"elements": elements}), encoding="utf-8")
                return subprocess.run(
                    [sys.executable, str(audit_script), str(scene)],
                    capture_output=True, text=True, encoding="utf-8", check=False,
                )

            deleted_res = run_audit("deleted.excalidraw", [
                {"id": "r1", "type": "rectangle", "x": 0, "y": 0, "width": 100, "height": 100},
                {"id": "r2", "type": "rectangle", "x": 50, "y": 50, "width": 100, "height": 100, "isDeleted": True},
                {"id": "t1", "type": "text", "x": 10, "y": 10, "width": 40, "height": 20, "text": "ok"},
                {"id": "t2", "type": "text", "x": 10, "y": 10, "width": 40, "height": 20, "text": "deleted", "isDeleted": True},
            ])
            self.assertEqual(0, deleted_res.returncode, deleted_res.stdout + deleted_res.stderr)

            equal_res = run_audit("equal.excalidraw", [
                {"id": "a", "type": "rectangle", "x": 0, "y": 0, "width": 100, "height": 100},
                {"id": "b", "type": "rectangle", "x": 50, "y": 50, "width": 100, "height": 100},
            ])
            self.assertEqual(1, equal_res.returncode, equal_res.stdout)
            self.assertIn("NESTING:", equal_res.stdout)

            straddle_res = run_audit("straddle.excalidraw", [
                {"id": "svc_auth", "type": "rectangle", "x": 100, "y": 0, "width": 40, "height": 100},
                {"id": "svc_auth_label", "type": "text", "x": 0, "y": 40, "width": 240, "height": 20, "text": "wide label across box"},
            ])
            self.assertEqual(1, straddle_res.returncode, straddle_res.stdout)
            self.assertIn("STRADDLE:", straddle_res.stdout)

            grouped_res = run_audit("grouped.excalidraw", [
                {"id": "svc_auth", "type": "rectangle", "x": 100, "y": 0, "width": 40, "height": 100, "groupIds": ["icon-1"]},
                {"id": "svc_auth_label", "type": "text", "x": 0, "y": 40, "width": 240, "height": 20, "text": "grouped", "groupIds": ["icon-1"]},
            ])
            self.assertEqual(0, grouped_res.returncode, grouped_res.stdout + grouped_res.stderr)


if __name__ == "__main__":
    unittest.main()
