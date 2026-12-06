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
PENDING = re.compile(r"(?i)^(?:tbd\b|todo\b|pending\b|placeholder\b|待补充|待复核)")
SECRET = re.compile(r"(?i)(?:gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|sk-(?:proj-)?[a-z0-9_-]{20,})")
PR_REF = re.compile(r"^#([1-9][0-9]*)$")
PUBLIC_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA = re.compile(r"^[0-9a-f]{40}$")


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


def review_text(body: str) -> str:
    body = re.sub(r'<!--.*?-->', '', body, flags=re.S)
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
    line = match.group(1).strip()
    if not line:
        continuation = body[match.end():].splitlines()
        collected = []
        for item in continuation:
            if re.match(r'^(?:##|[-*]\s+[^\s])', item):
                break
            if item.strip():
                collected.append(item.strip())
        line = ' '.join(collected)
    line = re.sub(r'\s+', ' ', line).strip()
    entries = [re.sub(r'^(?:[-*]\s*)+', '', entry) for entry in re.split(r'\s+[-*]\s+', line)]
    if len(line) < 12 or any(PLACEHOLDER.fullmatch(entry) or PENDING.match(entry) for entry in entries):
        raise EvidenceError('Experience review must describe entry points, scenarios, and observed results, or explain why it is not applicable')
    return line


def visible(paths: list[str]) -> bool:
    prefixes = ('site/', 'skills/', '.agents/skills/', 'packages/', 'docs/', 'scripts/', 'assets/')
    return any(path.startswith(prefixes) or path in {'README.md', 'README.zh-CN.md', 'CHANGELOG.md', 'CONTRIBUTING.md'} for path in paths)


def validate_pr(body: str, paths: list[str]) -> str:
    text = review_text(body)
    first = re.sub(r'^(?:[-*]\s*)+', '', text)
    if visible(paths) and re.match(r'(?i)^(?:n/?a\b|not applicable\b|无须|不适用)', first):
        raise EvidenceError('user-visible changes require recorded experience-review results')
    return text


def public_reference(value: str, repo: str) -> str:
    if '\n' in value or '\r' in value:
        raise EvidenceError('provide one public PR reference or tracked repository path')
    value = value.strip()
    if not value or len(value) > 240 or SECRET.search(value):
        raise EvidenceError('provide one public PR reference or tracked repository path')
    ref = PR_REF.fullmatch(value)
    prefix = f'https://github.com/{repo}/pull/'
    if value.startswith(prefix):
        ref = PR_REF.fullmatch('#' + value[len(prefix):])
    if ref:
        number = ref.group(1)
        data = api(f'repos/{repo}/pulls/{number}')
        if len(data) != 1 or not isinstance(data[0], dict) or not data[0].get('merged_at'):
            raise EvidenceError(f'PR #{number} is not an accessible merged PR')
        return f'https://github.com/{repo}/pull/{number}'
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {'', '.', '..'} for part in value.split('/')) or not re.fullmatch(r'[A-Za-z0-9_./-]+', value):
        raise EvidenceError('reference must be a merged PR or a tracked relative path')
    if command('git', 'cat-file', '-t', f'HEAD:{value}').strip() != 'blob':
        raise EvidenceError('reference must name a tracked file')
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
            except EvidenceError:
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
            paths = command('git', 'diff', '--name-only', '-z', '--no-renames', f'{args.base}...HEAD').split('\0')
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
