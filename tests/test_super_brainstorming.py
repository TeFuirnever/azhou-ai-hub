"""Package integrity tests for skills/super-brainstorming.

The package adapts obra/superpowers tag v7.0.2 (commit 22f0b463...):
verbatim files are pinned against the upstream pin, local anchor-span
digests are pinned, and full local digests cover every byte of
the five delta files, whose upstream SHA-256 anchors are recorded in
provenance.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.check_repository import (
    INSTALLABLE_SKILL_PATHS,
    RENAMED_AWAY_SKILLS,
    SKILL_BRAND_CONTRACTS,
)


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "skills" / "super-brainstorming"

UPSTREAM_COMMIT = "22f0b463e7a5e579904dd6211a520321035526f7"

UPSTREAM_SHA256 = {
    "SKILL.md": "2c9ca71f94886f9ca9f4aef055f7cafb3e1a9bdf3aeebf8f4cb547c69405d207",
    "builder-check-prompt.md": "36d51a4723d6f0a3ce5811a0ea3b3a8424f07533947e1355f5d8cb8cce40c55e",
    "visual-companion.md": "6ffcb038b53254bd31debaa15e12dcd4ff24bd63d690e0b644ac6396701cf2e2",
    "scripts/server.cjs": "763abf96510e0b892a1141397b31aa82ef900cf87ed34dde94bc8782baf4a7ca",
    "scripts/start-server.sh": "314dd68dc00e8dd94c7491aca8a5f004c7fddffc161e2b07482f29f48d13659a",
    "scripts/stop-server.sh": "0b5ccbbd57f62d3ed88993f7940b5ee0e5c0fc9b21c550c623da4f6292e47daf",
    "scripts/frame-template.html": "6a8a4e58bd6a44b904e2e3c57de774481d909204597e1498de53f1b2fecc4c4e",
    "scripts/helper.js": "43c6d69954a46ec34a2a262bcc62a9a7e83e839c739f199cb72646d397c686e3",
}
UPSTREAM_LICENSE_SHA256 = "a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400"

VERBATIM_FILES = (
    "builder-check-prompt.md",
    "scripts/start-server.sh",
    "scripts/helper.js",
)

DELTA_FILE_SHA256 = {
    "SKILL.md": "0b04e7aa0d6783ba81b655571d2059f014db5e4ea87065217ac6944f078bced0",
    "visual-companion.md": "0d00eeb35af93d8d822f2cde5088992ca442f1df87fcb6080f31142c66ff461c",
    "scripts/server.cjs": "06906cfa7b3ccb68fb1be76ee237a12bd8854b3d8c43ffe2c646198cb9f0d21a",
    "scripts/stop-server.sh": "a9eece9a2abfd790aab39ff7dd4de9b09bb9ca99acafe734b077e3bef81f3fab",
    "scripts/frame-template.html": "e75dcce1c6e0c68f3554573d34e236ba787eb1f5f0f109f6dca034d0dfa66601",
}

EXPECTED_FILES = frozenset(
    {
        "SKILL.md",
        "LICENSE",
        "builder-check-prompt.md",
        "visual-companion.md",
        "references/provenance.md",
        "references/setup.md",
        "references/brand-layer.md",
        "references/upstream-compatibility.md",
        "scripts/server.cjs",
        "scripts/start-server.sh",
        "scripts/stop-server.sh",
        "scripts/frame-template.html",
        "scripts/helper.js",
    }
)

SEGMENTS = {
    "SKILL.md": (
        ("## Red Flags", None, "014a99130262e31b5aeb5cbc60cf2d531ceaf70eed98e51969fe8ebdda4b4470"),
        ("## The Conversation", "## Play It Back", "460a430f91b9e47563c645e0628bb50ee381d62e3723026379a63b612c8b546c"),
    ),
    "visual-companion.md": (
        ("**Launching the server by platform:**", None, "295ba52fcba12be372f776fa2f0209f13ef190256fc95276a43515f9587baaa5"),
    ),
    "scripts/server.cjs": (
        ("function brandMarkup() {", None, "f76e4de24366cf94a9a0ca23dd024e54801ae130bb303ca4b1b1d07a1b4ff78d"),
    ),
    "scripts/frame-template.html": (
        ("<!DOCTYPE", "<style>", "ac79f21fff31d746f97bc28d783ace6a86c59ea08b6b42c8d550204c7aeffa68"),
    ),
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def segment_digest(text: str, start: str, end: str | None) -> str:
    begin = 0 if start is None else text.index(start)
    stop = len(text) if end is None else text.index(end)
    return sha256_text(text[begin:stop])


class SuperBrainstormingPackageTest(unittest.TestCase):
    def test_verbatim_files_match_upstream_pin(self) -> None:
        for relative in VERBATIM_FILES:
            with self.subTest(file=relative):
                local = (PACKAGE / relative).read_bytes()
                self.assertEqual(
                    hashlib.sha256(local).hexdigest(),
                    UPSTREAM_SHA256[relative],
                    f"{relative} drifted from the upstream pin {UPSTREAM_COMMIT[:12]}",
                )

    def test_license_matches_upstream_root_license(self) -> None:
        local = (PACKAGE / "LICENSE").read_bytes()
        self.assertEqual(hashlib.sha256(local).hexdigest(), UPSTREAM_LICENSE_SHA256)
        mirrored = (ROOT / "LICENSES" / "Obra-Superpowers-MIT.txt").read_bytes()
        self.assertEqual(mirrored, local)

    def test_package_file_set_is_exhaustive(self) -> None:
        present = {
            path.relative_to(PACKAGE).as_posix()
            for path in PACKAGE.rglob("*")
            if path.is_file()
        }
        self.assertEqual(present, set(EXPECTED_FILES))

    def test_provenance_records_upstream_drift_anchors(self) -> None:
        provenance = (PACKAGE / "references" / "provenance.md").read_text(encoding="utf-8")
        for relative, digest in UPSTREAM_SHA256.items():
            with self.subTest(file=relative):
                self.assertIn(digest, provenance)
        self.assertIn(UPSTREAM_LICENSE_SHA256, provenance)
        self.assertIn(UPSTREAM_COMMIT, provenance)

    def test_anchor_span_digests_are_pinned(self) -> None:
        for relative, segments in SEGMENTS.items():
            text = (PACKAGE / relative).read_text(encoding="utf-8")
            for start, end, digest in segments:
                with self.subTest(file=relative, start=start):
                    self.assertEqual(segment_digest(text, start, end), digest)

    def test_delta_files_match_full_local_digests(self) -> None:
        for relative, digest in DELTA_FILE_SHA256.items():
            with self.subTest(file=relative):
                local = (PACKAGE / relative).read_bytes()
                self.assertEqual(
                    hashlib.sha256(local).hexdigest(),
                    digest,
                    f"{relative} drifted from its pinned local bytes",
                )

    def test_skill_md_keeps_deltas_and_foundation(self) -> None:
        text = (PACKAGE / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Azhou skill. Renamed from brainstorming (the old name still triggers this skill).", text)
        self.assertIn("🦊 阿舟 · Brainstorming", text)
        self.assertNotIn("superpowers:writing-plans", text)
        self.assertNotIn("docs/superpowers/specs/", text)
        self.assertIn("Classification: `adapted`", (PACKAGE / "references" / "provenance.md").read_text(encoding="utf-8"))

    def test_brand_contract_registered(self) -> None:
        key = "skills/super-brainstorming/SKILL.md"
        self.assertIn(key, INSTALLABLE_SKILL_PATHS)
        self.assertIn(key, SKILL_BRAND_CONTRACTS)
        contract = SKILL_BRAND_CONTRACTS[key]
        self.assertEqual(contract["display_name"], "Brainstorming")
        self.assertIn("brand_path", contract)
        self.assertEqual(RENAMED_AWAY_SKILLS.get("brainstorming"), "super-brainstorming")

    def test_startup_line_consistent_between_contract_files(self) -> None:
        contract = SKILL_BRAND_CONTRACTS["skills/super-brainstorming/SKILL.md"]
        startup = contract["startup"]
        self.assertIn(startup, (PACKAGE / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn(startup, (PACKAGE / "references" / "brand-layer.md").read_text(encoding="utf-8"))

    def test_first_question_anchor_is_available_in_the_entry(self) -> None:
        anchor = "🧭 探询开始（stage=questions, focus=<area>）"
        entry = (PACKAGE / "SKILL.md").read_text(encoding="utf-8")
        layer = (PACKAGE / "references" / "brand-layer.md").read_text(encoding="utf-8")
        self.assertIn(f"| design conversation opened | `{anchor}` |", layer)
        self.assertEqual(entry.count(anchor), 1)

    def test_showcase_scene_is_metadata_sanitized(self) -> None:
        import struct

        scene = ROOT / "assets" / "skills" / "super-brainstorming-effect.png"
        data = scene.read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "7a6885b4bdb3f12b4a7b56ab885f6e366a9a4428fb630121927dee14c36da412",
        )
        chunks = []
        offset = 8
        while offset < len(data):
            (length,) = struct.unpack(">I", data[offset : offset + 4])
            chunks.append(data[offset + 4 : offset + 8].decode("ascii"))
            offset += 12 + length
        self.assertEqual(set(chunks), {"IHDR", "IDAT", "IEND"})
        self.assertEqual(chunks[0], "IHDR")
        self.assertEqual(chunks[-1], "IEND")


@unittest.skipIf(os.name == "nt", "POSIX shell scripts")
@unittest.skipUnless(shutil.which("bash"), "bash is not available")
class StopServerCleanupGuardTest(unittest.TestCase):
    STOP_SCRIPT = PACKAGE / "scripts" / "stop-server.sh"

    def _spawn_session_server(self, session_dir: Path, server_id: str) -> int:
        state_dir = session_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "server-instance-id").write_text(server_id + "\n", encoding="utf-8")
        launcher = (
            "import subprocess, sys; "
            "proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)', sys.argv[1]], "
            "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); "
            "print(proc.pid)"
        )
        pid = int(
            subprocess.check_output(
                [sys.executable, "-c", launcher, f"--brainstorm-server-id={server_id}"],
                text=True,
                encoding="utf-8",
            ).strip()
        )
        self.addCleanup(self._terminate_pid, pid)
        (state_dir / "server.pid").write_text(f"{pid}\n", encoding="utf-8")
        return pid

    @staticmethod
    def _terminate_pid(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def _run_stop(self, session_arg: str) -> dict[str, object]:
        result = subprocess.run(
            ["bash", str(self.STOP_SCRIPT), session_arg],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return json.loads(result.stdout.strip())

    def test_traversal_path_is_not_deleted(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="bs-outside-", dir="/var/tmp"))
        self.addCleanup(lambda: shutil.rmtree(outside, ignore_errors=True))
        sentinel = outside / "keep.txt"
        sentinel.write_text("keep\n", encoding="utf-8")
        self._spawn_session_server(outside, "a" * 32)
        traversal = f"/tmp/../var/tmp/{outside.name}"
        payload = self._run_stop(traversal)
        self.assertEqual("stopped", payload.get("status"))
        self.assertTrue(sentinel.is_file())

    def test_symlink_under_tmp_is_not_deleted(self) -> None:
        outside = Path(tempfile.mkdtemp(prefix="bs-outside-", dir="/var/tmp"))
        self.addCleanup(lambda: shutil.rmtree(outside, ignore_errors=True))
        sentinel = outside / "keep.txt"
        sentinel.write_text("keep\n", encoding="utf-8")
        link_path = Path(f"/tmp/brainstorm-symlink-{os.getpid()}-{id(self)}")
        if link_path.exists() or link_path.is_symlink():
            link_path.unlink()
        link_path.symlink_to(outside)
        self.addCleanup(lambda: link_path.unlink() if link_path.is_symlink() else None)
        self._spawn_session_server(outside, "b" * 32)
        payload = self._run_stop(str(link_path))
        self.assertEqual("stopped", payload.get("status"))
        self.assertTrue(sentinel.is_file())

    def test_project_backed_session_under_tmp_is_not_deleted(self) -> None:
        proj_root = Path(tempfile.mkdtemp(prefix="bs-proj-", dir="/tmp"))
        self.addCleanup(lambda: shutil.rmtree(proj_root, ignore_errors=True))
        session_dir = proj_root / ".superpowers" / "brainstorm" / "123"
        self._spawn_session_server(session_dir, "c" * 32)
        mockup = session_dir / "mockup.html"
        mockup.write_text("<h1>keep</h1>", encoding="utf-8")
        payload = self._run_stop(str(session_dir))
        self.assertEqual("stopped", payload.get("status"))
        self.assertTrue(mockup.is_file())

    def test_ephemeral_brainstorm_dir_under_tmp_is_deleted(self) -> None:
        session_dir = Path(tempfile.mkdtemp(prefix="brainstorm-test-", dir="/tmp"))
        self.addCleanup(lambda: shutil.rmtree(session_dir, ignore_errors=True))
        self._spawn_session_server(session_dir, "d" * 32)
        payload = self._run_stop(str(session_dir))
        self.assertEqual("stopped", payload.get("status"))
        self.assertFalse(session_dir.exists())


if __name__ == "__main__":
    unittest.main()
