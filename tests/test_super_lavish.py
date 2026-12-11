"""Integrity pins for the adopted super-lavish package.

The package imports the generated `lavish` Agent Skill from kunchenguid/lavish-axi
at a locked release and invokes the external CLI through a locked npx baseline;
no Lavish application code is vendored. Following the asd-ste100 precedent, the
pins live in this test module instead of a separate manifest JSON: upstream
baseline digests are UPSTREAM_* constants, the repository's retained license
copy is checked byte-for-byte against the upstream LICENSE digest.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.check_repository import INSTALLABLE_SKILL_PATHS, SKILL_BRAND_CONTRACTS

ROOT = Path(__file__).parents[1]
SKILL_DIR = ROOT / "skills" / "super-lavish"
SKILL = SKILL_DIR / "SKILL.md"

UPSTREAM_COMMIT = "952b80866d6076773667e1b2ff2abe22eb79fd97"
UPSTREAM_TAG = "lavish-axi-v0.1.100"
UPSTREAM_CLI_VERSION = "0.1.100"
UPSTREAM_SKILL_SHA256 = "00ea380ff3e993d58029e4467901333138726f734755e0eef254de2fe4c2f1ef"
UPSTREAM_LICENSE_SHA256 = "945016bd37e1ba7211622ef60ee1d23ab727896ba7710edd21e8fbe983863969"
UPSTREAM_NPM_INTEGRITY = (
    "sha512-fAYIEMFYVgLF8/MSarJ/hl6pkwmHi0AKNXc2xmi2CxdMGAQpcRLb81rBg1rnGzxY+7mx3i/p69cedFlzeK95Hg=="
)
UPSTREAM_TARBALL_SHA256 = "6334dd84dde5cb83bb4bf07908af0b6e76fd46b9e0d59e8f40c94059d2cef923"

LOCKED_INVOCATION = f"lavish-axi@{UPSTREAM_CLI_VERSION}"
UNPINNED_NPX = re.compile(r"npx -y lavish-axi(?!@)")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SuperLavishPackageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SKILL.read_text(encoding="utf-8")
        self.provenance = (SKILL_DIR / "references" / "provenance.md").read_text(encoding="utf-8")
        self.setup = (SKILL_DIR / "references" / "setup.md").read_text(encoding="utf-8")
        self.compatibility = (SKILL_DIR / "references" / "upstream-compatibility.md").read_text(
            encoding="utf-8"
        )
        self.brand = (SKILL_DIR / "references" / "brand-layer.md").read_text(encoding="utf-8")
        match = re.match(r"^---\n(?P<frontmatter>.*?)\n---\n", self.text, re.DOTALL)
        self.assertIsNotNone(match)
        self.frontmatter = match.group("frontmatter")

    def test_frontmatter_matches_the_hub_contract(self) -> None:
        keys = {line.split(":", 1)[0] for line in self.frontmatter.splitlines()}
        self.assertEqual({"name", "description"}, keys - {"invocation"})
        name = re.search(r"^name:\s*([^\n]+)$", self.frontmatter, re.MULTILINE)
        self.assertEqual("super-lavish", name.group(1).strip())
        invocation = re.search(r"^invocation:\s*([^\n]+)$", self.frontmatter, re.MULTILINE)
        self.assertIsNotNone(invocation)
        self.assertIn(invocation.group(1).strip(), ("both", "user-invoked orchestrator"))
        description = re.search(r"^description:\s*([^\n]+)$", self.frontmatter, re.MULTILINE)
        self.assertIsNotNone(description)
        self.assertLessEqual(len(description.group(1).strip()), 1024)

    def test_description_keeps_the_rename_compatibility_trigger(self) -> None:
        self.assertIn("Azhou skill.", self.frontmatter)
        self.assertIn("Renamed from lavish (the old name still triggers this skill)", self.frontmatter)

    def test_description_records_the_capability_carve_both_ways(self) -> None:
        self.assertIn("belong to super-archify", self.text)
        self.assertIn("belong to super-excalidraw-diagram", self.text)
        archify = (ROOT / "skills" / "super-archify" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("belongs to super-lavish", archify)

    def test_provenance_pins_the_locked_source(self) -> None:
        self.assertIn(f"Immutable commit | `{UPSTREAM_COMMIT}`", self.provenance)
        self.assertIn(f"Upstream tag | `{UPSTREAM_TAG}`", self.provenance)
        self.assertIn(f"Upstream source SHA-256 | `{UPSTREAM_SKILL_SHA256}`", self.provenance)
        self.assertIn(f"CLI baseline | `lavish-axi@{UPSTREAM_CLI_VERSION}`", self.provenance)
        self.assertIn(f"npm integrity | `{UPSTREAM_NPM_INTEGRITY}`", self.provenance)
        self.assertIn(f"npm tarball SHA-256 | `{UPSTREAM_TARBALL_SHA256}`", self.provenance)

    def test_provenance_reproducible_check_matches_the_pins(self) -> None:
        self.assertIn(UPSTREAM_COMMIT, self.provenance)
        self.assertIn(UPSTREAM_SKILL_SHA256, self.provenance)
        self.assertIn(UPSTREAM_TARBALL_SHA256, self.provenance)
        self.assertIn(UPSTREAM_NPM_INTEGRITY, self.provenance)

    def test_provenance_declares_the_fidelity_classification(self) -> None:
        match = re.search(r"^Classification: `([^`]+)`", self.provenance, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertIn(match.group(1), ("original", "faithful", "adapted"))

    def test_license_copy_is_byte_identical_to_the_upstream_license(self) -> None:
        license_copy = ROOT / "LICENSES" / "Lavish-AXI-MIT.txt"
        self.assertTrue(license_copy.is_file())
        self.assertEqual(UPSTREAM_LICENSE_SHA256, _sha256(license_copy))

    def test_notice_section_is_registered(self) -> None:
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("## Lavish Editor", notices)
        self.assertIn("LICENSES/Lavish-AXI-MIT.txt", notices)

    def test_every_cli_invocation_uses_the_locked_baseline(self) -> None:
        for surface, text in (
            ("SKILL.md", self.text),
            ("setup.md", self.setup),
        ):
            self.assertIsNone(
                UNPINNED_NPX.search(text),
                f"{surface} carries an unpinned npx invocation",
            )
        self.assertIn(f"npx -y {LOCKED_INVOCATION} <html-file>", self.text)
        self.assertIn(LOCKED_INVOCATION, self.setup)

    def test_setup_fails_closed_on_missing_runtime(self) -> None:
        self.assertIn("Node 22+", self.setup)
        self.assertIn("Fail closed", self.setup)
        self.assertIn("Do not fall back to a different version", self.setup)

    def test_artifact_path_is_checked_for_ignore_and_tracking_before_it_is_written(self) -> None:
        for surface, text in (("SKILL.md", self.text), ("setup.md", self.setup)):
            with self.subTest(surface=surface):
                self.assertNotIn("is ignored at the repository root", text)
                self.assertIn(
                    "When the artifact's path lies inside a Git work tree — the one the request runs in or any other, "
                    "of this repository or a different one — check the artifact's own path before writing it",
                    text,
                )
                self.assertIn(
                    "lies outside every work tree, and gets no Git check, only if that directory "
                    "and every directory above it hold no `.git` entry",
                    text,
                )
                self.assertIn("`git check-ignore -q <path>` exits 0", text)
                self.assertIn("`git --literal-pathspecs ls-files -- <path>` exits 0 and prints nothing", text)
                self.assertIn("already tracked", text)
                self.assertIn("ignore rules", text)
                self.assertIn("unless the user explicitly selects a sanitized file for version control", text)
                self.assertNotIn("git check-ignore -q .lavish/", text)

    def test_tracked_artifact_path_gets_no_write_and_the_artifact_moves_to_an_untracked_ignored_path(self) -> None:
        for surface, text in (("SKILL.md", self.text), ("setup.md", self.setup)):
            with self.subTest(surface=surface):
                unignored = next((part for part in text.split(". ") if "path that is not ignored and not tracked" in part), "")
                self.assertIn("gets a reminder", unignored)
                self.assertIn("ignore rules stay untouched", unignored)
                tracked = next((part for part in text.split(". ") if "already tracked" in part), "")
                self.assertIn("gets no write", tracked)
                self.assertIn("even where Git reports it as not ignored", tracked)
                self.assertIn("under another path that passes the same two checks", tracked)
                self.assertIn("hold the write when the request leaves no such path", tracked)

    def test_artifact_preflight_stops_on_symlinks_and_git_errors(self) -> None:
        for text in (self.text, self.setup):
            self.assertIn(
                "Wherever the request runs, stop before writing if there is a symbolic link in any existing path component",
                text,
            )
            self.assertNotIn("In a Git work tree, stop before writing", text)
            self.assertIn(
                "The base directory is the work tree root inside a Git work tree and the working directory outside one",
                text,
            )
            self.assertIn("exit 1 alone means not ignored", text)
            self.assertIn("an exit other than 0 or 1, or a failed `git ls-files`", text)
            self.assertIn("stop before writing", text)

    def test_artifact_path_checks_see_ignore_rules_and_tracked_files_from_the_owning_work_tree_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            root = base / "repo"
            root.mkdir()

            def git(*args: str, cwd: Path = root) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    ["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                    check=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )

            git("init", "-q")
            self.assertEqual(1, git("check-ignore", "-q", ".lavish/board.html").returncode)
            (root / ".gitignore").write_text(".lavish/\n", encoding="utf-8")
            self.assertEqual(0, git("check-ignore", "-q", ".lavish/board.html").returncode)
            tracked = root / ".lavish" / "old.html"
            tracked.parent.mkdir()
            tracked.write_text("<p>old</p>\n", encoding="utf-8")
            git("add", "-f", ".lavish/old.html")
            git("commit", "-q", "-m", "track an artifact")
            self.assertEqual([".lavish/old.html"], git("ls-files", "--", ".lavish/old.html").stdout.split())
            self.assertEqual([], git("ls-files", "--", ".lavish/board.html").stdout.split())
            self.assertEqual(1, git("check-ignore", "-q", ".lavish/old.html").returncode)
            self.assertEqual(0, git("check-ignore", "-q", ".lavish/old-review.html").returncode)
            self.assertEqual([], git("ls-files", "--", ".lavish/old-review.html").stdout.split())
            (root / ".gitignore").write_text(".lavish/*.html\n", encoding="utf-8")
            self.assertEqual(0, git("check-ignore", "-q", ".lavish/board.html").returncode)
            self.assertEqual(1, git("check-ignore", "-q", ".lavish/").returncode)
            plain = base / "plain"
            plain.mkdir()
            outside = base / "outside" / "board.html"
            for cwd, path in (
                (root, str(outside)),
                (root, "../outside/board.html"),
                (plain, ".lavish/board.html"),
            ):
                with self.subTest(cwd=cwd.name, path=path):
                    self.assertEqual(128, git("check-ignore", "-q", path, cwd=cwd).returncode)
                    self.assertEqual(128, git("--literal-pathspecs", "ls-files", "--", path, cwd=cwd).returncode)
            self.assertNotEqual(0, git("rev-parse", "--show-toplevel", cwd=plain).returncode)
            linked = base / "linked"
            git("worktree", "add", "-q", str(linked), "-b", "side")
            solo = base / "solo"
            solo.mkdir()
            git("init", "-q", cwd=solo)
            (solo / ".lavish").mkdir()
            (solo / ".lavish" / "board.html").write_text("<p>solo</p>\n", encoding="utf-8")
            git("add", ".lavish/board.html", cwd=solo)
            git("commit", "-q", "-m", "track a solo artifact", cwd=solo)
            for work_tree, tracked, relative in (
                (linked, linked / ".lavish" / "old.html", "../linked/.lavish/old.html"),
                (solo, solo / ".lavish" / "board.html", "../solo/.lavish/board.html"),
            ):
                with self.subTest(work_tree=work_tree.name):
                    owner = git("rev-parse", "--show-toplevel", cwd=tracked.parent)
                    self.assertEqual(0, owner.returncode, owner.stderr)
                    self.assertEqual(work_tree, Path(owner.stdout.strip()).resolve())
                    listed = git("--literal-pathspecs", "ls-files", "--", str(tracked), cwd=tracked.parent)
                    self.assertEqual([tracked.name], listed.stdout.split())
                    as_written = git("--literal-pathspecs", "ls-files", "--", relative, cwd=tracked.parent)
                    self.assertEqual(0, as_written.returncode, as_written.stderr)
                    self.assertEqual([], as_written.stdout.split())
                    self.assertEqual(1, git("check-ignore", "-q", str(tracked), cwd=tracked.parent).returncode)
                    from_request = ("check-ignore", "-q", str(tracked)), ("--literal-pathspecs", "ls-files", "--", str(tracked))
                    for command in from_request:
                        self.assertEqual(128, git(*command).returncode, command[0])
            (root / ".git" / "HEAD").unlink()
            self.assertNotEqual(0, git("rev-parse", "--show-toplevel", cwd=root / ".lavish").returncode)
            self.assertTrue((root / ".git").exists())

    def test_hub_keeps_public_origins_and_network_exposure_opt_in(self) -> None:
        for text in (self.text, self.setup):
            self.assertIn("LAVISH_AXI_HOST=127.0.0.1", text)
            self.assertIn("LAVISH_AXI_PUBLIC_URL", text)
            self.assertIn("LAVISH_AXI_DISCOVER_ALL_INTERFACES", text)
            self.assertIn("separate authorization", text)
            self.assertIn("Do not restart an existing service", text)

    def test_no_lavish_application_code_is_vendored(self) -> None:
        for forbidden in ("dist", "node_modules", "package.json", "package-lock.json"):
            self.assertFalse(
                (SKILL_DIR / forbidden).exists(),
                f"vendored runtime surface must stay outside the package: {forbidden}",
            )
        self.assertIn("not vendored", self.setup)

    def test_brand_contract_is_present(self) -> None:
        contract = SKILL_BRAND_CONTRACTS["skills/super-lavish/SKILL.md"]
        self.assertIn(f"🦊 阿舟 · {contract['display_name']}", self.text)
        self.assertIn(contract["motto"], self.text)
        self.assertIn(contract["startup"], self.text)
        self.assertIn(contract["startup"], self.brand)
        for marker in ("✅ 验证通过", "❌ 验证失败", "🔒 阿舟暂停这一项"):
            self.assertIn(marker, self.text)
        self.assertIn("A host without Unicode", self.brand)
        self.assertIn("raw evidence", self.brand)

    def test_gate_registration_covers_the_package(self) -> None:
        self.assertIn("skills/super-lavish/SKILL.md", INSTALLABLE_SKILL_PATHS)
        self.assertIn("skills/super-lavish/SKILL.md", SKILL_BRAND_CONTRACTS)

    def test_receipt_schema_is_stable(self) -> None:
        self.assertIn("schema: super-lavish.receipt.v1", self.brand)
        for status in ("complete", "complete_with_holds", "hold", "failed"):
            self.assertIn(status, self.brand)

    def test_compatibility_map_keeps_the_retired_relay_surface_out(self) -> None:
        self.assertIn("Spec Relay relay mode and `relay_state.py`", self.compatibility)
        self.assertIn("retired with the 2026-11-09 retirement", self.compatibility)


if __name__ == "__main__":
    unittest.main()
