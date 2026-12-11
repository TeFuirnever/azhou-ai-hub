"""Trigger and discovery surface gates from the u4 batch.

Covers three evidence-backed surfaces (docs/research/2026-10-06-cross-harness-
execution-evidence.md §3.3): the super-ask-azhou routing catalog is generated from
the canonical skills manifest and gate-checked for parity; super-eli5's frontmatter
carries a paired positive/negative trigger-phrase list (the repo-pedant C1
precedent); and every canonical description declares its trigger surface.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from scripts.check_repository import (
    INSTALLABLE_SKILL_PATHS,
    BOOK_SKILL_PATHS,
    REPOSITORY_EXTENSION_SKILL_PATHS,
    check_router_generated_index,
)

ROOT = Path(__file__).parents[1]
GENERATOR = ROOT / "skills" / "super-ask-azhou" / "scripts" / "generate_routing_index.py"
ROUTER = ROOT / "skills" / "super-ask-azhou" / "SKILL.md"
ELI5 = ROOT / "skills" / "super-eli5" / "SKILL.md"
BEGIN_MARKER = "<!-- generated-routing-index:begin -->"
END_MARKER = "<!-- generated-routing-index:end -->"
UPSTREAM_ELI5_SENTENCE = (
    "Explain like I'm someone who knows nothing about this topic, "
    "using a HTML artifact with big pictures and few words."
)


def run_script(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        timeout=120,
    )


def write_skill(package: Path, name: str, description: str) -> None:
    package.mkdir(parents=True, exist_ok=True)
    (package / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\ninvocation: user-invoked orchestrator\n---\n\n# {name}\n",
        encoding="utf-8",
    )


def make_router(package: Path, body: str = "Router catalog:\n") -> None:
    package.mkdir(parents=True, exist_ok=True)
    (package / "SKILL.md").write_text(
        f"---\nname: super-ask-azhou\ndescription: Router probe\ninvocation: user-invoked orchestrator\n---\n\n# Ask Azhou\n\n{body}"
        f"{BEGIN_MARKER}\n{END_MARKER}\n",
        encoding="utf-8",
    )


def install_generator(root: Path) -> None:
    """Copy the generator into a fixture root so the gate wrapper can run it."""
    destination = root / "skills" / "super-ask-azhou" / "scripts" / "generate_routing_index.py"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(GENERATOR.read_text(encoding="utf-8"), encoding="utf-8")


class RoutingIndexGenerationTest(unittest.TestCase):
    def test_workspace_book_list_matches_registered_mini_rule_sets(self) -> None:
        books = []
        for entry in BOOK_SKILL_PATHS:
            package = (ROOT / entry).parent
            if (package / f"{package.name}.mini.md").is_file():
                books.append(package.name)
        book_list = ROUTER.parent / "references" / "book-skills.txt"
        self.assertEqual(sorted(books), book_list.read_text(encoding="utf-8").splitlines())

    def test_checked_in_block_matches_the_manifest(self) -> None:
        result = run_script(GENERATOR, "--root", str(ROOT), "--check")
        self.assertEqual(0, result.returncode, result.stderr.decode("utf-8"))

    def test_generated_index_gate_passes_on_the_repository(self) -> None:
        self.assertEqual([], check_router_generated_index(ROOT))

    def test_stale_block_fails_check_and_regeneration_repairs_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_skill(root / "skills" / "alpha", "alpha", "Alpha probe surface.")
            write_skill(root / "skills" / "beta", "beta", "Beta probe surface.")
            make_router(root / "skills" / "super-ask-azhou")
            self.assertEqual(0, run_script(GENERATOR, "--root", str(root)).returncode)
            self.assertEqual(0, run_script(GENERATOR, "--root", str(root), "--check").returncode)

            write_skill(root / "skills" / "beta", "beta", "Beta probe surface, re-described.")
            stale = run_script(GENERATOR, "--root", str(root), "--check")
            self.assertEqual(1, stale.returncode)
            self.assertIn("routing index is stale", stale.stderr.decode("utf-8"))
            install_generator(root)
            self.assertEqual(
                ["router generated index drift: routing index is stale; regenerate with "
                 "python skills/super-ask-azhou/scripts/generate_routing_index.py"],
                check_router_generated_index(root),
            )

            self.assertEqual(0, run_script(GENERATOR, "--root", str(root)).returncode)
            self.assertEqual(0, run_script(GENERATOR, "--root", str(root), "--check").returncode)
            text = (root / "skills" / "super-ask-azhou" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("`beta` — Beta probe surface, re-described.", text)

    def test_added_skill_without_regeneration_is_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_skill(root / "skills" / "alpha", "alpha", "Alpha probe surface.")
            make_router(root / "skills" / "super-ask-azhou")
            self.assertEqual(0, run_script(GENERATOR, "--root", str(root)).returncode)
            write_skill(root / "skills" / "gamma", "gamma", "Gamma probe surface.")
            self.assertEqual(1, run_script(GENERATOR, "--root", str(root), "--check").returncode)

    def test_name_folder_mismatch_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_skill(root / "skills" / "alpha", "not-alpha", "Alpha probe surface.")
            make_router(root / "skills" / "super-ask-azhou")
            result = run_script(GENERATOR, "--root", str(root), "--check")
            self.assertEqual(1, result.returncode)
            self.assertIn("does not match the package folder", result.stderr.decode("utf-8"))

    def test_unsupported_frontmatter_line_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills" / "alpha"
            package.mkdir(parents=True)
            (package / "SKILL.md").write_text(
                "---\nname: alpha\ndescription: Alpha probe surface.\ntriggers: [x]\n---\n",
                encoding="utf-8",
            )
            make_router(root / "skills" / "super-ask-azhou")
            result = run_script(GENERATOR, "--root", str(root), "--check")
            self.assertEqual(1, result.returncode)
            self.assertIn("unsupported frontmatter line", result.stderr.decode("utf-8"))

    def test_missing_markers_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_skill(root / "skills" / "alpha", "alpha", "Alpha probe surface.")
            package = root / "skills" / "super-ask-azhou"
            package.mkdir(parents=True)
            (package / "SKILL.md").write_text(
                "---\nname: super-ask-azhou\ndescription: Router probe\n---\n\n# Ask Azhou\n",
                encoding="utf-8",
            )
            result = run_script(GENERATOR, "--root", str(root))
            self.assertEqual(1, result.returncode)
            self.assertIn("markers missing", result.stderr.decode("utf-8"))

    def test_duplicated_markers_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_skill(root / "skills" / "alpha", "alpha", "Alpha probe surface.")
            package = root / "skills" / "super-ask-azhou"
            package.mkdir(parents=True)
            (package / "SKILL.md").write_text(
                f"---\nname: super-ask-azhou\ndescription: Router probe\n---\n\n{BEGIN_MARKER}\n{END_MARKER}\n{BEGIN_MARKER}\n{END_MARKER}\n",
                encoding="utf-8",
            )
            result = run_script(GENERATOR, "--root", str(root))
            self.assertEqual(1, result.returncode)
            self.assertIn("duplicated", result.stderr.decode("utf-8"))


class Eli5TriggerSurfaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = ELI5.read_text(encoding="utf-8")
        match = re.match(r"^---\n(?P<frontmatter>.*?)\n---\n", self.text, re.DOTALL)
        self.assertIsNotNone(match)
        self.frontmatter = match.group("frontmatter")
        description = re.search(r"^description:\s*(.+)$", self.frontmatter, re.MULTILINE)
        self.assertIsNotNone(description)
        self.description = description.group(1).strip()

    def test_positive_and_negative_trigger_phrases_are_paired(self) -> None:
        for phrase in (
            "MUST trigger",
            "/eli5 <topic>",
            "explain like I'm 5",
            "ELI5",
            "dead-simple picture explainer",
            "给我讲明白",
            "用大白话讲",
            "讲给零基础",
            "通俗易懂",
        ):
            self.assertIn(phrase, self.description)
        for boundary in (
            "Precision-critical asks",
            "spec review",
            "security analysis",
            "migration plans",
            "numerical",
            "never degrade into eli5",
        ):
            self.assertIn(boundary, self.description)

    def test_frontmatter_shape_and_upstream_baseline_survive(self) -> None:
        keys = {line.split(":", 1)[0] for line in self.frontmatter.splitlines()}
        self.assertEqual({"name", "description"}, keys - {"invocation"})
        self.assertLessEqual(len(self.description), 1024)
        self.assertIn(UPSTREAM_ELI5_SENTENCE, self.text)


class DescriptionTriggerSurfaceTest(unittest.TestCase):
    def test_every_canonical_description_declares_a_trigger_surface(self) -> None:
        markers = ("MUST trigger", "Use when", "Use for", "Use before", "Also for")
        frontmatter_pattern = re.compile(r"^---\n(?P<frontmatter>.*?)\n---\n", re.DOTALL)
        for relative in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
            text = (ROOT / relative).read_text(encoding="utf-8")
            match = frontmatter_pattern.match(text)
            self.assertIsNotNone(match, relative)
            description = re.search(r"^description:\s*(.+)$", match.group("frontmatter"), re.MULTILINE)
            self.assertIsNotNone(description, relative)
            self.assertTrue(
                any(marker in description.group(1) for marker in markers),
                f"trigger surface missing in {relative}",
            )


if __name__ == "__main__":
    unittest.main()
