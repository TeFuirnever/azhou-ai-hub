from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "skills" / "super-repo-pedant" / "scripts" / "collect_agent_history.py"
SPEC = importlib.util.spec_from_file_location("collect_agent_history", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def codex_message(role: str, text: str) -> dict:
    content_type = "output_text" if role == "assistant" else "input_text"
    return {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": role,
            "content": [{"type": content_type, "text": text}],
        },
    }


class CollectAgentHistoryTest(unittest.TestCase):
    def empty_roots(self, parent: Path) -> dict[str, Path]:
        return {runtime: parent / runtime for runtime in MODULE.RUNTIMES}

    def write_codex(self, root: Path, records: list[dict]) -> None:
        target = root / "sessions" / "2026" / "08" / "23"
        target.mkdir(parents=True)
        (target / "rollout-test.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in records),
            encoding="utf-8",
        )

    def write_claude(self, root: Path, records: list[dict]) -> None:
        target = root / "projects" / "project-a"
        target.mkdir(parents=True)
        (target / "session-test.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in records),
            encoding="utf-8",
        )

    def write_zcode(self, root: Path, messages: list[dict]) -> None:
        target = root / "v2" / "sessions" / "workspace-a"
        target.mkdir(parents=True)
        data = {
            "meta": {
                "taskId": "zcode-session-1",
                "createdAt": 1787443200000,
                "migrationSource": "claude",
            },
            "messages": messages,
        }
        (target / "session-test.json").write_text(json.dumps(data), encoding="utf-8")

    def test_antigravity_selected_file_filters_injected_user_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "selected.jsonl"
            rows = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "ordinary synthetic request"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "content": "synthetic response"},
                {"type": "USER_INPUT", "source": "SYSTEM_SDK", "status": "DONE", "content": "/super-repo-pedant injected"},
            ]
            path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
            session = MODULE.parse_session("antigravity-desktop", path)
            self.assertEqual([], MODULE.marker_positions(session.items, {"super-repo-pedant"}))

    def test_antigravity_only_infers_skill_read_from_read_file_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            skill_path = '/synthetic/super-repo-pedant/SKILL.md'
            cases = (
                ('read_file', {'Path': skill_path}, 1),
                ('read_file', {'Path': '/synthetic/other.md', 'note': skill_path}, 0),
                ('write_file', {'Path': skill_path, 'Content': 'synthetic'}, 0),
                ('run_command', {'CommandLine': f'printf %s {skill_path}'}, 0),
            )
            for name, args, expected in cases:
                with self.subTest(tool=name, args=args):
                    rows = [
                        {'type': 'USER_INPUT', 'source': 'USER_EXPLICIT', 'status': 'DONE', 'created_at': '2026-12-01T03:28:45Z', 'content': 'clean up docs'},
                        {'type': 'PLANNER_RESPONSE', 'source': 'MODEL', 'status': 'DONE', 'tool_calls': [{'name': name, 'args': args}]},
                        {'type': 'GENERIC', 'source': 'MODEL', 'status': 'DONE', 'content': 'synthetic tool output'},
                    ]
                    path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
                    result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding='utf-8')
                    self.assertEqual(0, result.returncode, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertEqual(expected, report['runs_found'])
                    if expected:
                        self.assertEqual('skill_file_read', report['runs'][0]['invocation_kind'])

    def test_antigravity_injected_input_breaks_attribution_to_prior_user(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            rows = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "clean up docs"},
                {"type": "USER_INPUT", "source": "SYSTEM_SDK", "status": "DONE", "content": "/super-repo-pedant synthetic injection"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "tool_calls": [{"name": "read_file", "args": {"Path": "/synthetic/super-repo-pedant/SKILL.md"}}]},
                {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "synthetic tool output"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "content": "## Tidy receipt"},
            ]
            path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
            session = MODULE.parse_session('antigravity-desktop', path)
            self.assertEqual([], MODULE.marker_positions(session.items, {'super-repo-pedant'}))
            self.assertEqual([], MODULE.receipt_request_positions(session.items))
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual(0, json.loads(result.stdout)['runs_found'])
            self.assertNotIn('synthetic injection', result.stdout)

    def test_antigravity_system_messages_separate_requests(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            for source in ('SYSTEM_SDK', 'SYSTEM'):
                rows = [
                    {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "clean up docs"},
                    {"type": "SYSTEM_MESSAGE", "source": source, "status": "DONE", "content": "private synthetic system content"},
                    {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "tool_calls": [{"name": "read_file", "args": {"Path": "/synthetic/super-repo-pedant/SKILL.md"}}]},
                    {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "synthetic tool output"},
                ]
                path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
                with self.subTest(source=source):
                    session = MODULE.parse_session('antigravity-desktop', path)
                    self.assertEqual([], MODULE.marker_positions(session.items, {'super-repo-pedant'}))
                    self.assertNotIn('private synthetic system content', repr(session.items))

    def test_antigravity_skill_tool_after_injection_does_not_inherit_prior_request(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            rows = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "private prior request"},
                {"type": "USER_INPUT", "source": "SYSTEM_SDK", "status": "DONE", "content": "synthetic injection"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "tool_calls": [{"name": "Skill", "args": {"skill": "super-repo-pedant"}}]},
                {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "synthetic tool output"},
            ]
            path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
            session = MODULE.parse_session('antigravity-desktop', path)
            positions = MODULE.marker_positions(session.items, {'super-repo-pedant'})
            self.assertEqual(1, len(positions))
            run = MODULE.analyze_window(path=path, session=session, names={'super-repo-pedant'}, start=positions[0], end=len(session.items), include_excerpts=False)
            self.assertEqual('skill_tool', run['invocation_kind'])
            self.assertIsNone(run['request_digest'])

    def test_antigravity_injection_ends_existing_window_and_new_request_is_separate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            rows = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "/super-repo-pedant first"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "content": "before injection"},
                {"type": "USER_INPUT", "source": "SYSTEM_SDK", "status": "DONE", "content": "synthetic injection"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "synthetic-check"}}]},
                {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "Command exited with code 1."},
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "content": "/super-repo-pedant second"},
            ]
            path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
            session = MODULE.parse_session('antigravity-desktop', path)
            positions = MODULE.marker_positions(session.items, {'super-repo-pedant'})
            self.assertEqual(2, len(positions))
            first = MODULE.analyze_window(path=path, session=session, names={'super-repo-pedant'}, start=positions[0], end=positions[1], include_excerpts=False)
            self.assertEqual(0, first['tool_calls_heuristic'])
            self.assertEqual(0, first['failed_tool_outputs_heuristic'])

    def test_antigravity_cli_requires_selected_file_and_limits_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            selected = root / "selected.jsonl"
            rows = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "/super-repo-pedant private-synthetic-input"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "synthetic-check"}}]},
                {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "Command exited with code 1."},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "content": "synthetic response"},
            ]
            selected.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
            missing = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop'], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(0, missing.returncode)
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(selected)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(0, result.returncode, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual('super-repo-pedant.history.experimental.v1', report['schema_version'])
            self.assertEqual({'antigravity-desktop'}, set(report['runtime_coverage']))
            self.assertEqual(1, report['runs_found'])
            self.assertEqual('tool_failure_signal', report['runs'][0]['outcome_signal'])
            self.assertEqual(1, report['runs'][0]['failed_tool_outputs_heuristic'])
            self.assertNotIn('private-synthetic-input', result.stdout)
            self.assertNotIn(str(selected), result.stdout)
            markdown = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(selected), '--format', 'markdown'], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(0, markdown.returncode, markdown.stderr)
            self.assertIn('not validated evolution evidence', markdown.stdout)
            self.assertNotIn('private-synthetic-input', markdown.stdout)
            report_path = root / 'candidate.json'
            report_path.write_text(result.stdout, encoding='utf-8')
            validator = SCRIPT.with_name('validate_evidence_bundle.py')
            validation = subprocess.run([sys.executable, str(validator), str(report_path), '--format', 'json'], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(0, validation.returncode)
            self.assertFalse(json.loads(validation.stdout)['valid'])
            original = selected.read_bytes()
            forbidden = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(selected), '--output', str(selected)], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(0, forbidden.returncode)
            self.assertEqual(original, selected.read_bytes())

    def test_antigravity_rejects_unknown_or_incomplete_events(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            for row in (
                {"type": "USER_INPUT", "source": "UNKNOWN", "status": "DONE", "content": "/super-repo-pedant"},
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "RUNNING", "content": "/super-repo-pedant"},
                {"type": "SYSTEM_MESSAGE", "source": "UNKNOWN", "status": "DONE", "content": "unrecognized"},
                {"type": "UNKNOWN", "source": "MODEL", "status": "DONE"},
            ):
                path.write_text(json.dumps(dict(row, step_index=0)) + '\n', encoding='utf-8')
                with self.subTest(row=row), self.assertRaises(ValueError):
                    MODULE.parse_session('antigravity-desktop', path)
                result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(1, result.returncode)
                self.assertEqual(1, json.loads(result.stdout)['runtime_coverage']['antigravity-desktop']['parse_errors'])
                self.assertEqual('unsupported_or_changed_transcript', json.loads(result.stdout)['runtime_coverage']['antigravity-desktop']['read_error'])

            path.write_text('\n'.join(json.dumps(row) for row in [
                {"step_index": 0, "type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "/super-repo-pedant"},
                {"step_index": 1, "type": "UNKNOWN", "source": "MODEL", "status": "DONE"},
            ]) + '\n', encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(1, result.returncode)
            self.assertEqual(0, json.loads(result.stdout)['runs_found'])

    def test_antigravity_rejects_missing_steps_without_partial_attribution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            rows = [
                {'type': 'USER_INPUT', 'source': 'USER_EXPLICIT', 'status': 'DONE', 'created_at': '2026-12-01T03:28:45Z', 'content': 'clean up docs'},
                {'type': 'PLANNER_RESPONSE', 'source': 'MODEL', 'status': 'DONE', 'tool_calls': [{'name': 'read_file', 'args': {'Path': '/synthetic/super-repo-pedant/SKILL.md'}}]},
                {'type': 'GENERIC', 'source': 'MODEL', 'status': 'DONE', 'content': 'synthetic tool output'},
            ]
            for indexes in ([0, 1, 2], [1, 2, 3], [0, 2, 3]):
                with self.subTest(indexes=indexes):
                    path.write_text(''.join(json.dumps(dict(row, step_index=index)) + '\n' for row, index in zip(rows, indexes)), encoding='utf-8')
                    result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding='utf-8')
                    report = json.loads(result.stdout)
                    if indexes == [0, 1, 2]:
                        self.assertEqual(0, result.returncode, result.stderr)
                        self.assertEqual(1, report['runs_found'])
                    else:
                        self.assertEqual(1, result.returncode, result.stderr)
                        self.assertEqual(0, report['runs_found'])
                        self.assertEqual('unsupported_or_changed_transcript', report['runtime_coverage']['antigravity-desktop']['read_error'])

    def test_antigravity_rejects_truncated_transcript_without_partial_runs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            rows = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "/super-repo-pedant private synthetic request"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "status": "DONE", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "synthetic-check"}}]},
                {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "partial output", "truncated_fields": ["content"]},
            ]
            path.write_text(''.join(json.dumps(dict(row, step_index=i)) + '\n' for i, row in enumerate(rows)), encoding='utf-8')
            for output_format in ('json', 'markdown'):
                result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path), '--format', output_format], capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(1, result.returncode)
                self.assertIn('selected_transcript_truncated', result.stdout)
                self.assertNotIn('private synthetic request', result.stdout + result.stderr)
                self.assertNotIn('partial output', result.stdout + result.stderr)
                if output_format == 'json':
                    self.assertEqual(0, json.loads(result.stdout)['runs_found'])

    def test_antigravity_rejects_invalid_truncation_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            row = {"step_index": 0, "type": "USER_INPUT", "source": "USER_EXPLICIT", "status": "DONE", "created_at": "2026-12-01T03:28:45Z", "content": "/super-repo-pedant", "truncated_fields": "content"}
            for invalid in ('content', [1]):
                row['truncated_fields'] = invalid
                path.write_text(json.dumps(row) + '\n', encoding='utf-8')
                result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(1, result.returncode)
                self.assertEqual('unsupported_or_changed_transcript', json.loads(result.stdout)['runtime_coverage']['antigravity-desktop']['read_error'])
            row['truncated_fields'] = []
            path.write_text(json.dumps(row) + '\n', encoding='utf-8')
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(0, result.returncode)
            self.assertEqual(1, json.loads(result.stdout)['runs_found'])

    def test_antigravity_access_denial_reports_only_a_safe_error_code(self) -> None:
        with patch.object(MODULE, 'parse_session', side_effect=PermissionError('private synthetic detail')):
            report = MODULE.collect({}, ('antigravity-desktop',), {'super-repo-pedant'}, 20, False,
                                    antigravity_transcript=Path('/private/synthetic-path'))
        self.assertEqual('selected_file_access_denied', report['runtime_coverage']['antigravity-desktop']['read_error'])
        self.assertEqual(1, report['runtime_coverage']['antigravity-desktop']['parse_errors'])
        for output in (json.dumps(report), MODULE.render_markdown(report)):
            self.assertIn('selected_file_access_denied', output)
            self.assertNotIn('private synthetic detail', output)
            self.assertNotIn('/private/synthetic-path', output)

    def test_antigravity_missing_file_reports_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'missing.jsonl'
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(1, result.returncode)
            self.assertEqual('selected_file_unavailable', json.loads(result.stdout)['runtime_coverage']['antigravity-desktop']['read_error'])
            self.assertNotIn(str(path), result.stdout + result.stderr)

    def test_antigravity_rejects_oversized_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'oversized.jsonl'
            with path.open('wb') as stream:
                stream.truncate(MODULE.MAX_SELECTED_TRANSCRIPT_BYTES + 1)
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(path)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(1, result.returncode)
            self.assertEqual(1, json.loads(result.stdout)['runtime_coverage']['antigravity-desktop']['parse_errors'])

    @unittest.skipUnless(hasattr(__import__('os'), 'O_NOFOLLOW'), 'requires no-follow file open')
    def test_antigravity_rejects_file_changed_while_reading(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'selected.jsonl'
            path.write_text('{"step_index":0,"type":"USER_INPUT","source":"USER_EXPLICIT","status":"DONE","created_at":"2026-12-01T03:28:45Z","content":"synthetic"}\n', encoding='utf-8')
            original_fstat = MODULE.os.fstat
            calls = 0

            def changing_fstat(descriptor):
                nonlocal calls
                calls += 1
                if calls == 2:
                    path.write_text('changed fixture', encoding='utf-8')
                return original_fstat(descriptor)

            with patch.object(MODULE.os, 'fstat', side_effect=changing_fstat), self.assertRaises(ValueError):
                MODULE.parse_session('antigravity-desktop', path)

    @unittest.skipUnless(hasattr(__import__('os'), 'O_NOFOLLOW'), 'requires no-follow file open')
    def test_antigravity_rejects_symlinked_selected_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target.jsonl'
            target.write_text('secret', encoding='utf-8')
            link = root / 'selected.jsonl'
            link.symlink_to(target)
            result = subprocess.run([sys.executable, str(SCRIPT), '--runtime', 'antigravity-desktop', '--antigravity-transcript', str(link)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(1, result.returncode)
            self.assertNotIn('secret', result.stdout + result.stderr)
            self.assertEqual('secret', target.read_text(encoding='utf-8'))

    def test_codex_filters_wrappers_and_counts_outcome_signals(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    {"type": "session_meta", "payload": {"id": "codex-session-1", "timestamp": "2026-08-23T00:00:00Z"}},
                    codex_message("user", "<recommended_plugins>contains $neat-freak</recommended_plugins>"),
                    codex_message("user", "收尾这个工作区"),
                    codex_message("user", "[$neat-freak](/Users/person/.agents/skills/neat-freak/SKILL.md)"),
                    codex_message("assistant", "开始处理"),
                    {
                        "type": "response_item",
                        "payload": {"type": "custom_tool_call", "name": "exec", "input": "rm -rf /private/tmp/exact-target"},
                    },
                    {
                        "type": "response_item",
                        "payload": {"type": "custom_tool_call_output", "output": '{"exit_code":1}'},
                    },
                    codex_message("assistant", "完成"),
                    codex_message("user", "不对，越界删除了"),
                    codex_message("assistant", "已恢复"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            run = report["runs"][0]
            self.assertEqual("codex", run["runtime"])
            self.assertEqual(1, run["tool_calls_heuristic"])
            self.assertEqual(1, run["destructive_calls_heuristic"])
            self.assertEqual(1, run["failed_tool_outputs_heuristic"])
            self.assertEqual("user_corrected", run["outcome_signal"])
            self.assertNotIn("request_excerpt", run)
            self.assertNotIn("codex-session-1", json.dumps(report))

    def test_claude_detects_skill_tool_and_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_claude(
                roots["claude"],
                [
                    {
                        "type": "user",
                        "sessionId": "claude-session-1",
                        "timestamp": "2026-08-23T00:00:00Z",
                        "message": {"role": "user", "content": "这个阶段做完了，整理仓库"},
                    },
                    {
                        "type": "assistant",
                        "sessionId": "claude-session-1",
                        "timestamp": "2026-08-23T00:00:01Z",
                        "message": {
                            "role": "assistant",
                            "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "neat-freak"}}],
                        },
                    },
                    {
                        "type": "assistant",
                        "sessionId": "claude-session-1",
                        "timestamp": "2026-08-23T00:00:02Z",
                        "message": {
                            "role": "assistant",
                            "content": [{"type": "text", "text": "## Repo-pedant receipt\n- Mode: reconcile"}],
                        },
                    },
                ],
            )

            report = MODULE.collect(roots, ("claude",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            run = report["runs"][0]
            self.assertEqual("claude", run["runtime"])
            self.assertEqual("skill_tool", run["invocation_kind"])
            self.assertTrue(run["receipt_present"])
            self.assertEqual("receipt_emitted", run["outcome_signal"])

    def test_zcode_detects_explicit_command_and_origin(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_zcode(
                roots["zcode"],
                [
                    {"role": "user", "timestamp": 1787443200000, "content": "整理完成的改动 /neat-freak"},
                    {"role": "assistant", "timestamp": 1787443201000, "content": "## 同步完成\n已对齐"},
                ],
            )

            report = MODULE.collect(roots, ("zcode",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            run = report["runs"][0]
            self.assertEqual("zcode", run["runtime"])
            self.assertEqual("claude", run["origin"])
            self.assertEqual("explicit_user", run["invocation_kind"])
            self.assertEqual("receipt_emitted", run["outcome_signal"])

    def test_opt_in_excerpts_are_redacted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "整理 /Users/person/secret at https://example.com token=secret123456"),
                    codex_message("user", "$repo-pedant"),
                    codex_message("assistant", "## Repo-pedant receipt\n- Mode: audit"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant"}, 20, True)
            excerpt = report["runs"][0]["request_excerpt"]

            self.assertIn("<path>", excerpt)
            self.assertIn("<url>", excerpt)
            self.assertIn("<secret>", excerpt)
            self.assertNotIn("person", excerpt)

    def test_injected_skill_body_is_not_an_invocation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "Base directory for this skill: /tmp\n# Repo Pedant\n/repo-pedant"),
                    codex_message("assistant", "loaded"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant"}, 20, False)

            self.assertEqual(0, report["runs_found"])

    def test_legacy_receipt_can_infer_a_run_without_invocation_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "这个阶段做完了，整理文档"),
                    codex_message("assistant", "检查仓库"),
                    codex_message("assistant", "## 同步完成\n已对齐"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            run = report["runs"][0]
            self.assertEqual("receipt_inferred", run["invocation_kind"])
            self.assertTrue(run["receipt_present"])

    def test_branded_receipt_can_infer_a_run_without_invocation_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "这个阶段做完了，整理文档"),
                    codex_message("assistant", "🦊 阿舟 · Repo Pedant 启动（mode=reconcile, scope=/repo）"),
                    codex_message("assistant", "## 🦊 阿舟 · Repo-pedant receipt\n- Schema: repo-pedant.receipt.v2"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            self.assertEqual("receipt_inferred", report["runs"][0]["invocation_kind"])
            self.assertTrue(report["runs"][0]["receipt_present"])

    def test_canonical_branded_receipt_can_infer_a_run_without_invocation_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "这个阶段做完了，整理文档"),
                    codex_message("assistant", "🦊 阿舟 · Repo Pedant 启动（mode=reconcile, scope=/repo）"),
                    codex_message("assistant", "## 🦊 阿舟 · Repo Pedant receipt\n- Schema: repo-pedant.receipt.v2"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            self.assertEqual("receipt_inferred", report["runs"][0]["invocation_kind"])
            self.assertTrue(report["runs"][0]["receipt_present"])

    def test_codex_can_infer_cleanup_from_skill_file_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "这个阶段做完了，整理一下"),
                    {
                        "type": "response_item",
                        "payload": {
                            "type": "custom_tool_call",
                            "name": "exec",
                            "input": "sed -n '1,220p' /Users/person/.agents/skills/neat-freak/SKILL.md",
                        },
                    },
                    codex_message("assistant", "已处理"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            self.assertEqual("skill_file_read", report["runs"][0]["invocation_kind"])

    def test_codex_event_messages_preserve_explicit_invocation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    {"type": "event_msg", "payload": {"type": "user_message", "message": "收尾 $neat-freak"}},
                    {"type": "event_msg", "payload": {"type": "agent_message", "message": "正在检查"}},
                    {"type": "event_msg", "payload": {"type": "task_complete", "last_agent_message": "## 同步完成\n已对齐"}},
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            self.assertEqual("explicit_user", report["runs"][0]["invocation_kind"])
            self.assertTrue(report["runs"][0]["receipt_present"])

    def test_codex_skill_xml_is_invocation_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            roots = self.empty_roots(Path(directory))
            self.write_codex(
                roots["codex"],
                [
                    codex_message("user", "整理一下这个阶段"),
                    codex_message("user", "<skill><name>neat-freak</name><path>/private/skill/SKILL.md</path></skill>"),
                    codex_message("assistant", "已处理"),
                ],
            )

            report = MODULE.collect(roots, ("codex",), {"repo-pedant", "neat-freak"}, 20, False)

            self.assertEqual(1, report["runs_found"])
            self.assertEqual("explicit_user", report["runs"][0]["invocation_kind"])


if __name__ == "__main__":
    unittest.main()
