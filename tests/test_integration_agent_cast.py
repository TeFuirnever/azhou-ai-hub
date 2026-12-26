"""Policy checks for the optional Pi projection of Super Agent Cast."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

from scripts import azhou_integrations, integration_common


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = "super-agent-cast"


class PiAgentCastIntegrationTest(unittest.TestCase):
    def test_catalog_and_native_plan_match_current_runtime_bytes(self):
        entry = next(item for item in azhou_integrations.catalog()["integrations"] if item["id"] == COMPONENT)
        self.assertFalse(entry["enabled_by_default"])
        self.assertEqual("Super Agent Cast", entry["name"])

        result = io.StringIO()
        with redirect_stdout(result):
            self.assertEqual(0, azhou_integrations.main([COMPONENT, "plan", "--harness", "pi"]))
        plan = json.loads(result.getvalue())
        source = ROOT / "packages" / COMPONENT
        package = source / "plugins" / "pi"
        self.assertEqual(str(package), plan["package_root"])
        self.assertEqual(["pi", "install", str(package), "--local"], plan["install_argv"])
        self.assertEqual(["pi", "remove", str(package), "--local"], plan["remove_argv"])
        lock = integration_common.load_lock(COMPONENT)
        self.assertEqual(entry["source_lock_sha256"], plan["source_lock_sha256"])
        self.assertEqual(integration_common.plan_digest(lock), plan["source_lock_sha256"])
        self.assertEqual({
            "README.md", "hub-package.json", "plugins/pi/LICENSE",
            "plugins/pi/index.ts", "plugins/pi/package.json", "plugins/pi/dispatch-contract.ts", "plugins/pi/route-contract.ts",
            "plugins/pi/role-consumer.ts", "plugins/pi/native-reviewer.ts", "plugins/pi/native-worker-provider.ts",
            "plugins/pi/native-registry-bridge.ts", "plugins/pi/native-runtime-pin.ts",
            "plugins/pi/cast-copy.ts", "plugins/pi/ui-locale.mjs", "plugins/pi/cross-judge-contract.mjs",
        }, set(lock["files"]))

        native = json.loads((package / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["version"], native["version"])
        self.assertEqual({"extensions": ["./index.ts"], "skills": [], "prompts": [], "themes": []}, native["pi"])

    def test_locale_projection_is_shared_and_self_contained(self):
        workbench = ROOT / "packages" / "azhou-agent-inspector"
        cast_locale = ROOT / "packages" / COMPONENT / "plugins" / "pi" / "ui-locale.mjs"
        self.assertEqual((workbench / "shared" / "workbench-locale.mjs").read_bytes(), cast_locale.read_bytes())
        result = subprocess.run(
            [sys.executable, str(workbench / "scripts" / "build-shared.py"), "--check"],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    @unittest.skipUnless(
        sys.platform == "darwin" and os.environ.get("AZHOU_TEST_PI"),
        "requires explicit native Pi binary",
    )
    def test_native_glm_messages_compatibility_loopback(self):
        fixture = ROOT / "packages" / COMPONENT / "test" / "pi_compat_route_smoke.py"
        result = subprocess.run(
            [sys.executable, "-B", str(fixture), os.environ["AZHOU_TEST_PI"]],
            capture_output=True, text=True, encoding="utf-8", check=False, timeout=180,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("actual Pi GLM Messages-compatibility loopback", result.stdout)
        if os.environ.get("AZHOU_TEST_NATIVE_SANDBOX"):
            self.assertIn("native GLM-compatible Reviewer and Builder real Pi RPC", result.stdout)

    def test_plan_fails_closed_for_non_pi_harnesses(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            azhou_integrations.main([COMPONENT, "plan", "--harness", "zcode"])
        self.assertEqual(2, error.exception.code)

    @unittest.skipUnless(shutil.which("node"), "Node is required for the Pi extension contract tests")
    def test_reviewer_dispatch_contract(self):
        fixture = ROOT / "packages" / COMPONENT / "test"
        result = subprocess.run(
            ["node", "--test", str(fixture / "index.test.mjs"), str(fixture / "dispatch-contract.test.mjs"), str(fixture / "dispatch-replay.test.mjs"), str(fixture / "native-reviewer.test.mjs"), str(fixture / "native-registry-bridge.test.mjs"), str(ROOT / "benchmarks" / COMPONENT / "cross-judge-contract.test.mjs")], capture_output=True, text=True, encoding="utf-8", check=False, timeout=20
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    @unittest.skipUnless(
        sys.platform == "darwin" and shutil.which("node")
        and os.environ.get("AZHOU_TEST_PI") and os.environ.get("AZHOU_TEST_CODEX_SANDBOX"),
        "requires explicit native Pi and macOS sandbox binaries",
    )
    def test_native_isolated_worker_receipts(self):
        fixture = ROOT / "packages" / COMPONENT / "test" / "pi-native-isolated-smoke.mjs"
        result = subprocess.run(
            ["node", str(fixture), os.environ["AZHOU_TEST_PI"], os.environ["AZHOU_TEST_CODEX_SANDBOX"]],
            capture_output=True, text=True, encoding="utf-8", check=False, timeout=75,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("synthetic provider only", result.stdout)


    @unittest.skipUnless(
        sys.platform == "darwin" and shutil.which("node")
        and os.environ.get("AZHOU_TEST_PI") and os.environ.get("AZHOU_TEST_NATIVE_SANDBOX"),
        "requires explicit native Pi and actual Mach-O sandbox launcher",
    )
    def test_native_reviewer_product_transport(self):
        fixture = ROOT / "packages" / COMPONENT / "test" / "native-reviewer-smoke.mjs"
        result = subprocess.run(
            ["node", str(fixture), os.environ["AZHOU_TEST_PI"], os.environ["AZHOU_TEST_NATIVE_SANDBOX"]],
            capture_output=True, text=True, encoding="utf-8", check=False, timeout=120,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("synthetic bridge", result.stdout)

    @unittest.skipUnless(
        sys.platform == "darwin" and shutil.which("node")
        and os.environ.get("AZHOU_TEST_PI") and os.environ.get("AZHOU_TEST_NATIVE_SANDBOX"),
        "requires explicit native Pi and actual Mach-O sandbox launcher",
    )
    def test_native_builder_product_transport(self):
        fixture = ROOT / "packages" / COMPONENT / "test" / "native-builder-smoke.mjs"
        result = subprocess.run(
            ["node", str(fixture), os.environ["AZHOU_TEST_PI"], os.environ["AZHOU_TEST_NATIVE_SANDBOX"]],
            capture_output=True, text=True, encoding="utf-8", check=False, timeout=120,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("native builder mediated read/write", result.stdout)

    @unittest.skipUnless(
        sys.platform == "darwin" and shutil.which("node")
        and os.environ.get("AZHOU_TEST_PI") and os.environ.get("AZHOU_TEST_NATIVE_SANDBOX"),
        "requires explicit native Pi and actual Mach-O sandbox launcher",
    )
    def test_native_reviewer_explicit_role_command(self):
        fixture = ROOT / "packages" / COMPONENT / "test" / "pi_native_smoke.py"
        result = subprocess.run(
            [sys.executable, str(fixture), os.environ["AZHOU_TEST_PI"]],
            capture_output=True, text=True, encoding="utf-8", check=False, timeout=240,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("PASS: explicit native role command", result.stdout)
        self.assertIn("PASS: explicit native builder command", result.stdout)
        self.assertIn("PASS: explicit model route preflight", result.stdout)
        self.assertIn("PASS: explicit native explainer command", result.stdout)
        self.assertIn("PASS: explicit native cross-judge command", result.stdout)
        self.assertIn("PASS: actual Pi SDK cross-judge wire redirect denied", result.stdout)
        self.assertIn("PASS: three-source explainer uses four requests; batched call rejected after one", result.stdout)
