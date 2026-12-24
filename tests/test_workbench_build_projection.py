import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1] / "packages" / "azhou-agent-inspector"
SPEC = importlib.util.spec_from_file_location("workbench_build_shared", ROOT / "scripts" / "build-shared.py")
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


class WorkbenchBuildProjectionTest(unittest.TestCase):
    def test_generated_artifacts_match_checked_in_delivery(self):
        artifacts = list(BUILD.artifacts())
        self.assertEqual(len(artifacts), 15)
        self.assertEqual(len({path for path, _ in artifacts}), 15)
        for path, expected in artifacts:
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertEqual(path.read_bytes(), expected)

    def test_non_panel_projection_reuses_the_same_shared_metrics_without_html(self):
        pi_root = ROOT / "plugins/pi"
        artifacts = {path.name: data for path, data in BUILD.artifacts() if pi_root in path.parents}
        self.assertEqual(set(artifacts), {"performance.sql", "workbench-performance.mjs", "workbench-locale.mjs"})
        for name, data in artifacts.items():
            self.assertEqual((ROOT / "shared" / name).read_bytes(), data)

    def test_registered_projection_can_render_without_host_name_branches(self):
        with TemporaryDirectory() as directory:
            outer = Path(directory)
            root = outer / "example"
            root.mkdir()
            (root / "panel-bridge.js").write_text("/* example bridge */", encoding="utf-8")
            (root / "history.html").write_text("example history", encoding="utf-8")
            with patch.object(BUILD, "PLUGINS", outer), patch.dict(
                BUILD.PROJECTIONS,
                {"example": BUILD.Projection(
                    "workbench-performance.mjs", "custom.html", history="history.html", embedded_art=False,
                )},
                clear=True,
            ):
                artifacts = {path.relative_to(root).as_posix(): data for path, data in BUILD.artifacts()}

        self.assertEqual(set(artifacts), {"performance.sql", "workbench-performance.mjs", "workbench-locale.mjs", "custom.html"})
        panel = artifacts["custom.html"].decode()
        self.assertIn("/* example bridge */", panel)
        self.assertIn("example history", panel)
        self.assertNotIn("__ART__", panel)
        self.assertNotIn("__WALLPAPER__", panel)
        self.assertNotIn((ROOT / "shared" / "panel-mcp.js").read_text(encoding="utf-8").rstrip(), panel)
