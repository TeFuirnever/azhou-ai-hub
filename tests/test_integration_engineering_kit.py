from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import re
import runpy
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from scripts import engineering_kit_catalog as catalog
from scripts import engineering_kit_workflow_projection as workflows
from scripts import integration_common as common
from scripts import integration_engineering_kit as kit


PI_BABYSIT_DESCRIPTION = (
    "Inspect CI, mergeability, and review threads for one explicitly authorized GitHub pull request. "
    "Report status or run a bounded read-only watch; no fixes, reruns, pushes, or merges."
)


PI_ADAPTER_TRANCHE = {
    "create-verification-skill",
    "principle-build-the-lever",
    "principle-guard-the-context-window",
    "principle-never-block-on-the-human",
    "technical-writing",
}


class EngineeringKitTest(unittest.TestCase):
    def test_cli_build_matches_plan_and_native_layout_without_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            for host, activation, native, explicit in (
                ("codex", "explicit", 4, 6),
            ):
                with self.subTest(host=host):
                    output = Path(tmp) / host
                    cmd = [sys.executable, "scripts/azhou_hub.py", "integrations", kit.COMPONENT]

                    def run(*args):
                        return json.loads(subprocess.check_output(
                            [*cmd, *args, "--host", host], cwd=common.ROOT, text=True, encoding="utf-8",
                        ))

                    plan = run("plan")
                    self.assertFalse(output.exists())
                    self.assertEqual(run("build", "--output", str(output.absolute())),
                                     {**plan, "output": str(output.absolute())})
                    self.assertEqual(json.loads((output / "components.json").read_bytes()), plan)
                    self.assertEqual(plan["host"], host)
                    self.assertEqual(plan["activation"], {"hooks": False, "mcp": False, "project_roles": activation})
                    self.assertEqual(plan["adapter_sha256"], hashlib.sha256(Path(kit.__file__).read_bytes()).hexdigest())
                    inputs = {k: v for k, v in plan.items() if k not in {"status", "fingerprint"}}
                    self.assertEqual(plan["fingerprint"], common.plan_digest(inputs))
                    upstream_blast = kit._pstack(common.ROOT, "codex") / "skills/blast-radius/SKILL.md"
                    self.assertEqual((output / "skills/blast-radius/SKILL.md").read_bytes(), upstream_blast.read_bytes())
                    self.assertEqual(len(list((output / "agents").glob("*.md"))), native)
                    self.assertEqual(len(list((output / "project-roles/agents").glob("*.toml"))), explicit)
                    registrations = {".mcp.json", "mcp.json", "mcp_config.json", "hooks.json", "config.toml"}
                    self.assertFalse([p for p in output.rglob("*") if p.name.lower() in registrations])

    def test_plans_cover_all_reviewed_sources_and_bind_catalog_implementation(self):
        codex = kit.plan("codex", common.ROOT)
        pi = kit.plan("pi", common.ROOT)
        antigravity = kit.plan("antigravity", common.ROOT)
        for plan, count in ((codex, 79), (pi, 63), (antigravity, 52), (kit.plan("zcode", common.ROOT), 32)):
            with self.subTest(host=plan["host"]):
                receipt = plan["catalog"]
                rows = receipt["skills"]
                self.assertEqual(receipt["schema"], "azhou-hub.engineering-kit-catalog.v1")
                self.assertEqual(receipt["implementation_sha256"],
                                 hashlib.sha256(Path(catalog.__file__).read_bytes()).hexdigest())
                self.assertEqual(len(rows), 80)
                self.assertEqual(sum(row["derived_from"] is None for row in rows), 79)
                self.assertEqual(sum(row["gate"] == "packaged" for row in rows), count)
                self.assertEqual(len({row["id"] for row in rows}), len(rows))
                by_id = {row["id"]: row for row in rows}
                scanner = by_id["agent-compatibility/scan-agent-compatibility"]
                self.assertEqual(scanner["derived_from"], "agent-compatibility/check-agent-compatibility")
                self.assertEqual(scanner["gate"], {"codex": "not-projected", "zcode": "adapter-required"}.get(plan["host"], "packaged"))
                figure = by_id["pstack/figure-it-out"]
                trail = by_id["pstack/show-me-your-work"]
                if plan["host"] == "codex":
                    self.assertEqual(figure["gate"], "packaged")
                    self.assertEqual(figure["blocked_by"], [])
                    self.assertEqual(trail["gate"], "packaged")
                    self.assertEqual(trail["blocked_by"], [])
                else:
                    self.assertEqual(figure["gate"], "adapter-required")
                    self.assertEqual(figure["blocked_by"],
                                     ["pstack/poteto-mode", "pstack/show-me-your-work"])
                    self.assertEqual(trail["gate"], "independent-dispatch-required")
                    self.assertEqual(trail["blocked_by"], ["pstack/poteto-mode"])
                aliases = {row["id"]: row["native_name"] for row in rows}
                self.assertEqual(aliases["pstack/thermos"], "thermos")
                self.assertEqual(aliases["cursor-toolkit/thermos/thermos"], "cursor-toolkit-thermos")
        self.assertEqual(pi["workflow_projection_sha256"],
                         hashlib.sha256(Path(workflows.__file__).read_bytes()).hexdigest())
        pi_rows = {row["id"]: row for row in pi["catalog"]["skills"]}
        self.assertEqual(sum(row["gate"] == "adapter-required" for row in pi_rows.values()), 6)
        self.assertEqual(sum(row["gate"] == "independent-dispatch-required" for row in pi_rows.values()), 11)
        self.assertEqual(pi_rows["pstack/make-bot-ui"]["gate"], "adapter-required")
        no_prose = pi_rows["pstack/no-prose"]
        self.assertEqual(no_prose["gate"], "adapter-required")
        self.assertEqual(no_prose["hard_dependencies"], ["pstack/principle-encode-lessons-in-structure"])
        self.assertEqual(no_prose["missing_optional"], ["pstack/poteto-mode"])
        self.assertEqual(pi_rows["pstack/teach"]["blocked_by"], ["pstack/how"])
        self.assertEqual(pi_rows["pstack/architect"]["missing_optional"], ["pstack/arena"])
        self.assertEqual(pi_rows["pstack/blast-radius"]["blocked_by"], ["pstack/arena"])
        self.assertEqual(pi_rows["pstack/create-verification-skill"]["missing_optional"],
                         ["pstack/maintain-verification-skill"])
        self.assertEqual(pi_rows["pstack/typescript-best-practices"]["gate"], "packaged")
        self.assertIn("pstack/principle-type-system-discipline",
                      pi_rows["pstack/typescript-best-practices"]["hard_dependencies"])
        self.assertIn("pstack/benchmark-checklist",
                      pi_rows["pstack/principle-explain-the-number"]["hard_dependencies"])
        self.assertEqual(pi_rows["cursor-toolkit/cursor-team-kit/verify-this"]["optional_dependencies"],
                         ["cursor-toolkit/cursor-team-kit/control-cli",
                          "cursor-toolkit/cursor-team-kit/control-ui"])

    def test_planning_gate_cannot_bypass_mandatory_mode_and_review_trail(self):
        def force_figure(entries):
            return tuple(catalog.Projection(item.id, item.native_name, catalog.Gate.PACKAGED)
                         if item.id.name == "figure-it-out" else item
                         for item in catalog.pi_projections(entries))

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            with patch.object(kit.PiKit, "project_skills", staticmethod(force_figure)):
                result = kit.build("pi", output, common.ROOT)
            rows = {row["id"]: row for row in result["catalog"]["skills"]}
            figure = rows["pstack/figure-it-out"]
            self.assertEqual(figure["gate"], "dependency-required")
            self.assertEqual(figure["blocked_by"],
                             ["pstack/poteto-mode", "pstack/show-me-your-work"])
            self.assertEqual(rows["pstack/show-me-your-work"]["gate"],
                             "independent-dispatch-required")
            self.assertEqual(rows["pstack/show-me-your-work"]["blocked_by"], ["pstack/poteto-mode"])
            self.assertIn("pstack/arena", figure["missing_optional"])
            self.assertIn("pstack/show-me-your-work", rows["pstack/poteto-mode"]["missing_optional"])
            self.assertFalse((output / "skills/figure-it-out").exists())
            help_text = (output / "skills/poteto-help/SKILL.md").read_bytes()
            self.assertNotIn(b"/skill:figure-it-out", help_text)
            self.assertNotIn(b"../figure-it-out/SKILL.md", help_text)
            self.assertEqual(len(list(output.glob("skills/*/SKILL.md"))), 63)

    def test_no_prose_prerequisites_distinguish_enforcement_from_conditional_eval(self):
        source = (kit._pstack(common.ROOT, "skills-root") / "skills/no-prose/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Apply the **principle-encode-lessons-in-structure** skill before ablating any prose.", source)
        self.assertIn("If zero prose survives Step 2", source)
        self.assertIn("Follow the [Eval playbook](../poteto-mode/playbooks/eval.md) of the **poteto-mode** skill", source)
        names = [path.name for path in (kit._pstack(common.ROOT, "skills-root") / "skills").iterdir()]
        entries = catalog.inventory(names, kit.toolkit.SELECTION, kit.compatibility.SKILL)
        projections = catalog.pi_projections(entries)
        identity = catalog.SkillId("pstack", "", "no-prose")
        principle = catalog.SkillId("pstack", "", "principle-encode-lessons-in-structure")
        mode = catalog.SkillId("pstack", "", "poteto-mode")
        by_id = {row.entry.id: row for row in catalog.resolve(entries, projections)}
        self.assertEqual(by_id[identity].entry.hard_dependencies, (principle,))
        self.assertEqual(by_id[identity].entry.optional_dependencies, (mode,))
        self.assertEqual(by_id[identity].gate, catalog.Gate.ADAPTER_REQUIRED)
        self.assertEqual(by_id[identity].blocked_by, ())
        self.assertEqual(by_id[identity].missing_optional, (mode,))

        def candidate(with_principle):
            return tuple(catalog.Projection(item.id, item.native_name,
                         catalog.Gate.PACKAGED if item.id == identity else
                         catalog.Gate.ADAPTER_REQUIRED if item.id == principle and not with_principle else item.gate)
                         for item in projections)

        for with_principle, gate, blocked in (
            (True, catalog.Gate.PACKAGED, ()),
            (False, catalog.Gate.DEPENDENCY_REQUIRED, (principle,)),
        ):
            rows = {row.entry.id: row for row in catalog.resolve(entries, candidate(with_principle))}
            self.assertEqual(rows[identity].gate, gate)
            self.assertEqual(rows[identity].blocked_by, blocked)
            self.assertEqual(rows[identity].missing_optional, (mode,))
            self.assertEqual(rows[mode].gate, catalog.Gate.ADAPTER_REQUIRED)

    def test_source_inventory_change_is_not_silently_projected(self):
        names = [path.name for path in (kit._pstack(common.ROOT, "skills-root") / "skills").iterdir()]
        with self.assertRaisesRegex(catalog.CatalogError, "inventory changed.*unreviewed"):
            catalog.inventory([*names, "unreviewed"], kit.toolkit.SELECTION, kit.compatibility.SKILL)
        with self.assertRaisesRegex(catalog.CatalogError, "inventory changed.*arena"):
            catalog.inventory([name for name in names if name != "arena"],
                              kit.toolkit.SELECTION, kit.compatibility.SKILL)

    def test_unexpected_built_skill_cleans_only_candidate_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            preserved = Path(tmp) / "unrelated.txt"
            preserved.write_text("unchanged")
            populate = kit.PiKit.populate

            def extra(adapter, root, pstack, destination, projected):
                populate(adapter, root, pstack, destination, projected)
                unexpected = destination / "skills" / "unexpected"
                unexpected.mkdir()
                (unexpected / "SKILL.md").write_text("---\nname: unexpected\n---\n")

            with patch.object(kit.PiKit, "populate", extra):
                with self.assertRaisesRegex(common.IntegrationError, "projections differ.*unexpected"):
                    kit.build("pi", output, common.ROOT)
            self.assertFalse(output.exists())
            self.assertEqual(preserved.read_text(), "unchanged")

    def test_pi_special_projection_gates_control_file_emission(self):
        exclusions = {"create-verification-skill", "pr-review-canvas", "scan-agent-compatibility", "babysit"}

        def project(entries):
            return tuple(catalog.Projection(item.id, item.native_name, catalog.Gate.ADAPTER_REQUIRED)
                         if item.id.name in exclusions else item
                         for item in catalog.pi_projections(entries))

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            with patch.object(kit.PiKit, "project_skills", staticmethod(project)):
                result = kit.build("pi", output, common.ROOT)
            installed = {p.parent.name for p in (output / "skills").glob("*/SKILL.md")}
            self.assertEqual(len(installed), 59)
            self.assertFalse(installed & exclusions)
            help_path = output / "skills/poteto-help/SKILL.md"
            help_text = help_path.read_text(encoding="utf-8")
            self.assertNotIn("/skill:create-verification-skill", help_text)
            self.assertNotIn("../create-verification-skill/SKILL.md", help_text)
            self.assertNotIn("/skill:babysit", help_text)
            self.assertNotIn("../babysit/SKILL.md", help_text)
            for link in re.findall(r"\]\((\.\./[^)]+)\)", help_text):
                self.assertTrue((help_path.parent / link).is_file(), link)
            linked = set(re.findall(r"\[`/skill:([a-z0-9-]+)`\]\(\.\./[a-z0-9-]+/SKILL\.md\)", help_text))
            expected_links = {row["native_name"] for row in result["catalog"]["skills"]
                              if row["id"].startswith("pstack/") and row["gate"] == "packaged"} - {"poteto-help"}
            self.assertEqual(linked, expected_links)
            gates = {row["native_name"]: row["gate"] for row in result["catalog"]["skills"]}
            for excluded in exclusions:
                self.assertEqual(gates[excluded], "adapter-required")

    def test_wrong_or_duplicate_native_skill_header_cleans_only_candidate_output(self):
        populate = kit.PiKit.populate
        for variant in ("wrong", "duplicate", "quoted", "malformed", "folded", "separator"):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "kit"
                preserved = Path(tmp) / "unrelated.txt"
                preserved.write_text("unchanged")

                def damaged(adapter, root, pstack, destination, projected):
                    populate(adapter, root, pstack, destination, projected)
                    skill = destination / "skills/bro/SKILL.md"
                    raw = skill.read_bytes()
                    newline = b"\r\n" if b"\r\n" in raw else b"\n"
                    marker = b"name: bro"
                    self.assertEqual(raw.count(marker), 1)
                    header = {
                        "wrong": b"name: wrong-native-name",
                        "duplicate": marker + newline + b"name: other",
                        "quoted": marker + newline + b'"name": other',
                        "malformed": b"? name" + newline + b": bro",
                        "folded": marker + newline + b"  wrong-native-name",
                        "separator": marker + newline + b"unexpected-key:payload",
                    }[variant]
                    skill.write_bytes(raw.replace(marker, header))

                with patch.object(kit.PiKit, "populate", damaged):
                    with self.assertRaisesRegex(common.IntegrationError, "unexpected frontmatter for bro"):
                        kit.build("pi", output, common.ROOT)
                self.assertFalse(output.exists())
                self.assertEqual(preserved.read_text(), "unchanged")

    def test_skill_alias_changes_only_frontmatter_name_across_newlines(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "SKILL.md"
            for newline in (b"\n", b"\r\n"):
                with self.subTest(newline=newline):
                    original = newline.join((b"---", b"name: review", b"description: Review",
                                             b"---", b"", b"name: review", "Review café".encode()))
                    skill.write_bytes(original)
                    with patch.object(Path, "write_text", autospec=True,
                                      side_effect=lambda path, data, **_: path.write_bytes(
                                          data.replace("\n", "\r\n").encode())):
                        kit._rename_header(skill, "review", "toolkit-review")
                    self.assertEqual(skill.read_bytes(),
                                     original.replace(b"name: review", b"name: toolkit-review", 1))

    def test_pi_babysit_discovery_matches_read_only_watcher(self):
        source = kit._pstack(common.ROOT, "skills-root") / "skills/babysit/SKILL.md"
        original = source.read_bytes()
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "kit"
            result = kit.build("pi", output, common.ROOT)
            projected = (output / "skills/babysit/SKILL.md").read_text(encoding="utf-8")
            header = projected.split("---", 2)[1].splitlines()
            self.assertEqual([line for line in header if line.startswith("description:")],
                             ["description: " + PI_BABYSIT_DESCRIPTION])
            self.assertIn("The bundled watcher is read-only", projected)
            self.assertEqual(len(list(output.glob("skills/*/SKILL.md"))), 63)
            self.assertEqual(result["activation"], {"hooks": False, "mcp": False,
                                                      "project_roles": "unsupported"})
        self.assertEqual(source.read_bytes(), original)

    def test_pi_babysit_entrypoint_is_canonical_under_crlf_text_defaults(self):
        write_text = Path.write_text

        def crlf_default(path, data, *args, **kwargs):
            if path.name == "observe.ts" and kwargs.get("newline") is None:
                kwargs["newline"] = "\r\n"
            return write_text(path, data, *args, **kwargs)

        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "kit"
            with patch.object(Path, "write_text", crlf_default):
                kit.build("pi", output, common.ROOT)
            actual = output / "skills/babysit/scripts/observe.ts"
            self.assertEqual(actual.read_bytes(), workflows.BABYSIT_ENTRYPOINT.encode("utf-8"))

    def test_pi_is_a_skills_only_native_package(self):
        expected = {
            "principle-boundary-discipline",
            "principle-test-behavior-not-implementation",
            "typescript-best-practices",
            "cli-for-agents",
            "scan-agent-compatibility",
            "benchmark-checklist",
            "correct",
            "fix-ci",
            "fix-merge-conflicts",
            "get-pr-comments",
            "make-pr-easy-to-review",
            "reframe",
            "tdd",
            "thermo-nuclear-code-quality-review",
            "thermo-nuclear-review",
            "what-did-i-get-done",
            "why",
            "control-cli",
            "control-ui",
            "pr-review-canvas",
            "verify-this",
            "cursor-toolkit-thermo-nuclear-review",
            "cursor-toolkit-thermo-nuclear-code-quality-review",
            "bro",
            "deslop",
            "in-your-own-words",
            "principle-attack-the-premise",
            "principle-encode-lessons-in-structure",
            "principle-exhaust-the-design-space",
            "principle-explain-the-number",
            "principle-experience-first",
            "principle-fix-root-causes",
            "principle-foundational-thinking",
            "principle-laziness-protocol",
            "principle-make-operations-idempotent",
            "principle-migrate-callers-then-delete-legacy-apis",
            "principle-minimize-reader-load",
            "principle-model-the-domain",
            "principle-outcome-oriented-execution",
            "principle-prove-it-works",
            "principle-type-system-discipline",
            "principle-redesign-from-first-principles",
            "principle-separate-before-serializing-shared-state",
            "principle-sequence-verifiable-units",
            "principle-subtract-before-you-add",
            "sharpen",
            "unslop",
        }
        expected.update(PI_ADAPTER_TRANCHE | workflows.WORKFLOWS)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "pi-kit"
            plan = kit.plan("pi", common.ROOT)
            self.assertFalse(output.exists())
            self.assertEqual(set(plan["components"]), {
                "pstack", "cursor-toolkit", "agent-compatibility",
            })
            self.assertEqual(plan["activation"], {
                "hooks": False, "mcp": False, "project_roles": "unsupported",
            })
            self.assertEqual(kit.build("pi", output, common.ROOT),
                             {**plan, "output": str(output)})
            self.assertEqual(json.loads((output / "components.json").read_bytes()), plan)
            manifest = json.loads((output / "package.json").read_bytes())
            self.assertEqual(manifest["pi"], {"skills": ["./skills"]})
            self.assertFalse((output / "skills/make-bot-ui").exists())
            self.assertNotIn("scripts", manifest)
            self.assertNotIn("dependencies", manifest)
            self.assertEqual({p.parent.name for p in output.glob("skills/*/SKILL.md")}, expected)
            prerequisite = output / "skills/principle-type-system-discipline/SKILL.md"
            self.assertIn(prerequisite.parent.name, expected)
            self.assertIn("type-system-discipline", (output / "skills/typescript-best-practices/SKILL.md").read_text(encoding="utf-8"))
            guide = prerequisite.parent / "../../docs/harness/skills-root.md"
            guide_text = guide.read_text(encoding="utf-8")
            self.assertIn("/skill:<name>", guide_text)
            self.assertIn("Do not delegate", guide_text)
            self.assertIn("explicit authorization", guide_text)
            for name in PI_ADAPTER_TRANCHE:
                skill = output / "skills" / name / "SKILL.md"
                skill_text = skill.read_text(encoding="utf-8")
                links = re.findall(r"\]\((\.\./[^)]+)\)", skill_text)
                self.assertEqual(len(links), 1)
                self.assertEqual((skill.parent / links[0]).resolve(), guide.resolve())
            writing = output / "skills/technical-writing/SKILL.md"
            self.assertIn("**unslop** skill", writing.read_text(encoding="utf-8"))
            self.assertTrue((output / "skills/unslop/SKILL.md").is_file())
            pstack = kit._pstack(common.ROOT, "skills-root") / "skills"
            toolkit = common.ROOT / "packages/cursor-toolkit/upstream"
            portable_toolkit = {
                "cli-for-agents": ("cli-for-agent", "cli-for-agents"),
                "control-cli": ("cursor-team-kit", "control-cli"),
                "control-ui": ("cursor-team-kit", "control-ui"),
                "verify-this": ("cursor-team-kit", "verify-this"),
                "cursor-toolkit-thermo-nuclear-review": ("thermos", "thermo-nuclear-review"),
                "cursor-toolkit-thermo-nuclear-code-quality-review": ("thermos", "thermo-nuclear-code-quality-review"),
            }
            for name in expected - set(portable_toolkit) - {"scan-agent-compatibility", "pr-review-canvas"}:
                actual = output / "skills" / name
                source = pstack / name
                with self.subTest(skill=name):
                    observed = {item.relative_to(actual): item.read_bytes()
                                for item in actual.rglob("*") if item.is_file()}
                    original = {item.relative_to(source): item.read_bytes()
                                for item in source.rglob("*") if item.is_file()}
                    if name in PI_ADAPTER_TRANCHE - {"technical-writing", "create-verification-skill"}:
                        doc = Path("SKILL.md")
                        newline = b"\r\n" if b"\r\n" in original[doc] else b"\n"
                        note = (newline + b"Read [the Pi skills-only guide](../../docs/harness/skills-root.md) "
                                b"before applying this Skill." + newline)
                        self.assertEqual(observed[doc].count(note), 1)
                        observed[doc] = observed[doc].replace(note, b"", 1)
                    if name == "create-verification-skill":
                        doc = Path("SKILL.md")
                        self.assertEqual(
                            observed[doc].count(b".agents/skills/verify-<app>/"), 3
                        )
                        self.assertNotIn(b".cursor/skills/", observed[doc])
                        self.assertIn(b"independent dispatch is not available", observed[doc])
                        self.assertNotIn(b"/maintain-verification-skill", observed[doc])
                        self.assertIn(b"Existing or symlinked destinations", observed[doc])
                        observed.pop(doc)
                        original.pop(doc)
                        self.assertEqual(len(original), 3)
                    if name in workflows.WORKFLOWS:
                        doc = Path("SKILL.md")
                        resolved_pstack = frozenset(item for item in expected if (pstack / item / "SKILL.md").is_file())
                        self.assertEqual(observed.pop(doc), workflows.project(name, original.pop(doc), resolved_pstack))
                    if name == "statechart":
                        self.assertEqual(observed.pop(Path("scripts/check-tla.mjs")), workflows.STATECHART_ENTRYPOINT.encode())
                    if name == "babysit":
                        watcher_source = pstack / "poteto-mode/scripts"
                        self.assertEqual(observed.pop(Path("scripts/observe.ts")), workflows.BABYSIT_ENTRYPOINT.encode())
                        for file in ("watch-pr/cli.ts", "watch-pr/github.ts", "watch-pr/policy.ts",
                                     "watch-pr/render.ts", "watch-pr/types.ts", "package.json", "bun.lock"):
                            self.assertEqual(observed.pop(Path("scripts") / file), (watcher_source / file).read_bytes())
                    self.assertEqual(observed, original)
            for name, (component, original) in portable_toolkit.items():
                with self.subTest(skill=name):
                    payload = output / "skills" / name
                    upstream = toolkit / component
                    identity = (payload / "SKILL.md").read_bytes()
                    self.assertEqual(identity, (upstream / "skills" / original / "SKILL.md").read_bytes()
                                     .replace(f"name: {original}\n".encode(), f"name: {name}\n".encode(), 1))
                    self.assertEqual((payload / "LICENSE").read_bytes(), (upstream / "LICENSE").read_bytes())
            canvas = output / "skills/pr-review-canvas"
            local_assets = common.ROOT / "packages/cursor-toolkit"
            self.assertEqual((canvas / "SKILL.md").read_bytes(), (local_assets / "pi-review-canvas.md").read_bytes())
            self.assertEqual((canvas / "render_pi_review_canvas.py").read_bytes(),
                             (local_assets / "render_pi_review_canvas.py").read_bytes())
            self.assertEqual((canvas / "LICENSE").read_bytes(), (toolkit / "cursor-team-kit/LICENSE").read_bytes())
            banned = {"agents", "project-roles", "hooks", "extensions", ".pi", ".codex",
                      ".codex-plugin", "plugin.json", "hooks.json", "mcp.json", ".mcp.json"}
            self.assertFalse([p for p in output.rglob("*") if p.name.lower() in banned])
            scan = output / "skills/scan-agent-compatibility"
            text = (scan / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("scanner/scan.py", text)
            self.assertIn("not the full four-reviewer", text)
            for filename in ("scan.py", "package.json", "package-lock.json"):
                self.assertEqual((scan / "scanner" / filename).read_bytes(),
                                 (common.ROOT / "packages/agent-compatibility/scanner" / filename).read_bytes())
            for component in ("pstack", "agent-compatibility", "cli-for-agent", "cursor-team-kit", "thermos"):
                self.assertTrue((output / "licenses" / f"{component}.txt").is_file())

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_PI"), "requires an explicit Pi binary")
    def test_native_pi_package_lifecycle_and_project_trust(self):
        binary = Path(os.environ["AZHOU_TEST_PI"]).resolve(strict=True)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            project, home, output = (base / name for name in ("project", "pi-home", "kit"))
            project.mkdir()
            home.mkdir()
            kit.build("pi", output, common.ROOT)
            env = {
                "HOME": str(home), "PATH": os.defpath + os.pathsep + "/usr/local/bin",
                "PI_OFFLINE": "1", "NO_COLOR": "1", "CI": "1",
            }

            def pi(*args, **kwargs):
                result = subprocess.run(
                    [str(binary), "--agent-dir", str(home), *args], cwd=project, env=env,
                    text=True, encoding="utf-8", capture_output=True, timeout=20, **kwargs,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            def skills(trust):
                commands = pi("--mode", "rpc", "--no-session", trust,
                              input='{"id":"skills","type":"get_commands"}\n')
                result = next(item for line in commands.splitlines() if line.strip()
                              for item in [json.loads(line)] if item.get("id") == "skills")
                self.assertTrue(result["success"], result)
                for item in result["data"]["commands"]:
                    if item["source"] == "skill" and item["name"] == "skill:babysit":
                        self.assertEqual(item["description"], PI_BABYSIT_DESCRIPTION)
                return {item["name"]: item["sourceInfo"] for item in result["data"]["commands"]
                        if item["source"] == "skill"}

            self.assertEqual(skills("--approve"), {})
            pi("install", "--local", "--approve", str(output))
            project_settings = project / ".pi/settings.json"
            self.assertEqual(len(json.loads(project_settings.read_bytes())["packages"]), 1)
            self.assertFalse((home / "settings.json").exists())
            names = {f"skill:{file.parent.name}": file for file in output.glob("skills/*/SKILL.md")}
            found = skills("--approve")
            prerequisite = "skill:principle-type-system-discipline"
            self.assertIn(prerequisite, set(found), "TypeScript best practices requires the type-system principle")
            principle = Path(found[prerequisite]["path"]).resolve()
            self.assertTrue((principle.parent / "../../docs/harness/skills-root.md").is_file())
            self.assertFalse({"skill:blast-radius", "skill:arena", "skill:figure-it-out",
                              "skill:poteto-mode", "skill:show-me-your-work", "skill:no-prose"} & set(found))
            explain = "skill:principle-explain-the-number"
            self.assertIn(explain, set(found))
            self.assertEqual(Path(found[explain]["path"]).resolve().parent.parent / "benchmark-checklist/SKILL.md",
                             Path(found["skill:benchmark-checklist"]["path"]).resolve())
            self.assertIn("skill:pr-review-canvas", set(found))
            self.assertEqual(len(names), 63)
            self.assertTrue({f"skill:{name}" for name in PI_ADAPTER_TRANCHE} <= set(found))
            self.assertEqual(set(found), set(names))
            for name, source in found.items():
                self.assertEqual(Path(source["path"]).resolve(), names[name])
                self.assertEqual((source["scope"], source["origin"]), ("project", "package"))
            self.assertEqual(skills("--no-approve"), {})
            self.assert_tranche_expansion(pi, home, names)
            pi("remove", "--local", "--approve", str(output))
            self.assertFalse(json.loads(project_settings.read_bytes()).get("packages"))
            self.assertEqual(skills("--approve"), {})
            self.assertTrue((output / "package.json").is_file())
            generated = self.exercise_generated_cli_fixture(project, base, home, env)
            source_info = skills("--approve")
            self.assertEqual(set(source_info), {"skill:verify-counter"})
            self.assertEqual(Path(source_info["skill:verify-counter"]["path"]).resolve(), generated)
            self.assertEqual(skills("--no-approve"), {})
            mode = project / ".agents/skills/fixture-mode"
            recipe = mode / "SKILL.md"
            def author_mode(explicitly_approved):
                if not explicitly_approved:
                    return False
                mode.mkdir()
                with recipe.open("x", encoding="utf-8") as stream:
                    stream.write("---\nname: fixture-mode\ndescription: Apply the fixture mode.\n"
                                 "disable-model-invocation: true\n---\n\nOnly use confirmed preferences.\n")
                return True
            self.assertFalse(author_mode(False))
            self.assertFalse(mode.exists())
            self.assertNotIn("skill:fixture-mode", skills("--approve"))
            self.assertTrue(author_mode(True))
            sibling = base / "foreign/.agents/skills/fixture-mode"
            sibling.mkdir(parents=True)
            foreign = sibling / "SKILL.md"
            foreign.write_text("---\nname: fixture-mode\ndescription: Foreign project.\n---\nForeign.\n", encoding="utf-8")
            before = recipe.read_bytes(), foreign.read_bytes()
            with self.assertRaises(FileExistsError):
                author_mode(True)
            found_mode = skills("--approve")["skill:fixture-mode"]
            self.assertEqual(Path(found_mode["path"]).resolve(), recipe)
            self.assertEqual(skills("--no-approve"), {})
            self.assertEqual((recipe.read_bytes(), foreign.read_bytes()), before)

    def exercise_generated_cli_fixture(self, project, base, profile, env):
        skill = project / ".agents/skills/verify-counter"
        skill.mkdir(parents=True)
        recipe = skill / "SKILL.md"
        recipe.write_text(
            "---\nname: verify-counter\ndescription: Verify a disposable counter CLI.\n---\n\n"
            "# Verify counter\n\n"
            "Launch: create an isolated state file. Doctor: run `--version`. "
            "Drive: run `add` with the isolated state path. Evidence: record stdout and the persisted count. "
            "Cleanup: remove only the state file, keep the evidence.\n",
            encoding="utf-8",
        )
        feature = skill / "features"
        feature.mkdir()
        (feature / "README.md").write_text("# Counter features\n\n[Add](add.md)\n", encoding="utf-8")
        (feature / "add.md").write_text(
            "## Sub-features\nAdd one count.\n\n## How to get to it (user POV)\nRun add.\n\n"
            "## Driving it with the CLI\nUse the isolated state file.\n\n"
            "## Gotchas\nAn invalid command must not change the count.\n",
            encoding="utf-8",
        )
        cli = project / "counter.py"
        cli.write_text(
            "import sys\nfrom pathlib import Path\n"
            "if sys.argv[1:] == ['--version']:\n    print('counter 1')\n    raise SystemExit(0)\n"
            "if len(sys.argv) != 3 or sys.argv[1] != 'add':\n    raise SystemExit(2)\n"
            "path = Path(sys.argv[2])\nvalue = int(path.read_text()) + 1\n"
            "path.write_text(str(value))\nprint(value)\n",
            encoding="utf-8",
        )
        state = base / "counter-state"
        state.write_text("0", encoding="utf-8")

        def run(*args):
            return subprocess.run([sys.executable, str(cli), *args], cwd=project, env=env,
                                  text=True, encoding="utf-8", capture_output=True, timeout=10)

        doctor = run("--version")
        self.assertEqual((doctor.returncode, doctor.stdout.strip()), (0, "counter 1"))
        action = run("add", str(state))
        self.assertEqual((action.returncode, action.stdout.strip(), state.read_text()), (0, "1", "1"))
        rejected = run("invalid", str(state))
        self.assertEqual((rejected.returncode, state.read_text()), (2, "1"))
        receipt = base / "counter-evidence.json"
        receipt.write_text(json.dumps({"stdout": action.stdout.strip(), "count": state.read_text(),
                                       "invalid_exit": rejected.returncode}), encoding="utf-8")
        state.unlink()
        self.assertFalse(state.exists())
        self.assertEqual(json.loads(receipt.read_bytes()), {"stdout": "1", "count": "1", "invalid_exit": 2})
        self.assertFalse((profile / "settings.json").exists())
        return recipe

    def assert_tranche_expansion(self, pi, profile, names):
        fixture = runpy.run_path(str(common.ROOT / "benchmarks/foundation-cli/pi_native_skills.py"))
        with ThreadingHTTPServer(("127.0.0.1", 0), fixture["Fixture"]) as server:
            server.requests = []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                model_config = {"providers": {"pi-loopback": {
                    "baseUrl": f"http://127.0.0.1:{server.server_port}/v1",
                    "api": "openai-completions", "apiKey": "fixture-not-a-secret",
                    "models": [{"id": "fixture"}],
                }}}
                (profile / "models.json").write_text(json.dumps(model_config), encoding="utf-8")
                base = ("--offline", "--no-session", "--no-tools", "--no-extensions",
                        "--no-mcp", "--no-context-files", "--provider", "pi-loopback",
                        "--model", "fixture", "--print")
                for name in sorted(PI_ADAPTER_TRANCHE | workflows.WORKFLOWS):
                    argument = f"PI_KIT_NATIVE_{name}"
                    command = f"/skill:{name} {argument}"
                    with self.subTest(skill=name):
                        size = len(server.requests)
                        self.assertEqual(pi(*base, "--approve", command).strip(), fixture["ACK"])
                        self.assertEqual(len(server.requests), size + 1)
                        prompt = fixture["message_text"](server.requests[-1])
                        location = names[f"skill:{name}"]
                        expected = re.split(r"(?m)^---\s*$", location.read_text(encoding="utf-8"),
                                            maxsplit=2)[-1].strip()
                        inside, separator, actual_argument = prompt.partition("</skill>")
                        self.assertTrue(inside.startswith(f'<skill name="{name}" location="{location}">'))
                        self.assertTrue(inside.rstrip().endswith(expected))
                        self.assertEqual(separator, "</skill>")
                        self.assertEqual(actual_argument.strip(), argument)
                denied = "/skill:technical-writing PI_KIT_UNTRUSTED"
                size = len(server.requests)
                pi(*base, "--no-approve", denied)
                requests = server.requests[size:]
                self.assertLessEqual(len(requests), 1)
                for request in requests:
                    self.assertEqual(fixture["message_text"](request).strip(), denied)
            finally:
                server.shutdown()
                thread.join()

    def test_role_preview_is_only_for_supported_project_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            for host in ("claude-code", "dsh", "pi", "zcode", "antigravity"):
                with self.subTest(host=host), self.assertRaises(SystemExit) as rejected, redirect_stderr(io.StringIO()):
                    kit.main(["roles", "--host", host, "--project", str(project)])
                self.assertEqual(rejected.exception.code, 2)
                self.assertEqual(list(project.iterdir()), [])

    def test_each_command_selects_one_adapter_including_role_preview_and_drift_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            for host, action in (("codex", "build"), ("codex", "roles"), ("pi", "build")):
                args = ["--project", str(project)] if action == "roles" else ["--output", str(project / host)]
                with self.subTest(host=host, action=action), redirect_stdout(io.StringIO()):
                    with patch.object(kit, "kit_adapter", wraps=kit.kit_adapter) as select:
                        self.assertEqual(kit.main([action, "--host", host, *args]), 0)
                        select.assert_called_once_with(host)
            self.assertFalse((project / ".codex").exists())

    def test_codex_plugin_and_project_roles_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            result = kit.build("codex", output, common.ROOT)
            manifest = json.loads((output / ".codex-plugin/plugin.json").read_text())
            self.assertEqual(manifest["name"], "super-engineering-kit")
            self.assertEqual(manifest["skills"], "./skills/")
            self.assertFalse({"hooks", "mcpServers", "agents"} & set(manifest))
            self.assertEqual(len(list((output / "agents").glob("*.md"))), 4)
            self.assertFalse(list((output / "agents").glob("*.toml")))
            self.assertFalse(list(output.rglob("config.toml")))
            roles = output / "project-roles/agents"
            self.assertEqual(len(list(roles.glob("*.toml"))), 6)
            self.assertIn('name = "cursor-toolkit-thermo-nuclear-review-subagent"',
                          (roles / "cursor-toolkit-thermo-nuclear-review-subagent.toml").read_text())
            self.assertEqual(result["activation"]["project_roles"], "explicit")
            self.assertFalse((roles / "poteto-agent.toml").exists())
            self.assertEqual(
                (output / "skills/poteto-mode/SKILL.md").read_bytes(),
                (kit._pstack(common.ROOT, "codex") / "skills/poteto-mode/SKILL.md").read_bytes(),
            )
            self.assertTrue((output / "skills/cli-for-agents/SKILL.md").is_file())

    def test_toolkit_dispatch_and_roles_resolve_their_own_rubrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            for host, directory, suffix in (
                ("codex", "project-roles/agents", ".toml"),
            ):
                with self.subTest(host=host):
                    output = Path(tmp) / host
                    kit.build(host, output, common.ROOT)
                    dispatch = output / "skills/cursor-toolkit-thermos/SKILL.md"
                    for skill in ("thermo-nuclear-review", "thermo-nuclear-code-quality-review"):
                        alias = f"cursor-toolkit-{skill}"
                        link = f"../{alias}/SKILL.md"
                        self.assertIn(link, dispatch.read_text())
                        self.assertNotIn(f"../{skill}/SKILL.md", dispatch.read_text())
                        rubric = dispatch.parent / link
                        self.assertIn(f"name: {alias}\n", rubric.read_text())
                        role = (output / directory / f"{alias}-subagent{suffix}").read_text()
                        prompt = tomllib.loads(role)["developer_instructions"] if suffix == ".toml" else role
                        self.assertIn(f"`{alias}`", prompt)
                        self.assertNotIn(f"`{skill}`", prompt)
                        self.assertNotIn(f'type: "{skill}-subagent"', prompt)

    def test_unsupported_host_and_existing_output_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            with self.assertRaisesRegex(common.IntegrationError, "unsupported host"):
                kit.plan("unknown", common.ROOT)
            for host in ("claude", "claude-code"):
                with self.assertRaisesRegex(common.IntegrationError, "unsupported host"):
                    kit.build(host, output / host, common.ROOT)
            with self.assertRaisesRegex(common.IntegrationError, "new directory"):
                kit.build("codex", output, common.ROOT)
            self.assertEqual(list(output.iterdir()), [])

    @unittest.skipUnless(os.name == "posix", "exclusive role publication is a POSIX candidate")
    def test_explicit_activation_refuses_stale_plans_and_existing_role_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve() / "project"
            project.mkdir()
            payload = {"reviewer.toml": b'name = "reviewer"\n'}
            plan = kit.role_plan(project, payload)
            self.assertFalse((project / ".codex").exists())
            with self.assertRaisesRegex(common.IntegrationError, "plan changed"):
                kit.apply_roles(project, payload, "old")
            self.assertFalse((project / ".codex").exists())
            result = kit.apply_roles(project, payload, plan["plan_id"])
            role = project / ".codex/agents/reviewer.toml"
            self.assertEqual(role.read_bytes(), payload[role.name])
            self.assertEqual(result["status"], "applied")
            self.assertEqual(kit.role_plan(project, payload)["status"], "already_present")
            (role.parent / "other.toml").write_text("user owned")
            with self.assertRaisesRegex(common.IntegrationError, "existing project roles"):
                kit.role_plan(project, payload)
            self.assertEqual((role.parent / "other.toml").read_text(), "user owned")

    @unittest.skipUnless(os.name == "posix", "requires directory symlinks")
    def test_role_plan_refuses_symlinked_project_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            project, outside = base / "project", base / "outside"
            project.mkdir()
            outside.mkdir()
            (project / ".codex").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(common.IntegrationError, "must not be a symlink"):
                kit.role_plan(project, {"reviewer.toml": b"role"})
            self.assertEqual(list(outside.iterdir()), [])

    def test_source_drift_cleans_only_the_owned_new_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "kit"
            with patch.object(kit, "_plan", side_effect=[{"fingerprint": "old"}, {"fingerprint": "new"}]):
                with self.assertRaisesRegex(common.IntegrationError, "changed"):
                    kit.build("codex", output, common.ROOT)
            self.assertFalse(output.exists())
