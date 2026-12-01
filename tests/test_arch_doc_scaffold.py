from __future__ import annotations

import errno
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / 'skills' / 'super-arch-doc' / 'scripts' / 'new_doc.py'
SPEC = importlib.util.spec_from_file_location('arch_doc_scaffold', SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def run_scaffold(out: Path, profile: str = 'design-doc') -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), profile, 'ARCH-2026-099', 'Synthetic system', '--out', str(out)],
        capture_output=True, text=True, encoding='utf-8', check=False,
    )


class ArchDocScaffoldTest(unittest.TestCase):
    def test_each_profile_has_no_broken_template_links(self) -> None:
        verifier = SCRIPT.with_name('verify_doc.py')
        with tempfile.TemporaryDirectory() as directory:
            for profile in MODULE.PROFILES:
                with self.subTest(profile=profile):
                    out = Path(directory) / profile / 'document.md'
                    created = run_scaffold(out, profile)
                    self.assertEqual(0, created.returncode, created.stdout + created.stderr)
                    checked = subprocess.run([sys.executable, str(verifier), str(out)], capture_output=True, text=True, encoding='utf-8')
                    self.assertEqual(0, checked.returncode, checked.stdout + checked.stderr)
                    body = out.read_text(encoding='utf-8')
                    self.assertIn('https://', body)
                    self.assertIn('Synthetic system', body.splitlines()[0])
                    if profile == 'design-doc':
                        for name in ('references/templates/prd.md', 'references/templates/software-implementation-architecture.md', 'references/templates/feature-detailed-design.md', 'references/adr-template.md', 'references/templates/industry-best-practice-baseline.md'):
                            self.assertIn(f'super-arch-doc skill 内 {name}', body)

    def test_title_is_not_rewritten_as_a_template_reference(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'document.md'
            title = '[Project](prd.md)'
            result = subprocess.run([sys.executable, str(SCRIPT), 'software-implementation-architecture', 'ARCH-2026-099', title, '--out', str(out)], capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(title, out.read_text(encoding='utf-8'))

    def test_existing_output_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'document.md'
            first = run_scaffold(out)
            self.assertEqual(0, first.returncode, first.stdout + first.stderr)
            original = out.read_bytes()
            second = run_scaffold(out)
            self.assertEqual(1, second.returncode, second.stdout + second.stderr)
            self.assertIn('output already exists', second.stdout)
            self.assertEqual(original, out.read_bytes())

    def test_dangling_symlink_is_not_followed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'document.md'
            target = Path(directory) / 'other.md'
            try:
                out.symlink_to(target)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f'symlink unavailable: {type(exc).__name__}')
            result = run_scaffold(out)
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertTrue(out.is_symlink())
            self.assertFalse(target.exists())

    def test_competing_file_created_before_publish_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'new' / 'document.md'
            original_mkdir = Path.mkdir

            def mkdir_then_compete(path, *args, **kwargs):
                result = original_mkdir(path, *args, **kwargs)
                if path == out.parent:
                    out.write_text('another writer', encoding='utf-8')
                return result

            args = ['new_doc.py', 'design-doc', 'ARCH-2026-099', 'Synthetic system', '--out', str(out)]
            with patch.object(sys, 'argv', args), patch.object(Path, 'mkdir', autospec=True, side_effect=mkdir_then_compete), redirect_stdout(io.StringIO()):
                result = MODULE.main()
            self.assertEqual(1, result)
            self.assertEqual('another writer', out.read_text(encoding='utf-8'))

    def test_partial_write_is_reported_and_left_for_inspection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            original_open = Path.open

            class FailingWriter:
                def __init__(self, stream):
                    self.stream = stream

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    self.stream.close()

                def write(self, text):
                    self.stream.write(text[:10])
                    self.stream.flush()
                    raise OSError(error_number, 'synthetic write failure')

            def open_with_failure(path, mode='r', *args, **kwargs):
                stream = original_open(path, mode, *args, **kwargs)
                return FailingWriter(stream) if path == out and mode == 'x' else stream

            for error_number in (errno.ENOSPC, errno.EEXIST):
                with self.subTest(error_number=error_number):
                    out = Path(directory) / f'document-{error_number}.md'
                    args = ['new_doc.py', 'design-doc', 'ARCH-2026-099', 'Synthetic system', '--out', str(out)]
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with patch.object(sys, 'argv', args), patch.object(Path, 'open', autospec=True, side_effect=open_with_failure), redirect_stdout(stdout), redirect_stderr(stderr):
                        result = MODULE.main()
                    self.assertEqual(1, result)
                    self.assertTrue(out.is_file())
                    self.assertIn('partial', stderr.getvalue())
                    self.assertNotIn('scaffolded:', stdout.getvalue())

    def test_parent_creation_failure_reports_no_scaffold(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'unavailable' / 'document.md'
            args = ['new_doc.py', 'design-doc', 'ARCH-2026-099', 'Synthetic system', '--out', str(out)]
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(sys, 'argv', args), patch.object(Path, 'mkdir', side_effect=PermissionError(errno.EACCES, 'synthetic denial')), redirect_stdout(stdout), redirect_stderr(stderr):
                result = MODULE.main()
            self.assertEqual(1, result)
            self.assertFalse(out.exists())
            self.assertIn('cannot prepare output directory', stderr.getvalue())
            self.assertNotIn('scaffolded:', stdout.getvalue())
