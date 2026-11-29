from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import check_repository


class PythonCommentRatchetTests(TestCase):
    def check_files(self, sources, baseline=None):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            files = []
            for relative, text in sources.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                files.append(path)
            with patch.object(check_repository, "PYTHON_COMMENT_BASELINE", baseline or {}):
                return check_repository.check_python_comment_ratchet(files, root)

    def test_keeps_shebang_and_hashes_in_literals_and_leaves_other_paths_outside_scope(self):
        self.assertEqual([], self.check_files({
            "scripts/example.py": '#!/usr/bin/env python3\n"""# text"""\nvalue = "# text"\n',
            "scripts/example.sh": "# shell\n",
            "tests/example.py": "# outside the initial scope\n",
        }))

    def test_flags_standalone_and_inline_comments_in_nested_scripts(self):
        self.assertEqual([
            "scripts/nested/run.py:1:1: Python comment outside the ratchet",
            "scripts/nested/run.py:2:15: Python comment outside the ratchet",
            "scripts/nested/run.py:3:1: Python comment outside the ratchet",
        ], self.check_files({
            "scripts/nested/run.py": '# added\nvalue = "#"   # inline\n#!/usr/bin/env python3\n',
        }))

    def test_exact_baseline_moves_by_line_and_cannot_be_used_twice_or_in_another_file(self):
        baseline = {"scripts/legacy.py": ("# legacy",)}
        self.assertEqual([
            "scripts/legacy.py:4:1: Python comment outside the ratchet",
            "scripts/new.py:1:1: Python comment outside the ratchet",
        ], self.check_files({
            "scripts/legacy.py": "value = 1\n\n# legacy\n# legacy\n",
            "scripts/new.py": "# legacy\n",
        }, baseline))

    def test_same_count_substitution_fails_and_deletion_requires_pruning(self):
        path = "scripts/legacy.py"
        baseline = {path: ("# legacy",)}
        stale = f"remove unused Python comment baseline entry: {path}: # legacy"
        self.assertEqual([f"{path}:1:1: Python comment outside the ratchet", stale],
                         self.check_files({path: "# substitute\n"}, baseline))
        self.assertEqual([stale], self.check_files({path: "value = 1\n"}, baseline))
        self.assertEqual([stale], self.check_files({}, baseline))

    def test_unreadable_token_stream_fails_closed(self):
        errors = self.check_files({"scripts/broken.py": '"""unterminated\n'})
        self.assertEqual(1, len(errors))
        self.assertIn("cannot tokenize Python source scripts/broken.py", errors[0])
