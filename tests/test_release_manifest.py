from contextlib import redirect_stderr
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import integration_engineering_kit as kit
from scripts import release_manifest
from scripts.release_manifest import (
    ROOT, WORKBENCH, WORKBENCH_HOSTS, build_manifest, kit_release_record, synchronized_files,
)


class ReleaseManifestTest(unittest.TestCase):
    tag = "v" + (ROOT / "VERSION").read_text().strip()
    commit = "a" * 40

    @classmethod
    def setUpClass(cls) -> None:
        cls.plans = [kit.plan(host, ROOT) for host in kit.HOST_MANIFESTS]

    @staticmethod
    def read_file(path: str) -> bytes:
        return (ROOT / path).read_bytes()

    def test_release_preserves_component_identity(self) -> None:
        manifest = build_manifest(self.tag, self.commit, self.read_file, self.plans)
        self.assertEqual(manifest["hub_version"], self.tag)
        self.assertEqual(manifest["commit"], self.commit)
        components = manifest["components"]
        self.assertEqual(components["workbench"]["hosts"], ["codex", "zcode", "antigravity", "pi"])
        for name, path in (
            ("workbench", f"{WORKBENCH}/hub-package.json"),
            ("pstack", "packages/pstack-agent-harness/hub-package.json"),
        ):
            self.assertEqual(components[name]["version"], json.loads(self.read_file(path))["version"])
        kit = components["super_engineering_kit"]
        self.assertEqual(kit["status"], "build-candidate")
        self.assertEqual(kit["version"], self.plans[0]["version"])
        self.assertEqual(
            kit["builds"],
            {plan["host"]: {"input_sha256": plan["fingerprint"]} for plan in self.plans},
        )
        self.assertEqual(set(kit["builds"]), {"codex", "pi", "antigravity", "zcode"})
        self.assertEqual(set(kit["sources"]), {"pstack", "cursor-toolkit", "agent-compatibility"})
        self.assertEqual(kit["sources"]["pstack"]["version"], components["pstack"]["version"])
        self.assertEqual(kit["sources"]["pstack"]["source_commit"], components["pstack"]["upstream_commit"])
        self.assertIn("build", components["cursor_pendant"])
        self.assertEqual(components["cursor_pendant"]["version"], self.tag[1:])
        self.assertEqual(components["site"]["version"], self.tag[1:])
        self.assertEqual(components["source_library"]["version"], self.tag[1:])

    def test_kit_manifest_rejects_missing_duplicate_or_retired_host_plans(self) -> None:
        retired = {**self.plans[0], "host": "claude-code"}
        for plans in ([], self.plans[:1], self.plans[1:], self.plans * 2, [retired], [*self.plans, retired]):
            with self.subTest(hosts=[plan["host"] for plan in plans]):
                with self.assertRaisesRegex(ValueError, "one Engineering Kit plan"):
                    kit_release_record(plans)

    def test_kit_manifest_rejects_the_wrong_component(self) -> None:
        altered = copy.deepcopy(self.plans)
        altered[0]["component"] = "pstack"
        with self.assertRaisesRegex(ValueError, "disagree"):
            kit_release_record(altered)

    def test_release_rejects_a_mismatched_host(self) -> None:
        for host, path in WORKBENCH_HOSTS.items():
            with self.subTest(host=host):
                def read_file(name: str) -> bytes:
                    if name == f"{WORKBENCH}/{path}":
                        return b'{"version":"1.99.99"}'
                    return self.read_file(name)

                with self.assertRaisesRegex(ValueError, "Component version mismatch") as raised:
                    build_manifest(self.tag, self.commit, read_file, self.plans)
                self.assertIn(path, str(raised.exception))

    def test_release_rejects_a_stale_zcode_marketplace_entry(self) -> None:
        def read_file(name: str) -> bytes:
            if name == f"{WORKBENCH}/marketplace.json":
                return b'{"plugins":[{"name":"azhou-agent-inspector","version":"1.99.99"}]}'
            return self.read_file(name)

        with self.assertRaisesRegex(ValueError, "Component version mismatch") as raised:
            build_manifest(self.tag, self.commit, read_file, self.plans)
        self.assertIn("marketplace.json", str(raised.exception))

    def test_release_rejects_a_tag_different_from_the_version_file(self) -> None:
        with self.assertRaisesRegex(ValueError, "must match VERSION"):
            build_manifest("v0.0.0", self.commit, self.read_file, self.plans)

    def test_dirty_kit_input_fails_exact_release_guard_before_build(self) -> None:
        for relative in ("scripts/engineering_kit_catalog.py", "scripts/integration_pstack_antigravity.py",
                         "scripts/engineering_kit_workflow_projection.py"):
            with self.subTest(source=relative):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    source = root / relative
                    source.parent.mkdir()
                    source.write_text("initial fixture\n", encoding="utf-8")
                    with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}):
                        git = ["git", "-C", str(root), "-c", "user.name=fixture",
                               "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false"]
                        subprocess.run([*git, "init", "--quiet", "--template="], check=True)
                        subprocess.run([*git, "add", relative], check=True)
                        subprocess.run([*git, "commit", "--quiet", "-m", "Fixture"], check=True)
                        source.write_text("dirty fixture\n", encoding="utf-8")
                        with patch.object(release_manifest, "ROOT", root), \
                             patch.object(sys, "argv", ["release_manifest.py", "build", self.tag]), \
                             patch.object(kit, "plan", side_effect=AssertionError("dirty inputs reached Kit plan")) as plan, \
                             redirect_stderr(io.StringIO()) as errors:
                            with self.assertRaises(SystemExit) as rejected:
                                release_manifest.main()
                            self.assertEqual(rejected.exception.code, 2)
                            self.assertIn("Release manifest requires clean Kit inputs", errors.getvalue())
                            plan.assert_not_called()

    def test_changing_one_version_updates_only_first_party_metadata(self) -> None:
        updated = synchronized_files(self.read_file, "99.99.99")
        self.assertIn("site/package-lock.json", updated)
        self.assertIn("packages/source-library/uv.lock", updated)
        self.assertNotIn("packages/pstack-agent-harness/hub-package.json", updated)
        self.assertEqual(
            {},
            synchronized_files(
                lambda path: updated[path] if path in updated else self.read_file(path),
                "99.99.99",
            ),
        )
