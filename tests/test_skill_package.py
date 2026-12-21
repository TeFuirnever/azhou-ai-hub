from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from scripts.check_repository import BOOK_SKILL_PATHS, INVOCATION_CLASSES


ROOT = Path(__file__).parents[1]
SKILL_DIR = ROOT / "skills" / "super-repo-pedant"
SKILL = SKILL_DIR / "SKILL.md"
AZHOU_SKILL_NAMES = (
    "super-azhou-doctor",
    "super-azhou-info",
    "super-azhou-setup",
    "super-azhou-verify",
)
TASK_SKILL_NAMES = ("super-eli5",)
SKILL_DIRS = (
    SKILL_DIR,
    ROOT / "skills" / "super-excalidraw-diagram",
    *(ROOT / "skills" / name for name in AZHOU_SKILL_NAMES),
    *(ROOT / "skills" / name for name in TASK_SKILL_NAMES),
    ROOT / "skills" / "super-ask-azhou",
    ROOT / "skills" / "super-arch-doc",
    ROOT / "skills" / "super-archify",
    ROOT / "skills" / "super-lavish",
    ROOT / "skills" / "super-imagegen",
    ROOT / "skills" / "super-i-have-adhd",
    ROOT / "skills" / "super-gh-axi",
    ROOT / "skills" / "super-session-insights",
    ROOT / "skills" / "super-asd-ste100",
    ROOT / "skills" / "super-rederive",
    ROOT / "skills" / "super-margin-sieve",
    ROOT / "skills" / "super-agent-cast",
    ROOT / "skills" / "super-makers-mark",
    ROOT / "skills" / "super-sounding-line",
    ROOT / "skills" / "super-ink-scale",
    ROOT / "skills" / "super-diagram-design",
    ROOT / "skills" / "super-frontend-design",
    ROOT / "skills" / "super-brainstorming",
)
PACKAGE_COUNT_WORDS = {
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "十六": 16,
    "十七": 17,
    "十八": 18,
    "十九": 19,
    "二十": 20,
    "二十一": 21,
}


class SkillPackageTest(unittest.TestCase):
    def test_frontmatter_and_folder_name_match(self) -> None:
        for package in SKILL_DIRS:
            text = (package / "SKILL.md").read_text(encoding="utf-8")
            match = re.match(r"^---\n(?P<frontmatter>.*?)\n---\n", text, re.DOTALL)
            self.assertIsNotNone(match)
            frontmatter = match.group("frontmatter")
            name = re.search(r"^name:\s*([^\n]+)$", frontmatter, re.MULTILINE)
            description = re.search(r"^description:\s*([^\n]+)$", frontmatter, re.MULTILINE)
            self.assertIsNotNone(name)
            self.assertIsNotNone(description)
            self.assertEqual(package.name, name.group(1).strip())
            self.assertLessEqual(len(description.group(1).strip()), 1024)
            self.assertRegex(name.group(1).strip(), r"^[a-z0-9-]+$")
            keys = {line.split(":", 1)[0] for line in frontmatter.splitlines()}
            self.assertEqual({"name", "description"}, keys - {"invocation"})
            invocation = re.search(r"^invocation:\s*([^\n]+)$", frontmatter, re.MULTILINE)
            if invocation is not None:
                self.assertIn(invocation.group(1).strip(), INVOCATION_CLASSES)

    def test_skill_links_resolve(self) -> None:
        for package in SKILL_DIRS:
            text = (package / "SKILL.md").read_text(encoding="utf-8")
            links = re.findall(r"\[[^]]+\]\(([^)]+)\)", text)
            relative_links = [value for value in links if "://" not in value and not value.startswith("#")]
            self.assertTrue(relative_links)
            for value in relative_links:
                target = value.split("#", 1)[0]
                self.assertTrue((package / target).exists(), f"{package.name}: {value}")

    def test_no_scaffold_placeholders(self) -> None:
        text_suffixes = {".md", ".py", ".mjs", ".json", ".toml", ".yaml", ".yml", ".html"}
        for package in SKILL_DIRS:
            for path in package.rglob("*"):
                if (
                    not path.is_file()
                    or path.suffix not in text_suffixes
                    or {"node_modules", ".venv"} & set(path.parts)
                ):
                    continue
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("[TODO", text, str(path))
                self.assertNotIn("TODO:", text, str(path))

    def test_repo_pedant_is_the_only_current_package_name(self) -> None:
        legacy = ROOT / "skills" / "tidy"
        self.assertFalse(any(path.is_file() for path in legacy.rglob("*")) if legacy.exists() else False)
        self.assertTrue((SKILL_DIR / "scripts" / "collect_agent_history.py").exists())
        self.assertTrue((SKILL_DIR / "scripts" / "validate_evidence_bundle.py").exists())
        self.assertTrue((SKILL_DIR / "scripts" / "inventory_knowledge.py").exists())
        self.assertTrue((SKILL_DIR / "scripts" / "closeout_hook.py").exists())
        self.assertTrue((SKILL_DIR / "scripts" / "manage_evolution.py").exists())
        self.assertTrue((SKILL_DIR / "scripts" / "validate_execution_protocol.py").exists())

    def test_runtime_packages_are_harness_neutral(self) -> None:
        for package in SKILL_DIRS:
            self.assertFalse((package / "agents" / "openai.yaml").exists())
            self.assertFalse((package / "benchmarks").exists())

    def test_azhou_skills_are_independently_installable_packages(self) -> None:
        for name in AZHOU_SKILL_NAMES:
            package = ROOT / "skills" / name
            self.assertTrue((package / "SKILL.md").is_file(), name)
            self.assertTrue((package / "references" / "setup.md").is_file(), name)

    def test_public_readmes_expose_the_foundation_skill_contract(self) -> None:
        command_map = {
            "super-azhou-info": ("info", "version"),
            "super-azhou-doctor": ("doctor",),
            "super-azhou-setup": ("setup", "repair", "migrate", "uninstall"),
            "super-azhou-verify": ("verify",),
        }
        readmes = {
            "English": (ROOT / "README.md").read_text(encoding="utf-8"),
            "Chinese": (ROOT / "README.zh-CN.md").read_text(encoding="utf-8"),
        }

        for language, text in readmes.items():
            lines = text.splitlines()
            self.assertIn("docs/installation.md#package-manager-install", text, language)
            self.assertIn("docs/installation.md#checkout-assisted-setup", text, language)
            for skill, commands in command_map.items():
                mapping = next((line for line in lines if line.startswith(f"| `{skill}` |")), "")
                self.assertTrue(mapping, f"{language}: {skill} CLI mapping")
                for command in commands:
                    self.assertIn(f"`{command}`", mapping, f"{language}: {skill} -> {command}")

        self.assertNotRegex(readmes["English"], r"\b\d+ deterministic tests\b")
        self.assertIn("complete deterministic test suite", readmes["English"])
        self.assertNotIn("Evidence today", readmes["English"])
        self.assertIn("Verification basis", readmes["English"])
        self.assertNotRegex(readmes["Chinese"], r"\b\d+ 项确定性测试\b")
        self.assertIn("完整确定性测试套件", readmes["Chinese"])
        self.assertNotIn("当前证据", readmes["Chinese"])
        self.assertIn("验证依据", readmes["Chinese"])

    def test_public_release_contract_stays_unpublished(self) -> None:
        english = (ROOT / "README.md").read_text(encoding="utf-8")
        chinese = (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

        self.assertNotIn("## Install in 30 seconds", english)
        self.assertNotIn("## 30 秒安装", chinese)
        self.assertNotIn("compare/v0.1.0...HEAD", changelog)
        self.assertNotIn("releases/tag/v0.1.0", changelog)
        self.assertRegex(changelog.lower(), r"draft|unpublished")

    def test_public_support_contract_separates_package_and_host_evidence(self) -> None:
        support = "\n".join(
            (ROOT / relative).read_text(encoding="utf-8").lower()
            for relative in (
                "docs/support-matrix.md",
                "docs/integrations.md",
                "docs/skill-standard.md",
            )
        )

        shipped = tuple(sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md")))
        self.assertEqual(tuple(sorted(path.name for path in SKILL_DIRS)), shipped)
        claim_families = (
            r"\b([a-z]+|\d+) canonical packages\b",
            r"\bhas ([a-z]+|\d+) packages\b",
            r"\b([a-z]+|\d+)-package catalog\b",
            r"\b([a-z]+|\d+) canonical skills\b",
            r"全部\s*([0-9一二三四五六七八九十百]+)\s*个\s*canonical\s+skills?\b",
        )
        counts = set()
        for pattern in claim_families:
            tokens = re.findall(pattern, support)
            self.assertTrue(tokens, pattern)
            counts.update(
                int(token) if token.isdigit() else PACKAGE_COUNT_WORDS[token] for token in tokens
            )
        self.assertEqual({len(shipped)}, counts)
        for pattern, relative in (
            (r"\b([a-z]+|\d+) installable packages\b", "README.md"),
            (r"([0-9一二三四五六七八九十百]+)\s*个可安装包", "README.zh-CN.md"),
        ):
            tokens = re.findall(pattern, (ROOT / relative).read_text(encoding="utf-8").lower())
            self.assertTrue(tokens, pattern)
            self.assertEqual(
                {len(shipped)},
                {
                    int(token) if token.isdigit() else PACKAGE_COUNT_WORDS[token]
                    for token in tokens
                },
            )
        self.assertIn("package availability", support)
        self.assertIn("host integration", support)
        self.assertIn("discovery/invocation", support)

    def test_public_install_examples_and_catalog_match_the_shipped_tree(self) -> None:
        shipped = sorted(path.parent.name for path in ROOT.glob("skills/*/SKILL.md"))
        installable = set(shipped) | {
            Path(relative).parent.name for relative in BOOK_SKILL_PATHS if (ROOT / relative).is_file()
        }
        excalidraw = "SKILLS_DOWNLOAD_MAX_BYTES=40000000 SKILLS_EXTRACT_MAX_BYTES=40000000 "
        repo_examples = {
            "docs/installation.md": [
                ("", "super-ask-azhou", ""), ("", "refactoring", ""),
                ("", "super-archify", ""), (excalidraw, "super-excalidraw-diagram", ""),
            ],
            "README.md": [("", "super-ask-azhou", ""), ("", "refactoring", "")],
            "README.zh-CN.md": [("", "super-ask-azhou", ""), ("", "refactoring", "")],
            "skills/super-azhou-setup/references/setup.md": [("", "super-ask-azhou", "")],
        }
        install_guide = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
        agent_examples = re.findall(r"^[ \t]*npx skills@[^\n]+$", install_guide, re.MULTILINE)
        self.assertEqual(
            [
                "npx skills@1.11.0 add "
                "https://tefuirnever.github.io/azhou-ai-hub/downloads/<package-name>.tgz "
                "--agent codex --project --no-gitignore -y"
            ],
            [line.strip() for line in agent_examples],
        )
        other_source = re.compile(
            r"^[ \t]*(?:SKILLS_[A-Z_]+=\d+ )*npx skills add (?!https://tefuirnever\.github\.io/azhou-ai-hub/downloads/)",
            re.MULTILINE,
        )
        for relative, expected in repo_examples.items():
            text = (ROOT / relative).read_text(encoding="utf-8")
            commands = re.findall(
                r"^[ \t]*((?:SKILLS_[A-Z_]+=\d+ )*)npx skills add https://tefuirnever\.github\.io/azhou-ai-hub/downloads/"
                r"([a-z0-9<>-]+)\.tgz --agent codex( -y)?$",
                text, re.MULTILINE,
            )
            self.assertEqual(expected, commands, relative)
            self.assertNotRegex(text, other_source, relative)
            self.assertLessEqual({name for _, name, _ in commands} - {"<package-name>"}, installable, relative)
        for relative in ("README.md", "README.zh-CN.md"):
            text = (ROOT / relative).read_text(encoding="utf-8")
            rows = re.findall(
                r"^\| \[[^]]+\]\(skills/([a-z0-9-]+)/SKILL\.md\)", text, re.MULTILINE
            )
            self.assertEqual(shipped, sorted(rows), relative)

    def test_public_provenance_contract_stays_reproducible(self) -> None:
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        provenance = (
            ROOT / "skills" / "super-excalidraw-diagram" / "references" / "provenance.md"
        ).read_text(encoding="utf-8")
        diagram_types = (
            ROOT / "skills" / "super-excalidraw-diagram" / "references" / "diagram-types.md"
        ).read_text(encoding="utf-8")
        github_license_path = ROOT / "LICENSES" / "GitHub-Awesome-Copilot-MIT.txt"

        self.assertNotIn("\\`", notices)
        self.assertNotIn("\\`", provenance)
        self.assertIn("selected comparison baseline", provenance)
        self.assertIn("exact historical import commit was not recorded", provenance)
        self.assertIn("github/awesome-copilot", diagram_types)
        self.assertTrue(github_license_path.is_file())
        github_license = github_license_path.read_text(encoding="utf-8")
        self.assertIn("Copyright GitHub, Inc.", github_license)
        self.assertIn("GitHub-Awesome-Copilot-MIT.txt", notices)
        self.assertIn("GitHub-Awesome-Copilot-MIT.txt", provenance)

    def test_research_notes_use_portable_source_coordinates(self) -> None:
        for path in (
            ROOT / "docs" / "research" / "azhou-skill-portability.md",
            ROOT / "docs" / "research" / "oh-my-claudecode-foundation-capabilities.md",
        ):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("/Users/", text, str(path))

    def test_active_entry_docs_do_not_make_unverified_duration_claims(self) -> None:
        for path in (
            ROOT / "README.md",
            ROOT / "README.zh-CN.md",
            ROOT / "docs" / "README.md",
        ):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"\b(?:30|60) seconds\b|(?:30|60) 秒", str(path))

    def test_azhou_setup_optional_support_is_link_only_and_bounded(self) -> None:
        skill = (ROOT / "skills" / "super-azhou-setup" / "SKILL.md").read_text(encoding="utf-8")
        cli = (ROOT / "scripts" / "azhou_hub.py").read_text(encoding="utf-8")

        self.assertIn("optional_support", skill)
        self.assertIn("https://github.com/TeFuirnever/azhou-ai-hub", skill)
        for boundary in (
            "mode is `setup`",
            "`--apply` succeeded",
            "at least one skill was newly installed",
            "dry-run",
            "repair",
            "migrate",
            "uninstall",
            "non-interactive",
        ):
            self.assertIn(boundary, skill)
        self.assertIn("must not replace `next_action`", skill)
        self.assertIn("Do not probe GitHub authentication", skill)
        self.assertNotIn("/user/starred/", skill)
        self.assertNotIn("github.com/TeFuirnever/azhou-ai-hub", cli)
        self.assertNotIn("/user/starred/", cli)
    def test_repo_pedant_brand_layer_covers_the_interactive_lifecycle(self) -> None:
        skill = SKILL.read_text(encoding="utf-8")
        brand = (SKILL_DIR / "references" / "brand-layer.md").read_text(encoding="utf-8")
        hook = (SKILL_DIR / "scripts" / "closeout_hook.py").read_text(encoding="utf-8")
        anchors = (
            "🦊 阿舟 · Super Repo Pedant 启动",
            "🧭 范围锁定",
            "🗂️ 清单完成",
            "🕸️ 影响确认",
            "🧹 同步完成",
            "✅ 验证通过",
            "❌ 验证失败",
            "🔒 阿舟暂停这一项",
            "🟡 阿舟提醒",
            "🧠 阿舟记忆检查",
        )
        for anchor in anchors:
            self.assertIn(anchor, brand)
        self.assertIn("[brand-layer.md](references/brand-layer.md)", skill)
        self.assertIn("## 🦊 阿舟 · Super Repo Pedant receipt", skill)
        self.assertNotIn("## 🦊 阿舟 · Repo Pedant receipt", skill)
        self.assertNotIn("## 🦊 阿舟 · Repo-pedant receipt", skill)
        self.assertIn('REMINDER = "🟡 阿舟提醒 — ', hook)
        self.assertIn('PRECOMPACT_REMINDER = "🧠 阿舟记忆检查 — ', hook)

    def test_project_skill_standard_is_the_shared_authority(self) -> None:
        standard = (ROOT / "docs" / "skill-standard.md").read_text(encoding="utf-8")
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/skill-standard.md", agents)
        self.assertIn("docs/skill-standard.md", readme)
        for phrase in (
            "skills/<canonical-name>/",
            "agents/openai.yaml",
            "references/brand-layer.md",
            "至少 3 个独立 paired judges",
            "repo-pedant",
        ):
            self.assertIn(phrase, standard)

    def test_excalidraw_brand_and_evolution_cover_the_shared_lifecycle(self) -> None:
        package = ROOT / "skills" / "super-excalidraw-diagram"
        skill = (package / "SKILL.md").read_text(encoding="utf-8")
        brand = (package / "references" / "brand-layer.md").read_text(encoding="utf-8")
        history = (package / "references" / "history-evolution.md").read_text(encoding="utf-8")
        evolution = (package / "references" / "evolution-contract.md").read_text(encoding="utf-8")
        for anchor in (
            "🦊 阿舟 · Excalidraw Diagram 启动",
            "🧭 需求锁定",
            "🔎 事实确认",
            "✏️ 场景生成",
            "🧪 审核第 n 轮",
            "📦 交付完成",
            "✅ 验证通过",
            "❌ 验证失败",
            "🔒 阿舟暂停这一项",
        ):
            self.assertIn(anchor, brand)
        self.assertIn("super-excalidraw-diagram.receipt.v1", brand)
        self.assertIn("(references/brand-layer.md)", skill)
        for runtime in ("Codex", "Claude", "zcode"):
            self.assertIn(runtime, history)
        self.assertIn("至少 3 个独立 paired judges", evolution)
        self.assertIn("exact diff", evolution)
        self.assertIn("不能写 live", evolution)

    def test_excalidraw_uses_one_canonical_public_motto(self) -> None:
        package = ROOT / "skills" / "super-excalidraw-diagram"
        skill = (package / "SKILL.md").read_text(encoding="utf-8")
        brand = (package / "references" / "brand-layer.md").read_text(encoding="utf-8")
        motto = "先让结构讲清关系，再让文字补充证据。"

        self.assertIn(f"> ✏️ {motto}", skill)
        self.assertIn(f"- 口号：`{motto}`", brand)
        self.assertIn(f"> ✏️ {motto}", brand)
        self.assertNotIn("图要可编辑，也要把关系说清楚。", brand)

    def test_excalidraw_export_example_matches_locked_runtime_and_cli(self) -> None:
        package = ROOT / "skills" / "super-excalidraw-diagram"
        skill = (package / "SKILL.md").read_text(encoding="utf-8")
        exporter = (package / "scripts" / "export-official-svg.py").read_text(encoding="utf-8")
        self.assertIn('cd "$SKILL_DIR/references"', skill)
        self.assertIn('uv run python "$SKILL_DIR/scripts/export-official-svg.py"', skill)
        self.assertIn('uv run python "$SKILL_DIR/scripts/visual-check.py"', skill)
        self.assertNotRegex(skill, r"export-official-svg\.py[\s\\]+.*--output")
        self.assertIn('ap.add_argument("dst", type=Path', exporter)

    def test_public_markdown_links_resolve(self) -> None:
        for document in (
            ROOT / "AGENTS.md",
            ROOT / "CLAUDE.md",
            ROOT / "README.md",
            ROOT / "CONTRIBUTING.md",
            ROOT / "docs" / "skill-standard.md",
            ROOT / "docs" / "super-excalidraw-diagram.md",
            ROOT / "benchmarks" / "super-repo-pedant" / "README.md",
            ROOT / "benchmarks" / "super-excalidraw-diagram" / "README.md",
            ROOT / "benchmarks" / "super-excalidraw-diagram" / "ordinary-model-floor" / "README.md",
            ROOT / "evidence" / "README.md",
        ):
            text = document.read_text(encoding="utf-8")
            for value in re.findall(r"\[[^]]+\]\(([^)]+)\)", text):
                if "://" in value or value.startswith("#"):
                    continue
                target = value.split("#", 1)[0]
                self.assertTrue((document.parent / target).exists(), f"{document}: {value}")

    def test_public_json_artifacts_parse(self) -> None:
        paths = [
            SKILL_DIR / "assets" / "history-report.schema.json",
            SKILL_DIR / "assets" / "inventory.schema.json",
            SKILL_DIR / "assets" / "closeout-state.schema.json",
            SKILL_DIR / "assets" / "evolution-evaluation.schema.json",
            SKILL_DIR / "assets" / "evolution-signal.schema.json",
            SKILL_DIR / "assets" / "evolution-candidate.schema.json",
            SKILL_DIR / "assets" / "execution-protocol.schema.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "manifest.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "neat-freak-parity.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "regression-map.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "trigger-cases.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "history" / "baseline-2026-08-23.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "protocol" / "valid.execution.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "protocol" / "prior-drift.execution.json",
            ROOT / "benchmarks" / "super-repo-pedant" / "protocol" / "freeform-drift.execution.json",
            *(ROOT / "benchmarks" / "super-repo-pedant" / "cases").glob("*.case.json"),
            ROOT / "benchmarks" / "super-excalidraw-diagram" / "ordinary-model-floor" / "manifest.json",
            *(ROOT / "benchmarks" / "super-excalidraw-diagram" / "ordinary-model-floor" / "cases").glob("*.case.json"),
        ]
        for path in paths:
            self.assertIsInstance(json.loads(path.read_text(encoding="utf-8")), (list, dict))

    def test_evolution_signal_schema_matches_current_and_legacy_runtime_rules(self) -> None:
        schema = json.loads((SKILL_DIR / "assets" / "evolution-signal.schema.json").read_text(encoding="utf-8"))
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual("digests-only", schema["properties"]["privacy"]["const"])
        self.assertEqual("observation-only", schema["properties"]["authorization"]["const"])
        self.assertEqual(1, len(schema["allOf"]))
        self.assertNotIn("privacy", schema["required"])
        self.assertNotIn("authorization", schema["required"])

        requirements = {}
        for clause in schema["allOf"]:
            version = clause["if"]["properties"]["schema_version"]["const"]
            requirements[version] = set(clause["then"].get("required", []))
        self.assertEqual(["super-repo-pedant.evolution-signal.v1"], list(requirements))
        self.assertEqual(
            {"privacy", "authorization"},
            requirements["super-repo-pedant.evolution-signal.v1"],
        )


if __name__ == "__main__":
    unittest.main()
