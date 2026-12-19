from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import azhou_hub


ROOT = Path(__file__).resolve().parents[1]
SKILL = "super-azhou-info"


class ManagedLifecycleCliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name).resolve() / "project" / ".agents" / "skills"
        self.target.mkdir(parents=True)
        self.receipt = self.target / ".azhou" / "hub" / "receipts" / f"{SKILL}.json"
        self.installed = self.target / SKILL
        self.setup_args = (
            "setup", "--managed", "--receipt", self.receipt, "--skill", SKILL,
            "--target", self.target, "--mode", "copy",
        )

    def cli(self, *args: object, expected: int = 0) -> dict:
        process = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "azhou_hub.py"), *map(str, args), "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(expected, process.returncode, process.stderr + process.stdout)
        return json.loads(process.stdout)

    def install(self) -> None:
        preview = self.cli(*self.setup_args)
        self.assertEqual("dry_run", preview["status"])
        self.assertFalse(self.installed.exists())
        applied = self.cli(*self.setup_args, "--apply", "--plan-id", preview["planId"])
        self.assertEqual("pass", applied["status"])
        self.assertTrue(self.receipt.is_file())
        self.assertTrue((self.installed / "SKILL.md").is_file())

    def test_info_setup_doctor_managed_link(self) -> None:
        self.check_managed_full_flow("link")

    def test_info_setup_doctor_managed_copy(self) -> None:
        self.check_managed_full_flow("copy")

    def check_managed_full_flow(self, mode: str) -> None:
        skill = "super-session-insights"
        target = self.target
        installed = target / skill
        receipt_path = target / ".azhou" / "hub" / "receipts" / f"{skill}.json"
        setup = ("setup", "--managed", "--skill", skill, "--target", target, "--mode", mode)
        doctor = ("doctor", "--skill", skill, "--target", target)

        info = self.cli("info")
        self.assertIn(skill, info["installable_skills"])
        revision = info["revision"]["commit"]
        self.assertRegex(revision, r"^[0-9a-f]{40}$")

        preview = self.cli(*setup)
        self.assertEqual("dry_run", preview["status"])
        self.assertFalse(preview["applied"])
        self.assertEqual(receipt_path, Path(preview["planned_receipt"]))
        self.assertFalse(installed.exists())
        self.assertFalse(receipt_path.parent.exists())

        apply = ("--apply", "--plan-id", preview["planId"])
        unmanaged = tuple(arg for arg in setup if arg != "--managed")
        rejected = self.cli(*unmanaged, *apply, expected=1)
        self.assertIn("plan changed", rejected["error"])
        self.assertFalse(installed.exists())
        self.assertFalse(receipt_path.exists())

        applied = self.cli(*setup, *apply)
        self.assertEqual("pass", applied["status"])
        self.assertTrue(applied["applied"])
        self.assertEqual(receipt_path, Path(applied["receipt"]))
        receipt_bytes = receipt_path.read_bytes()
        receipt = json.loads(receipt_bytes)
        self.assertEqual("azhou-ai-hub.install-receipt.v2", receipt["schema"])
        self.assertEqual(revision, receipt["repo_commit"])
        self.assertEqual(mode, receipt["mode"])
        self.assertEqual(target, Path(receipt["target"]))
        item, = receipt["skills"]
        self.assertEqual(skill, item["name"])
        self.assertEqual(installed, Path(item["destination"]))
        self.assertEqual(mode == "link", installed.is_symlink())
        self.assertTrue((installed / "SKILL.md").is_file())

        healthy = self.cli(*doctor)
        checks = {check["name"]: check for check in healthy["checks"]}
        self.assertEqual("healthy", healthy["status"])
        self.assertEqual("pass", checks[f"target:{skill}"]["status"])
        self.assertEqual("pass", checks["target:hub-receipts"]["status"])
        self.assertIn("1 checkout-managed receipt(s) verified", checks["target:hub-receipts"]["details"])

        receipt_path.unlink()
        missing = self.cli(*doctor)
        check = next(check for check in missing["checks"] if check["name"] == "target:hub-receipts")
        self.assertEqual("pass", check["status"])
        self.assertEqual("0 checkout-managed receipt(s) verified in .azhou/hub/receipts", check["details"])

        receipt_path.write_bytes(b"invalid JSON")
        corrupt = self.cli(*doctor, expected=1)
        check = next(check for check in corrupt["checks"] if check["name"] == "target:hub-receipts")
        self.assertEqual("fail", check["status"])
        self.assertIn("cannot read receipt", check["details"])

        receipt_path.write_bytes(receipt_bytes)
        installed.rename(target / "displaced")
        displaced = self.cli(*doctor, expected=1)
        checks = {check["name"]: check for check in displaced["checks"]}
        self.assertEqual("unhealthy", displaced["status"])
        self.assertEqual("warn", checks[f"target:{skill}"]["status"])
        self.assertEqual("fail", checks["target:hub-receipts"]["status"])

    def test_setup_rejects_changed_state_after_review(self) -> None:
        preview = self.cli(*self.setup_args)
        self.assertEqual("dry_run", preview["status"])
        self.assertFalse(self.installed.exists())
        self.installed.mkdir()
        foreign = self.installed / "user-data.txt"
        foreign.write_text("user data\n", encoding="utf-8")

        result = self.cli(*self.setup_args, "--apply", "--plan-id", preview["planId"], expected=1)
        self.assertEqual("fail", result["status"])
        self.assertIn("plan changed", result.get("error", ""))
        self.assertNotEqual(preview["planId"], result["planId"])
        self.assertEqual("user data\n", foreign.read_text(encoding="utf-8"))
        self.assertFalse(self.receipt.exists())

    def test_repair_rechecks_after_install_disappears(self) -> None:
        self.install()
        args = ("repair", "--receipt", self.receipt, "--target", self.target)
        preview = self.cli(*args)
        self.assertEqual("current", preview["skills"][0]["status"])
        self.assertNotIn("planId", preview)
        shutil.rmtree(self.installed)

        result = self.cli(*args, "--apply")
        self.assertEqual("pass", result["status"])
        self.assertEqual("repaired", result["skills"][0]["status"])
        self.assertTrue((self.installed / "SKILL.md").is_file())

    def test_migrate_rechecks_edited_install(self) -> None:
        self.install()
        args = ("migrate", "--receipt", self.receipt, "--target", self.target, "--mode", "link")
        preview = self.cli(*args)
        self.assertEqual("dry_run", preview["status"])
        self.assertNotIn("planId", preview)
        content = self.installed / "SKILL.md"
        original = content.read_bytes()
        changed = original + b"\nuser change\n"
        content.write_bytes(changed)

        result = self.cli(*args, "--apply", expected=1)
        self.assertEqual("fail", result["status"])
        self.assertEqual("conflict", result["skills"][0]["status"])
        self.assertEqual(changed, content.read_bytes())
        self.assertFalse(self.installed.is_symlink())
        content.write_bytes(original)
        self.assertEqual("pass", self.cli(*args, "--apply")["status"])
        self.assertTrue(self.installed.is_symlink())
        self.assertEqual("link", json.loads(self.receipt.read_text(encoding="utf-8"))["mode"])

    def test_uninstall_rechecks_edited_install(self) -> None:
        self.install()
        args = ("uninstall", "--receipt", self.receipt, "--target", self.target)
        preview = self.cli(*args)
        self.assertEqual("current", preview["skills"][0]["status"])
        self.assertNotIn("planId", preview)
        content = self.installed / "SKILL.md"
        original = content.read_bytes()
        changed = original + b"\nuser change\n"
        content.write_bytes(changed)
        receipt_bytes = self.receipt.read_bytes()

        result = self.cli(*args, "--apply", expected=1)
        self.assertEqual("fail", result["status"])
        self.assertEqual("conflict", result["skills"][0]["status"])
        self.assertEqual(changed, content.read_bytes())
        self.assertEqual(receipt_bytes, self.receipt.read_bytes())
        content.write_bytes(original)
        self.assertEqual("pass", self.cli(*args, "--apply")["status"])
        self.assertFalse(self.installed.exists())
        self.assertEqual(receipt_bytes, self.receipt.read_bytes())
        records = list((self.target / ".azhou" / "hub" / "uninstalled").iterdir())
        self.assertEqual(1, len(records))
        self.assertTrue(os.path.samefile(records[0], self.receipt))
        doctor = self.cli("doctor", "--target", self.target, "--skill", SKILL)
        self.assertEqual("pass", next(c for c in doctor["checks"] if c["name"] == "target:hub-receipts")["status"])

    def test_device_only_receipt_drift_keeps_the_managed_lifecycle_usable(self) -> None:
        self.install()
        package_bytes = {path.relative_to(self.installed): path.read_bytes() for path in self.installed.rglob("*") if path.is_file()}
        receipt = json.loads(self.receipt.read_text(encoding="utf-8"))
        identity = receipt["skills"][0]["installed_identity"]
        self.assertEqual(self.installed.stat().st_dev, identity["device"])
        receipt["skills"][0]["installed_identity"]["device"] = identity["device"] + 1
        receipt["integrity_digest"] = azhou_hub._receipt_digest(receipt)
        self.receipt.write_text(json.dumps(receipt), encoding="utf-8")
        drifted = self.receipt.read_bytes()

        doctor = self.cli("doctor", "--target", self.target, "--skill", SKILL)
        checks = {check["name"]: check for check in doctor["checks"]}
        self.assertEqual("healthy", doctor["status"])
        self.assertEqual("pass", checks[f"target:{SKILL}"]["status"])
        self.assertEqual("pass", checks["target:hub-receipts"]["status"])
        self.assertEqual("current", self.cli(*self.setup_args)["skills"][0]["status"])
        repair = self.cli("repair", "--receipt", self.receipt, "--target", self.target)
        self.assertEqual("current", repair["skills"][0]["status"])
        migrate = self.cli("migrate", "--receipt", self.receipt, "--target", self.target, "--mode", "link")
        self.assertEqual("planned", migrate["skills"][0]["status"])
        preview = self.cli("uninstall", "--receipt", self.receipt, "--target", self.target)
        self.assertEqual("current", preview["skills"][0]["status"])
        self.assertEqual(drifted, self.receipt.read_bytes())
        self.assertEqual(package_bytes, {path.relative_to(self.installed): path.read_bytes() for path in self.installed.rglob("*") if path.is_file()})

        removed = self.cli("uninstall", "--receipt", self.receipt, "--target", self.target, "--apply")
        self.assertEqual("removed", removed["skills"][0]["status"])
        self.assertFalse(self.installed.exists())
        self.assertEqual(1, len(list((self.target / ".azhou" / "hub" / "uninstalled").iterdir())))
        after = self.cli("doctor", "--target", self.target, "--skill", SKILL)
        self.assertEqual("pass", next(c for c in after["checks"] if c["name"] == "target:hub-receipts")["status"])


if __name__ == "__main__":
    unittest.main()
