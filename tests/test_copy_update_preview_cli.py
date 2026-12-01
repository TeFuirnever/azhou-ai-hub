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
        self.backup.chmod(0o700)
        self.scripts = self.checkout / 'scripts'
        self.scripts.mkdir(parents=True)
        original = Path(__file__).resolve().parents[1] / 'scripts'
        for name in ('azhou_hub.py', 'azhou_runtime_state.py', 'azhou_copy_update_plan.py', 'azhou_copy_update_apply.py'):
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

    def test_access_denial_reports_host_permissions_without_retry(self) -> None:
        program = '''
import errno, sys
from pathlib import Path
from unittest.mock import patch
root = Path(sys.argv[1])
sys.path.insert(0, str(root / 'scripts'))
import azhou_hub
error = PermissionError(errno.EPERM, 'synthetic permission denial')
with patch.object(azhou_hub, 'prepare_copy_update', side_effect=error):
    sys.exit(azhou_hub.main(sys.argv[2:], root=root))
'''
        common = ['--catalog', 'hub-skills', '--name', 'sample', '--workspace', str(self.project), '--backup-dir', str(self.backup)]
        for command, extra in (('preview-copy-update', []), ('update-project-copy', ['--plan-id', '0' * 64, '--apply'])):
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, '-c', program, str(self.checkout), command, *common, *extra, '--json'], cwd=self.root, capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(1, result.returncode)
                report = json.loads(result.stdout)
                self.assertEqual('fail', report['status'])
                self.assertFalse(report['applied'])
                self.assertEqual('access_denied', report['error_code'])
                self.assertIn('host', report['next_action'])
                self.assertIn('do not bypass', report['next_action'].lower())
        result = subprocess.run([sys.executable, '-c', program, str(self.checkout), 'preview-copy-update', *common], cwd=self.root, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(1, result.returncode)
        self.assertIn('host', result.stderr)
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_unreadable_installed_copy_reports_access_denial(self) -> None:
        if os.geteuid() == 0:
            self.skipTest('root can read a mode-000 directory')
        installed = self.installed / 'sample'
        installed.chmod(0)
        self.addCleanup(installed.chmod, 0o700)
        result = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(1, result.returncode)
        report = json.loads(result.stdout)
        self.assertEqual('access_denied', report['error_code'])
        self.assertFalse(report['applied'])
        self.assertEqual([], list(self.backup.iterdir()))

    def test_existing_receipt_and_backup_block_without_changing_the_copy(self) -> None:
        receipts = self.installed / '.azhou' / 'hub' / 'receipts'
        receipts.mkdir(parents=True)
        receipt = receipts / 'other.json'
        receipt.write_text('unrelated synthetic receipt')
        blocked = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(1, blocked.returncode)
        self.assertIn('ownership review', json.loads(blocked.stdout)['error'])
        self.assertNotIn('error_code', json.loads(blocked.stdout))
        self.assertNotIn('next_action', json.loads(blocked.stdout))
        self.assertEqual('unrelated synthetic receipt', receipt.read_text())
        receipt.unlink()
        (self.backup / 'sample.previous').mkdir()
        blocked = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(1, blocked.returncode)
        self.assertIn('backup destination already exists', json.loads(blocked.stdout)['error'])
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())

    def test_legacy_managed_receipt_blocks_project_copy_update(self) -> None:
        shutil.rmtree(self.installed / 'sample')
        command = [sys.executable, str(self.scripts / 'azhou_hub.py'), 'setup', '--target', str(self.installed),
                   '--skill', 'sample', '--mode', 'copy', '--managed', '--json']
        planned = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=True)
        plan = json.loads(planned.stdout)
        applied = subprocess.run(command + ['--apply', '--plan-id', plan['planId']], cwd=self.root,
                                 capture_output=True, text=True, encoding='utf-8', check=True)
        receipt = Path(json.loads(applied.stdout)['receipt'])
        original_receipt = receipt.read_bytes()
        legacy = self.installed / '.azhou-ai-hub' / 'receipts' / 'sample.json'
        legacy.parent.mkdir(parents=True)
        shutil.copy2(receipt, legacy)
        shutil.rmtree(self.installed / '.azhou')
        before = (self.installed / 'sample' / 'SKILL.md').read_bytes()
        preview = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(1, preview.returncode, preview.stdout)
        self.assertIn('legacy receipts', json.loads(preview.stdout)['error'])
        self.assertEqual(original_receipt, legacy.read_bytes())
        self.assertEqual(before, (self.installed / 'sample' / 'SKILL.md').read_bytes())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_inventory_requires_json_and_invalid_name_is_rejected(self) -> None:
        output = self.cli('hub-skills', 'sample', '--include-inventory')
        self.assertEqual(1, output.returncode)
        self.assertIn('requires --json', output.stderr)
        output = self.cli('hub-skills', '../sample', '--json')
        self.assertEqual(1, output.returncode)
        self.assertIn('invalid package name', output.stdout)

    def test_reviewed_update_retains_original_for_each_catalog(self) -> None:
        for catalog, name, source in (
            ('hub-skills', 'sample', self.hub_source),
            ('agent-rules-books', 'sample-book', self.book_source),
        ):
            with self.subTest(catalog=catalog):
                installed = self.installed / name
                original = (installed / 'SKILL.md').read_text()
                preview = self.cli(catalog, name, '--json')
                self.assertEqual(0, preview.returncode, preview.stderr)
                plan_id = json.loads(preview.stdout)['planId']
                command = [sys.executable, str(self.scripts / 'azhou_hub.py'), 'update-project-copy',
                           '--catalog', catalog, '--name', name, '--workspace', str(self.project),
                           '--backup-dir', str(self.backup), '--plan-id', plan_id, '--apply', '--json']
                result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False)
                self.assertEqual(0, result.returncode, result.stderr + result.stdout)
                report = json.loads(result.stdout)
                self.assertEqual('pass', report['status'])
                self.assertTrue(report['applied'])
                self.assertEqual((source / 'SKILL.md').read_text(), (installed / 'SKILL.md').read_text())
                self.assertEqual(original, (Path(report['backup']) / 'SKILL.md').read_text())
                if name == 'sample':
                    self.assertEqual('synthetic local changes', (Path(report['backup']) / 'user-private.txt').read_text())
                events = [json.loads(line)['event'] for line in Path(report['recovery_record']).read_text().splitlines()]
                self.assertEqual(['prepared', 'staged', 'backup-moved', 'published', 'completed'], events)

    def test_stale_plan_refuses_update_without_moving_copy(self) -> None:
        preview = self.cli('hub-skills', 'sample', '--json')
        plan_id = json.loads(preview.stdout)['planId']
        (self.installed / 'sample' / 'user-private.txt').write_text('changed after preview')
        command = [sys.executable, str(self.scripts / 'azhou_hub.py'), 'update-project-copy',
                   '--catalog', 'hub-skills', '--name', 'sample', '--workspace', str(self.project),
                   '--backup-dir', str(self.backup), '--plan-id', plan_id, '--apply', '--json']
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False)
        self.assertEqual(1, result.returncode)
        self.assertEqual('fail', json.loads(result.stdout)['status'])
        self.assertEqual('changed after preview', (self.installed / 'sample' / 'user-private.txt').read_text())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_legacy_receipt_created_after_preview_blocks_apply(self) -> None:
        preview = self.cli('hub-skills', 'sample', '--json')
        self.assertEqual(0, preview.returncode, preview.stderr + preview.stdout)
        plan_id = json.loads(preview.stdout)['planId']
        receipt = self.installed / '.azhou-ai-hub' / 'receipts' / 'other.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text('synthetic legacy receipt')
        command = [sys.executable, str(self.scripts / 'azhou_hub.py'), 'update-project-copy',
                   '--catalog', 'hub-skills', '--name', 'sample', '--workspace', str(self.project),
                   '--backup-dir', str(self.backup), '--plan-id', plan_id, '--apply', '--json']
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False)
        self.assertEqual(1, result.returncode, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual('fail', report['status'])
        self.assertFalse(report['applied'])
        self.assertIn('legacy receipts', report['error'])
        self.assertEqual('synthetic legacy receipt', receipt.read_text())
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_changed_source_and_missing_apply_cannot_publish(self) -> None:
        preview = self.cli('hub-skills', 'sample', '--json')
        plan_id = json.loads(preview.stdout)['planId']
        command = [sys.executable, str(self.scripts / 'azhou_hub.py'), 'update-project-copy',
                   '--catalog', 'hub-skills', '--name', 'sample', '--workspace', str(self.project),
                   '--backup-dir', str(self.backup), '--plan-id', plan_id, '--json']
        missing_apply = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False)
        self.assertNotEqual(0, missing_apply.returncode)
        (self.hub_source / 'SKILL.md').write_text('changed after preview')
        stale = subprocess.run(command + ['--apply'], cwd=self.root, capture_output=True, text=True, encoding='utf-8', check=False)
        self.assertEqual(1, stale.returncode)
        self.assertEqual('fail', json.loads(stale.stdout)['status'])
        self.assertEqual('synthetic local changes', (self.installed / 'sample' / 'user-private.txt').read_text())
        self.assertEqual([], list(self.backup.iterdir()))

    def test_interrupted_after_backup_preserves_original_and_recovery_record(self) -> None:
        preview = self.cli('hub-skills', 'sample', '--json')
        plan_id = json.loads(preview.stdout)['planId']
        argv = ['update-project-copy', '--catalog', 'hub-skills', '--name', 'sample',
                '--workspace', str(self.project), '--backup-dir', str(self.backup),
                '--plan-id', plan_id, '--apply', '--json']
        program = '''
import json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / 'scripts'))
import azhou_hub
import azhou_copy_update_apply as update
rename = update.rename_exclusive_at
def interrupt_after_rename(*args):
    rename(*args)
    os._exit(41)
update.rename_exclusive_at = interrupt_after_rename
os._exit(azhou_hub.main(json.loads(sys.argv[2]), root=root))
'''
        result = subprocess.run([sys.executable, '-c', program, str(self.checkout), json.dumps(argv)],
                                cwd=self.root, capture_output=True, text=True, encoding='utf-8', timeout=15, check=False)
        self.assertEqual(41, result.returncode, result.stderr)
        self.assertFalse((self.installed / 'sample').exists())
        self.assertEqual('synthetic local changes', (self.backup / 'sample.previous' / 'user-private.txt').read_text())
        records = list(self.backup.glob('sample.update-*.jsonl'))
        self.assertEqual(1, len(records))
        events = [json.loads(line)['event'] for line in records[0].read_text().splitlines()]
        self.assertEqual(['prepared', 'staged'], events)
        self.assertTrue((self.installed / '.azhou/hub/mutation.lock').is_dir())
        self.assertTrue(any(p.name.startswith('.sample.stage-') for p in self.installed.iterdir()))

    def test_unexpected_execution_error_is_reported_as_uncertain(self) -> None:
        preview = self.cli('hub-skills', 'sample', '--json')
        plan_id = json.loads(preview.stdout)['planId']
        argv = ['update-project-copy', '--catalog', 'hub-skills', '--name', 'sample',
                '--workspace', str(self.project), '--backup-dir', str(self.backup),
                '--plan-id', plan_id, '--apply', '--json']
        program = '''
import json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / 'scripts'))
import azhou_hub
import azhou_copy_update_apply as update
def move_then_fail(plan, ignored):
    os.rename(plan['installed'], plan['backup'])
    raise RuntimeError('synthetic unexpected error')
update.execute_plan = move_then_fail
raise SystemExit(azhou_hub.main(json.loads(sys.argv[2]), root=root))
'''
        result = subprocess.run([sys.executable, '-c', program, str(self.checkout), json.dumps(argv)],
                                cwd=self.root, capture_output=True, text=True, encoding='utf-8', timeout=15, check=False)
        self.assertEqual(1, result.returncode, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual('partial', report['status'])
        self.assertIsNone(report['applied'])
        self.assertEqual(str(self.backup / 'sample.previous'), report['expected_backup'])
        self.assertEqual('synthetic local changes', (self.backup / 'sample.previous' / 'user-private.txt').read_text())
        self.assertIn('Do not delete or retry automatically', report['next_action'])


if __name__ == '__main__':
    unittest.main()
