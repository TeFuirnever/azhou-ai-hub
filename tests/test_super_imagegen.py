"""Integrity pins for the contract-only super-imagegen package.

The package wraps the machine's already-installed private ``azhou-imagegen``
skill without vendoring any of it: no generation code, no prompt bodies, no
master or reference assets, no receipt stores, no weights. The pins below
hold the package to the contract-only shape, pin the registered private
baseline hashes in provenance, and keep the fail-closed setup and brand
contract in place.
"""

from __future__ import annotations

import hashlib
import re
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.check_repository import INSTALLABLE_SKILL_PATHS, INVOCATION_CLASSES, SKILL_BRAND_CONTRACTS

ROOT = Path(__file__).parents[1]
SKILL_DIR = ROOT / "skills" / "super-imagegen"
SKILL = SKILL_DIR / "SKILL.md"

BASELINE_DATE = "2026-11-16"
BASELINE_SKILL_MD_SHA256 = "0dcca3866f5ec6910040d639f92fc2b01785f6c3baeb9f6ec9f43e16d8b1a92d"
BASELINE_CLI_SHA256 = "681ea164c306d8ee3a0500e279485c5a256eb6c26ef3d565a9e294b405dad5d0"
BASELINE_LICENSE_SHA256 = "b2e167d36a6ccbdb21c49dd0bdad6449f24bbb6988a15629b3df11915a311b03"

PRIVATE_ROOT = Path.home() / ".agents" / "skills" / "azhou-imagegen"

ALLOWED_PACKAGE_FILES = {
    "SKILL.md",
    "references/setup.md",
    "references/provenance.md",
    "references/brand-layer.md",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SuperImagegenPackageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = SKILL.read_text(encoding="utf-8")
        self.provenance = (SKILL_DIR / "references" / "provenance.md").read_text(encoding="utf-8")
        self.setup = (SKILL_DIR / "references" / "setup.md").read_text(encoding="utf-8")
        self.brand = (SKILL_DIR / "references" / "brand-layer.md").read_text(encoding="utf-8")
        match = re.match(r"^---\n(?P<frontmatter>.*?)\n---\n", self.text, re.DOTALL)
        self.assertIsNotNone(match)
        self.frontmatter = match.group("frontmatter")

    def test_frontmatter_matches_the_hub_contract(self) -> None:
        keys = {line.split(":", 1)[0] for line in self.frontmatter.splitlines()}
        self.assertEqual({"name", "description"}, keys - {"invocation"})
        name = re.search(r"^name:\s*([^\n]+)$", self.frontmatter, re.MULTILINE)
        self.assertEqual("super-imagegen", name.group(1).strip())
        invocation = re.search(r"^invocation:\s*([^\n]+)$", self.frontmatter, re.MULTILINE)
        self.assertIsNotNone(invocation)
        self.assertIn(invocation.group(1).strip(), INVOCATION_CLASSES)

    def test_description_keeps_the_private_name_compatibility_trigger(self) -> None:
        self.assertIn("Azhou skill.", self.frontmatter)
        self.assertIn("azhou-imagegen", self.frontmatter)
        self.assertIn("still triggers this contract", self.frontmatter)

    def test_description_records_the_capability_carve_both_ways(self) -> None:
        self.assertIn("belong to super-archify", self.frontmatter)
        self.assertIn("belong to super-excalidraw-diagram", self.frontmatter)
        self.assertIn("belong to super-lavish", self.frontmatter)
        archify = (ROOT / "skills" / "super-archify" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("belong to super-imagegen", archify)
        diagram = (ROOT / "skills" / "super-excalidraw-diagram" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("belong to super-imagegen", diagram)
        lavish = (ROOT / "skills" / "super-lavish" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("belong to super-imagegen", lavish)

    def test_package_is_contract_only(self) -> None:
        actual = {
            path.relative_to(SKILL_DIR).as_posix()
            for path in SKILL_DIR.rglob("*")
            if path.is_file()
        }
        self.assertEqual(ALLOWED_PACKAGE_FILES, actual)

    def test_no_private_capability_bytes_are_vendored(self) -> None:
        for forbidden in ("scripts", "config", "agents", "assets", "templates", "benchmarks"):
            self.assertFalse(
                (SKILL_DIR / forbidden).exists(),
                f"private runtime surface must stay outside the package: {forbidden}",
            )
        self.assertIn("not vendored", self.setup)
        self.assertIn("never carries", self.provenance)

    def test_provenance_pins_the_registered_private_baseline(self) -> None:
        self.assertIn(BASELINE_DATE, self.provenance)
        self.assertIn(f"`{BASELINE_SKILL_MD_SHA256}`", self.provenance)
        self.assertIn(f"`{BASELINE_CLI_SHA256}`", self.provenance)
        self.assertIn(f"`{BASELINE_LICENSE_SHA256}`", self.provenance)

    def test_provenance_declares_the_fidelity_classification(self) -> None:
        match = re.search(r"^Classification: `([^`]+)`", self.provenance, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertEqual("original", match.group(1))
        self.assertIn("Skill-standard §2.3", self.provenance)

    def test_provenance_records_the_proprietary_boundary(self) -> None:
        self.assertIn("Proprietary", self.provenance)
        self.assertIn("non-commercial research and evaluation", self.provenance)
        self.assertIn("does not grant", self.provenance)

    def test_setup_and_entry_fail_closed_on_missing_runtime(self) -> None:
        self.assertIn("Fail closed", self.setup)
        self.assertIn("Do not fall back to another generator", self.setup)
        self.assertIn("--doctor --json", self.text)
        self.assertIn("--doctor --json", self.setup)
        self.assertIn("never downloads", self.setup.lower().replace("Never downloads", "never downloads"))

    def test_runtime_is_resolved_from_the_installed_skill_not_a_copy(self) -> None:
        self.assertIn("already-installed", self.text)
        self.assertIn("--help", self.text)
        self.assertIn("does not search development checkouts", self.text.replace(
            "it does not search development checkouts", "does not search development checkouts"
        ))

    def _step(self, number: int, title: str) -> str:
        match = re.search(rf"^{number}\. \*\*{re.escape(title)}\*\*(.*?)(?=^\d+\. \*\*|\Z)", self.text, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(match, title)
        return match.group(1)

    def _routing_items(self) -> list[str]:
        lines = [line.strip() for line in self._step(1, "Route the request.").splitlines() if line.strip().startswith("- ")]
        return [line[2:] for line in lines]

    def _routing_item(self, needle: str) -> str:
        return next(item for item in self._routing_items() if needle in item)

    def _setup_rule(self, needle: str) -> str:
        return next(rule for rule in self.setup.splitlines() if rule.startswith("- ") and needle in rule)[2:]

    def test_handoff_delivers_the_prompt_and_path_free_export_copy(self) -> None:
        handoff = self._step(4, "Verify and hand off.")
        self.assertIn("For a plain image, the engine-written original is internal evidence", handoff)
        self.assertIn("Plain images deliver the prompt- and path-free export copy at the requested path", handoff)
        self.assertIn("it is never the delivered file", handoff)
        boundaries = self.text.split("## Authorization boundaries", 1)[1]
        self.assertIn("the engine-written original", boundaries)
        self.assertIn("a plain image delivers only the prompt- and path-free export copy", boundaries)

    def test_setup_carries_the_same_delivery_and_private_path_rules_as_the_entry(self) -> None:
        self.assertIn("A plain image delivers the export copy:", self.setup)
        self.assertIn("keep every private path inside the authorized root and out of Git", self.setup)
        for surface, text in (("SKILL.md", self.text), ("setup.md", self.setup)):
            with self.subTest(surface=surface):
                self.assertNotIn("unless the user explicitly selects a sanitized copy", text)
                self.assertNotIn("metadata-stripped", text)
                self.assertNotIn("or an ignored local path", text)

    def test_handoff_names_the_attributes_the_exporter_gives_the_export_copy(self) -> None:
        handoff = self._step(4, "Verify and hand off.")
        self.assertIn("The copy is not metadata-free", handoff)
        for key in ("Software", "AI_Generated", "Attribution", "Model", "Usage"):
            self.assertIn(f"`{key}`", handoff)
        self.assertIn("mode `0600`", handoff)
        self.assertIn("other accounts cannot read it", handoff)

    def test_prepared_candidate_request_hands_over_the_candidate_original(self) -> None:
        handoff = self._step(4, "Verify and hand off.")
        candidate = handoff.split("A prepared candidate request hands over", 1)[1]
        candidate = candidate.split(" The internal original is never modified", 1)[0]
        self.assertIn("the candidate original that its receipt names, unmodified", candidate)
        self.assertIn("sanitized only before publishing", candidate)
        self.assertIn("never withholds that original or replaces it with an export copy", candidate)

    def test_entry_names_the_private_default_and_defers_the_preflight_to_setup(self) -> None:
        landing = self._routing_item("private paths")
        self.assertIn("by default under `.azhou/super-imagegen/` at the authorized project root", landing)
        self.assertIn("the requested path receives only the delivered copy from step 4", landing)
        self.assertIn("run the preflight in [setup](references/setup.md)", landing)
        self.assertIn("Before any write and before the doctor gate", landing)
        self.assertIn("a failed check stops this attempt with a named hold and no write", landing)
        for detail in ("git check-ignore", "umask 077"):
            self.assertNotIn(detail, self.text)

    def test_setup_gives_the_run_area_a_private_default_and_names_run_dir(self) -> None:
        landing = self._setup_rule("`--run-dir` to place that run directory elsewhere")
        self.assertIn("write `--out` to a new file under `.azhou/super-imagegen/`", landing)
        self.assertIn("single-seed runs only", landing)
        self.assertIn("A prompt file this entry writes goes under `.azhou/super-imagegen/` as well", landing)

    def test_requested_delivery_path_is_checked_before_any_inference(self) -> None:
        check = self._setup_rule("Check the requested delivery path")
        self.assertIn("Check the requested delivery path before the doctor gate", check)
        self.assertIn("writes a new `.png` only", check)
        for condition in ("another extension", "already exists", "outside the authorized root"):
            self.assertIn(condition, check)
        self.assertIn("named hold that names a usable path", check)
        self.assertIn("No inference runs", check)

    def test_run_area_is_kept_private_in_its_file_modes(self) -> None:
        modes = self._setup_rule("umask 077")
        self.assertIn("create the run area's directories as `0700`", modes)
        self.assertIn("write any file of your own there as `0600`", modes)
        self.assertIn("run the generation command under `umask 077`", modes)
        self.assertIn("check those modes after the run", modes)

    def test_every_private_path_must_land_inside_the_authorized_root_without_symlinks(self) -> None:
        gate = self._setup_rule("symbolic link")
        self.assertIn("Before any write, prove where each private path lands", gate)
        for path in ("the private `--out`", "wherever `--run-dir` puts it", "any prompt file this entry writes"):
            self.assertIn(path, gate)
        self.assertIn("inside the root authorized for this request", gate)
        self.assertIn("no symbolic link from that root down", gate)
        self.assertIn("stops this attempt with a named hold and no write", gate)

    def test_git_gate_covers_every_private_path_inside_the_work_tree(self) -> None:
        gate = self._setup_rule("git check-ignore")
        self.assertIn("for each private path inside it", gate)
        self.assertIn("`git check-ignore -q <path>` exits 0", gate)
        self.assertIn("with a trailing slash for a directory that does not exist yet", gate)
        self.assertIn("`git --literal-pathspecs ls-files -- <path>` exits 0 and prints nothing", gate)
        self.assertIn("stop before the write with a named hold", gate)
        self.assertIn("which path failed", gate)
        self.assertIn("leave the project's ignore rules alone", gate)
        self.assertIn("names a location outside every Git work tree", gate)
        self.assertNotIn("name it in the reply", gate)

    def test_multi_seed_preflight_checks_actual_output_and_run_paths(self) -> None:
        gate = self._setup_rule("For a multi-seed request")
        self.assertIn("`<stem>-seed-<seed><suffix>`", gate)
        self.assertIn("`<output>.run/`", gate)
        self.assertIn("each output and its own run directory", gate)
        self.assertIn("before any write", gate)
        self.assertIn("stop the entire attempt", gate)

    def test_git_gate_commands_judge_a_missing_directory_by_its_trailing_slash_and_see_tracked_files_from_the_owning_work_tree_only(
        self,
    ) -> None:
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
            self.assertEqual(1, git("check-ignore", "-q", ".azhou/super-imagegen/").returncode)
            (root / ".gitignore").write_text(".azhou/\n", encoding="utf-8")
            self.assertEqual(0, git("check-ignore", "-q", ".azhou/super-imagegen/").returncode)
            self.assertEqual(0, git("check-ignore", "-q", ".azhou/super-imagegen/fox.png").returncode)
            self.assertEqual("", git("ls-files", "--", ".azhou/super-imagegen/").stdout)
            tracked = root / ".azhou" / "super-imagegen" / "old-receipt.json"
            tracked.parent.mkdir(parents=True)
            tracked.write_text("{}\n", encoding="utf-8")
            git("add", "-f", ".azhou/super-imagegen/old-receipt.json")
            git("commit", "-q", "-m", "track a receipt")
            self.assertEqual(
                [".azhou/super-imagegen/old-receipt.json"],
                git("ls-files", "--", ".azhou/super-imagegen/").stdout.split(),
            )
            self.assertEqual([".azhou/super-imagegen/old-receipt.json"], git("ls-files", "--", ".azhou/super-imagegen/old-receipt.json").stdout.split())
            (root / ".gitignore").write_text("*.run/\n", encoding="utf-8")
            self.assertEqual(1, git("check-ignore", "-q", "exports/private.run").returncode)
            self.assertEqual(0, git("check-ignore", "-q", "exports/private.run/").returncode)
            self.assertEqual(1, git("check-ignore", "-q", "exports/").returncode)
            linked = base / "linked"
            git("worktree", "add", "-q", str(linked), "-b", "side")
            receipt = linked / ".azhou" / "super-imagegen" / "old-receipt.json"
            owner = git("rev-parse", "--show-toplevel", cwd=receipt.parent)
            self.assertEqual(0, owner.returncode, owner.stderr)
            self.assertEqual(linked, Path(owner.stdout.strip()).resolve())
            self.assertEqual(1, git("check-ignore", "-q", str(receipt), cwd=receipt.parent).returncode)
            listed = git("--literal-pathspecs", "ls-files", "--", str(receipt), cwd=receipt.parent)
            self.assertEqual(["old-receipt.json"], listed.stdout.split())
            self.assertEqual(128, git("check-ignore", "-q", str(receipt)).returncode)
            self.assertEqual(128, git("--literal-pathspecs", "ls-files", "--", str(receipt)).returncode)
            plain = base / "plain"
            plain.mkdir()
            self.assertNotEqual(0, git("rev-parse", "--show-toplevel", cwd=plain).returncode)
            (root / ".git" / "HEAD").unlink()
            self.assertNotEqual(0, git("rev-parse", "--show-toplevel", cwd=root / ".azhou" / "super-imagegen").returncode)
            self.assertTrue((root / ".git").exists())

    def test_routing_stops_a_plain_request_that_carries_a_reference_image(self) -> None:
        hold = self._routing_item("reference image")
        self.assertIn("stops here with a named hold", hold)
        self.assertIn("generates without a reference", hold)
        self.assertIn("never drop the reference", hold)

    def test_reference_hold_stops_before_the_doctor_gate_and_leaves_nothing_behind(self) -> None:
        hold = self._routing_item("reference image")
        self.assertIn("before the doctor gate, any private CLI call (`--help` or `--ref` included), or any file/directory write", hold)
        for side_effect in ("no run area", "no prompt file", "no probe with a placeholder receipt"):
            self.assertIn(side_effect, hold)
        self.assertIn("Naming the private CLI does not override this", hold)
        self.assertIn("only a prepared candidate request does", hold)

    def test_reference_hold_keeps_cli_flags_in_the_stop_boundary_only(self) -> None:
        hold = self._routing_item("reference image")
        self.assertIn("write:", hold)
        explanation = hold.split("write:", 1)[1]
        for flag in ("--help", "--ref"):
            with self.subTest(flag=flag):
                self.assertNotIn(flag, explanation)

    def test_reference_hold_names_a_route_the_user_can_take(self) -> None:
        items = self._routing_items()
        hold_index = next(index for index, item in enumerate(items) if "reference image" in item)
        route = items[hold_index + 1]
        self.assertIn("installed production skills", route)
        self.assertIn("none covers this request", route)
        self.assertIn("separate option the user chooses", route)
        self.assertIn("never the default", route)
        self.assertIn("next_action", route)

    def test_reference_hold_judges_the_route_without_a_search_of_other_skills(self) -> None:
        route = self._routing_item("That hold names a route")
        self.assertIn("judged only from the harness skill list", route)
        self.assertIn("without opening their files or the private install", route)
        self.assertIn("the list does not say", route)

    def test_completion_gate_scopes_the_private_output_location_to_plain_images(self) -> None:
        gate = self._routing_item("The completion gate")
        self.assertIn("for plain images, both the private `--out` and the requested delivery path", gate)

    def test_routing_step_is_written_as_short_nested_items(self) -> None:
        lines = [line.strip() for line in self._step(1, "Route the request.").splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines) - 1, 7)
        for line in lines:
            with self.subTest(head=line[:48]):
                self.assertLessEqual(len(line), 720)

    def test_brand_contract_is_present(self) -> None:
        contract = SKILL_BRAND_CONTRACTS["skills/super-imagegen/SKILL.md"]
        self.assertIn(f"🦊 阿舟 · {contract['display_name']}", self.text)
        self.assertIn(contract["motto"], self.text)
        self.assertIn(contract["startup"], self.text)
        self.assertIn(contract["startup"], self.brand)
        for marker in ("✅ 验证通过", "❌ 验证失败", "🔒 阿舟暂停这一项"):
            self.assertIn(marker, self.text)
        self.assertIn("A host without Unicode", self.brand)
        self.assertIn("raw evidence", self.brand)

    def test_gate_registration_covers_the_package(self) -> None:
        self.assertIn("skills/super-imagegen/SKILL.md", INSTALLABLE_SKILL_PATHS)
        self.assertIn("skills/super-imagegen/SKILL.md", SKILL_BRAND_CONTRACTS)

    def test_receipt_schema_is_stable(self) -> None:
        self.assertIn("schema: super-imagegen.receipt.v1", self.brand)
        for status in ("complete", "complete_with_holds", "hold", "failed"):
            self.assertIn(status, self.brand)
        self.assertIn("human_review", self.brand)
        self.assertIn("candidate_state", self.brand)

    @unittest.skipUnless(
        PRIVATE_ROOT.is_dir(), "private azhou-imagegen install not present on this machine"
    )
    def test_private_install_matches_the_registered_baseline(self) -> None:
        for relative, digest in (
            ("SKILL.md", BASELINE_SKILL_MD_SHA256),
            ("scripts/azhou_gen.py", BASELINE_CLI_SHA256),
            ("LICENSE", BASELINE_LICENSE_SHA256),
        ):
            with self.subTest(path=relative):
                path = PRIVATE_ROOT / relative
                self.assertTrue(path.is_file(), f"missing private baseline file: {relative}")
                self.assertEqual(digest, _sha256(path), f"private baseline drifted: {relative}")

    def test_showcase_effect_image_is_metadata_sanitized(self) -> None:
        data = (ROOT / "assets" / "skills" / "super-imagegen-effect.png").read_bytes()
        pos = 8
        present = []
        while pos < len(data):
            length = struct.unpack(">I", data[pos:pos + 4])[0]
            present.append(data[pos + 4:pos + 8])
            pos += 12 + length
        for forbidden in (b"iTXt", b"tEXt", b"zTXt", b"eXIf"):
            self.assertNotIn(forbidden, present, f"metadata chunk must stay out of the shipped image: {forbidden}")
        self.assertIn(b"IHDR", present)
        self.assertIn(b"IEND", present)

    def test_provenance_binds_the_sanitized_shipment_and_the_approved_candidate(self) -> None:
        self.assertIn("e038db573f137dfe42341167dcdf1c2d6481387e7aa33e65dd3b2ec24f98f419", self.provenance)
        self.assertIn("6b2526dd43855c56a1c481dfc0c47cda68316fc46dc8cb5e15f5dc397d0c275a", self.provenance)
        self.assertIn("metadata-sanitized", self.provenance)
        self.assertIn("byte-identical", self.provenance)


if __name__ == "__main__":
    unittest.main()
