import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts import engineering_kit_workflow_projection as workflows
from scripts import integration_engineering_kit as kit


class WorkflowProjectionTest(unittest.TestCase):
    def test_projection_preserves_identity_and_rejects_missing_hard_companion(self):
        source = kit._pstack(Path(__file__).resolve().parents[1], "skills-root")
        for name in workflows.WORKFLOWS:
            data = (source / "skills" / name / "SKILL.md").read_bytes()
            with self.subTest(name=name):
                projected = workflows.project(name, data, workflows.WORKFLOWS | {"bro"})
                self.assertIn(("name: " + name).encode(), projected)
                self.assertNotIn(b"../statechart/SKILL.md", projected)
                self.assertNotIn(b".cursor/skills", projected)
                if name in ("ketchup", "ketchup-video"):
                    with self.assertRaisesRegex(ValueError, "missing hard dependency"):
                        workflows.project(name, data, frozenset())

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_Z3"), "requires explicit Z3 binary")
    def test_formal_verifier_detects_real_mutant_and_stale_description(self):
        binary = Path(os.environ["AZHOU_TEST_Z3"]).resolve(strict=True)
        with tempfile.TemporaryDirectory() as directory:
            code = Path(directory) / "bounds.smt2"
            good = "(declare-const x Int)\n(assert (and (>= x 0) (<= x 100)))\n(assert (> x 100))\n(check-sat)\n"
            code.write_text(good, encoding="utf-8")
            def check(path):
                return subprocess.check_output([str(binary), str(path)], text=True, encoding="utf-8").strip()
            self.assertEqual(check(code), "unsat")
            stale = Path(directory) / "stale.smt2"
            shutil.copyfile(code, stale)
            code.write_text(good.replace("(and (>= x 0) (<= x 100))", "(>= x 0)"), encoding="utf-8")
            self.assertEqual(check(stale), "unsat")
            self.assertEqual(check(code), "sat")
            code.write_text(good, encoding="utf-8")
            self.assertEqual(check(code), "unsat")

    @unittest.skipUnless(os.environ.get("AZHOU_TEST_FFMPEG"), "requires explicit FFmpeg binary")
    def test_local_video_artifact_holds_and_no_overwrite(self):
        binary = Path(os.environ["AZHOU_TEST_FFMPEG"]).resolve(strict=True)
        with tempfile.TemporaryDirectory() as directory:
            from PIL import Image, ImageDraw, ImageFont
            base = Path(directory)
            names = ("Review pending", "Review accepted")
            for index, title in enumerate(names):
                image = Image.new("RGB", (480, 270), (250, 248, 244))
                draw = ImageDraw.Draw(image)
                draw.rounded_rectangle((30, 30, 450, 205), radius=16,
                                       fill=(235, 182, 130) if index == 0 else (171, 212, 180))
                draw.text((60, 100), title, font=ImageFont.load_default(size=28), fill=(35, 35, 35))
                draw.rectangle((0, 222, 480, 270), fill=(35, 35, 35))
                draw.text((20, 234), ("The review still needs evidence." if index == 0
                                     else "The verified change may proceed."),
                          font=ImageFont.load_default(size=17), fill=(250, 250, 250))
                image.save(base / f"slide{index}.png")
            movie = base / "summary.mp4"
            cmd = [str(binary), "-hide_banner", "-loglevel", "error", "-n",
                   "-loop", "1", "-framerate", "10", "-t", "4", "-i", str(base / "slide0.png"),
                   "-loop", "1", "-framerate", "10", "-t", "4", "-i", str(base / "slide1.png"),
                   "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
                   "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(movie)]
            subprocess.run(cmd, check=True, capture_output=True)
            raw = subprocess.check_output([str(binary), "-v", "error", "-i", str(movie),
                                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            frame_size = 480 * 270 * 3
            frames = len(raw) // frame_size
            self.assertEqual(frames, 80)
            self.assertEqual(len(raw) % frame_size, 0)
            offset = (100 * 480 + 40) * 3
            sample = [raw[i * frame_size + offset:i * frame_size + offset + 3] for i in range(frames)]
            self.assertTrue(all(color[0] > color[1] for color in sample[:40]))
            self.assertTrue(all(color[0] < color[1] for color in sample[40:]))
            strip = (230 * 480 + 5) * 3
            self.assertTrue(all(max(raw[i * frame_size + strip:i * frame_size + strip + 3]) < 55
                                for i in range(frames)))
            previous = movie.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(movie.read_bytes(), previous)
