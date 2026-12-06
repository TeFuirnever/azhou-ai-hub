from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap
import unittest
from unittest import mock

from scripts import check_experience_review as review
from scripts import check_post_merge_threads as threads

ROOT = Path(__file__).resolve().parents[1]
BASE = 'a' * 40
HEAD = 'b' * 40
REPO = 'owner/hub'


def draft_fixture(tmp: Path, sha: str) -> dict:
    git = tmp / 'git'
    git.write_text('#!/bin/sh\ncase "$1" in check-ref-format) exit 0;; ls-remote) exit 2;; esac\nexit 1\n')
    git.chmod(0o755)
    gh = tmp / 'gh'
    gh.write_text('#!/usr/bin/env python3\nimport json,os,sys\nopen(os.environ["CALL_LOG"],"w").write(json.dumps(sys.argv[1:]))\n')
    gh.chmod(0o755)
    env = {**os.environ, 'PATH': str(tmp) + os.pathsep + os.environ['PATH'], 'CALL_LOG': str(tmp / 'calls.json'),
           'GITHUB_SHA': sha, 'GITHUB_SERVER_URL': 'https://github.com', 'GITHUB_REPOSITORY': REPO}
    env.pop('EXPERIENCE_REVIEW_NOTES', None)
    return env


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
        review.validate_pr('## Evidence\n- Experience review:\n  - [x] Install page: opened, message visible, exit 1\n  - [x] Checkout page: opened and confirmed', ['site/index.html'])

    def test_crlf_body_matches_lf(self):
        lf = '## Evidence\n- Experience review: Opened install CLI; error message and exit 1 verified.\n- Benchmark: ok'
        self.assertEqual(review.validate_pr(lf, ['scripts/azhou_hub.py']),
                         review.validate_pr(lf.replace('\n', '\r\n'), ['scripts/azhou_hub.py']))
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Evidence\r\n- Benchmark: passed\r\n', ['site/index.html'])

    def test_release_replay_skips_prs_with_unverified_scenarios(self):
        body = ('## Evidence\n- Experience review:\n'
                '  - Simulated host fixtures exercised the sidebar states.\n'
                '  - Real-host invocation of the new entry remains unverified in this PR and requires separate verification.')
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

    def test_review_accepts_real_result_or_explained_non_visible_exception(self):
        review.validate_pr('## Evidence\n- Experience review: Opened install CLI; error message and exit 1 verified.', ['scripts/azhou_hub.py'])
        review.validate_pr('## Evidence\n- Experience review: Not applicable: only build metadata changed.', ['.github/workflows/ci.yml'])
        review.validate_pr('## Evidence\n- [Experience review](https://example.test/doc):\n  Opened the CLI and verified the failure path.\n- Other: value', ['skills/example/SKILL.md'])
        review.validate_pr('## Evidence\n- Experience review:\n  - Opened the CLI and checked the error.\n  - Confirmed exit 1.\n- Other: value', ['scripts/azhou_hub.py'])
        with self.assertRaises(review.EvidenceError):
            review.validate_pr('## Intent\n- Experience review: Opened CLI and checked the result.\n## Evidence\nNone', ['scripts/azhou_hub.py'])

    def test_manual_override_accepts_only_existing_public_references(self):
        with mock.patch.object(review, 'api', return_value=[{'merged_at': '2026-12-01T00:00:00Z'}]):
            self.assertEqual('https://github.com/owner/hub/pull/698', review.public_reference('#698', REPO))
            self.assertEqual('https://github.com/owner/hub/pull/698', review.public_reference('https://github.com/owner/hub/pull/698', REPO))
        with mock.patch.object(review, 'api', return_value=[{'merged_at': None}]):
            with self.assertRaises(review.EvidenceError):
                review.public_reference('#698', REPO)
        record = 'Review record\n\n- Experience review: Opened the install flow and confirmed the observed result.\n'
        with mock.patch.object(review, 'command', side_effect=['blob\n', record, HEAD + '\n']):
            self.assertEqual(f'https://github.com/owner/hub/blob/{HEAD}/docs/review.md', review.public_reference('docs/review.md', REPO))
        with mock.patch.object(review, 'command', side_effect=['blob\n', '0.4.1\n']):
            with self.assertRaises(review.EvidenceError):
                review.public_reference('VERSION', REPO)
        for value in ('../secret', '/Users/private/file', 'TBD', 'https://evil.test/pull/3', '#1\n#2', 'docs/token?secret=abc'):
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

    def step_script(self, workflow: str, step_name: str) -> str:
        text = (ROOT / '.github/workflows' / f'{workflow}.yml').read_text(encoding='utf-8')
        step = text.split(f'- name: {step_name}\n', 1)[1]
        script = re.search(r'^        run: \|\n((?:^          .*\n)+)', step, re.MULTILINE)
        self.assertIsNotNone(script, f'cannot extract the {step_name} step from {workflow}.yml')
        return textwrap.dedent(script[1])

    @unittest.skipIf(os.name == "nt", "draft workflows run on Ubuntu")
    def test_signed_rehearsal_step_passes_full_arguments_to_gh(self):
        notes = ('Keyless sigstore signing rehearsal (#225). Draft: not announced, not published. '
                 'Assets: the per-skill SHA-256 manifest plus its sigstore bundle (keyless, OIDC-bound to this workflow).')
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            log = tmp / 'calls.json'
            env = draft_fixture(tmp, HEAD)
            env['TAG'] = 'v1.2.3'
            result = subprocess.run(['bash', '-c', self.step_script('signed-release-rehearsal', 'Attach the signed manifest to a draft release')],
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


class WorkflowContractTest(unittest.TestCase):
    def test_edited_pull_request_rereads_latest_body(self):
        ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        triggers = ci.split('\njobs:', 1)[0]
        pull_request = re.search(r'(?ms)^  pull_request:.*?(?=^  [a-z-]+:)', triggers)
        self.assertIsNotNone(pull_request, 'missing the pull_request trigger')
        self.assertRegex(pull_request[0], r'(?m)^[ \t]*-[ \t]+edited[ \t]*$')
        job = ci.split('\n  experience-review:', 1)[1].split('\n  verify-windows:', 1)[0]
        self.assertNotIn('github.event.pull_request.body', job)
        self.assertIn('pull-requests: read', job)
        self.assertIn('gh pr view', job)
        self.assertIn('check_experience_review.py pr --base "$BASE_SHA"', job)

    def test_release_collects_evidence_in_read_only_job(self):
        release = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        evidence = release.split('\n  evidence:', 1)[1].split('\n  draft:', 1)[0]
        self.assertNotIn('contents: write', evidence)
        self.assertIn('check_experience_review.py release', evidence)
        draft = release.split('\n  draft:', 1)[1]
        self.assertEqual(2, len(re.findall(r"(?m)^    if: github\.ref == 'refs/heads/main'$", release)))
        self.assertNotIn('GH_TOKEN', draft.split('- name: Validate tag and create draft', 1)[0])
        draft_step = draft.split('- name: Validate tag and create draft', 1)[1]
        self.assertIn('contents: write', draft_step)
        self.assertIn('GH_TOKEN', draft_step)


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
