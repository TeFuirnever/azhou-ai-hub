from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(
    os.name == 'posix' and hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY')
    and os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd
    and os.stat in os.supports_follow_symlinks and os.listdir in os.supports_fd,
    'safe directory descriptor operations are unavailable',
)
class CopyUpdatePreviewCliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.checkout = self.root / 'checkout'
        self.project = self.root / 'project'
        self.backup = self.project / 'backups'
        self.backup.mkdir(parents=True)
        self.scripts = self.checkout / 'scripts'
        self.scripts.mkdir(parents=True)
        original = Path(__file__).resolve().parents[1] / 'scripts'
        for name in ('azhou_hub.py', 'azhou_runtime_state.py', 'azhou_copy_update_plan.py'):
            shutil.copyfile(original / name, self.scripts / name)
        self.hub_source = self.checkout / 'skills' / 'sample'
        self.book_source = self.checkout / '.agents' / 'skills' / 'sample-book'
        self.installed = self.project / '.agents' / 'skills'
        for directory in (self.hub_source, self.book_source, self.installed / 'sample', self.installed / 'sample-book'):
            directory.mkdir(parents=True)
            (directory / 'SKILL.md').write_text(f'fixture {directory}', encoding='utf-8')
        catalog = self.checkout / 'skills' / 'super-ask-azhou' / 'references' / 'book-skills.txt'
        catalog.parent.mkdir(parents=True)
        catalog.write_text('sample-book\n', encoding='utf-8')
        (self.installed / 'sample' / 'user-private.txt').write_text('synthetic local changes', encoding='utf-8')

    def cli(self, catalog: str = 'hub-skills', name: str = 'sample', *extra: str, backup: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.scripts / 'azhou_hub.py'), 'preview-copy-update', '--catalog', catalog,
             '--name', name, '--workspace', str(self.project), '--backup-dir', str(backup or self.backup), *extra],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False,
        )

    def test_preview_is_read_only_and_hides_inventory_by_default(self) -> None:
        output = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(0, output.returncode, output.stderr + output.stdout)
        report = json.loads(output.stdout)
        self.assertEqual('preview', report['status'])
        self.assertFalse(report['applied'])
        self.assertEqual(64, len(report['planId']))
        self.assertNotIn('user-private.txt', output.stdout)
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())
        self.assertEqual([], list(self.backup.iterdir()))
        detailed = self.cli('hub-skills', 'sample', '--json', '--include-inventory')
        self.assertEqual(0, detailed.returncode, detailed.stderr)
        self.assertEqual(report['planId'], json.loads(detailed.stdout)['planId'])
        self.assertIn('user-private.txt', detailed.stdout)

    def test_book_catalog_and_unambiguous_selection(self) -> None:
        output = self.cli('agent-rules-books', 'sample-book', '--json')
        self.assertEqual(0, output.returncode, output.stderr + output.stdout)
        self.assertEqual('agent-rules-books', json.loads(output.stdout)['catalog'])
        foreign = self.cli('agent-rules-books', 'sample', '--json')
        self.assertEqual(1, foreign.returncode)
        self.assertIn('not in the selected catalog', foreign.stdout)
        pstack = self.cli('hub-skills', 'pstack', '--json')
        self.assertEqual(1, pstack.returncode)
        self.assertIn('not in the selected catalog', pstack.stdout)

    def test_backup_outside_project_and_inside_agent_root_are_refused(self) -> None:
        outside = self.root / 'outside'
        outside.mkdir()
        for backup in (outside, self.installed):
            with self.subTest(backup=backup):
                output = self.cli('hub-skills', 'sample', '--json', backup=backup)
                self.assertEqual(1, output.returncode, output.stdout)
                self.assertFalse(json.loads(output.stdout)['applied'])
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())

    def test_workspace_with_symlinked_ancestor_is_not_followed(self) -> None:
        alias = self.root / 'alias'
        alias.symlink_to(self.root, target_is_directory=True)
        workspace = alias / 'project'
        output = subprocess.run(
            [sys.executable, str(self.scripts / 'azhou_hub.py'), 'preview-copy-update',
             '--catalog', 'hub-skills', '--name', 'sample', '--workspace', str(workspace),
             '--backup-dir', str(workspace / 'backups'), '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False,
        )
        self.assertEqual(1, output.returncode, output.stdout)
        self.assertFalse(json.loads(output.stdout)['applied'])
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())

    def test_preview_does_not_offer_an_apply_option(self) -> None:
        output = self.cli('hub-skills', 'sample', '--apply')
        self.assertNotEqual(0, output.returncode)
        self.assertEqual([], list(self.backup.iterdir()))

    def test_existing_receipt_and_backup_block_without_changing_the_copy(self) -> None:
        receipts = self.installed / '.azhou' / 'hub' / 'receipts'
        receipts.mkdir(parents=True)
        receipt = receipts / 'other.json'
        receipt.write_text('unrelated synthetic receipt')
        blocked = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(1, blocked.returncode)
        self.assertIn('ownership review', json.loads(blocked.stdout)['error'])
        self.assertEqual('unrelated synthetic receipt', receipt.read_text())
        receipt.unlink()
        (self.backup / 'sample.previous').mkdir()
        blocked = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(1, blocked.returncode)
        self.assertIn('backup destination already exists', json.loads(blocked.stdout)['error'])
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())

    def test_inventory_requires_json_and_invalid_name_is_rejected(self) -> None:
        output = self.cli('hub-skills', 'sample', '--include-inventory')
        self.assertEqual(1, output.returncode)
        self.assertIn('requires --json', output.stderr)
        output = self.cli('hub-skills', '../sample', '--json')
        self.assertEqual(1, output.returncode)
        self.assertIn('invalid package name', output.stdout)


if __name__ == '__main__':
    unittest.main()
