from __future__ import annotations

import ast
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

from scripts import check_experience_review as review
from scripts import check_post_merge_threads as threads

ROOT = Path(__file__).resolve().parents[1]
BASE = 'a' * 40
HEAD = 'b' * 40
NEXT = 'c' * 40
REPO = 'owner/hub'


def draft_fixture(tmp: Path, sha: str) -> dict:
    real_git = shutil.which('git')
    git = tmp / 'git'
    git.write_text(
        '#!/bin/sh\n'
        'case "$1" in\n'
        '  check-ref-format) exit 0;;\n'
        '  ls-remote) exit 2;;\n'
        f'  -C) shift 2; exec "{real_git}" "$@";;\n'
        f'  rev-parse) exec "{real_git}" "$@";;\n'
        'esac\n'
        'exit 1\n'
    )
    git.chmod(0o755)
    gh = tmp / 'gh'
    gh.write_text(
        '#!/usr/bin/env python3\n'
        'import json,os,sys\n'
        'open(os.environ["CALL_LOG"],"w").write(json.dumps(sys.argv[1:]))\n'
        'if sys.argv[1:2] == ["api"]:\n'
        '    print("HTTP/2.0 404 Not Found")\n'
        '    sys.exit(1)\n'
    )
    gh.chmod(0o755)
    env = {**os.environ, 'PATH': str(tmp) + os.pathsep + os.environ['PATH'], 'CALL_LOG': str(tmp / 'calls.json'),
           'GITHUB_SHA': sha, 'GITHUB_SERVER_URL': 'https://github.com', 'GITHUB_REPOSITORY': REPO}
    env.pop('EXPERIENCE_REVIEW_NOTES', None)
    return env


def step_script(workflow: str, step_name: str) -> str:
    text = (ROOT / '.github/workflows' / f'{workflow}.yml').read_text(encoding='utf-8')
    step = text.split(f'- name: {step_name}\n', 1)[1]
    script = re.search(r'^        run: \|\n((?:^          .*\n)+)', step, re.MULTILINE)
    if script is None:
        raise AssertionError(f'cannot extract the {step_name} step from {workflow}.yml')
    return textwrap.dedent(script[1])


class ExperienceReviewTest(unittest.TestCase):
    def test_template_placeholder_does_not_count_as_review(self):
        body = '## Evidence\n- [Experience review](https://example.test/docs):\n  <!-- List entry points and results. -->\n- Benchmark case / attempt:'
        with self.assertRaises(review.EvidenceError):
            review.validate_pr(body, ['skills/example/SKILL.md'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: N/A', ['skills/example/SKILL.md'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Not applicable because no UI', ['scripts/azhou_hub.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review:\n  - N/A: No UI involved.', ['scripts/azhou_hub.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: pending human review', ['site/index.html'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review:\n  - pending human review', ['site/index.html'])
        for path in ('README.zh-CN.md', '.agents/skills/example/SKILL.md', 'assets/icon.png'):
            with self.subTest(path=path), self.assertRaises(review.EvidenceError):
                review.validate_pr('## Evidence\n- Experience review: N/A: only build metadata changed.', [path])

    def test_internal_maintenance_scripts_are_exempt(self):
        review.validate_pr('## Evidence\n- Experience review: Not applicable: internal policy scanners and gates only.', ['scripts/check_comments.py'])
        review.validate_pr('## Evidence\n- Experience review: Not applicable: internal policy scanners and gates only.', ['scripts/verify.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Not applicable because no UI', ['scripts/azhou_hub.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: N/A because only dispatched code changed', ['scripts/azhou_integrations.py'])
        review.validate_pr('## Evidence\n- Experience review: Ran python scripts/azhou_hub.py integrations list --json and confirmed the catalog output.', ['scripts/azhou_integrations.py'])

    def test_public_cli_scope_covers_dispatched_implementations(self):
        scripts_dir = ROOT / 'scripts'
        stems = {path.stem for path in scripts_dir.glob('*.py')}
        scoped = {value.rsplit('/', 1)[-1][:-3] for value in review.PUBLIC_CLI_ENTRYPOINTS}
        self.assertIn('azhou_hub', scoped)
        seen = {'azhou_hub'}
        queue = ['azhou_hub']
        while queue:
            name = queue.pop()
            tree = ast.parse((scripts_dir / f'{name}.py').read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                found = []
                if isinstance(node, ast.Import):
                    found = [alias.name.split('.')[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    found = [alias.name for alias in node.names]
                    if node.module:
                        found.append(node.module.split('.')[0])
                elif isinstance(node, ast.Dict):
                    found = [item.value for item in node.values
                             if isinstance(item, ast.Constant) and isinstance(item.value, str) and item.value in stems]
                for candidate in found:
                    if candidate in stems and candidate not in seen:
                        seen.add(candidate)
                        queue.append(candidate)
        self.assertLessEqual(seen, scoped)
        for name in sorted(seen):
            with self.subTest(module=name), self.assertRaises(review.EvidenceError):
                review.validate_pr('## Evidence\n- Experience review: N/A because only dispatched code changed', [f'scripts/{name}.py'])

    def test_unfinished_and_unverified_entries_are_rejected(self):
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review:\n  - [x] Install page: opened, message visible, exit 1\n  - [ ] Checkout page: opened', ['site/index.html'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Install page verified.\n  - Checkout page pending real-host check', ['site/index.html'])
        unverified = ('## Evidence\n- Experience review:\n'
                      '  - Simulated host fixtures exercised the sidebar states.\n'
                      '  - Real-host invocation of the new entry remains unverified in this PR and requires separate verification.')
        with self.assertRaises(review.EvidenceError):
            review.validate_pr(unverified, ['skills/example/SKILL.md'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Opened desktop UI; mobile layout has not been verified.', ['site/index.html'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: The setup flow cannot be fully verified until a Windows host is available.', ['site/index.html'])
        review.validate_pr('## Evidence\n- Experience review:\n  - [x] Install page: opened, message visible, exit 1\n  - [x] Checkout page: opened and confirmed', ['site/index.html'])

    def test_pending_ui_state_is_not_confused_with_review_status(self):
        review.validate_pr('## Evidence\n- Experience review: Confirmed the website copy control enters the pending state first and then completes; result visible on the live page.', ['site/index.html'])
        review.validate_pr('## Evidence\n- Experience review: The upload row remains pending while the file transfers, then flips to done.', ['site/index.html'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Copy control exercised on desktop; verification still pending on mobile.', ['site/index.html'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Draft release flow opened; human review pending.', ['site/index.html'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review: Install page verified. Checkout page pending real-host check', ['site/index.html'])

    def test_crlf_body_matches_lf(self):
        lf = '## Evidence\n- Experience review: Opened install CLI; error message and exit 1 verified.\n- Benchmark: ok'
        self.assertEqual(review.validate_pr(lf, ['scripts/azhou_hub.py']),
                         review.validate_pr(lf.replace('\n', '\r\n'), ['scripts/azhou_hub.py']))
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\r\n- Benchmark: passed\r\n', ['site/index.html'])

    def test_release_replay_skips_prs_with_unverified_scenarios(self):
        bodies = (
            ('## Evidence\n- Experience review:\n'
             '  - Simulated host fixtures exercised the sidebar states.\n'
             '  - Real-host invocation of the new entry remains unverified in this PR and requires separate verification.'),
            '## Evidence\n- Experience review: Opened desktop UI; mobile layout has not been verified.',
        )
        for body in bodies:
            with self.subTest(body=body):
                def api(path):
                    if path.endswith('/releases/latest'): return [{'tag_name': 'v1.2.3'}]
                    if '/commits/' in path: return [[{'number': 12, 'merged_at': 'now', 'merge_commit_sha': HEAD}]]
                    if path.endswith('/pulls/12'): return [{'merged_at': 'now', 'merge_commit_sha': HEAD, 'changed_files': 1, 'body': body}]
                    if '/pulls/12/files' in path: return [[{'filename': 'site/index.html'}]]
                    raise AssertionError(path)
                def command(*args):
                    if args[1] == 'merge-base': return ''
                    if args[1] == 'rev-list': return HEAD + '\n'
                    raise AssertionError(args)
                with mock.patch.object(review, 'api', side_effect=api), mock.patch.object(review, 'command', side_effect=command):
                    with self.assertRaises(review.EvidenceError):
                        review.release_references(REPO)
        def api(path):
            if path.endswith('/releases/latest'): return [{'tag_name': 'v1.2.3'}]
            if '/commits/' in path:
                sha = path.split('/')[-2]
                number = 12 if sha == HEAD else 13
                return [[{'number': number, 'merged_at': 'now', 'merge_commit_sha': sha}]]
            if path.endswith('/pulls/12'):
                return [{'merged_at': 'now', 'merge_commit_sha': HEAD, 'changed_files': 1, 'body': bodies[0]}]
            if '/pulls/12/files' in path: return [[{'filename': 'site/index.html'}]]
            if path.endswith('/pulls/13'):
                return [{'merged_at': 'now', 'merge_commit_sha': NEXT, 'changed_files': 1,
                         'body': '## Evidence\n- Experience review: Opened the install flow and confirmed the result.'}]
            if '/pulls/13/files' in path: return [[{'filename': 'site/index.html'}]]
            raise AssertionError(path)
        def command(*args):
            if args[1] == 'merge-base': return ''
            if args[1] == 'rev-list': return HEAD + '\n' + NEXT + '\n'
            raise AssertionError(args)
        with mock.patch.object(review, 'api', side_effect=api), mock.patch.object(review, 'command', side_effect=command):
            with redirect_stderr(io.StringIO()) as error:
                self.assertEqual(['https://github.com/owner/hub/pull/13'], review.release_references(REPO))
            self.assertIn('PR #12', error.getvalue())

    def test_review_accepts_real_result_or_explained_non_visible_exception(self):
        review.validate_pr('## Evidence\n- Experience review: Opened install CLI; error message and exit 1 verified.', ['scripts/azhou_hub.py'])
        review.validate_pr('## Evidence\n- Experience review: Not applicable: only build metadata changed.', ['.github/workflows/ci.yml'])
        review.validate_pr('## Evidence\n- [Experience review](https://example.test/doc):\n  Opened the CLI and verified the failure path.\n- Other: value', ['skills/example/SKILL.md'])
        review.validate_pr('## Evidence\n- Experience review:\n  - Opened the CLI and checked the error.\n  - Confirmed exit 1.\n- Other: value', ['scripts/azhou_hub.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Intent\n- Experience review: Opened CLI and checked the result.\n## Evidence\nNone', ['scripts/azhou_hub.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\n- Experience review:\nUnindented follow-up text never joins an empty record entry.', ['site/index.html'])
        review.validate_pr('## Evidence\n- Experience review:\n  Indented continuation lines complete the record with observed results.', ['site/index.html'])

    def test_manual_override_accepts_only_existing_public_references(self):
        merged = {'merged_at': '2026-12-01T00:00:00Z',
                  'body': '## Evidence\n- Experience review: Opened the install flow and confirmed the observed result.'}
        with mock.patch.object(review, 'api', return_value=[merged]):
            self.assertEqual('https://github.com/owner/hub/pull/698', review.public_reference('#698', REPO))
        with mock.patch.object(review, 'api', return_value=[{'merged_at': None}]):
            with self.assertRaises(review.EvidenceError):
                review.public_reference('#698', REPO)
        for body in ('## Evidence\n- Experience review: N/A: nothing user-visible changed.',
                     'review notes without an evidence section',
                     '## Evidence\n- Experience review: Opened desktop UI; mobile layout has not been verified.'):
            with self.subTest(body=body), mock.patch.object(review, 'api', return_value=[{'merged_at': '2026-12-01T00:00:00Z', 'body': body}]), self.assertRaises(review.EvidenceError):
                review.public_reference('#698', REPO)
        record = 'Review record\n\n- Experience review: Opened the install flow and confirmed the observed result.\n'
        with mock.patch.object(review, 'command', side_effect=['blob\n', record, HEAD + '\n']):
            self.assertEqual(f'https://github.com/owner/hub/blob/{HEAD}/docs/review.md', review.public_reference('docs/review.md', REPO))
        with mock.patch.object(review, 'command', side_effect=['blob\n', '0.4.1\n']):
            with self.assertRaises(review.EvidenceError):
                review.public_reference('VERSION', REPO)
        for value in ('../secret', '/Users/private/file', 'TBD', 'https://evil.test/pull/3',
                      'https://github.com/owner/hub/pull/698', '#1\n#2', 'docs/token?secret=abc'):
            with self.subTest(value=value), self.assertRaises(review.EvidenceError):
                review.public_reference(value, REPO)
        with mock.patch.object(review, 'api', return_value=[{'merged_at': '2026-12-01T00:00:00Z'}]), self.assertRaises(review.EvidenceError):
            review.public_reference('#698\n', REPO)
        credential_path = 'docs/' + 'gh' + 'p_' + 'x' * 36
        with mock.patch.object(review, 'command') as command, self.assertRaises(review.EvidenceError):
            review.public_reference(credential_path, REPO)
        command.assert_not_called()
        with mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': REPO, 'EXPERIENCE_REVIEW_EVIDENCE': '#698\n'}), mock.patch.object(review, 'api') as api, mock.patch('sys.argv', ['review', 'release']), redirect_stderr(io.StringIO()):
            self.assertEqual(1, review.main())
            api.assert_not_called()

    def test_release_override_record_requires_actual_results(self):
        for record in ('Review record\n\n- Experience review: N/A: no review performed.\n',
                       'Review record\n\n- Experience review: Not applicable: nothing user-visible changed.\n'):
            with self.subTest(record=record):
                with mock.patch.object(review, 'command', side_effect=['blob\n', record, HEAD + '\n']), self.assertRaises(review.EvidenceError):
                    review.public_reference('docs/review.md', REPO)
        with mock.patch.object(review, 'command', side_effect=['blob\n', 'Review record\n\n- Experience review: Opened the install flow and confirmed the observed result.\n', HEAD + '\n']):
            self.assertEqual(f'https://github.com/owner/hub/blob/{HEAD}/docs/review.md', review.public_reference('docs/review.md', REPO))

    def test_release_collects_usable_references_from_range(self):
        def api(path):
            if path.endswith('/releases/latest'): return [{'tag_name': 'v1.2.3'}]
            if '/commits/' in path: return [[{'number': 12, 'merged_at': 'now', 'merge_commit_sha': HEAD}]]
            if path.endswith('/pulls/12'): return [{'merged_at': 'now', 'merge_commit_sha': HEAD, 'changed_files': 1, 'body': '## Evidence\n- Experience review: Opened the install flow and confirmed the result.'}]
            if '/pulls/12/files' in path: return [[{'filename': 'site/index.html'}]]
            raise AssertionError(path)
        def command(*args):
            if args[1] == 'merge-base': return ''
            if args[1] == 'rev-list': return HEAD + '\n'
            raise AssertionError(args)
        with mock.patch.object(review, 'api', side_effect=api), mock.patch.object(review, 'command', side_effect=command):
            self.assertEqual(['https://github.com/owner/hub/pull/12'], review.release_references(REPO))
        with mock.patch.object(review, 'api', side_effect=lambda path: [{'tag_name': 'v1.2.3'}] if path.endswith('/latest') else [[]]), mock.patch.object(review, 'command', side_effect=command):
            with self.assertRaises(review.EvidenceError):
                review.release_references(REPO)

    @unittest.skipIf(os.name == "nt", "draft workflows run on Ubuntu")
    def test_signed_rehearsal_step_passes_full_arguments_to_gh(self):
        notes = ('Keyless sigstore signing rehearsal (#225). Draft: not announced, not published. '
                 'Assets: the per-skill SHA-256 manifest plus its sigstore bundle (keyless, OIDC-bound to this workflow).')
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            log = tmp / 'calls.json'
            env = draft_fixture(tmp, HEAD)
            env['TAG'] = 'v1.2.3'
            result = subprocess.run(['bash', '-c', step_script('signed-release-rehearsal', 'Attach the signed manifest to a draft release')],
                                    cwd=str(ROOT), env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            call = json.loads(log.read_text())
            self.assertEqual(['release', 'create', 'v1.2.3', '--repo', REPO, '--draft', '--target', HEAD,
                              '--title', 'v1.2.3 (signing rehearsal — draft)', '--notes', notes,
                              'SKILL_SHA256SUMS.txt', 'SKILL_SHA256SUMS.txt.sigstore'], call)

    @unittest.skipIf(os.name == "nt", "draft workflows run on Ubuntu")
    def test_draft_without_evidence_keeps_existing_notes_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            log = tmp / 'calls.json'
            env = draft_fixture(tmp, HEAD)
            args = ['bash', str(ROOT / 'scripts/draft_release.sh'), 'v1.2.3', 'manifest.json', '--notes', 'signed rehearsal notes']
            result = subprocess.run(args, env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            call = json.loads(log.read_text())
            self.assertEqual(1, call.count('--notes'))
            self.assertEqual('signed rehearsal notes', call[call.index('--notes') + 1])
            env['EXPERIENCE_REVIEW_NOTES'] = 'Experience review: https://github.com/owner/hub/pull/12'
            result = subprocess.run(['bash', str(ROOT / 'scripts/draft_release.sh'), 'v1.2.3', 'manifest.json', '--generate-notes'], env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            call = json.loads(log.read_text())
            self.assertEqual(env['EXPERIENCE_REVIEW_NOTES'], call[call.index('--notes') + 1])
            self.assertIn('--generate-notes', call)
            self.assertLess(call.index('--notes'), call.index('--generate-notes'))

    @unittest.skipIf(os.name == "nt", "draft workflows run on Ubuntu")
    def test_release_draft_fails_closed_without_evidence_notes(self):
        release = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        draft = release.split('\n  draft:', 1)[1]
        steps = re.findall(r'(?m)^      - name: ([^\n]+)\n        run: \|\n((?:^          .*\n)+)', draft)
        self.assertTrue(any('draft_release.sh' in script for _, script in steps))
        chain = '\n'.join(textwrap.dedent(script) for _, script in steps)
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=str(ROOT), text=True, encoding='utf-8').strip()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            log = tmp / 'calls.json'
            env = draft_fixture(tmp, head)
            env['GITHUB_REF'] = 'refs/heads/main'
            env['RELEASE_TAG'] = 'v' + (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
            env['RUNNER_TEMP'] = str(tmp)
            result = subprocess.run(['bash', '-eu', '-c', chain], cwd=str(ROOT), env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertNotEqual(0, result.returncode, result.stdout)
            self.assertIn('experience-review', result.stderr)
            self.assertFalse(log.exists())
            env['EXPERIENCE_REVIEW_NOTES'] = 'Experience review: https://github.com/owner/hub/pull/12'
            result = subprocess.run(['bash', '-eu', '-c', chain], cwd=str(ROOT), env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            call = json.loads(log.read_text())
            self.assertEqual(['release', 'create'], call[:2])
            self.assertEqual(env['EXPERIENCE_REVIEW_NOTES'], call[call.index('--notes') + 1])


def permission_scopes(workflow: str):
    workflow_scope = None
    job_scopes = {}
    step_scopes = []
    current_job = None
    lines = workflow.splitlines()
    for index, line in enumerate(lines):
        job = re.fullmatch(r'  ([A-Za-z-]+):', line)
        if job:
            current_job = job.group(1)
        if line.strip() != 'permissions:':
            continue
        indent = len(line) - len(line.lstrip())
        scope = {}
        cursor = index + 1
        while cursor < len(lines):
            inner_indent = len(lines[cursor]) - len(lines[cursor].lstrip())
            item = re.fullmatch(r' +([a-z-]+): ([a-z-]+)', lines[cursor])
            if item is None or inner_indent <= indent:
                break
            scope[item.group(1)] = item.group(2)
            cursor += 1
        if indent == 0:
            workflow_scope = scope
        elif indent == 4 and current_job is not None:
            job_scopes[current_job] = scope
        else:
            step_scopes.append((current_job, scope))
    return workflow_scope, job_scopes, step_scopes


def job_block(workflow: str, name: str) -> str:
    text = (ROOT / '.github/workflows' / f'{workflow}.yml').read_text(encoding='utf-8')
    body = text.split('\njobs:', 1)[1]
    start = re.search(rf'(?m)^  {name}:\n', body)
    if start is None:
        raise AssertionError(f'missing the {name} job in {workflow}.yml')
    rest = body[start.end():]
    end = re.search(r'(?m)^  \S+:', rest)
    return rest[:end.start()] if end else rest


def job_if(block: str):
    match = re.search(r'(?m)^    if: (.+)$', block)
    return match.group(1).strip() if match else None


def job_mapping(block: str, key: str) -> dict:
    lines = block.splitlines()
    start = next((index for index, line in enumerate(lines) if line == f'    {key}:'), None)
    if start is None:
        return {}
    values = {}
    for line in lines[start + 1:]:
        if not line.strip():
            continue
        if not line.startswith('      '):
            break
        item = re.fullmatch(r' +([A-Za-z_][A-Za-z0-9_-]*): (.+)', line)
        assert item, f'unexpected entry under {key}: {line}'
        values[item.group(1)] = item.group(2).strip()
    return values


def step_envs(block: str) -> list:
    steps = []
    for chunk in re.split(r'(?m)^      - name: ', block)[1:]:
        lines = chunk.splitlines()
        env = {}
        start = next((index for index, line in enumerate(lines) if line == '        env:'), None)
        if start is not None:
            for line in lines[start + 1:]:
                if not line.strip():
                    continue
                if not line.startswith('          '):
                    break
                item = re.fullmatch(r' +([A-Za-z_][A-Za-z0-9_-]*): (.+)', line)
                assert item, f'unexpected entry under a step env: {line}'
                env[item.group(1)] = item.group(2).strip()
        steps.append((lines[0].strip(), env))
    return steps


class WorkflowContractTest(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "shebang path-shim fixtures run on POSIX")
    def test_edited_pull_request_rereads_latest_body(self):
        ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        triggers = ci.split('\njobs:', 1)[0]
        pull_request = re.search(r'(?ms)^  pull_request:.*?(?=^  [a-z-]+:)', triggers)
        self.assertIsNotNone(pull_request, 'missing the pull_request trigger')
        self.assertRegex(pull_request[0], r'(?m)^[ \t]*-[ \t]+edited[ \t]*$')
        job = ci.split('\n  experience-review:', 1)[1].split('\n  verify-windows:', 1)[0]
        self.assertIn('pull-requests: read', job)
        script = step_script('ci', 'Check experience-review record')
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            bin_dir = tmp / 'bin'
            bin_dir.mkdir()
            output = tmp / 'github-output.txt'
            calls = tmp / 'gh-calls.txt'
            (bin_dir / 'gh').write_text(
                '#!/usr/bin/env python3\n'
                'import os, sys\n'
                'args = sys.argv[1:]\n'
                'if args[:2] != ["pr", "view"]:\n'
                '    raise SystemExit(1)\n'
                'open(os.environ["GH_CALL_LOG"], "w").write("\\n".join(args))\n'
                'print(os.environ["GH_FAKE_BODY"])\n'
            )
            (bin_dir / 'git').write_text(
                '#!/usr/bin/env python3\n'
                'import sys\n'
                'args = sys.argv[1:]\n'
                'if args == ["rev-list", "--parents", "-n", "1", "HEAD"]:\n'
                f'    print("{HEAD} {BASE}")\n'
                'elif args[:2] == ["merge-base", "--is-ancestor"]:\n'
                '    raise SystemExit(0)\n'
                'elif args[:3] == ["diff", "--name-only", "-z"]:\n'
                '    sys.stdout.write("site/index.html\\0")\n'
                'else:\n'
                '    raise SystemExit(1)\n'
            )
            (bin_dir / 'python3').write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
            for path in bin_dir.iterdir():
                path.chmod(0o755)
            env = {**os.environ, 'PATH': str(bin_dir) + os.pathsep + os.environ['PATH'],
                   'GH_TOKEN': 'token', 'PR_NUMBER': '12', 'BASE_SHA': BASE, 'GITHUB_REPOSITORY': REPO,
                   'GITHUB_OUTPUT': str(output), 'GH_CALL_LOG': str(calls),
                   'GH_FAKE_BODY': '## Evidence\n- Experience review: Opened install CLI; error message and exit 1 verified.'}
            result = subprocess.run(['bash', '-c', script], cwd=str(ROOT), env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(['pr', 'view', '12', '--repo', REPO, '--json', 'body', '--jq', '.body'],
                             calls.read_text(encoding='utf-8').split('\n'))
            self.assertFalse(output.exists() and output.read_text(encoding='utf-8'))
            env['GH_FAKE_BODY'] = '## Evidence\n- Benchmark: value'
            result = subprocess.run(['bash', '-c', script], cwd=str(ROOT), env=env, text=True, encoding='utf-8', capture_output=True)
            self.assertNotEqual(0, result.returncode, result.stdout)
            self.assertFalse(output.exists() and output.read_text(encoding='utf-8'))

    @unittest.skipIf(os.name == "nt", "shebang path-shim fixtures run on POSIX")
    def test_required_gate_blocks_skipped_or_failed_jobs(self):
        script = step_script('ci', 'Require every CI gate')
        results = {
            'CHANGES_RESULT': 'success', 'DOCS_ONLY': 'false', 'TESTS_RESULT': 'success',
            'SITE_BUILD_RESULT': 'success', 'SOURCE_LIBRARY_RESULT': 'success', 'BENCHMARKS_RESULT': 'success',
            'POLICY_RESULT': 'success', 'WINDOWS_RESULT': 'success', 'AGENT_INSPECTOR_RESULT': 'success',
            'PSTACK_RESULT': 'success', 'EXPERIENCE_RESULT': 'success', 'EVENT_NAME': 'pull_request',
        }
        cases = (
            ({}, 0),
            ({'EVENT_NAME': 'push', 'EXPERIENCE_RESULT': 'skipped'}, 0),
            ({'EVENT_NAME': 'workflow_dispatch', 'EXPERIENCE_RESULT': 'skipped',
              'WINDOWS_RESULT': 'skipped', 'DOCS_ONLY': 'true'}, 0),
            ({'WINDOWS_RESULT': 'skipped', 'DOCS_ONLY': 'true'}, 0),
            ({'EVENT_NAME': 'push', 'EXPERIENCE_RESULT': 'success'}, 1),
            ({'EXPERIENCE_RESULT': 'skipped'}, 1),
            ({'EXPERIENCE_RESULT': 'failure'}, 1),
            ({'WINDOWS_RESULT': 'skipped'}, 1),
            ({'WINDOWS_RESULT': 'failure'}, 1),
            ({'TESTS_RESULT': 'failure'}, 1),
            ({'TESTS_RESULT': 'skipped'}, 1),
            ({'PSTACK_RESULT': 'skipped'}, 1),
            ({'POLICY_RESULT': 'failure'}, 1),
        )
        for overrides, expected in cases:
            with self.subTest(**overrides):
                env = {**os.environ, **results, **overrides}
                outcome = subprocess.run(['bash', '-e', '-c', script], cwd=str(ROOT), env=env,
                                         text=True, encoding='utf-8', capture_output=True)
                self.assertEqual(expected, outcome.returncode, outcome.stdout + outcome.stderr)

    def test_release_collects_evidence_in_read_only_job(self):
        release = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        evidence = job_block('release', 'evidence')
        draft = job_block('release', 'draft')
        self.assertIn('check_experience_review.py release', evidence)
        self.assertEqual("github.ref == 'refs/heads/main'", job_if(evidence))
        self.assertEqual({'GH_TOKEN': '${{ github.token }}',
                          'EXPERIENCE_REVIEW_EVIDENCE': '${{ inputs.experience_review_evidence }}'},
                         job_mapping(evidence, 'env'))
        self.assertEqual({'notes': '${{ steps.collect.outputs.notes }}'}, job_mapping(evidence, 'outputs'))
        self.assertEqual(2, len(re.findall(r"(?m)^    if: github\.ref == 'refs/heads/main'$", release)))
        self.assertEqual("github.ref == 'refs/heads/main'", job_if(draft))
        self.assertEqual({'RELEASE_TAG': '${{ inputs.tag }}',
                          'EXPERIENCE_REVIEW_NOTES': '${{ needs.evidence.outputs.notes }}'},
                         job_mapping(draft, 'env'))
        self.assertEqual([('Validate tag and create draft', {'GH_TOKEN': '${{ github.token }}'})],
                         [(name, env) for name, env in step_envs(draft) if env])

    def test_release_permissions_follow_the_actions_schema(self):
        workflow_scope, job_scopes, step_scopes = permission_scopes(
            (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8'))
        self.assertEqual({'contents': 'read'}, workflow_scope)
        self.assertEqual({'contents': 'read', 'pull-requests': 'read'}, job_scopes.get('evidence'))
        self.assertEqual({'contents': 'write'}, job_scopes.get('draft'))
        self.assertNotIn('verify', job_scopes)
        self.assertEqual([], step_scopes)


class ThreadAuditTest(unittest.TestCase):
    def test_recent_cutoff_and_unresolved_page_pagination(self):
        cutoff = datetime.now(timezone.utc) - timedelta(days=14)
        recent = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        old = (cutoff - timedelta(days=1)).isoformat()
        with mock.patch.object(threads, 'run_gh', return_value=[{'updated_at': recent, 'merged_at': recent, 'number': 1, 'html_url': 'https://example/1'}, {'updated_at': old, 'merged_at': old, 'number': 2, 'html_url': 'https://example/2'}]):
            self.assertEqual([(1, 'https://example/1')], list(threads.recent_pulls(REPO, cutoff)))
        first = [{'updated_at': recent, 'merged_at': None}] * 100
        second = [{'updated_at': recent, 'merged_at': recent, 'number': 3, 'html_url': 'https://example/3'}]
        with mock.patch.object(threads, 'run_gh', side_effect=[first, second]) as request:
            self.assertEqual([(3, 'https://example/3')], list(threads.recent_pulls(REPO, cutoff)))
            self.assertIn('page=2', request.call_args.args[1])
        def page(resolved, has_next, cursor):
            return {'data': {'repository': {'pullRequest': {'reviewThreads': {'nodes': [{'isResolved': resolved, 'comments': {'nodes': [{'url': 'https://example/thread'}]}}], 'pageInfo': {'hasNextPage': has_next, 'endCursor': cursor}}}}}}
        with mock.patch.object(threads, 'run_gh', side_effect=[page(True, True, 'next'), page(False, False, None)]):
            self.assertEqual(['https://example/thread'], list(threads.unresolved(REPO, 1)))

    def test_unresolved_thread_fails_and_query_errors_fail_closed(self):
        with mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': REPO}), mock.patch.object(threads, 'recent_pulls', return_value=[(1, 'https://example/1')]), mock.patch.object(threads, 'unresolved', return_value=['https://example/thread']), mock.patch('sys.argv', ['audit']), redirect_stderr(io.StringIO()) as error:
            self.assertEqual(1, threads.main())
            self.assertIn('https://example/thread', error.getvalue())
        with mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': REPO}), mock.patch.object(threads, 'recent_pulls', side_effect=RuntimeError('access denied')), mock.patch('sys.argv', ['audit']), redirect_stderr(io.StringIO()):
            self.assertEqual(1, threads.main())

    def test_clean_audit_reports_the_default_fourteen_day_window(self):
        captured = {}
        def recent_pulls(repo, cutoff):
            captured['cutoff'] = cutoff
            return iter(())
        with mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': REPO}), \
             mock.patch.object(threads, 'recent_pulls', recent_pulls), \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(0, threads.main())
        window = datetime.now(timezone.utc) - captured['cutoff']
        self.assertAlmostEqual(14 * 24 * 3600, window.total_seconds(), delta=3600)
        self.assertIn('14 days', out.getvalue())

    def test_query_failure_keeps_detected_threads(self):
        with mock.patch.dict(os.environ, {'GITHUB_REPOSITORY': REPO}), \
             mock.patch.object(threads, 'recent_pulls', return_value=[(1, 'https://example/1'), (2, 'https://example/2')]), \
             mock.patch.object(threads, 'unresolved', side_effect=[['https://example/thread-1'], RuntimeError('GraphQL rate limit')]), \
             mock.patch('sys.argv', ['audit']), redirect_stderr(io.StringIO()) as error:
            self.assertEqual(1, threads.main())
            value = error.getvalue()
            self.assertIn('https://example/thread-1', value)
            self.assertIn('GraphQL rate limit', value)


if __name__ == '__main__':
    unittest.main()
