#!/usr/bin/env python3
"""Check PR experience-review records and assemble public release references."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import PurePosixPath
import re
import subprocess
import sys

FIELD = re.compile(r"(?im)^[ \t]*(?:[-*][ \t]*)?(?:\[experience review\]\([^\n)]*\)|experience review)[^\n:]*:[ \t]*([^\n]*)")
PLACEHOLDER = re.compile(r"(?i)^(?:none|n/?a|not applicable|tbd|todo|pending|placeholder|待补充|无)[\s.:-]*$")
PENDING = re.compile(r"(?i)\b(?:tbd|todo|placeholder)\b|待补充|待复核"
                     r"|\bpending\b[ \t]+(?:[a-z-]+[ \t]+){0,2}?(?:reviews?|checks?|verification|validation|confirmation|approval|sign-?off|decision|re-?runs?|audit)\b"
                     r"|(?:reviews?|checks?|verification|validation|confirmation|approval|sign-?off|decisions?|results?|outcomes?|re-?runs?|audit)\b[ \t]+(?:is[ \t]+|are[ \t]+|was[ \t]+|were[ \t]+|still[ \t]+|remains?[ \t]+|left[ \t]+)*pending\b")
UNCHECKED = re.compile(r"\[[ \t]\]")
UNVERIFIED = re.compile(r"(?i)(?:\b(?:not|never|cannot)\b|\w+n't\b)[ \t]+(?:(?:be|been|yet|still|fully|completely|actually|really|entirely|properly)[ \t]+)*verified\b"
                        r"|\bunverified\b|尚未验证|还未验证|未验证|未经验证|待验证")
SECRET = re.compile(r"(?i)(?:gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|sk-(?:proj-)?[a-z0-9_-]{20,})")
PR_REF = re.compile(r"^#([1-9][0-9]*)$")
PUBLIC_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA = re.compile(r"^[0-9a-f]{40}$")
NOT_APPLICABLE = re.compile(r"(?i)^(?:n/?a\b|not applicable\b|无须|不适用)")
VISIBLE_PREFIXES = ('site/', 'skills/', '.agents/skills/', 'packages/', 'docs/', 'assets/')
VISIBLE_FILES = {'README.md', 'README.zh-CN.md', 'CHANGELOG.md', 'CONTRIBUTING.md'}
PUBLIC_CLI_ENTRYPOINTS = {
    'scripts/azhou_hub.py',
    'scripts/azhou_integrations.py',
    'scripts/azhou_runtime_state.py',
    'scripts/azhou_windows_path_guard.py',
    'scripts/codex_skill_discovery.py',
    'scripts/harness_skill_discovery.py',
    'scripts/pi_skill_discovery.py',
    'scripts/integration_common.py',
    'scripts/integration_pstack.py',
    'scripts/integration_agent_compatibility.py',
    'scripts/integration_agent_cast.py',
    'scripts/integration_cursor_toolkit.py',
    'scripts/integration_engineering_kit.py',
    'scripts/engineering_kit_catalog.py',
    'scripts/engineering_kit_workflow_projection.py',
    'scripts/integration_pstack_antigravity.py',
    'scripts/integration_agent_inspector.py',
}


class EvidenceError(Exception):
    pass


def command(*args: str) -> str:
    try:
        result = subprocess.run(args, text=True, encoding='utf-8', stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    except OSError as exc:
        raise EvidenceError(f"cannot run {args[0]}: {exc}") from exc
    if result.returncode:
        raise EvidenceError(f"{args[0]} failed: {result.stderr.strip() or 'no details'}")
    return result.stdout


def api(path: str):
    try:
        return json.loads(command('gh', 'api', '--paginate', '--slurp', path))
    except json.JSONDecodeError as exc:
        raise EvidenceError('GitHub returned invalid JSON') from exc


def pages(value):
    if not isinstance(value, list):
        raise EvidenceError('GitHub returned an unexpected page shape')
    rows = []
    for page in value:
        if not isinstance(page, list):
            raise EvidenceError('GitHub returned an unexpected result shape')
        rows.extend(page)
    return rows


def repository() -> str:
    value = os.environ.get('GITHUB_REPOSITORY', '')
    if not PUBLIC_REPO.fullmatch(value):
        raise EvidenceError('GITHUB_REPOSITORY must identify the repository')
    return value


def entry_text(fragment: str) -> str:
    lines = fragment.splitlines()
    match = FIELD.match(lines[0]) if lines else None
    if not match:
        raise EvidenceError('add an Experience review record under Evidence')
    value = match.group(1).strip()
    collected = [value] if value else []
    for item in lines[1:]:
        if re.match(r'^(?:##|[-*]\s+[^\s])', item):
            break
        if not item.strip():
            continue
        if not value and not item[0].isspace():
            break
        collected.append(item.strip())
    line = re.sub(r'\s+', ' ', ' '.join(collected)).strip()
    entries = [re.sub(r'^(?:[-*]\s*)+', '', entry) for entry in re.split(r'\s+[-*]\s+', line)]
    if len(line) < 12:
        raise EvidenceError('Experience review must describe entry points, scenarios, and observed results, or explain why it is not applicable')
    for entry in entries:
        if PLACEHOLDER.fullmatch(entry) or PENDING.search(entry):
            raise EvidenceError('Experience review must describe entry points, scenarios, and observed results, or explain why it is not applicable')
        if UNCHECKED.search(entry):
            raise EvidenceError('complete every Experience review task; an unticked task cannot close the gate')
        if UNVERIFIED.search(entry):
            raise EvidenceError('Experience review must record observed results; scenarios marked as unverified cannot close the gate')
    return line


def normalize(body: str) -> str:
    body = body.replace('\r\n', '\n').replace('\r', '\n')
    return re.sub(r'<!--.*?-->', '', body, flags=re.S)


def review_text(body: str) -> str:
    body = normalize(body)
    section = re.search(r'(?im)^##[ \t]+Evidence[ \t]*$', body)
    if not section:
        raise EvidenceError('add an Evidence section to the PR')
    body = body[section.end():]
    next_section = re.search(r'(?m)^##[ \t]+', body)
    if next_section:
        body = body[:next_section.start()]
    match = FIELD.search(body)
    if not match:
        raise EvidenceError('add an Experience review record under Evidence')
    return entry_text(body[match.start():])


def record_text(content: str) -> str:
    content = normalize(content)
    match = FIELD.search(content)
    if not match:
        raise EvidenceError('the referenced record must contain an Experience review entry with entry points, scenarios, and observed results')
    text = entry_text(content[match.start():])
    first = re.sub(r'^(?:[-*]\s*)+', '', text)
    if NOT_APPLICABLE.match(first):
        raise EvidenceError('the release evidence record must contain the actual experience-review results, not a not-applicable disclaimer')
    return text


def visible(paths: list[str]) -> bool:
    return any(
        path.startswith(VISIBLE_PREFIXES) or path in VISIBLE_FILES or path in PUBLIC_CLI_ENTRYPOINTS
        for path in paths
    )


def validate_pr(body: str, paths: list[str]) -> str:
    text = review_text(body)
    first = re.sub(r'^(?:[-*]\s*)+', '', text)
    if visible(paths) and NOT_APPLICABLE.match(first):
        raise EvidenceError('user-visible changes require recorded experience-review results')
    return text


def checkout_base(base: str) -> str:
    rows = command('git', 'rev-list', '--parents', '-n', '1', 'HEAD').split()
    if len(rows) >= 2 and SHA.fullmatch(rows[1]):
        try:
            command('git', 'merge-base', '--is-ancestor', base, rows[1])
        except EvidenceError:
            return base
        return rows[1]
    return base


def public_reference(value: str, repo: str) -> str:
    if '\n' in value or '\r' in value:
        raise EvidenceError('provide one public PR reference or tracked repository path')
    value = value.strip()
    if not value or len(value) > 240 or SECRET.search(value):
        raise EvidenceError('provide one public PR reference or tracked repository path')
    ref = PR_REF.fullmatch(value)
    if ref:
        number = ref.group(1)
        data = api(f'repos/{repo}/pulls/{number}')
        if len(data) != 1 or not isinstance(data[0], dict) or not data[0].get('merged_at'):
            raise EvidenceError(f'PR #{number} is not an accessible merged PR')
        validate_pr(data[0].get('body') or '', ['README.md'])
        return f'https://github.com/{repo}/pull/{number}'
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {'', '.', '..'} for part in value.split('/')) or not re.fullmatch(r'[A-Za-z0-9_./-]+', value):
        raise EvidenceError('reference must be a merged PR or a tracked relative path')
    if command('git', 'cat-file', '-t', f'HEAD:{value}').strip() != 'blob':
        raise EvidenceError('reference must name a tracked file')
    record_text(command('git', 'show', f'HEAD:{value}'))
    return f'https://github.com/{repo}/blob/{command("git", "rev-parse", "HEAD").strip()}/{value}'


def release_references(repo: str) -> list[str]:
    latest = api(f'repos/{repo}/releases/latest')
    if len(latest) != 1 or not isinstance(latest[0], dict):
        raise EvidenceError('cannot determine the previous formal release; provide a manual reference')
    tag = latest[0].get('tag_name')
    if not isinstance(tag, str) or not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', tag):
        raise EvidenceError('previous formal release has no valid SemVer tag; provide a manual reference')
    command('git', 'merge-base', '--is-ancestor', f'refs/tags/{tag}', 'HEAD')
    commits = command('git', 'rev-list', '--first-parent', f'refs/tags/{tag}..HEAD').splitlines()
    refs = []
    seen = set()
    for sha in commits:
        if not SHA.fullmatch(sha):
            raise EvidenceError('invalid commit in release range')
        pulls = pages(api(f'repos/{repo}/commits/{sha}/pulls?per_page=100'))
        for pr in pulls:
            if not isinstance(pr, dict) or not pr.get('merged_at') or pr.get('merge_commit_sha') != sha:
                continue
            number = pr.get('number')
            if not isinstance(number, int) or number < 1 or number in seen:
                continue
            seen.add(number)
            details = api(f'repos/{repo}/pulls/{number}')
            if len(details) != 1 or not isinstance(details[0], dict):
                raise EvidenceError(f'incomplete pull request data for PR #{number}')
            detail = details[0]
            if not detail.get('merged_at') or detail.get('merge_commit_sha') != sha:
                raise EvidenceError(f'PR #{number} no longer matches the release commit')
            files = pages(api(f'repos/{repo}/pulls/{number}/files?per_page=100'))
            expected = detail.get('changed_files')
            if not isinstance(expected, int) or expected != len(files):
                raise EvidenceError(f'incomplete changed-file list for PR #{number}')
            paths = [f.get('filename', '') for f in files if isinstance(f, dict)]
            if not visible(paths):
                continue
            try:
                validate_pr(detail.get('body') or '', paths)
            except EvidenceError as exc:
                print(f'skipping PR #{number}: {exc}', file=sys.stderr)
                continue
            refs.append(f'https://github.com/{repo}/pull/{number}')
    if not refs:
        raise EvidenceError('no usable experience-review references since the previous release; provide a manual reference')
    return refs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('pr', 'release'))
    parser.add_argument('--base', help='PR base commit')
    args = parser.parse_args()
    try:
        if args.mode == 'pr':
            if not args.base or not SHA.fullmatch(args.base):
                raise EvidenceError('a full PR base commit SHA is required')
            paths = command('git', 'diff', '--name-only', '-z', '--no-renames', f'{checkout_base(args.base)}...HEAD').split('\0')
            validate_pr(os.environ.get('PR_BODY', ''), paths)
            print('experience-review record present')
        else:
            repo = repository()
            override = os.environ.get('EXPERIENCE_REVIEW_EVIDENCE', '')
            if '\n' in override or '\r' in override:
                raise EvidenceError('provide one public PR reference or tracked repository path')
            override = override.strip()
            refs = [public_reference(override, repo)] if override else release_references(repo)
            print('Experience review: ' + ', '.join(refs))
    except EvidenceError as exc:
        print(f'experience review: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
