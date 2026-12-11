"""Protect the Ask Azhou routing and read-only boundaries."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "super-ask-azhou" / "scripts"


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"ask_azhou_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GENERATOR = load_script("generate_routing_index")


class AskAzhouRoutingBoundaryTest(unittest.TestCase):
    def test_quoted_descriptions_retain_apostrophes_colons_and_escapes(self):
        cases = [
            ("'Use Azhou''s skill: route a task.'", "Use Azhou's skill: route a task."),
            ('"Use \\"quoted\\" paths: C:\\\\tools\\tthen continue."', 'Use "quoted" paths: C:\\tools\tthen continue.'),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "SKILL.md"
            for encoded, description in cases:
                with self.subTest(encoded=encoded):
                    path.write_text(f"---\nname: super-example\ndescription: {encoded}\n---\n", encoding="utf-8")
                    self.assertEqual(("super-example", description), GENERATOR.parse_frontmatter(path))

    def test_unsupported_escape_and_unquoted_mapping_text_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "SKILL.md"
            for description in ('"Unsupported \\q escape"', "Unquoted: nested mapping"):
                with self.subTest(description=description):
                    text = f"---\nname: super-example\ndescription: {description}\n---\n"
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaises(GENERATOR.GenerationError):
                        GENERATOR.parse_frontmatter(path)
                    self.assertEqual(text, path.read_text(encoding="utf-8"))

    def test_regeneration_preserves_authored_sections_and_is_idempotent(self):
        prefix = "# 阿舟路由\n\nKeep this authored instruction.\n" + GENERATOR.BEGIN_MARKER
        suffix = GENERATOR.END_MARKER + "\n\n## Exceptions\nKeep this exception too.\n"
        original = prefix + "\n- stale generated entry\n" + suffix
        block = "- `super-example` — Example description.\n"
        updated = GENERATOR.splice(original, block, Path("router.md"))
        self.assertEqual(prefix + "\n" + block + suffix, updated)
        self.assertEqual(updated, GENERATOR.splice(updated, block, Path("router.md")))

    def test_reversed_generated_markers_are_rejected(self):
        original = GENERATOR.END_MARKER + "\nUser-authored text\n" + GENERATOR.BEGIN_MARKER
        with self.assertRaisesRegex(GENERATOR.GenerationError, "out of order"):
            GENERATOR.splice(original, "- generated\n", Path("router.md"))

    def test_no_match_is_read_only_and_still_gives_a_next_step(self):
        package = ROOT / "skills" / "super-ask-azhou"
        router = (package / "SKILL.md").read_text(encoding="utf-8")
        self.assertFalse((package / "scripts" / "record_unrouted.py").exists())
        self.assertNotRegex(router, r"(?i)record the miss|record_unrouted|unrouted telemetry")
        self.assertIn("name the nearest boundary", router)
        self.assertIn("Do not write routing state", router)
        self.assertIn("Use `artifacts/changes=none` for every outcome.", router)

    def test_authored_routes_never_send_editing_an_existing_bitmap_to_a_skill(self):
        router = (ROOT / "skills" / "super-ask-azhou" / "SKILL.md").read_text(encoding="utf-8")
        authored = router.split(GENERATOR.BEGIN_MARKER)[0]
        skills = [name for name, _ in GENERATOR.catalog_entries(ROOT)]
        routes = []
        for line in authored.splitlines():
            left, arrow, right = line.removeprefix("- ").partition("→")
            if arrow:
                routes.append((left.strip(), right.strip()))
        edits = [
            (left, right)
            for left, right in routes
            if re.search(r"\bedit", left, re.IGNORECASE) and re.search(r"raster|bitmap|image", left, re.IGNORECASE)
        ]
        self.assertTrue(edits, "the authored routing list must say where editing an existing bitmap goes")
        for left, right in edits:
            for name in skills:
                for mention in re.finditer(rf"`{re.escape(name)}`", right):
                    with self.subTest(route=left, skill=name):
                        self.assertRegex(
                            right[:mention.start()],
                            r"\b(?:do not|don't|never) recommend\s*$",
                            f"{left} → {right}",
                        )
        generations = [
            (left, right)
            for left, right in routes
            if re.search(r"\bgenerate", left, re.IGNORECASE) and re.search(r"raster|bitmap|image", left, re.IGNORECASE)
        ]
        self.assertTrue(generations, "the authored routing list must say where generating a raster image goes")
        for left, right in generations:
            with self.subTest(route=left):
                self.assertRegex(right, r"^`super-imagegen`", f"{left} → {right}")
        edit_text = " ".join(right for _, right in edits)
        for left, right in generations:
            target = re.match(r"`([a-z0-9-]+)`", right).group(1)
            with self.subTest(route=left, must_not_edit=target):
                self.assertRegex(
                    edit_text,
                    rf"\b(?:do not|don't|never) recommend `{re.escape(target)}`",
                    "the skill that generates a raster image must be named as not recommended for editing one",
                )


if __name__ == "__main__":
    unittest.main()
