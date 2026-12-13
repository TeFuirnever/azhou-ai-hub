from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts import check_repository
from scripts.check_repository import (
    MEMORY_CREDIT_SURFACES,
    SKILL_BRAND_CONTRACTS,
    check_action_pins,
    check_book_skill_packages,
    check_chat_presentation_examples,
    check_command_surface,
    check_fidelity_axis, check_azhou_description_brand,
    check_skill_effect_artwork,
    check_skill_frontmatter_name,
    check_skill_frontmatter_yaml,
    parse_skill_frontmatter,
    SkillFrontmatterError,
    check_integration_provenance_versions,
    check_invocation_axis,
    check_invocation_composition_law,
    check_skill_setup_contract,
    check_legacy_broadcast_delimiter,
    check_markdown_links,
    check_memory_credit_contract,
    peel_chat_presentation,
    check_public_boundaries,
    check_reference_script_paths,
    check_required,
    check_rename_residue,
    check_secret_patterns,
    check_skill_brand_contract,
    check_skill_discovery,
    check_skill_benchmark_coverage,
    check_router_coverage,
    check_skill_platform_view,
    check_treehouse_config,
    public_files,
    relative_markdown_targets,
    run_checks,
)


ROOT = Path(__file__).parents[1]


class RouterCoverageTest(unittest.TestCase):
    def test_router_names_every_canonical_skill(self) -> None:
        self.assertEqual([], check_router_coverage(ROOT))

    def test_router_missing_a_name_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            router = root / "skills" / "super-ask-azhou"
            router.mkdir(parents=True)
            (router / "SKILL.md").write_text("Routes to super-eli5 and lavish only.\n", encoding="utf-8")
            errors = check_router_coverage(root)
            self.assertTrue(
                any("router coverage missing" in error for error in errors),
                errors,
            )
            self.assertIn("router coverage missing: super-arch-doc", errors)
            self.assertNotIn("router coverage missing: super-eli5", errors)


class IntegrationProvenanceVersionsTest(unittest.TestCase):
    def test_declared_versions_match_shipped_packages(self) -> None:
        self.assertEqual([], check_integration_provenance_versions(ROOT))

    def test_stale_version_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "packages" / "pstack-agent-harness"
            package.mkdir(parents=True)
            (package / "hub-package.json").write_text('{"version": "0.9.200"}\n', encoding="utf-8")
            docs = root / "docs"
            docs.mkdir()
            (docs / "integration-provenance.md").write_text(
                "| Integration | Runtime version and rights |\n"
                "| --- | --- |\n"
                "| pstack | [packages/pstack-agent-harness](x) | `0.9.103`; MIT |\n",
                encoding="utf-8",
            )
            errors = check_integration_provenance_versions(root)
            self.assertIn(
                "integration provenance declares a different runtime version than "
                "packages/pstack-agent-harness/hub-package.json (shipped 0.9.200)",
                errors,
            )

    def test_unreleased_manifest_version_is_not_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "packages" / "pstack-agent-harness"
            package.mkdir(parents=True)
            (package / "hub-package.json").write_text('{"version": "unreleased"}\n', encoding="utf-8")
            docs = root / "docs"
            docs.mkdir()
            (docs / "integration-provenance.md").write_text(
                "| Integration | Runtime version and rights |\n"
                "| --- | --- |\n"
                "| pstack | [packages/pstack-agent-harness](x) | Unreleased package; MIT |\n",
                encoding="utf-8",
            )
            self.assertEqual([], check_integration_provenance_versions(root))


class SkillPlatformViewTest(unittest.TestCase):
    """The per-skill platform view is a derivation, never a second authority."""

    def test_view_is_derived_from_the_support_matrix(self) -> None:
        self.assertEqual([], check_skill_platform_view(ROOT))

    def test_support_set_header_drift_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_fixture(root, self.real_view())
            matrix = root / "docs" / "support-matrix.md"
            original = matrix.read_text(encoding="utf-8")
            mutated = original.replace(
                "| Codex | Claude Code | MiMo Code | zcode | DeepSeek Harness | Pi | Other harnesses (unsupported) |",
                "| Codex | Claude Code | Kimi Code | zcode | DeepSeek Harness | Pi | Other harnesses (unsupported) |",
                1,
            )
            self.assertNotEqual(original, mutated)
            matrix.write_text(mutated, encoding="utf-8")
            self.assertTrue(
                any("support matrix header invalid" in error for error in check_skill_platform_view(root))
            )

    def test_unsupported_harness_claim_fails_the_gate(self) -> None:
        for column in (3, 7):
            with self.subTest(column=column), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                rows = self.real_view().splitlines()
                for index, row in enumerate(rows):
                    if row.startswith("| super-ask-azhou |"):
                        cells = row.split("|")
                        self.assertEqual(cells[column + 1].strip(), "unsupported")
                        cells[column + 1] = " supported "
                        rows[index] = "|".join(cells)
                        break
                view = "\n".join(rows) + "\n"
                self.assertNotEqual(self.real_view(), view)
                self.write_fixture(root, view)
                self.assertIn(
                    "unsupported harness claim in skill platform view: super-ask-azhou",
                    check_skill_platform_view(root),
                )

    def test_unsupported_harness_claim_in_matrix_fails_the_gate(self) -> None:
        for column in (3, 5, 7):
            with self.subTest(column=column), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self.write_fixture(root, self.real_view())
                matrix = root / "docs" / "support-matrix.md"
                rows = matrix.read_text(encoding="utf-8").splitlines()
                for index, row in enumerate(rows):
                    if row.startswith("| Neutral package availability"):
                        cells = row.split("|")
                        self.assertEqual(cells[column + 1].strip(), "unsupported")
                        cells[column + 1] = " supported "
                        rows[index] = "|".join(cells)
                        break
                matrix.write_text("\n".join(rows) + "\n", encoding="utf-8")
                self.assertTrue(any("unsupported harness claim in support matrix" in error
                                    for error in check_skill_platform_view(root)))

    def write_fixture(self, root: Path, view_text: str) -> None:
        docs = root / "docs"
        docs.mkdir(parents=True)
        shutil.copy(ROOT / "docs" / "support-matrix.md", docs / "support-matrix.md")
        (docs / "skill-platform-view.md").write_text(view_text, encoding="utf-8")

    def real_view(self) -> str:
        return (ROOT / "docs" / "skill-platform-view.md").read_text(encoding="utf-8")

    def test_new_claim_in_the_view_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            view = self.real_view()
            rows = view.splitlines()
            index = next(i for i, row in enumerate(rows) if row.startswith("| super-eli5 |"))
            cells = rows[index].split("|")
            cells[2] = " supported everywhere out of the box "
            rows[index] = "|".join(cells)
            mutated = "\n".join(rows) + "\n"
            self.assertNotEqual(view, mutated)
            self.write_fixture(root, mutated)
            errors = check_skill_platform_view(root)
            self.assertTrue(
                any(
                    "claim not derived from its governing rows" in error
                    and "supported everywhere out of the box" in error
                    for error in errors
                ),
                errors,
            )

    def test_limited_hosts_cannot_inherit_another_hosts_evidence(self) -> None:
        for column, host in ((6, "DeepSeek Harness"), (7, "Pi")):
            for claim in ("supported", "codex-evidence"):
                with self.subTest(host=host, claim=claim), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    rows = self.real_view().splitlines()
                    index = next(i for i, row in enumerate(rows) if row.startswith("| super-agent-cast |"))
                    cells = rows[index].split("|")
                    cells[column] = cells[2] if claim == "codex-evidence" else " supported "
                    rows[index] = "|".join(cells)
                    self.write_fixture(root, "\n".join(rows) + "\n")
                    self.assertTrue(
                        any("claim not derived" in issue and host in issue for issue in check_skill_platform_view(root))
                    )

    def test_dsh_cannot_turn_a_discovery_receipt_into_dispatch_support(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_fixture(root, self.real_view())
            matrix = root / "docs" / "support-matrix.md"
            rows = matrix.read_text(encoding="utf-8").splitlines()
            index = next(i for i, row in enumerate(rows) if row.startswith("| Super Agent Cast named review"))
            cells = rows[index].split("|")
            cells[6] = " DSH Web 0.2.2-rc.5 on macOS: native role dispatch "
            rows[index] = "|".join(cells)
            matrix.write_text("\n".join(rows) + "\n", encoding="utf-8")
            errors = check_skill_platform_view(root)
            self.assertTrue(any("unsupported harness claim" in error and "Super Agent Cast" in error for error in errors))

    def test_skill_set_drift_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            mutated = self.real_view().replace("| super-ask-azhou |", "| retired-skill |", 1)
            self.assertNotIn("| retired-skill |", self.real_view())
            self.assertIn("| retired-skill |", mutated)
            self.write_fixture(root, mutated)
            errors = check_skill_platform_view(root)
            self.assertIn("skill platform view row missing: super-ask-azhou", errors)
            self.assertIn("skill platform view row unexpected: retired-skill", errors)

    def test_map_entry_without_a_matrix_row_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = self.real_view().splitlines()
            index = next(i for i, row in enumerate(rows) if row.startswith("| super-eli5 |") and "<br>" in row and row.count("|") == 3)
            cells = rows[index].split("|")
            fragments = cells[2].strip().split("<br>")
            fragments[-1] = "Eli5 fictional capability row"
            cells[2] = " " + "<br>".join(fragments) + " "
            rows[index] = "|".join(cells)
            mutated = "\n".join(rows) + "\n"
            self.assertNotIn("Eli5 fictional capability row", self.real_view())
            self.write_fixture(root, mutated)
            errors = check_skill_platform_view(root)
            self.assertTrue(
                any(
                    "map row not found in support matrix" in error and "super-eli5" in error
                    for error in errors
                ),
                errors,
            )

    def test_fragment_outside_governing_rows_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            view = self.real_view()
            row = next(row for row in view.splitlines() if row.startswith("| super-eli5 |") and row.count("|") > 3)
            evidence = re.search(r"\(evidence/[^)]+\.md\)", row)
            self.assertIsNotNone(evidence, "the live view needs a receipt for this mutation")
            mutated = view.replace(evidence.group(), "(evidence/retired-skill-fragment-2026-01-01.md)", 1)
            self.assertNotIn(
                "retired-skill-fragment-2026-01-01.md)",
                self.real_view(),
            )
            self.write_fixture(root, mutated)
            errors = check_skill_platform_view(root)
            self.assertTrue(
                any(
                    "claim not derived from its governing rows" in error and "super-eli5:" in error
                    for error in errors
                ),
                errors,
            )


class InvocationAxisTest(unittest.TestCase):
    def test_declared_invocation_values_match_the_enum(self) -> None:
        self.assertEqual([], check_invocation_axis(ROOT))

    def test_unknown_invocation_value_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "skills" / "super-arch-doc" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "---\nname: super-arch-doc\ndescription: probe\ninvocation: sometimes\n---\n# Probe\n",
                encoding="utf-8",
            )
            self.assertEqual(
                ["skill invocation enum invalid: skills/super-arch-doc/SKILL.md: sometimes"],
                check_invocation_axis(root),
            )

    def test_missing_invocation_declaration_fails_for_every_package(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for package in ("super-arch-doc", "super-eli5"):
                skill = root / "skills" / package / "SKILL.md"
                skill.parent.mkdir(parents=True)
                skill.write_text(
                    f"---\nname: {package}\ndescription: probe\n---\n# Probe\n",
                    encoding="utf-8",
                )
            self.assertEqual(
                [
                    "skill invocation declaration missing: skills/super-arch-doc/SKILL.md",
                    "skill invocation declaration missing: skills/super-eli5/SKILL.md",
                ],
                check_invocation_axis(root),
            )


class FidelityAxisTest(unittest.TestCase):
    def test_every_canonical_skill_matches_the_prefix_rule(self) -> None:
        self.assertEqual([], check_fidelity_axis(ROOT))

    def write_skill(self, root: Path, relative: str, classification: str | None) -> None:
        skill = root / relative
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text("---\nname: probe\ndescription: probe\ninvocation: both\n---\n# Probe\n", encoding="utf-8")
        if classification is not None:
            provenance = root / relative.replace("SKILL.md", "references/provenance.md")
            provenance.parent.mkdir(parents=True, exist_ok=True)
            provenance.write_text(f"# Provenance\n\nClassification: `{classification}` — probe.\n", encoding="utf-8")

    def test_new_skill_without_a_classification_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_skill(root, "skills/super-probe/SKILL.md", None)
            self.assertEqual(
                ["skill fidelity classification missing: skills/super-probe/SKILL.md"],
                check_fidelity_axis(root),
            )

    def test_unknown_classification_value_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_skill(root, "skills/super-probe/SKILL.md", "forked")
            self.assertEqual(
                ["skill fidelity classification enum invalid: skills/super-probe/SKILL.md: forked"],
                check_fidelity_axis(root),
            )

    def test_missing_brand_prefix_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_skill(root, "skills/probe/SKILL.md", "adapted")
            self.assertEqual(
                ["canonical package missing super- brand prefix: skills/probe/SKILL.md"],
                check_fidelity_axis(root),
            )

    def test_brand_prefix_accepts_any_fidelity_class(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_skill(root, "skills/super-arch-doc/SKILL.md", "original")
            self.assertEqual([], check_fidelity_axis(root))

    def test_probe_skill_requires_its_own_classification(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_skill(root, "skills/super-probe/SKILL.md", None)
            self.assertEqual(
                ["skill fidelity classification missing: skills/super-probe/SKILL.md"],
                check_fidelity_axis(root),
            )


class AzhouDescriptionBrandTest(unittest.TestCase):
    def test_repository_descriptions_carry_the_brand_keyword(self) -> None:
        self.assertEqual([], check_azhou_description_brand(ROOT))

    def test_incidental_azhou_substring_is_not_enough(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "skills" / "super-azhou-doctor" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "---\nname: super-azhou-doctor\ndescription: Renamed from azhou-doctor. Diagnose a checkout.\ninvocation: both\n---\n# Probe\n",
                encoding="utf-8",
            )
            self.assertEqual(
                ["skill description missing Azhou brand keyword: skills/super-azhou-doctor/SKILL.md"],
                check_azhou_description_brand(root),
            )

    def test_uniform_marker_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "skills" / "super-eli5" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "---\nname: super-eli5\ndescription: Azhou skill. Explain simply.\ninvocation: both\n---\n# Probe\n",
                encoding="utf-8",
            )
            self.assertEqual([], check_azhou_description_brand(root))


class SkillFrontmatterYamlTest(unittest.TestCase):
    def test_repository_skill_frontmatter_is_strict_yaml(self) -> None:
        self.assertEqual([], check_skill_frontmatter_yaml(public_files(ROOT), ROOT))

    def test_unquoted_colon_space_in_description_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "skills" / "super-probe" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "---\nname: super-probe\ndescription: Triggers: one, two\ninvocation: both\n---\n# Probe\n",
                encoding="utf-8",
            )
            errors = check_skill_frontmatter_yaml([skill], root)
            self.assertEqual(1, len(errors), errors)
            self.assertIn("skill frontmatter is not valid YAML: skills/super-probe/SKILL.md", errors[0])
            self.assertIn("': '", errors[0])

    def test_quoted_description_with_colon_space_parses(self) -> None:
        text = (
            "---\n"
            "name: super-probe\n"
            'description: "Triggers: one, two"\n'
            "invocation: both\n"
            "---\n# Probe\n"
        )
        parsed = parse_skill_frontmatter(text)
        self.assertEqual("Triggers: one, two", parsed["description"])
        self.assertEqual("super-probe", parsed["name"])
        self.assertEqual("both", parsed["invocation"])

    def test_mapping_colon_without_whitespace_fails_the_gate(self) -> None:
        with self.assertRaises(SkillFrontmatterError) as raised:
            parse_skill_frontmatter(
                "---\nname:super-ask-azhou\ndescription: Azhou skill. Probe.\ninvocation: both\n---\n# Probe\n"
            )
        self.assertIn("must be followed by whitespace or end of line", str(raised.exception))
        with self.assertRaises(SkillFrontmatterError) as nested:
            parse_skill_frontmatter(
                "---\nname: agent-experience\ndescription: \"Local.\"\nmetadata:\n  internal:true\n---\n# Probe\n"
            )
        self.assertIn("must be followed by whitespace or end of line", str(nested.exception))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "skills" / "super-probe" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "---\nname:super-probe\ndescription: Azhou skill. Probe.\ninvocation: both\n---\n# Probe\n",
                encoding="utf-8",
            )
            errors = check_skill_frontmatter_yaml([skill], root)
            self.assertEqual(1, len(errors), errors)
            self.assertIn("must be followed by whitespace or end of line", errors[0])

    def test_unescaped_interior_quotes_in_description_fail_the_gate(self) -> None:
        with self.assertRaises(SkillFrontmatterError) as raised:
            parse_skill_frontmatter(
                '---\nname: super-probe\ndescription: "Azhou skill. Explain "quoted" text."\ninvocation: both\n---\n# Probe\n'
            )
        self.assertIn("unexpected characters after a quoted YAML scalar", str(raised.exception))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "skills" / "super-probe" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                '---\nname: super-probe\ndescription: "Azhou skill. Explain "quoted" text."\ninvocation: both\n---\n# Probe\n',
                encoding="utf-8",
            )
            errors = check_skill_frontmatter_yaml([skill], root)
            self.assertEqual(1, len(errors), errors)
            self.assertIn("unexpected characters after a quoted YAML scalar", errors[0])

    def test_escaped_quotes_in_description_parse(self) -> None:
        parsed = parse_skill_frontmatter(
            '---\nname: super-probe\ndescription: "Azhou skill. Explain \\"quoted\\" text."\ninvocation: both\n---\n# Probe\n'
        )
        self.assertEqual('Azhou skill. Explain "quoted" text.', parsed["description"])

    def test_public_book_skill_requires_discovery_and_the_upstream_notice(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            notice = root / "LICENSES/agent-rules-books-MIT.txt"
            notice.parent.mkdir()
            notice.write_bytes(b"upstream copyright and permission notice\n")
            relative = "packages/agent-rules-books/skills/refactoring/SKILL.md"
            skill = root / relative
            skill.parent.mkdir(parents=True)
            book = "---\nname: refactoring\ndescription: Refactor code.\n"
            skill.write_text(book + "metadata:\n  internal: true\n---\n# Probe\n", encoding="utf-8")
            self.assertEqual(
                [
                    f"book skill must be publicly discoverable: {relative}",
                    "book skill must include its upstream notice: packages/agent-rules-books/skills/refactoring/LICENSE",
                ],
                check_book_skill_packages(root),
            )
            skill.write_text(book + "---\n# Probe\n", encoding="utf-8")
            skill.with_name("LICENSE").write_bytes(notice.read_bytes())
            self.assertEqual([], check_book_skill_packages(root))

    def test_missing_frontmatter_fails_closed(self) -> None:
        with self.assertRaises(SkillFrontmatterError):
            parse_skill_frontmatter("# No frontmatter\n")


class RenameResidueTest(unittest.TestCase):
    def test_renamed_catalog_has_no_residue_outside_allowed_surfaces(self) -> None:
        self.assertEqual([], check_rename_residue(public_files(ROOT), ROOT))

    def test_upstream_identity_exception_is_exact_and_path_scoped(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            preview = root / "skills/super-archify/bin/preview.mjs"
            preview.parent.mkdir(parents=True)
            literal = "const cliPath = path.join(here, 'archify.mjs');\n"
            preview.write_text(literal, encoding="utf-8")
            self.assertEqual([], check_rename_residue([preview], root))
            preview.write_text(literal + "// Run archify as the canonical skill.\n", encoding="utf-8")
            self.assertTrue(check_rename_residue([preview], root))
            other = root / "unexpected.mjs"
            other.write_text(literal, encoding="utf-8")
            self.assertTrue(check_rename_residue([other], root))
            preview.write_text(literal + "// repo-pedant\n", encoding="utf-8")
            self.assertTrue(any("repo-pedant ->" in e for e in check_rename_residue([preview], root)))

    def test_old_name_outside_allowed_surfaces_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            leaked = root / "docs" / "new-guide.md"
            leaked.parent.mkdir(parents=True)
            leaked.write_text("Run repo-pedant reconcile at close.\n", encoding="utf-8")
            self.assertEqual(
                ["rename residue outside allowed surfaces: docs/new-guide.md: repo-pedant -> super-repo-pedant"],
                check_rename_residue([leaked], root),
            )

    def test_old_name_inside_allowed_surfaces_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            allowed = root / "skills" / "super-repo-pedant" / "SKILL.md"
            allowed.parent.mkdir(parents=True)
            allowed.write_text(
                "description: Renamed from repo-pedant (the old name still triggers this skill).\n",
                encoding="utf-8",
            )
            history = root / "docs" / "research" / "note.md"
            history.parent.mkdir(parents=True)
            history.write_text("The repo-pedant package was renamed.\n", encoding="utf-8")
            self.assertEqual([], check_rename_residue([allowed, history], root))

    def test_compound_and_prefixed_forms_are_not_residue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc = root / "docs" / "new-guide.md"
            doc.parent.mkdir(parents=True)
            doc.write_text(
                "super-repo-pedant, .repo-pedant/, .azhou/repo-pedant, lavish-axi, .lavish/, super-lavish\n",
                encoding="utf-8",
            )
            self.assertEqual([], check_rename_residue([doc], root))


class ReferenceScriptPathsTest(unittest.TestCase):
    """Reference docs cite scripts mechanically: a `scripts/...` code span
    must resolve at the repository root or, on a skill's own reference page,
    inside the citing skill package (the super-arch-doc and super-excalidraw-diagram
    doc-script drift mechanism, now gated)."""

    def test_reference_docs_cite_existing_scripts(self) -> None:
        self.assertEqual([], check_reference_script_paths(public_files(ROOT), ROOT))

    def test_planted_broken_script_path_fails_the_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc = root / "docs" / "workflow.md"
            doc.parent.mkdir(parents=True)
            doc.write_text("Render the hero with `scripts/does-not-exist.py`.\n", encoding="utf-8")
            self.assertEqual(
                ["reference script path missing: docs/workflow.md:1: scripts/does-not-exist.py"],
                check_reference_script_paths([doc], root),
            )

    def test_skill_reference_pages_resolve_their_own_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packaged = root / "skills" / "super-eli5" / "scripts" / "check_audience.py"
            packaged.parent.mkdir(parents=True)
            packaged.write_text("print('ok')\n", encoding="utf-8")
            reference = root / "skills" / "super-eli5" / "references" / "setup.md"
            reference.parent.mkdir(parents=True)
            reference.write_text("Assert with `scripts/check_audience.py`.\n", encoding="utf-8")
            self.assertEqual([], check_reference_script_paths([reference], root))

            docs_page = root / "docs" / "super-eli5.md"
            docs_page.parent.mkdir(parents=True)
            docs_page.write_text("Assert with `scripts/check_audience.py`.\n", encoding="utf-8")
            self.assertEqual(
                ["reference script path missing: docs/super-eli5.md:1: scripts/check_audience.py"],
                check_reference_script_paths([docs_page], root),
            )

    def test_placeholders_and_non_path_spans_stay_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc = root / "docs" / "conventions.md"
            doc.parent.mkdir(parents=True)
            doc.write_text(
                "Template `<skill-dir>/scripts/verify_doc.py` stays a placeholder. "
                "Upstream source `packages/utils/src/export.ts` is not a repo path. "
                "Command spans like `python scripts/unplanted.py --check` and the bare "
                "`scripts/` directory mention are not path citations.\n",
                encoding="utf-8",
            )
            self.assertEqual([], check_reference_script_paths([doc], root))

    def test_historical_and_vendored_surfaces_stay_out_of_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            research = root / "docs" / "research" / "2026-01-01-note.md"
            research.parent.mkdir(parents=True)
            research.write_text("The survey recorded `scripts/gone.py`.\n", encoding="utf-8")
            vendored = root / "skills" / "super-excalidraw-diagram" / "references" / ".venv" / "lib" / "note.md"
            vendored.parent.mkdir(parents=True)
            vendored.write_text("Upstream ships `scripts/gone.py`.\n", encoding="utf-8")
            self.assertEqual(
                [], check_reference_script_paths([research, vendored], root)
            )


def copy_skill_brand_surfaces(root: Path) -> None:
    for relative, contract in SKILL_BRAND_CONTRACTS.items():
        source = ROOT / relative
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        brand_path = contract.get("brand_path")
        if brand_path:
            brand_source = ROOT / brand_path
            brand_target = root / brand_path
            brand_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(brand_source, brand_target)


def release_workflow_script() -> str:
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    marker = "      - name: Validate tag and create draft\n        run: |\n"
    _, body = workflow.split(marker, 1)
    script: list[str] = []
    for line in body.splitlines():
        if line and not line.startswith("          "):
            break
        script.append(line[10:] if line else "")
    return "\n".join(script) + "\n"


class LocalSkillInstallationTest(unittest.TestCase):
    def test_local_install_is_excluded_but_forced_publication_is_checked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            shutil.copy2(ROOT / ".gitignore", root / ".gitignore")
            skill = root / ".agents/skills/example/SKILL.md"
            metadata = root / ".agents/skills/example/agents/openai.yaml"
            metadata.parent.mkdir(parents=True)
            skill.write_text("# Local tool skill\n", encoding="utf-8")
            metadata.write_text("interface: {}\n", encoding="utf-8")
            self.assertNotIn(skill, public_files(root))
            self.assertNotIn(metadata, public_files(root))

            subprocess.run(
                ["git", "add", "-f", ".agents/skills/example"], cwd=root, check=True,
            )
            files = public_files(root)
            self.assertIn(skill, files)
            self.assertIn(metadata, files)
            self.assertIn(
                "unexpected installable skill: .agents/skills/example/SKILL.md",
                check_skill_discovery(files, root),
            )
            self.assertIn(
                "vendor-specific package metadata is forbidden: .agents/skills/example/agents/openai.yaml",
                check_public_boundaries(files, root),
            )


class RepositoryPolicyTest(unittest.TestCase):
    def test_rejects_forced_publication_of_private_startup_artwork(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            for relative in (".gitignore",):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / relative, target)

            private_assets = (
                "assets/azhou/fixture.png",
                "assets/azhou/private/fixture.png",
            )
            public_fixture = "docs/fixtures/icon.png"
            published_asset = "assets/azhou/working.png"
            for relative in (*private_assets, public_fixture, published_asset):
                asset = root / relative
                asset.parent.mkdir(parents=True, exist_ok=True)
                asset.write_bytes(b"synthetic artwork")

            def artwork_errors() -> list[str]:
                return [error for error in run_checks(root) if "private startup artwork" in error]

            self.assertEqual([], artwork_errors())
            subprocess.run(["git", "add", "-f", "--", *private_assets], cwd=root, check=True)
            subprocess.run(["git", "add", "--", public_fixture, published_asset], cwd=root, check=True)
            (root / private_assets[1]).unlink()
            self.assertCountEqual(
                [f"private startup artwork is public: {name}" for name in private_assets],
                artwork_errors(),
            )

    def test_all_canonical_skills_follow_the_shared_brand_contract(self) -> None:
        self.assertEqual([], check_skill_brand_contract(ROOT))

    def test_skill_brand_contract_rejects_a_drifted_startup_protocol(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)

            skill = root / "skills" / "super-azhou-info" / "SKILL.md"
            skill.write_text(
                skill.read_text(encoding="utf-8").replace(
                    "🦊 阿舟 · Azhou Info 启动（mode=<info|version>, scope=<checkout>）",
                    "🦊 阿舟 · Azhou Info 启动: mode=<info|version>, scope=<checkout>",
                ),
                encoding="utf-8",
            )

            errors = check_skill_brand_contract(root)

            self.assertIn(
                "skill brand startup drift: skills/super-azhou-info/SKILL.md",
                errors,
            )

    def test_skill_brand_contract_rejects_missing_required_markers(self) -> None:
        relative = "skills/super-repo-pedant/SKILL.md"
        contract = SKILL_BRAND_CONTRACTS[relative]
        cases = (
            ("identity", ("🦊 阿舟 · Super Repo Pedant",), "identity missing"),
            ("motto", (contract["motto"],), "motto missing"),
            ("success", ("✅ 验证通过",), "success marker missing"),
            ("failure", ("❌ 验证失败",), "failure marker missing"),
            ("hold", ("🔒 阿舟暂停这一项",), "hold marker missing"),
            ("emoji boundary", ("Emoji",), "emoji boundary missing"),
            ("raw evidence", ("原始证据", "raw evidence"), "raw-evidence boundary missing"),
            (
                "Unicode fallback",
                ("host 不支持 Unicode", "Host 不支持 Unicode", "A host without Unicode"),
                "Unicode fallback missing",
            ),
        )

        for name, markers, expected in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                copy_skill_brand_surfaces(root)
                surfaces = [root / relative, root / contract["brand_path"]]
                replacements = 0
                for surface in surfaces:
                    text = surface.read_text(encoding="utf-8")
                    for marker in markers:
                        replacements += text.count(marker)
                        text = text.replace(marker, "removed-marker")
                    surface.write_text(text, encoding="utf-8")

                self.assertGreater(replacements, 0)
                self.assertIn(
                    f"skill brand {expected}: {relative}",
                    check_skill_brand_contract(root),
                )

    def test_skill_brand_contract_rejects_a_missing_brand_layer(self) -> None:
        relative = "skills/super-repo-pedant/SKILL.md"
        contract = SKILL_BRAND_CONTRACTS[relative]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            (root / contract["brand_path"]).unlink()

            self.assertIn(
                f"skill brand layer missing: {contract['brand_path']}",
                check_skill_brand_contract(root),
            )

    def test_skill_brand_contract_requires_identity_in_skill_md_itself(self) -> None:
        relative = "skills/super-excalidraw-diagram/SKILL.md"
        contract = SKILL_BRAND_CONTRACTS[relative]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            skill = root / relative
            skill.write_text(
                skill.read_text(encoding="utf-8").replace(
                    f"🦊 阿舟 · {contract['display_name']}", "removed-marker"
                ),
                encoding="utf-8",
            )

            self.assertIn(
                f"skill brand identity missing: {relative}",
                check_skill_brand_contract(root),
            )

    def test_memory_credit_contract_passes_on_the_live_repo(self) -> None:
        self.assertEqual([], check_memory_credit_contract(ROOT))

    def test_memory_credit_contract_rejects_a_dropped_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in MEMORY_CREDIT_SURFACES:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("# surface\n", encoding="utf-8")

            errors = check_memory_credit_contract(root)

            self.assertEqual(len(MEMORY_CREDIT_SURFACES), len(errors))
            for relative in MEMORY_CREDIT_SURFACES:
                self.assertIn(f"memory credit format missing: {relative}", errors)

    def test_legacy_broadcast_delimiter_passes_on_the_live_repo(self) -> None:
        self.assertEqual([], check_legacy_broadcast_delimiter(public_files(ROOT), ROOT))

    def test_legacy_broadcast_delimiter_rejects_the_pipe_grammar(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            surface = root / "skills" / "probe" / "brand-layer.md"
            surface.parent.mkdir(parents=True)
            pipe = "｜"
            surface.write_text(
                f"🦊 阿舟 · Probe 启动{pipe}mode=route{pipe}scope=/repo\n", encoding="utf-8"
            )

            errors = check_legacy_broadcast_delimiter([surface], root)

            self.assertIn(
                "legacy broadcast delimiter: skills/probe/brand-layer.md:1", errors
            )

    def test_legacy_broadcast_delimiter_allows_new_grammar_and_held_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            surface = root / "skills" / "probe" / "SKILL.md"
            surface.parent.mkdir(parents=True)
            surface.write_text(
                "🦊 阿舟 · Probe 启动（mode=route, scope=/repo）\n", encoding="utf-8"
            )
            held = root / "scripts" / "check_repository.py"
            held.parent.mkdir(parents=True)
            pipe = "｜"
            held.write_text(
                f"🦊 阿舟 · Probe 启动{pipe}mode=x{pipe}scope=y\n", encoding="utf-8"
            )

            self.assertEqual(
                [], check_legacy_broadcast_delimiter([surface, held], root)
            )

    def test_only_canonical_runtime_skills_are_discoverable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = [
                root / "skills" / "super-excalidraw-diagram" / "SKILL.md",
                root / "skills" / "super-frontend-design" / "SKILL.md",
                root / "skills" / "super-azhou-doctor" / "SKILL.md",
                root / "skills" / "super-azhou-info" / "SKILL.md",
                root / "skills" / "super-azhou-setup" / "SKILL.md",
                root / "skills" / "super-azhou-verify" / "SKILL.md",
                root / "skills" / "super-diagram-design" / "SKILL.md",
                root / "skills" / "super-margin-sieve" / "SKILL.md",
                root / "skills" / "super-agent-cast" / "SKILL.md",
                root / "skills" / "super-sounding-line" / "SKILL.md",
                root / "skills" / "super-ink-scale" / "SKILL.md",
                root / "skills" / "super-repo-pedant" / "SKILL.md",
                root / "skills" / "super-rederive" / "SKILL.md",
                root / "skills" / "super-eli5" / "SKILL.md",
                root / "skills" / "super-ask-azhou" / "SKILL.md",
                root / "skills" / "super-arch-doc" / "SKILL.md",
                root / "skills" / "super-archify" / "SKILL.md",
                root / "skills" / "super-asd-ste100" / "SKILL.md",
                root / "skills" / "super-lavish" / "SKILL.md",
                root / "skills" / "super-imagegen" / "SKILL.md",
                root / "skills" / "super-i-have-adhd" / "SKILL.md",
                root / "skills" / "super-gh-axi" / "SKILL.md",
                root / "skills" / "super-session-insights" / "SKILL.md",
                root / "skills" / "super-brainstorming" / "SKILL.md",
            ]
            self.assertEqual([], check_skill_discovery(expected, root))
            bundled = [
                root / "packages/pstack-agent-harness/components/cursor-team-kit/skills/deslop/SKILL.md",
            ]
            self.assertEqual([], check_skill_discovery([*expected, *bundled], root))
            stray = root / "packages/unknown/skills/new/SKILL.md"
            self.assertIn("unexpected installable skill: packages/unknown/skills/new/SKILL.md",
                          check_skill_discovery([*expected, stray], root))
            legacy = root / "benchmarks" / "super-repo-pedant" / "upstream" / "neat-freak" / "SKILL.md"
            errors = check_skill_discovery([*expected, legacy], root)
            self.assertEqual(["unexpected installable skill: benchmarks/super-repo-pedant/upstream/neat-freak/SKILL.md"], errors)

            local = root / ".agents/skills/dep-refs/SKILL.md"
            local.parent.mkdir(parents=True)
            local.write_text("project workflow", encoding="utf-8")
            self.assertEqual(
                ["unexpected installable skill: .agents/skills/dep-refs/SKILL.md"],
                check_skill_discovery([*expected, local], root),
            )

    def test_relative_markdown_targets_skip_remote_and_anchor_links(self) -> None:
        text = "[local](docs/run.md) [remote](https://example.com/x) [anchor](#install)"
        self.assertEqual(["docs/run.md"], relative_markdown_targets(text))

    def test_markdown_code_examples_are_not_local_links(self) -> None:
        text = "`[example](path with spaces.md)`\n```md\n[example](missing.md)\n```\n[real](docs/run.md)"
        self.assertEqual(["docs/run.md"], relative_markdown_targets(text))

    def test_tilde_fenced_examples_are_not_local_links(self) -> None:
        text = "~~~md\n[example](missing.md)\n~~~\n[real](docs/run.md)"
        self.assertEqual(["docs/run.md"], relative_markdown_targets(text))

    def test_comment_fences_do_not_hide_later_links(self) -> None:
        text = "<!--\n~~~\n-->\nSee [the guide](missing-file.md) for details.\n"
        self.assertEqual(["missing-file.md"], relative_markdown_targets(text))

    def test_commented_out_links_are_not_live_evidence(self) -> None:
        text = "<!-- [the guide](missing-file.md) -->\n<!--\n~~~\n-->\n"
        self.assertEqual([], relative_markdown_targets(text))

    def test_image_embeds_are_not_link_targets(self) -> None:
        text = "![screenshot](missing-image.png)\n[real](docs/run.md)"
        self.assertEqual(["docs/run.md"], relative_markdown_targets(text))

    def test_escaped_bang_links_are_link_targets(self) -> None:
        text = "\\![brand layer](references/brand-layer.md)"
        self.assertEqual(["references/brand-layer.md"], relative_markdown_targets(text))

    def test_broken_markdown_link_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            readme.write_text("[missing](docs/missing.md)\n", encoding="utf-8")
            errors = check_markdown_links([readme], root)
            self.assertEqual(1, len(errors))
            self.assertIn("broken local link", errors[0])

    def test_evidence_citation_of_a_retired_package_root_stays_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = root / "evidence" / "record.md"
            evidence.parent.mkdir(parents=True)
            evidence.write_text(
                "[kit](../packages/agent-orchestration-kit/UPSTREAM.md)\n[missing](docs/missing.md)\n",
                encoding="utf-8",
            )
            errors = check_markdown_links([evidence], root)
            self.assertEqual(1, len(errors))
            self.assertIn("docs/missing.md", errors[0])
            self.assertNotIn("agent-orchestration-kit", errors[0])
            living = root / "README.md"
            living.write_text("[kit](packages/agent-orchestration-kit/UPSTREAM.md)\n", encoding="utf-8")
            errors = check_markdown_links([living], root)
            self.assertEqual(1, len(errors))
            self.assertIn("broken local link", errors[0])

    def test_command_surface_reports_posix_only_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "docs" / "installation.md"
            target.parent.mkdir(parents=True)
            target.write_text("```bash\npython3 scripts/x.py --json\n```\n", encoding="utf-8")
            errors = check_command_surface([target], root)
            self.assertEqual(1, len(errors))
            self.assertIn("POSIX-only interpreter 'python3' in docs/installation.md:2", errors[0])

    def test_command_surface_skips_historical_surfaces(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            historical = root / "docs" / "research" / "2026-09-07-note.md"
            historical.parent.mkdir(parents=True)
            historical.write_text("the survey counted python3 occurrences\n", encoding="utf-8")
            self.assertEqual([], check_command_surface([historical], root))

    def test_workflow_action_requires_full_sha(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workflows = root / ".github" / "workflows"
            workflows.mkdir(parents=True)
            workflow = workflows / "ci.yml"
            workflow.write_text("steps:\n  - uses: actions/checkout@v4\n", encoding="utf-8")
            errors = check_action_pins([workflow], root)
            self.assertEqual(1, len(errors))
            workflow.write_text(
                "steps:\n  - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n",
                encoding="utf-8",
            )
            self.assertEqual([], check_action_pins([workflow], root))

    def test_benchmark_workflow_fetches_full_history(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        _, benchmark_tail = workflow.split("  benchmarks:\n", 1)
        benchmark_job, _ = benchmark_tail.split("\n  policy:\n", 1)

        self.assertIn("fetch-depth: 0", benchmark_job)

    @unittest.skipIf(
        os.name == "nt",
        "the release-workflow mock drives a POSIX sh gh shim; the workflow itself runs on ubuntu",
    )
    def test_release_workflow_enforces_ref_and_api_outcomes(self) -> None:
        release_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, encoding="utf-8",
        ).strip()
        release_tag = "v" + (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        cases = (
            ("outside-main", "refs/heads/feature", 2, False),
            ("exists", "refs/heads/main", 1, False),
            ("not-found", "refs/heads/main", 0, True),
            ("api-error", "refs/heads/main", 1, False),
        )
        for scenario, git_ref, expected_code, creates_release in cases:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as directory:
                temp = Path(directory)
                remote = temp / "TeFuirnever" / "azhou-ai-hub.git"
                remote.parent.mkdir()
                subprocess.run(["git", "init", "--quiet", "--bare", str(remote)], check=True)
                calls = temp / "gh-calls.log"
                gh = temp / "gh"
                gh.write_text(
                    """#!/bin/sh
set -eu
printf '%s\\n' "$*" >> "$MOCK_GH_CALLS"
if [ "$1" = "api" ]; then
  case "$MOCK_GH_SCENARIO" in
    exists) printf 'HTTP/2.0 200 OK\\n'; exit 0 ;;
    not-found) printf 'HTTP/2.0 404 Not Found\\n'; exit 1 ;;
    api-error) printf 'HTTP/2.0 403 Forbidden\\n'; printf 'denied\\n' >&2; exit 1 ;;
  esac
fi
exit 0
""",
                    encoding="utf-8",
                )
                gh.chmod(0o755)
                env = os.environ.copy()
                env.update(
                    {
                        "PATH": f"{temp}{os.pathsep}{env['PATH']}",
                        "MOCK_GH_CALLS": str(calls),
                        "MOCK_GH_SCENARIO": scenario,
                        "GITHUB_REF": git_ref,
                        "GITHUB_REPOSITORY": "TeFuirnever/azhou-ai-hub",
                        "GITHUB_SERVER_URL": str(temp),
                        "GITHUB_SHA": release_sha,
                        "RELEASE_TAG": release_tag,
                        "RUNNER_TEMP": str(temp),
                    }
                )

                result = subprocess.run(
                    ["bash", "-eu", "-c", release_workflow_script()],
                    cwd=ROOT,
                    env=env,
                    check=False,
                    capture_output=True,
                    text=True, encoding="utf-8",
                )

                self.assertEqual(expected_code, result.returncode, result.stderr)
                observed_calls = calls.read_text(encoding="utf-8") if calls.exists() else ""
                self.assertEqual(creates_release, "release create" in observed_calls)
                if scenario == "api-error":
                    self.assertIn("unable to determine whether release exists", result.stderr)

    def test_secret_shapes_are_reported_without_echoing_values(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "fixture.txt"
            marker = "AI" + "za" + ("A" * 35)
            fixture.write_text(f"credential={marker}\n", encoding="utf-8")

            errors = check_secret_patterns([fixture], root)

            self.assertEqual(1, len(errors))
            self.assertIn("google-api-key", errors[0])
            self.assertNotIn(marker, errors[0])
            fixture.write_text("credential=offline-renderer-disabled\n", encoding="utf-8")
            self.assertEqual([], check_secret_patterns([fixture], root))

    def test_aws_shape_requires_token_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "fixture.txt"
            marker = "AK" + "IA" + ("A" * 16)
            fixture.write_text(f"encoded=Q{marker}Z\n", encoding="utf-8")
            self.assertEqual([], check_secret_patterns([fixture], root))
            fixture.write_text(f'credential="{marker}"\n', encoding="utf-8")
            self.assertEqual(1, len(check_secret_patterns([fixture], root)))

    def test_treehouse_config_requires_a_small_git_pool(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "treehouse.toml"
            config.write_text('max_trees = 4\nvcs = "git"\n', encoding="utf-8")
            self.assertEqual([], check_treehouse_config(root))

            config.write_text('max_trees = 16\nvcs = "jj"\n', encoding="utf-8")
            errors = check_treehouse_config(root)
            self.assertIn("treehouse max_trees must be an integer from 1 through 8", errors)
            self.assertIn("treehouse vcs must be git", errors)

    def test_treehouse_config_rejects_repo_hooks_and_invalid_toml(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "treehouse.toml"
            config.write_text(
                'max_trees = 4\nvcs = "git"\nroot = "./"\n[hooks]\npost_create = ["unsafe"]\n',
                encoding="utf-8",
            )
            self.assertEqual(
                [
                    "treehouse repo config must not define hooks; use reviewed user-level hooks",
                    "treehouse repo config must not pin a machine-specific pool root",
                ],
                check_treehouse_config(root),
            )

            config.write_text("max_trees = [\n", encoding="utf-8")
            errors = check_treehouse_config(root)
            self.assertEqual(1, len(errors))
            self.assertTrue(errors[0].startswith("treehouse config is invalid TOML:"))


class WorkflowExitCodePolicyTest(unittest.TestCase):
    """A receipt pipeline must propagate the original exit code (F09)."""

    def test_no_run_block_swallows_failures_with_an_echo_tail(self) -> None:
        offenders = [
            f"{path.name}:{line_number}"
            for path in sorted((ROOT / ".github" / "workflows").glob("*.yml"))
            for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if '|| echo "exit=' in line
        ]
        self.assertEqual([], offenders, "run steps must propagate failures instead of echoing past them")


class ChatPresentationTest(unittest.TestCase):
    def test_peel_chat_presentation_restores_protocol_core(self) -> None:
        decorated = "> 🦊 **阿舟 · Azhou Info 启动**（mode=info, scope=checkout）"
        core = "🦊 阿舟 · Azhou Info 启动（mode=info, scope=checkout）"
        self.assertEqual(core, peel_chat_presentation(decorated))

    def test_peel_chat_presentation_rejects_unpaired_bold(self) -> None:
        line = "> 🧠 **From 阿舟 memory（page）— content"
        self.assertEqual(line, peel_chat_presentation(line))

    def test_chat_presentation_examples_pass_on_the_live_repo(self) -> None:
        self.assertEqual([], check_chat_presentation_examples(ROOT))

    def test_chat_presentation_examples_reject_a_missing_marker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "docs" / "skill-standard.md"
            path.parent.mkdir(parents=True)
            path.write_text("# empty\n", encoding="utf-8")
            errors = check_chat_presentation_examples(root)
            self.assertIn("chat presentation marker missing: docs/skill-standard.md", errors)


class PublicFilesWorktreeTest(unittest.TestCase):
    def test_public_files_excludes_tracked_paths_deleted_in_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            present = root / "present.md"
            present.write_text("current\n", encoding="utf-8")
            result = mock.Mock(stdout=b"present.md\0deleted.md\0")
            with mock.patch("scripts.check_repository.subprocess.run", return_value=result):
                self.assertEqual([present], public_files(root))


class SkillFrontmatterNameTest(unittest.TestCase):
    def _seed_canonical_skills(self, root: Path, overrides: dict[str, str] | None = None) -> None:
        from scripts.check_repository import INSTALLABLE_SKILL_PATHS, REPOSITORY_EXTENSION_SKILL_PATHS

        overrides = overrides or {}
        for rel in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            name = path.parent.name
            text = overrides.get(
                rel,
                f"---\nname: {name}\ndescription: Azhou skill.\ninvocation: both\n---\n",
            )
            path.write_text(text, encoding="utf-8")

    def test_live_repository_passes_frontmatter_name_parity(self) -> None:
        self.assertEqual([], check_skill_frontmatter_name(ROOT))

    def test_missing_and_mismatched_frontmatter_name_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._seed_canonical_skills(
                root,
                overrides={
                    "skills/super-ask-azhou/SKILL.md": "---\ndescription: Azhou skill.\ninvocation: user-invoked orchestrator\n---\n",
                    "skills/super-azhou-info/SKILL.md": "---\nname: super-wrong-name\ndescription: Azhou skill.\ninvocation: user-invoked orchestrator\n---\n",
                },
            )
            errors = check_skill_frontmatter_name(root)
            self.assertIn("skill frontmatter name missing: skills/super-ask-azhou/SKILL.md", errors)
            self.assertIn(
                "skill frontmatter name mismatch: skills/super-azhou-info/SKILL.md: super-wrong-name != super-azhou-info",
                errors,
            )


class SkillEffectArtworkTest(unittest.TestCase):
    def _seed_artwork(self, root: Path) -> None:
        from scripts.check_repository import (
            DEFERRED_EFFECT_ARTWORK_SKILLS,
            FOUNDATION_SHARED_EFFECT_ARTWORK,
            FOUNDATION_SKILL_NAMES,
            INSTALLABLE_SKILL_PATHS,
            REPOSITORY_EXTENSION_SKILL_PATHS,
        )

        shared = root / FOUNDATION_SHARED_EFFECT_ARTWORK
        shared.parent.mkdir(parents=True, exist_ok=True)
        shared.write_bytes(b"png")
        skills_assets = root / "assets" / "skills"
        skills_assets.mkdir(parents=True, exist_ok=True)
        for rel in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
            name = Path(rel).parent.name
            if name in FOUNDATION_SKILL_NAMES or name in DEFERRED_EFFECT_ARTWORK_SKILLS:
                continue
            (skills_assets / f"{name}-effect.png").write_bytes(b"png")

    def test_live_repository_passes_effect_artwork_gate(self) -> None:
        self.assertEqual([], check_skill_effect_artwork(ROOT))

    def test_missing_effect_artwork_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._seed_artwork(root)
            (root / "assets" / "skills" / "super-eli5-effect.png").unlink()
            errors = check_skill_effect_artwork(root)
            self.assertIn("skill effect artwork missing: assets/skills/super-eli5-effect.png", errors)

    def test_deferred_skill_with_present_artwork_fails_self_cleaning_allowlist(self) -> None:
        with mock.patch("scripts.check_repository.DEFERRED_EFFECT_ARTWORK_SKILLS", frozenset({"super-diagram-design"})):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                self._seed_artwork(root)
                (root / "assets" / "skills" / "super-diagram-design-effect.png").write_bytes(b"png")
                errors = check_skill_effect_artwork(root)
                self.assertIn(
                    "deferred skill effect artwork now exists; remove from allowlist: super-diagram-design",
                    errors,
                )


class SkillBenchmarkCoverageTest(unittest.TestCase):
    def _seed_benchmarks(self, root: Path) -> None:
        from scripts.check_repository import (
            FOUNDATION_SHARED_BENCHMARK,
            FOUNDATION_SKILL_NAMES,
            INSTALLABLE_SKILL_PATHS,
            REPOSITORY_EXTENSION_SKILL_PATHS,
            SPECIAL_BENCHMARK_ENTRYPOINTS,
        )

        shared = root / FOUNDATION_SHARED_BENCHMARK
        shared.mkdir(parents=True, exist_ok=True)
        (shared / "benchmark.py").write_text("", encoding="utf-8")
        (shared / "README.md").write_text("", encoding="utf-8")
        (shared / "manifest.json").write_text(
            f'{{"skills": {sorted(FOUNDATION_SKILL_NAMES)!r}}}'.replace("'", '"'),
            encoding="utf-8",
        )

        for rel in sorted(INSTALLABLE_SKILL_PATHS | REPOSITORY_EXTENSION_SKILL_PATHS):
            name = Path(rel).parent.name
            if name in FOUNDATION_SKILL_NAMES:
                continue
            entry = SPECIAL_BENCHMARK_ENTRYPOINTS.get(name, f"benchmarks/{name}/benchmark.py")
            entry_path = root / entry
            entry_path.parent.mkdir(parents=True, exist_ok=True)
            entry_path.write_text("", encoding="utf-8")
            if entry == f"benchmarks/{name}/benchmark.py":
                (entry_path.parent / "manifest.json").write_text("{}", encoding="utf-8")
                (entry_path.parent / "README.md").write_text("", encoding="utf-8")

        (root / "scripts").mkdir(parents=True, exist_ok=True)
        (root / "scripts" / "verify.py").touch()
        workflow = root / ".github" / "workflows"
        workflow.mkdir(parents=True, exist_ok=True)
        (workflow / "ci.yml").write_text(
            "jobs:\n  benchmarks:\n    steps:\n"
            "      - run: python scripts/verify.py --benchmarks-only\n"
            "  policy:\n    steps: []\n",
            encoding="utf-8",
        )

    def test_live_repository_passes_benchmark_coverage_gate(self) -> None:
        self.assertEqual([], check_skill_benchmark_coverage(ROOT))

    def test_missing_suite_and_missing_registration_fail_gate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._seed_benchmarks(root)
            self.assertEqual([], check_skill_benchmark_coverage(root))
            (root / "benchmarks" / "super-lavish" / "benchmark.py").unlink()
            from scripts.verify import benchmark_commands
            registered = benchmark_commands("python")
            registered = [row for row in registered if row[1][1] != "benchmarks/super-lavish/benchmark.py"]
            with mock.patch("scripts.verify.benchmark_commands", return_value=registered):
                errors = check_skill_benchmark_coverage(root)
            self.assertIn("skill benchmark entrypoint missing: benchmarks/super-lavish/benchmark.py", errors)
            self.assertIn(
                "benchmark entrypoint not registered in scripts/verify.py: benchmarks/super-lavish/benchmark.py",
                errors,
            )


    def test_ci_must_execute_benchmark_verifier_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._seed_benchmarks(root)
            path = root / ".github/workflows/ci.yml"
            workflow = path.read_text(encoding="utf-8")
            target = "      - run: python scripts/verify.py --benchmarks-only"
            for replacement in ("      # " + target.strip(), target + "\n" + target):
                with self.subTest(replacement=replacement):
                    path.write_text(workflow.replace(target, replacement), encoding="utf-8")
                    self.assertIn(
                        "ci.yml benchmarks job must run the registered verifier benchmark suites once",
                        check_skill_benchmark_coverage(root),
                    )


class InvocationCompositionLawTest(unittest.TestCase):
    def _write_skill(self, root: Path, rel: str, invocation: str, body: str, description: str = "Azhou skill.") -> None:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\nname: {path.parent.name}\ndescription: {description}\ninvocation: {invocation}\n---\n{body}",
            encoding="utf-8",
        )

    def test_live_repository_passes_invocation_composition_law(self) -> None:
        self.assertEqual([], check_invocation_composition_law(ROOT))

    def test_orchestrator_chaining_and_discipline_to_orchestrator_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_skill(root, "skills/super-azhou-info/SKILL.md", "user-invoked orchestrator", "# Info\n")
            self._write_skill(
                root,
                "skills/super-ask-azhou/SKILL.md",
                "user-invoked orchestrator",
                "Routes users to super-azhou-info and super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-eli5/SKILL.md",
                "user-invoked orchestrator",
                "Call super-azhou-info next.\n",
            )
            self._write_skill(
                root,
                "skills/super-brainstorming/SKILL.md",
                "model-invoked discipline",
                "Run super-eli5 to explain.\n",
            )
            self._write_skill(
                root,
                "skills/super-diagram-design/SKILL.md",
                "model-invoked discipline",
                "Keep drawing standalone.\n",
                description="Azhou skill. Non-overlapping contrast with super-eli5.",
            )
            errors = check_invocation_composition_law(root)
            self.assertIn(
                "invocation composition violation (user-invoked orchestrator -> user-invoked orchestrator): skills/super-eli5/SKILL.md: super-azhou-info",
                errors,
            )
            self.assertIn(
                "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-brainstorming/SKILL.md: super-eli5",
                errors,
            )
            self.assertFalse(any("super-ask-azhou" in err for err in errors), errors)
            self.assertFalse(any("super-diagram-design" in err for err in errors), errors)

    def test_non_invoking_prohibition_and_boundary_mentions_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_skill(root, "skills/super-azhou-info/SKILL.md", "user-invoked orchestrator", "# Info\n")
            self._write_skill(root, "skills/super-eli5/SKILL.md", "user-invoked orchestrator", "# Eli5\n")
            self._write_skill(
                root,
                "skills/super-brainstorming/SKILL.md",
                "model-invoked discipline",
                (
                    "Do not invoke super-eli5; complete this discipline directly.\n"
                    "Do not invoke or chain into super-azhou-info or super-eli5.\n"
                    "Never chain into super-azhou-info.\n"
                    "Zero-background explainers belong to super-eli5.\n"
                    "本技能不调用 super-eli5，直接完成评审。\n"
                    "零基础科普归属 super-eli5。\n"
                    "- super-eli5 is out of scope.\n"
                    "super-azhou-info 超出本技能范围。\n"
                ),
            )
            self.assertEqual([], check_invocation_composition_law(root))

    def test_mixed_negation_and_invoking_clause_still_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_skill(root, "skills/super-azhou-info/SKILL.md", "user-invoked orchestrator", "# Info\n")
            self._write_skill(root, "skills/super-eli5/SKILL.md", "user-invoked orchestrator", "# Eli5\n")
            self._write_skill(
                root,
                "skills/super-brainstorming/SKILL.md",
                "model-invoked discipline",
                "Do not skip calling super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-diagram-design/SKILL.md",
                "model-invoked discipline",
                "Use super-eli5 instead of writing prose.\n",
            )
            self._write_skill(
                root,
                "skills/super-gh-axi/SKILL.md",
                "model-invoked discipline",
                "Do not invoke super-azhou-info; instead call super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-archify/SKILL.md",
                "model-invoked discipline",
                "Do not invoke super-azhou-info, but call super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-frontend-design/SKILL.md",
                "model-invoked discipline",
                "Do not invoke super-azhou-info and instead call super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-asd-ste100/SKILL.md",
                "model-invoked discipline",
                "Zero-background explainers belong to super-azhou-info, so call super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-i-have-adhd/SKILL.md",
                "model-invoked discipline",
                "本技能不调用 super-azhou-info，而是调用 super-eli5。\n",
            )
            errors = check_invocation_composition_law(root)
            self.assertEqual(
                [
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-archify/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-asd-ste100/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-brainstorming/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-diagram-design/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-frontend-design/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-gh-axi/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-i-have-adhd/SKILL.md: super-eli5",
                ],
                errors,
            )

    def test_negated_prohibitions_and_affirmative_chinese_handoffs_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_skill(root, "skills/super-eli5/SKILL.md", "user-invoked orchestrator", "# Eli5\n")
            self._write_skill(
                root,
                "skills/super-brainstorming/SKILL.md",
                "model-invoked discipline",
                "Do not avoid calling super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-diagram-design/SKILL.md",
                "model-invoked discipline",
                "Never refuse to invoke super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-archify/SKILL.md",
                "model-invoked discipline",
                "不要拒绝调用 super-eli5。\n",
            )
            self._write_skill(
                root,
                "skills/super-frontend-design/SKILL.md",
                "model-invoked discipline",
                "请将解释任务交给 super-eli5。\n",
            )
            self._write_skill(
                root,
                "skills/super-i-have-adhd/SKILL.md",
                "model-invoked discipline",
                "请由 super-eli5 处理该任务。\n",
            )
            self._write_skill(
                root,
                "skills/super-gh-axi/SKILL.md",
                "model-invoked discipline",
                "Ensure super-eli5 handles the explanation before continuing.\n",
            )
            self._write_skill(
                root,
                "skills/super-lavish/SKILL.md",
                "model-invoked discipline",
                "Ensure this task is handled by super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-rederive/SKILL.md",
                "model-invoked discipline",
                "确保由 super-eli5 负责解释。\n",
            )
            errors = check_invocation_composition_law(root)
            self.assertEqual(
                [
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-archify/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-brainstorming/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-diagram-design/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-frontend-design/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-gh-axi/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-i-have-adhd/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-lavish/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-rederive/SKILL.md: super-eli5",
                ],
                errors,
            )

    def test_prerequisites_and_conditional_invocations_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_skill(root, "skills/super-eli5/SKILL.md", "user-invoked orchestrator", "# Eli5\n")
            self._write_skill(
                root,
                "skills/super-brainstorming/SKILL.md",
                "model-invoked discipline",
                "Do not proceed without calling super-eli5.\n",
            )
            self._write_skill(
                root,
                "skills/super-diagram-design/SKILL.md",
                "model-invoked discipline",
                "Never call super-eli5 before checking the config.\n",
            )
            self._write_skill(
                root,
                "skills/super-archify/SKILL.md",
                "model-invoked discipline",
                "Do not invoke super-eli5 unless the user asks.\n",
            )
            self._write_skill(
                root,
                "skills/super-frontend-design/SKILL.md",
                "model-invoked discipline",
                "如果不调用 super-eli5 就无法继续。\n",
            )
            self._write_skill(
                root,
                "skills/super-gh-axi/SKILL.md",
                "model-invoked discipline",
                "super-eli5 is out of scope unless the user asks, in which case invoke it.\n",
            )
            errors = check_invocation_composition_law(root)
            self.assertEqual(
                [
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-archify/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-brainstorming/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-diagram-design/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-frontend-design/SKILL.md: super-eli5",
                    "invocation composition violation (model-invoked discipline -> user-invoked orchestrator): skills/super-gh-axi/SKILL.md: super-eli5",
                ],
                errors,
            )


class SkillSetupContractTest(unittest.TestCase):
    def test_live_repository_passes_setup_contract(self) -> None:
        self.assertEqual([], check_skill_setup_contract(ROOT))

    def test_external_dependency_cannot_be_replaced_by_a_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-rederive"
            (package / "references").mkdir(parents=True)
            (package / "references/setup.md").write_text(
                "# Setup\nGit is required. None of the verification steps are documented yet.\n",
                encoding="utf-8",
            )
            self.assertTrue(check_skill_setup_contract(root))

    def test_external_dependency_without_scripts_requires_setup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "skills/super-gh-axi").mkdir(parents=True)
            self.assertTrue(check_skill_setup_contract(root))

    def test_install_command_is_not_a_verification_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\nRequires Node 20. Verification will be added later.\n"
                "```sh\nnpm install example\n```\n", encoding="utf-8"
            )
            self.assertTrue(any("verification command" in error for error in check_skill_setup_contract(root)))

    def test_install_command_package_name_is_not_a_verification_probe(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verification equals loading.\n\n"
                "```sh\nnpm install check\n```\n", encoding="utf-8"
            )
            self.assertTrue(
                any("missing a verification command" in error for error in check_skill_setup_contract(root))
            )

    def test_structured_probes_pass_while_install_arguments_stay_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verify before first use.\n\n"
                "```sh\nnpm install check-tool@1.0.0\n"
                "npx -y check-tool@1.0.0 --version\n"
                "node bin/check-tool.mjs doctor\n"
                "python scripts/azhou_hub.py check --json\n"
                "```\n", encoding="utf-8"
            )
            self.assertEqual(
                [],
                [error for error in check_skill_setup_contract(root) if "verification command" in error],
            )

    def test_command_minus_v_span_is_a_verification_probe(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verify the binary with `command -v check-tool`.\n",
                encoding="utf-8"
            )
            self.assertEqual(
                [],
                [error for error in check_skill_setup_contract(root) if "verification command" in error],
            )

    def test_bare_help_flag_is_not_a_verification_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\nNode 20 required; verification: `--help`.\n", encoding="utf-8"
            )
            self.assertTrue(any("verification command" in error for error in check_skill_setup_contract(root)))

    def test_commented_probe_is_not_a_verification_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verify before first use.\n\n"
                "```sh\nnpm install example # -v\n```\n", encoding="utf-8"
            )
            self.assertTrue(
                any("missing a verification command" in error for error in check_skill_setup_contract(root))
            )

    def test_commented_probe_after_unknown_option_is_not_a_verification_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verify before first use.\n\n"
                "```sh\nnpx foo --verbose # -v\n```\n", encoding="utf-8"
            )
            self.assertTrue(
                any("missing a verification command" in error for error in check_skill_setup_contract(root))
            )

    def test_argument_terminator_ends_option_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verify before first use.\n\n"
                "```sh\nnpm install example -- -v\n```\n", encoding="utf-8"
            )
            self.assertTrue(
                any("missing a verification command" in error for error in check_skill_setup_contract(root))
            )

    def test_shell_lexer_produces_argv_per_simple_command(self) -> None:
        cases = (
            ("npm install example # -v", [["npm", "install", "example"]]),
            ("npm install example;# -v", [["npm", "install", "example"]]),
            ('echo "# -v"', [["echo", "# -v"]]),
            ('"x#y"', [["x#y"]]),
            ("npx foo --verbose # -v", [["npx", "foo", "--verbose"]]),
            ("npm install example -- -v", [["npm", "install", "example", "--", "-v"]]),
            ("python scripts/azhou_hub.py doctor --json", [["python", "scripts/azhou_hub.py", "doctor", "--json"]]),
            ("node bin/archify.mjs doctor", [["node", "bin/archify.mjs", "doctor"]]),
            ("npx -y gh-axi@0.1.52 --version", [["npx", "-y", "gh-axi@0.1.52", "--version"]]),
            (
                "python -m scripts.run_unittest discover -s tests",
                [["python", "-m", "scripts.run_unittest", "discover", "-s", "tests"]],
            ),
            ("command -v check-tool # probe", [["command", "-v", "check-tool"]]),
            ("# heading", []),
            ("a'#'b", [["a#b"]]),
            ('echo a && node --version || npm doctor; python --check',
             [["echo", "a"], ["node", "--version"], ["npm", "doctor"], ["python", "--check"]]),
            ("echo 'a b' \"c#d\" # tail", [["echo", "a b", "c#d"]]),
            ("git commit -m 'fix: x #1'", [["git", "commit", "-m", "fix: x #1"]]),
            ("echo \\# tail # comment", [["echo", "#", "tail"]]),
            ("echo example >| python --version", [["echo", "example", "--version"]]),
            ('"" python --version', [["", "python", "--version"]]),
            ("a >| b # -v", [["a"]]),
            ("X='' python --version", [["python", "--version"]]),
            ("npm install 2>&1 # -v", [["npm", "install"]]),
            ("npm install > log.txt # -v", [["npm", "install"]]),
            ("X=1 npm doctor", [["npm", "doctor"]]),
            ("python X=1 --version", [["python", "X=1", "--version"]]),
            ('"X"=1 python --version', [["X=1", "python", "--version"]]),
            ("''X=1 python --version", [["X=1", "python", "--version"]]),
            ("echo a|python --version", [["echo", "a"], ["python", "--version"]]),
            ("npm install ;; python --check", [["npm", "install"], ["python", "--check"]]),
            ("cat <<'EOF' && python --version", [["cat"], ["python", "--version"]]),
            ("echo a<<EOF && python --version", [["echo", "a"], ["python", "--version"]]),
        )
        for command, expected in cases:
            with self.subTest(command=command):
                self.assertEqual(expected, check_repository._shell_tokens(command))

    def test_verification_declaration_decides_per_simple_command(self) -> None:
        cases = (
            ("```sh\nnpm install example # -v\n```\n", False),
            ("```sh\nnpm install example;# -v\n```\n", False),
            ('```sh\necho "# -v"\n```\n', False),
            ("```sh\nnpx foo --verbose # -v\n```\n", False),
            ("```sh\nnpm install example -- -v\n```\n", False),
            ("```sh\npython scripts/azhou_hub.py doctor --json\n```\n", True),
            ("```sh\nnode bin/archify.mjs doctor\n```\n", True),
            ("```sh\nnpx -y gh-axi@0.1.52 --version\n```\n", True),
            ("```sh\npython -m scripts.run_unittest discover -s tests\n```\n", False),
            ("Verify with `command -v check-tool`.\n", True),
            ("```sh\nnpm install example && python scripts/azhou_hub.py doctor\n```\n", True),
            ("```sh\nnpm install example; python --version\n```\n", True),
        )
        for text, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(expected, check_repository._declares_verification_command(text))

    def test_comment_adjacent_to_statement_is_not_a_verification_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-gh-axi/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text(
                "# Setup\n\nRequires Node 20 or newer. Verify before first use.\n\n"
                "```sh\nnpm install example;# -v\n```\n", encoding="utf-8"
            )
            self.assertTrue(
                any("missing a verification command" in error for error in check_skill_setup_contract(root))
            )

    def test_history_contract_cannot_be_replaced_with_tbd(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-session-insights/references"
            package.mkdir(parents=True)
            (package / "history-evolution.md").write_text("# TBD\n", encoding="utf-8")
            self.assertTrue(check_skill_setup_contract(root))

    def test_history_keywords_alone_are_not_a_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-arch-doc/references"
            package.mkdir(parents=True)
            shutil.copy(ROOT / "skills/super-arch-doc/references/setup.md", package / "setup.md")
            (package / "history-evolution.md").write_text("# History\n观察 隐私 机制 候选\n", encoding="utf-8")
            self.assertTrue(any("history-evolution missing" in error for error in check_skill_setup_contract(root)))

    def test_excalidraw_promotion_requires_constraints_or_contract_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-excalidraw-diagram/references"
            package.mkdir(parents=True)
            shutil.copy(ROOT / "skills/super-excalidraw-diagram/references/setup.md", package / "setup.md")
            history = package / "history-evolution.md"
            contract = package / "evolution-contract.md"
            boundaries = (
                "# 历史执行与持续改进\n\n"
                "每个可比较运行至少记录：runtime、model、工具权限。\n\n"
                "原始对话与 tool trace 留在 Git 外。\n\n"
                "先把观察分类为一个机制。\n"
            )
            lead_in_only = boundaries + "形成候选前必须：\n"
            placeholder_list = boundaries + "形成候选前必须：\n\n1. 待补。\n"
            bold_placeholder_list = boundaries + "形成候选前必须：\n\n1. **待补充。**\n"
            with_contract_link = (
                boundaries
                + "形成候选前必须：\n\n"
                + "具体 promotion 约束见 [evolution-contract.md](evolution-contract.md)。\n"
            )
            with_constraint_list = (
                boundaries
                + "形成候选前必须：\n\n"
                + "1. 写出可证伪假设；\n2. 冻结 baseline 与 candidate 的运行条件。\n"
            )
            bold_lead_in_with_constraint = (
                boundaries
                + "**形成候选前必须：**\n\n"
                + "1. 冻结 baseline 与 candidate 的运行条件。\n"
            )
            bold_lead_in_with_placeholder = (
                boundaries
                + "**形成候选前必须：**\n\n"
                + "1. **待补充。**\n"
            )
            unrelated_list = (
                boundaries
                + "按可信度优先使用：\n\n1. 用户对交付物的明确纠正、接受或拒绝；\n\n"
                + "形成候选前必须：\n"
            )
            for content, contract_exists, expected_error in (
                (lead_in_only, False, True),
                (placeholder_list, False, True),
                (bold_placeholder_list, False, True),
                (bold_lead_in_with_constraint, False, False),
                (bold_lead_in_with_placeholder, False, True),
                (with_contract_link, False, True),
                (with_contract_link, True, False),
                (with_constraint_list, False, False),
                (unrelated_list, False, True),
            ):
                with self.subTest(content=expected_error, contract=contract_exists):
                    if contract_exists:
                        contract.write_text("# Evolution contract\n", encoding="utf-8")
                    elif contract.exists():
                        contract.unlink()
                    history.write_text(content, encoding="utf-8")
                    errors = [
                        error
                        for error in check_skill_setup_contract(root)
                        if "history-evolution missing promotion boundary" in error
                    ]
                    self.assertEqual(expected_error, bool(errors), errors)

    def test_new_setup_and_history_contracts_need_registration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-ask-azhou/references"
            package.mkdir(parents=True)
            (package / "setup.md").write_text("# Setup\nPython 3.11\n`python --version`\n", encoding="utf-8")
            (package / "history-evolution.md").write_text("# History\n", encoding="utf-8")
            errors = check_skill_setup_contract(root)
            self.assertTrue(any("setup classification missing" in error for error in errors))
            self.assertTrue(any("history-evolution contract is not registered" in error for error in errors))

    def test_unregistered_brand_layer_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-azhou-info"
            (package / "references").mkdir(parents=True)
            shutil.copy(ROOT / "skills/super-azhou-info/SKILL.md", package / "SKILL.md")
            (package / "references/brand-layer.md").write_text("# Brand\n", encoding="utf-8")
            self.assertTrue(any("brand" in error for error in check_skill_brand_contract(root)))

    def test_registered_brand_layer_requires_a_link_from_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "skills/super-brainstorming"
            (package / "references").mkdir(parents=True)
            skill = (ROOT / "skills/super-brainstorming/SKILL.md").read_text(encoding="utf-8")
            (package / "SKILL.md").write_text(skill.replace("](references/brand-layer.md)", "](removed.md)"), encoding="utf-8")
            shutil.copy(ROOT / "skills/super-brainstorming/references/brand-layer.md", package / "references/brand-layer.md")
            self.assertTrue(any("brand layer is not linked" in error for error in check_skill_brand_contract(root)))

    def test_commented_brand_link_does_not_satisfy_the_link_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            skill.write_text(text.replace(link, f"<!-- {link} -->", 1), encoding="utf-8")
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_code_example_brand_link_does_not_satisfy_the_link_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            prose = text.replace(link, "the interaction layer reference", 1)
            skill.write_text(prose + "\nLink syntax reference:\n\n```\n" + link + "\n```\n", encoding="utf-8")
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_tilde_fenced_brand_link_does_not_satisfy_the_link_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            prose = text.replace(link, "the interaction layer reference", 1)
            skill.write_text(prose + "\nLink syntax reference:\n\n~~~\n" + link + "\n~~~\n", encoding="utf-8")
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_list_container_tilde_fence_hides_the_brand_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            prose = text.replace(link, "the interaction layer reference", 1)
            skill.write_text(
                prose + "\n1. Link syntax reference:\n\n    ~~~\n    " + link + "\n    ~~~\n",
                encoding="utf-8",
            )
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_quote_container_fence_hides_the_brand_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            prose = text.replace(link, "the interaction layer reference", 1)
            skill.write_text(prose + "\n> ~~~\n> " + link + "\n> ~~~\n", encoding="utf-8")
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_escaped_bang_link_is_valid_brand_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            skill.write_text(text.replace(link, "\\!" + link, 1), encoding="utf-8")
            self.assertEqual(
                [],
                [
                    error
                    for error in check_skill_brand_contract(root)
                    if f"brand layer is not linked from: {relative}" in error
                ],
            )

    def test_cross_line_inline_comment_close_keeps_the_brand_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            skill.write_text(text.replace(link, "shown <!-- note\nstill hidden --> " + link, 1), encoding="utf-8")
            self.assertEqual(
                [],
                [
                    error
                    for error in check_skill_brand_contract(root)
                    if f"brand layer is not linked from: {relative}" in error
                ],
            )

    def test_markdown_effective_extracts_evidence_in_document_order(self) -> None:
        cases = (
            ("backtick fence", "```sh\n[link](a.md)\n```\n[real](b.md)", ["[real](b.md)"], ["[link](a.md)"]),
            ("tilde fence", "~~~\n[link](a.md)\n~~~\n[real](b.md)", ["[real](b.md)"], ["[link](a.md)"]),
            ("tilde fence with info", "~~~text\n[link](a.md)\n~~~\n[real](b.md)", ["[real](b.md)"], ["[link](a.md)"]),
            (
                "list container indented fence",
                "1. step\n    ~~~\n    [link](a.md)\n    ~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "quote container fence",
                "> ~~~\n> [link](a.md)\n> ~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            ("unclosed fence swallows to end", "```\n[link](a.md)\n[real](b.md)", [], ["[link](a.md)", "[real](b.md)"]),
            (
                "shorter close does not end a longer fence",
                "~~~~\n[link](a.md)\n~~~\n[real](b.md)",
                [],
                ["[link](a.md)", "[real](b.md)"],
            ),
            (
                "backtick fence info with a backtick stays prose",
                "``` ```\n[real](b.md)\n```fake\n[fenced](a.md)\n",
                ["[real](b.md)"],
                ["[fenced](a.md)"],
            ),
            ("image syntax removed", "![alt](a.png) [real](b.md)", ["[real](b.md)"], ["![alt](a.png)"]),
            (
                "escaped bang keeps the clickable link",
                "\\![alt](a.md) [real](b.md)",
                ["![alt](a.md)", "[real](b.md)"],
                [],
            ),
            (
                "comment with a standalone tilde line",
                "<!--\n~~~\n-->\n[real](b.md)",
                ["[real](b.md)"],
                ["~~~"],
            ),
            ("inline code removed", "`[link](a.md)` [real](b.md)", ["[real](b.md)"], ["[link](a.md)"]),
            ("comment removed", "before <!-- [link](a.md) --> [real](b.md)", ["[real](b.md)"], ["[link](a.md)"]),
            (
                "list first line fence",
                "- ~~~\n  [link](a.md)\n  ~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "list first line fence with info",
                "- ~~~text\n  [link](a.md)\n  ~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "shallow line exits the list fence",
                "- ~~~\n[link](a.md)\n[real](b.md)",
                ["[link](a.md)", "[real](b.md)"],
                [],
            ),
            (
                "tight quote fence opens and closes",
                ">~~~\n> [link](a.md)\n> ~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "quote fence exits on shallower container",
                ">~~~\n[link](a.md)\n[real](b.md)",
                ["[link](a.md)", "[real](b.md)"],
                [],
            ),
            (
                "inline code hides comment markers",
                "`<!--` [real](b.md)",
                ["[real](b.md)"],
                [],
            ),
            (
                "fence beats same line comment opener",
                "~~~ <!--\n[link](a.md)\n~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)", "<!--"],
            ),
            (
                "comment swallows fence marker then releases links",
                "<!--\n~~~\n-->\n[link](missing.md)",
                ["[link](missing.md)"],
                [],
            ),
            (
                "indented top fence swallows shallow body",
                " ~~~\n[link](a.md)\n~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "indented code block does not open a fence",
                "    ~~~\n\nprose\n~~~\n[link](hidden.md)\n~~~\n[real](b.md)",
                ["[real](b.md)", "prose"],
                ["[link](hidden.md)"],
            ),
            (
                "one space list marker opens a container fence",
                " - ~~~\n ~~~\n[link](a.md)\n[real](b.md)",
                [],
                ["[link](a.md)", "[real](b.md)"],
            ),
            (
                "one space list marker fence swallows its indented entry",
                " - ~~~\n   - [link](a.md)\n - ~~~\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "one space list marker fence releases a dedented entry line",
                " - ~~~\n - [link](a.md)\n - ~~~\n[real](b.md)",
                ["[link](a.md)", "[real](b.md)"],
                [],
            ),
            (
                "block comment swallows the rest of its line",
                "<!-- ` --> [link](missing.md) `",
                [],
                ["[link](missing.md)"],
            ),
            (
                "block comment close releases the next line",
                "<!-- hidden --> - [link](a.md)\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "multi-line block comment consumes its closing line tail",
                "<!--\n[link](a.md)\n--> trailing [also](x.md)\n[real](b.md)",
                ["[real](b.md)"],
                ["[link](a.md)", "trailing", "[also](x.md)"],
            ),
            (
                "inline comment inside a paragraph releases the rest of the line",
                "before <!-- note --> - [link](a.md) after [real](b.md)",
                ["[link](a.md)", "[real](b.md)"],
                ["<!-- note -->"],
            ),
            (
                "cross-line inline comment close releases its line tail",
                "before <!-- note\nstill hidden --> [link](a.md) [real](b.md)",
                ["[link](a.md)", "[real](b.md)"],
                ["still hidden"],
            ),
            (
                "fence interrupts an open inline comment",
                "shown <!-- note\n~~~\n--> [link](a.md)\n~~~\n[real](b.md)",
                ["shown", "[real](b.md)"],
                ["[link](a.md)"],
            ),
            (
                "blank line ends an open inline comment",
                "shown <!-- note\n\n[real](b.md)",
                ["[real](b.md)"],
                ["<!-- note"],
            ),
        )
        for label, body, kept, removed in cases:
            with self.subTest(label=label):
                effective = check_repository._markdown_effective(body)
                for fragment in kept:
                    self.assertIn(fragment, effective)
                for fragment in removed:
                    self.assertNotIn(fragment, effective)

    def test_image_brand_link_does_not_satisfy_the_link_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            skill.write_text(
                text.replace(link, "![Azhou interaction layer](references/brand-layer.md)", 1),
                encoding="utf-8",
            )
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_unclosed_fence_hides_the_brand_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy_skill_brand_surfaces(root)
            relative = "skills/super-brainstorming/SKILL.md"
            skill = root / relative
            link = "[Azhou interaction layer](references/brand-layer.md)"
            text = skill.read_text(encoding="utf-8")
            self.assertIn(link, text)
            prose = text.replace(link, "the interaction layer reference", 1)
            skill.write_text(prose + "\n```\n" + link + "\n", encoding="utf-8")
            self.assertTrue(
                any(f"brand layer is not linked from: {relative}" in error for error in check_skill_brand_contract(root))
            )

    def test_pr_template_must_keep_experience_review_entry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            template.write_text("## Evidence\n- Test results\n", encoding="utf-8")
            self.assertTrue(any("experience review" in error.lower() for error in check_required(root)))

    def test_pr_template_entry_inside_html_comment_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(original.replace(entry, "<!--\n" + entry + "\n-->", 1), encoding="utf-8")
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_inside_tilde_fence_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(original.replace(entry, "~~~\n" + entry + "\n~~~", 1), encoding="utf-8")
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_inside_indented_tilde_fence_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, "    ~~~\n    " + entry + "\n    ~~~", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_inside_one_space_indented_tilde_fence_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, " ~~~\n" + entry + "\n~~~", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_inside_indented_code_before_real_fence_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, "    ~~~\n\nprose\n~~~\n" + entry + "\n~~~", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_inside_one_space_list_marker_fence_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, " - ~~~\n   " + entry + "\n - ~~~", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_after_block_comment_close_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, "<!-- ` --> " + entry + " `", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_after_inline_comment_close_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(
                    entry,
                    "- [Experience review](docs/principles.md#上线前体验复核) <!-- inline note --> keeps rendering",
                    1,
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                [], [error for error in check_required(root) if "Experience review entry" in error]
            )

    def test_pr_template_entry_inside_fence_after_unclosed_inline_comment_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            line = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核) for user-visible website, Skill, or CLI changes:"
            )
            self.assertIn(line, original)
            template.write_text(
                original.replace(line, "\nshown <!-- note\n~~~\n--> " + line + "\n~~~", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_entry_as_image_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, "- ![Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核)", 1),
                encoding="utf-8",
            )
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_experience_review_link_must_target_the_principles_section(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            target = "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
            self.assertIn(target, original)
            template.write_text(original.replace(target, "https://example.com/experience-review", 1), encoding="utf-8")
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_link_with_same_path_on_a_different_domain_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            target = "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
            self.assertIn(target, original)
            mirror = "https://example.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
            template.write_text(original.replace(target, mirror, 1), encoding="utf-8")
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_link_over_http_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            target = "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
            self.assertIn(target, original)
            insecure = "http://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
            template.write_text(original.replace(target, insecure, 1), encoding="utf-8")
            self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_link_with_path_traversal_fails(self) -> None:
        for traversal in (
            "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/../../../evil/docs/principles.md#上线前体验复核",
            "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/%2e%2e/%2e%2e/%2e%2e/evil/docs/principles.md#上线前体验复核",
            "https://github.com/other//../TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核",
        ):
            with self.subTest(traversal=traversal):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    template = root / ".github/PULL_REQUEST_TEMPLATE.md"
                    template.parent.mkdir(parents=True)
                    original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
                    target = "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
                    self.assertIn(target, original)
                    template.write_text(original.replace(target, traversal, 1), encoding="utf-8")
                    self.assertTrue(any("Experience review entry" in error for error in check_required(root)))

    def test_pr_template_link_with_dot_segments_passes_after_normalization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            target = "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md#上线前体验复核"
            self.assertIn(target, original)
            dotted = "https://github.com/TeFuirnever/azhou-ai-hub/blob/main/x/../docs/principles.md#上线前体验复核"
            template.write_text(original.replace(target, dotted, 1), encoding="utf-8")
            self.assertEqual(
                [], [error for error in check_required(root) if "Experience review entry" in error]
            )

    def test_pr_template_relative_principles_link_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            original = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
            entry = (
                "- [Experience review](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/"
                "docs/principles.md#上线前体验复核)"
            )
            self.assertIn(entry, original)
            template.write_text(
                original.replace(entry, "- [Experience review](docs/principles.md#上线前体验复核)", 1),
                encoding="utf-8",
            )
            self.assertEqual(
                [], [error for error in check_required(root) if "Experience review entry" in error]
            )

    def test_url_path_normalization_follows_remove_dot_segments(self) -> None:
        cases = (
            ("/a//../b/", "/a/b/"),
            ("/other//../TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md", "/other/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md"),
            ("/TeFuirnever/azhou-ai-hub/blob/main/../../evil/docs/principles.md", "/TeFuirnever/azhou-ai-hub/evil/docs/principles.md"),
            ("/TeFuirnever/azhou-ai-hub/blob/main/x/../docs/principles.md", "/TeFuirnever/azhou-ai-hub/blob/main/docs/principles.md"),
            ("docs/./principles.md", "docs/principles.md"),
            ("../docs/principles.md", "docs/principles.md"),
            ("../other/../docs/principles.md", "docs/principles.md"),
            ("/x/../..", "/"),
            ("/", "/"),
            (".", "."),
            ("..", "."),
            ("", "."),
        )
        for path, expected in cases:
            with self.subTest(path=path):
                self.assertEqual(expected, check_repository._normalize_url_path(path))

    def test_pr_template_experience_review_link_to_the_principles_section_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / ".github/PULL_REQUEST_TEMPLATE.md"
            template.parent.mkdir(parents=True)
            template.write_text((ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(
                [], [error for error in check_required(root) if "Experience review entry" in error]
            )

    def test_missing_floor_missing_verify_and_missing_setup_for_js_script_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            no_floor = root / "skills" / "super-ask-azhou"
            (no_floor / "references").mkdir(parents=True)
            (no_floor / "references" / "setup.md").write_text("# Setup\nRun checks later.\n", encoding="utf-8")

            no_verify = root / "skills" / "super-azhou-info"
            (no_verify / "references").mkdir(parents=True)
            (no_verify / "references" / "setup.md").write_text("# Setup\nRequires Python 3.11 or newer.\n", encoding="utf-8")

            missing_setup = root / "skills" / "super-archify"
            (missing_setup / "scripts").mkdir(parents=True)
            (missing_setup / "SKILL.md").write_text("---\nname: super-archify\n---\n", encoding="utf-8")
            (missing_setup / "scripts" / "render.mjs").write_text("console.log('ok');\n", encoding="utf-8")

            errors = check_skill_setup_contract(root)
            self.assertIn(
                "skill setup reference missing runtime floor or dependency statement: skills/super-ask-azhou/references/setup.md",
                errors,
            )
            self.assertIn(
                "skill setup reference missing verification or smoke check guidance: skills/super-azhou-info/references/setup.md",
                errors,
            )
            self.assertIn(
                "skill with non-Python runtime scripts requires references/setup.md: skills/super-archify/SKILL.md",
                errors,
            )


if __name__ == "__main__":
    unittest.main()
