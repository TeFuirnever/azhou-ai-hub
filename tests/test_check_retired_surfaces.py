from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.check_retired_surfaces import (  # noqa: E402
    check_retired_surface_references,
    run_checks,
)


def write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class RetiredSurfaceReverseScanTest(unittest.TestCase):
    def test_repository_scans_clean_after_the_cut(self) -> None:
        self.assertEqual([], run_checks(ROOT))

    def test_retired_harness_paths_and_live_directions_cannot_return(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = write(root, "scripts/dsh_skill_discovery.py", "")
            preview = write(root, "packages/azhou-agent-inspector/examples/dsh/index.mjs", "")
            guide = write(root, "docs/install.md", "doctor --harness-project dsh .\nUse ~/.dsh/sessions/\n")
            provider = write(root, "docs/providers.md", "Use a DeepSeek model.\n")
            history = write(root, "evidence/old.md", "doctor --harness-project dsh .\n")
            self.assertEqual(
                [
                    "retired surface resurrected: scripts/dsh_skill_discovery.py",
                    "retired surface resurrected: packages/azhou-agent-inspector/examples/dsh/index.mjs",
                    "retired-surface reference: docs/install.md:1: DSH",
                    "retired-surface reference: docs/install.md:2: DSH",
                ],
                check_retired_surface_references([adapter, preview, guide, provider, history], root),
            )

    def test_retired_harness_guidance_is_distinct_from_history_and_models(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for text in (
                'doctor --harness-project "dsh" .',
                "Use dsh --profile web",
                "DeepSeek Harness Web 0.2.2-rc.5 is supported.",
                "[DSH preview](dsh/README.md)",
                "[project discovery](docs/foundations.md#deepseek-harness-web-project-skill-discovery)",
                "Query a native Skill catalog (codex, pi, or dsh)",
            ):
                with self.subTest(text=text):
                    guide = write(root, "docs/new.md", text)
                    self.assertTrue(check_retired_surface_references([guide], root))
            notice = write(root, "docs/exit.md", "DeepSeek Harness is retired. Uninstall the old DSH plugin. "
                           "DeepSeek models remain available. DSH Web is not supported.")
            self.assertEqual([], check_retired_surface_references([notice], root))

    def test_retired_grill_me_package_and_catalog_cannot_return(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = write(root, "skills/super-grill-me/SKILL.md", "")
            catalog = write(root, "docs/catalog.md", "Install super-grill-me.\n")
            history = write(root, "CHANGELOG.md", "Retired super-grill-me.\n")
            self.assertEqual(
                [
                    "retired surface resurrected: skills/super-grill-me/SKILL.md",
                    "retired-surface reference: docs/catalog.md:1: super-grill-me",
                ],
                check_retired_surface_references([package, catalog, history], root),
            )

    def test_retired_pdf_skill_cannot_return_but_generic_pdf_work_stays(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = write(root, "skills/super-pdf/scripts/new.py", "")
            guide = write(root, "docs/runbook.md", "Install super-pdf.\nSuper Pdf is available.\nRender and inspect the PDF.\n")
            history = write(root, "CHANGELOG.md", "Retired super-pdf.\n")
            self.assertEqual(
                [
                    "retired surface resurrected: skills/super-pdf/scripts/new.py",
                    "retired-surface reference: docs/runbook.md:1: super-pdf",
                    "retired-surface reference: docs/runbook.md:2: super-pdf",
                ],
                check_retired_surface_references([package, guide, history], root),
            )

    def test_azhou_pet_tooling_cannot_return_to_live_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tool = write(root, "packages/agent-skin/tools/manage-codex-pet.py", "")
            guide = write(root, "docs/pet-live.md", "Run tools/manage-codex-pet.py.\n")
            record = write(root, "evidence/old-pet.md", "Run tools/manage-codex-pet.py.\n")
            self.assertEqual(
                [
                    "retired surface resurrected: packages/agent-skin/tools/manage-codex-pet.py",
                    "retired-surface reference: docs/pet-live.md:1: Codex Pet tooling",
                ],
                check_retired_surface_references([tool, guide, record], root),
            )

    def test_kit_name_in_a_live_file_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            guide = write(root, "docs/new-guide.md", "Install agent-orchestration-kit first.\n")
            self.assertEqual(
                ["retired-surface reference: docs/new-guide.md:1: agent-orchestration-kit"],
                check_retired_surface_references([guide], root),
            )

    def test_deleted_hub_adapter_surfaces_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = write(
                root,
                "scripts/new_router_seam.py",
                "from scripts.integration_model_router import install\n"
                "verdict = kit_installer.pstack_coexistence\n"
                "# compound identifiers like load_pstack_coexistence are not the seam\n",
            )
            errors = check_retired_surface_references([script], root)
            self.assertIn(
                "retired-surface reference: scripts/new_router_seam.py:1: integration_model_router",
                errors,
            )
            self.assertIn(
                "retired-surface reference: scripts/new_router_seam.py:2: pstack_coexistence",
                errors,
            )

    def test_legacy_root_name_fails_but_frozen_identities_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            frozen = write(
                root,
                "scripts/new-check.mjs",
                "const owner = 'azhou.codex-startup-animation';\n"
                "const pet = 'codex-startup-animation/native-pet-v1';\n"
                "const upstream = 'panding999/codex-startup-animation';\n"
                "const origin = 'TeFuirnever/codex-startup-animation';\n",
            )
            self.assertEqual([], check_retired_surface_references([frozen], root))
            live = write(
                root,
                "docs/new-guide.md",
                "Build from the codex-startup-animation checkout.\n",
            )
            self.assertEqual(
                ["retired-surface reference: docs/new-guide.md:1: codex-startup-animation"],
                check_retired_surface_references([live], root),
            )

    def test_kit_prose_names_fail_in_live_docs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            guide = write(
                root,
                "docs/principles.md",
                "| Orchestrator Kit | token efficiency |\n"
                "Install the Agent Orchestration Kit first.\n"
                "Use the Codex model-routing integration.\n"
                "Register the Model-Router entry.\n"
                "pstack / Kit acceptance continues.\n"
                "Remove it with the Kit's own uninstaller.\n",
            )
            self.assertEqual(
                [
                    "retired-surface reference: docs/principles.md:1: Orchestration Kit",
                    "retired-surface reference: docs/principles.md:1: Kit",
                    "retired-surface reference: docs/principles.md:2: Orchestration Kit",
                    "retired-surface reference: docs/principles.md:2: Kit",
                    "retired-surface reference: docs/principles.md:3: model-router",
                    "retired-surface reference: docs/principles.md:4: model-router",
                    "retired-surface reference: docs/principles.md:5: Kit",
                    "retired-surface reference: docs/principles.md:6: Kit",
                ],
                check_retired_surface_references([guide], root),
            )

    def test_kit_tokens_avoid_living_and_generic_uses(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prose = write(
                root,
                "docs/new-guide.md",
                "MIT with retained Cursor Team Kit and thermos notices.\n"
                "Super Engineering Kit is a new plugin, not an old routing surface.\n"
                "Kit-owned files and cursor-team-kit stay compounds.\n"
                "The same text a model router sees.\n"
                "WebKit and SDKs are unrelated.\n",
            )
            self.assertEqual([], check_retired_surface_references([prose], root))
            bundle = write(root, "skills/demo/references/vendor/app.js", "const Kit = 1;\n")
            self.assertEqual([], check_retired_surface_references([bundle], root))
            script = write(root, "scripts/new_tool.py", "# wraps the Orchestration Kit\n")
            self.assertEqual(
                ["retired-surface reference: scripts/new_tool.py:1: Orchestration Kit"],
                check_retired_surface_references([script], root),
            )

    def test_kit_retirement_narrative_is_path_scoped(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            line = (
                "- **Agent Orchestration Kit (model router)** — never released; removed "
                "together with the model-router Hub entry: remove it with the Kit's own uninstaller.\n"
            )
            readme = write(root, "README.md", line)
            self.assertEqual([], check_retired_surface_references([readme], root))
            mirror = write(root, "docs/new-guide.md", line)
            self.assertTrue(check_retired_surface_references([mirror], root))

    def test_zcode_host_surface_tokens_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = write(
                root,
                "scripts/build-macos.sh",
                "swiftc Native/ZCodeSkinDriver.swift\n"
                "node tools/test-zcode-runtime.py\n"
                "open extension/hosts/zcode.mjs\n"
                "OWNER=azhou-zcode-startup\n"
                "cat docs/offline-acceptance-runbook.md\n",
            )
            errors = check_retired_surface_references([script], root)
            self.assertEqual(
                [
                    "retired-surface reference: scripts/build-macos.sh:1: ZCodeSkin",
                    "retired-surface reference: scripts/build-macos.sh:2: test-zcode-",
                    "retired-surface reference: scripts/build-macos.sh:3: hosts/zcode.mjs",
                    "retired-surface reference: scripts/build-macos.sh:4: azhou-zcode-startup",
                    "retired-surface reference: scripts/build-macos.sh:5: offline-acceptance-runbook",
                ],
                errors,
            )

    def test_retired_paths_fail_even_without_content_references(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            kit = write(root, "packages/agent-orchestration-kit/UPSTREAM.md", "restored\n")
            legacy = write(root, "packages/codex-startup-animation/README.md", "restored\n")
            adapter = write(root, "packages/agent-skin/extension/hosts/zcode.mjs", "export {}\n")
            driver = write(root, "packages/agent-skin/Native/ZCodeSkinRuntime.swift", "// back\n")
            errors = check_retired_surface_references([kit, legacy, adapter, driver], root)
            self.assertEqual(
                [
                    "retired surface resurrected: packages/agent-orchestration-kit/UPSTREAM.md",
                    "retired surface resurrected: packages/codex-startup-animation/README.md",
                    "retired surface resurrected: packages/agent-skin/extension/hosts/zcode.mjs",
                    "retired surface resurrected: packages/agent-skin/Native/ZCodeSkinRuntime.swift",
                ],
                errors,
            )

    def test_historical_record_surfaces_pass(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipts = [
                write(root, "evidence/old.md", "ZCodeSkinDriver and agent-orchestration-kit\n"),
                write(
                    root,
                    "evidence/old.md",
                    "hosts/zcode.mjs and codex-startup-animation\n",
                ),
                write(root, "docs/decisions/old.md", "agent-orchestration-kit removed\n"),
                write(root, "docs/design/old/plan.md", "codex-startup-animation plan\n"),
                write(root, "docs/research/old.md", "zcode-adapter study\n"),
                write(root, "docs/specs/old.md", "test-zcode- spec\n"),
                write(root, "CHANGELOG.md", "- Removed agent-orchestration-kit.\n"),
            ]
            self.assertEqual([], check_retired_surface_references(receipts, root))

    def test_retired_skin_runtime_and_adapter_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("packages/agent-skin/extension.mjs", "scripts/integration_startup_animation.py"):
                with self.subTest(name=name):
                    self.assertEqual(
                        [f"retired surface resurrected: {name}"],
                        check_retired_surface_references([write(root, name, "")], root),
                    )

    def test_frozen_narrative_fragment_is_path_scoped(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = write(
                root,
                "README.md",
                "- **Legacy `codex-startup-animation` package** — last version `0.7.1/build 8`.\n",
            )
            self.assertEqual([], check_retired_surface_references([readme], root))
            readme.write_text(
                readme.read_text(encoding="utf-8")
                + "Rebuild it from codex-startup-animation locally.\n",
                encoding="utf-8",
            )
            self.assertEqual(
                ["retired-surface reference: README.md:2: codex-startup-animation"],
                check_retired_surface_references([readme], root),
            )
            mirror = write(
                root,
                "docs/new-guide.md",
                "- **Legacy `codex-startup-animation` package** — copy below.\n",
            )
            self.assertTrue(check_retired_surface_references([mirror], root))

    def test_gate_definition_paths_only_excuse_themselves(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = (ROOT / "scripts/check_retired_surfaces.py").read_text(encoding="utf-8")
            self_path = write(root, "scripts/check_retired_surfaces.py", definition)
            self.assertEqual([], check_retired_surface_references([self_path], root))
            elsewhere = write(root, "docs/gate-dump.md", definition)
            errors = check_retired_surface_references([elsewhere], root)
            self.assertTrue(any("agent-orchestration-kit" in error for error in errors))

    def test_binary_files_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            blob = root / "assets" / "snapshot.bin"
            blob.parent.mkdir(parents=True)
            blob.write_bytes(b"agent-orchestration-kit\x00codex-startup-animation\x00")
            self.assertEqual([], check_retired_surface_references([blob], root))


if __name__ == "__main__":
    unittest.main()
