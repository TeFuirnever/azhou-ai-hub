"""Offline proof of the Pi statechart adapter, with explicit verifier opt-in."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts import integration_common as common
from scripts import integration_engineering_kit as kit

PIN = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"

class StatechartProjectionTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node required for statechart entrypoint")
    def test_missing_unapproved_and_wrong_prerequisites_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            output = root / "kit"
            kit.build("pi", output, common.ROOT)
            entry = output / "skills/statechart/scripts/check-tla.mjs"
            self.assertTrue(entry.is_file())
            env = os.environ.copy()
            env.pop("TLA2TOOLS", None)
            env.pop("JAVA", None)
            spec = root / "Model.tla"
            out = root / "out"
            spec.write_text("unused", encoding="utf-8")
            cmd = ["node", str(entry), str(spec), "--out", str(out)]
            def run(argv=cmd):
                result = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=10)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(out.exists())
                return result.stderr
            self.assertIn("TLA2TOOLS", run())
            fake = root / "wrong.jar"
            fake.write_bytes(b"not TLC")
            env["TLA2TOOLS"] = str(fake)
            env["JAVA"] = str(root / "missing-java")
            self.assertIn("checksum", run())
            self.assertIn("TLA+", run(["node", str(entry), "Proof.lean", "--out", str(out)]))

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_TLC") and os.environ.get("AZHOU_TEST_JAVA") and shutil.which("node"),
                         "official TLC jar and Java required explicitly")
    def test_actual_tlc_checks_green_and_broken_model_and_draws_chart(self):
        jar = Path(os.environ["AZHOU_TEST_TLC"]).resolve()
        self.assertEqual(hashlib.sha256(jar.read_bytes()).hexdigest(), PIN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            output = root / "kit"
            kit.build("pi", output, common.ROOT)
            entry = output / "skills/statechart/scripts/check-tla.mjs"
            env = os.environ.copy()
            env["TLA2TOOLS"] = str(jar)
            env["JAVA"] = str(Path(os.environ["AZHOU_TEST_JAVA"]).resolve())
            spec = root / "Counter.tla"
            spec.write_text("---- MODULE Counter ----\nEXTENDS Naturals\nVARIABLE x\nInit == x = 0\nInc == /\\ x < 2 /\\ x' = x + 1\nDone == /\\ x = 2 /\\ UNCHANGED x\nNext == Inc \\/ Done\nSafe == x <= 2\nBroken == x < 2\n====\n", encoding="utf-8")
            cfg = root / "Counter.cfg"
            source = spec.read_bytes()
            cfg.write_text("INIT Init\nNEXT Next\nINVARIANT Safe\n", encoding="utf-8")
            def rejected(out, argv=()):
                result = subprocess.run(["node", str(entry), str(spec), "--config", str(cfg), "--out", str(out), *argv],
                                        cwd=root, env=env, text=True, encoding="utf-8", capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            java = env.pop("JAVA")
            blocked = root / "missing-java-output"
            rejected(blocked)
            self.assertFalse(blocked.exists())
            nonexec = root / "nonexec"
            nonexec.write_bytes(b"not java")
            nonexec.chmod(0o600)
            if os.name != "nt":
                env["JAVA"] = str(nonexec)
                rejected(blocked)
                self.assertFalse(blocked.exists())
            env["JAVA"] = java
            foreign = root / "foreign"
            foreign.mkdir()
            rejected(foreign / "out")
            self.assertEqual(list(foreign.iterdir()), [])
            if os.name != "nt":
                linked = root / "linked"
                linked.symlink_to(foreign, target_is_directory=True)
                rejected(linked / "out")
                self.assertEqual(list(foreign.iterdir()), [])
            reserved = root / "reserved"
            reservation = Path(str(reserved) + ".pi-statechart-lock")
            reservation.mkdir()
            rejected(reserved)
            self.assertFalse(reserved.exists())
            self.assertTrue(reservation.is_dir())
            rejected(root / "invalid-flag", ("--unknown",))
            rejected(nonexec / "not-a-directory")
            missing = root / "missing-config-output"
            rejected(missing, ("--config", str(root / "missing.cfg")))
            self.assertFalse(missing.exists())
            for name, code, expected in (("Safe", 0, "Safe"), ("Broken", 1, "Broken")):
                cfg.write_text(f"INIT Init\nNEXT Next\nINVARIANT {name}\n", encoding="utf-8")
                out = root / name
                result = subprocess.run(["node", str(entry), str(spec), "--config", str(cfg), "--out", str(out)],
                                        cwd=root, env=env, text=True, encoding="utf-8", capture_output=True, timeout=90)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                report = (out / "report.md").read_text(encoding="utf-8")
                chart = (out / "chart.mmd").read_text(encoding="utf-8")
                self.assertIn(expected, report)
                self.assertIn("stateDiagram-v2", chart)
                self.assertTrue((out / "tlc.out").is_file())
                self.assertFalse(Path(str(out) + ".pi-statechart-lock").exists())
                if code == 1:
                    self.assertIn("bugPath", chart)
                    self.assertIn("shortest", report.lower())
                before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
                overwrite = subprocess.run(["node", str(entry), str(spec), "--config", str(cfg), "--out", str(out)],
                                           cwd=root, env=env, text=True, encoding="utf-8", capture_output=True, timeout=10)
                self.assertEqual(overwrite.returncode, 2)
                self.assertEqual(before, {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()})
            self.assertEqual(spec.read_bytes(), source)
            runtime = entry.parent / "statechart.ts"
            runtime.rename(runtime.with_suffix(".unavailable"))
            blocked = root / "missing-runtime"
            rejected(blocked)
            self.assertFalse(blocked.exists())
            self.assertFalse(Path(str(blocked) + ".pi-statechart-lock").exists())
