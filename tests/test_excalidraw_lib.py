from __future__ import annotations

import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "skills" / "super-excalidraw-diagram" / "scripts" / "excalidraw_lib.py"


def load_module():
    spec = importlib.util.spec_from_file_location("excalidraw_lib", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExcalidrawLibSecurityTest(unittest.TestCase):
    def test_traversal_source_is_rejected(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(mod, "CACHE", tmpdir):
                for bad in (
                    "../escape.excalidrawlib",
                    "author/../escape.excalidrawlib",
                    "./escape.excalidrawlib",
                    "author/./escape.excalidrawlib",
                ):
                    with self.subTest(source=bad):
                        with self.assertRaises(SystemExit):
                            mod.load_lib(bad)

    def test_fetch_is_atomic_and_cleans_up_on_error(self) -> None:
        mod = load_module()

        class PartialResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                raise OSError("network interrupted")

        with tempfile.TemporaryDirectory() as tmpdir:
            dest = Path(tmpdir) / "author" / "demo.excalidrawlib"
            with mock.patch.object(mod.urllib.request, "urlopen", return_value=PartialResponse()):
                with self.assertRaises(OSError):
                    mod.fetch("https://example.invalid/demo.excalidrawlib", dest)
            self.assertFalse(dest.exists())
            self.assertEqual([], list(dest.parent.iterdir()))

            payload = b'{"type":"excalidrawlib","version":2,"libraryItems":[]}'
            with mock.patch.object(mod.urllib.request, "urlopen", return_value=io.BytesIO(payload)):
                returned = mod.fetch("https://example.invalid/demo.excalidrawlib", dest)
            self.assertEqual(str(dest), returned)
            self.assertEqual(payload, dest.read_bytes())
            self.assertEqual([dest], list(dest.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
