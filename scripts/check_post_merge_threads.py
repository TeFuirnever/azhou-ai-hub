#!/usr/bin/env python3
"""Report unresolved review threads on recently merged pull requests."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import re
import subprocess
import sys

QUERY = '''query($owner: String!, $repo: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) {
        nodes { isResolved comments(first: 1) { nodes { url } } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}'''


def run_gh(*args: str):
    try:
        result = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=False)
    except OSError as exc:
        raise RuntimeError(f'cannot run gh: {exc}') from exc
    if result.returncode:
        raise RuntimeError(f'GitHub query failed: {result.stderr.strip()}')
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError('GitHub returned invalid JSON') from exc


def recent_pulls(repo: str, cutoff: datetime):
    page_number = 1
    while True:
        page = run_gh('api', f'repos/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=100&page={page_number}')
        if not isinstance(page, list):
            raise RuntimeError('GitHub returned an unexpected pull request list')
        if not page:
            return
        for pr in page:
            if not isinstance(pr, dict):
                raise RuntimeError('GitHub returned an invalid pull request')
            try:
                updated = datetime.fromisoformat(pr['updated_at'].replace('Z', '+00:00'))
            except (KeyError, TypeError, ValueError) as exc:
                raise RuntimeError('GitHub returned an invalid update timestamp') from exc
            if updated < cutoff:
                return
            merged = pr.get('merged_at')
            if merged is None:
                continue
            try:
                timestamp = datetime.fromisoformat(merged.replace('Z', '+00:00'))
            except (TypeError, ValueError) as exc:
                raise RuntimeError('GitHub returned an invalid merge timestamp') from exc
            if timestamp >= cutoff:
                number, url = pr.get('number'), pr.get('html_url')
                if not isinstance(number, int) or number < 1 or not isinstance(url, str):
                    raise RuntimeError('GitHub returned an invalid merged pull request')
                yield number, url
        if len(page) < 100:
            return
        page_number += 1


def unresolved(repo: str, number: int):
    owner, name = repo.split('/')
    cursor = None
    seen = set()
    while True:
        args = ['api', 'graphql', '-f', f'query={QUERY}', '-f', f'owner={owner}', '-f', f'repo={name}', '-F', f'number={number}']
        if cursor is not None:
            args += ['-f', f'cursor={cursor}']
        payload = run_gh(*args)
        try:
            if payload.get('errors'):
                raise ValueError('GraphQL returned errors')
            threads = payload['data']['repository']['pullRequest']['reviewThreads']
            nodes, info = threads['nodes'], threads['pageInfo']
            if not isinstance(nodes, list) or not isinstance(info['hasNextPage'], bool):
                raise ValueError('invalid page')
            for thread in nodes:
                if not isinstance(thread['isResolved'], bool):
                    raise ValueError('invalid thread status')
                if not thread['isResolved']:
                    comments = thread['comments']['nodes']
                    if not comments or not isinstance(comments[0].get('url'), str):
                        raise ValueError('thread has no comment URL')
                    yield comments[0]['url']
            if not info['hasNextPage']:
                return
            cursor = info['endCursor']
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                raise ValueError('invalid pagination cursor')
            seen.add(cursor)
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f'incomplete review-thread data for PR #{number}: {exc}') from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--days', type=int, default=14)
    args = parser.parse_args()
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or args.days < 1:
        print('set GITHUB_REPOSITORY and a positive --days value', file=sys.stderr)
        return 2
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    findings = []
    failure = None
    try:
        for number, url in recent_pulls(repo, cutoff):
            findings.extend((number, url, thread) for thread in unresolved(repo, number))
    except RuntimeError as exc:
        failure = exc
    if findings:
        for number, url, thread in findings:
            print(f'PR #{number} {url}: unresolved {thread}', file=sys.stderr)
    if failure is not None:
        print(f'review-thread audit failed: {failure}', file=sys.stderr)
        return 1
    if findings:
        return 1
    print(f'no unresolved review threads on PRs merged in the last {args.days} days')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
