from collections import Counter
from unittest import TestCase

from scripts import check_comments


class CommentRatchetTests(TestCase):
    def test_tokenizers_find_real_comments_and_preserve_strings(self):
        cases = (
            ("scripts/run.py", '#!/usr/bin/env python3\nvalue = "# literal"  # real\n', ['# real']),
            ("site/src/main.mjs", 'const r = /[//]/; /* real */ const text = "// literal";', ['/* real */']),
            ("tests/main.ts", 'const x: string = "/* literal */"; // real', ['// real']),
            ("tests/main.tsx", 'const x = <div>{/* real */}{"// literal"}</div>;', ['/* real */']),
            ("skills/example/start.sh", 'echo "${value#prefix}" # real\n', ['# real']),
            ("skills/example/start.ps1", '$a = "# literal"\n<# real #>\n', ['<# real #>']),
            ("packages/demo/App.swift", 'let value = "http://host" // real\n', ['// real']),
            ("site/style.css", 'p { content: "/* literal */"; } /* real */', ['/* real */']),
            ("site/page.njk", '{# template #}\n<!-- html -->\n<script>// js\n</script>',
             ['{# template #}', '<!-- html -->', '// js']),
            ("packages/demo/config.toml", 'label = "# literal" # real\n', ['# real']),
            ("packages/demo/config.plist", '<!-- real --><string># literal</string>', ['<!-- real -->']),
        )
        for path, source, expected in cases:
            with self.subTest(path=path):
                comments, _ = check_comments.scan_source(path, source)
                self.assertEqual(expected, [item.text for item in comments])

    def test_github_workflow_scans_embedded_shell_comments(self):
        samples = 'steps:\n  - run: |\n      echo "# literal"\n      # shell\n  - uses: actions/foo@sha # yaml\n'
        comments, lines = check_comments.scan_source('.github/workflows/verify.yml', samples)
        self.assertEqual([(4, 7, '# shell'), (5, 27, '# yaml')],
                         [(item.line, item.column, item.text) for item in comments])
        self.assertEqual(1, lines)

    def test_count_comment_only_lines_once(self):
        comments, lines = check_comments.scan_source('site/style.css', '/* one */ /* two */\n/* multi\nline */\np {} /* inline */\n')
        self.assertEqual(4, len(comments))
        self.assertEqual(3, lines)

    def test_exact_baseline_rejects_substitution_duplication_and_moves_between_files(self):
        path = 'tests/a.py'
        old, _ = check_comments.scan_source(path, '# old\n')
        baseline = check_comments.counts(old)
        duplicates, _ = check_comments.scan_source(path, '\n# old\n# old\n')
        self.assertEqual([f'{path}:3:1: comment outside the ratchet'], check_comments.violations(duplicates, baseline))
        substitute, _ = check_comments.scan_source(path, '# substitute\n')
        moved, _ = check_comments.scan_source('tests/b.py', '# old\n')
        self.assertEqual(2, len(check_comments.violations(substitute, baseline)))
        self.assertEqual(2, len(check_comments.violations(moved, baseline)))
        self.assertIn('remove unused', check_comments.violations([], baseline)[0])

    def test_ci_baseline_may_only_shrink(self):
        before = {'site/a.js': Counter({'x': 2})}
        self.assertEqual([], check_comments.disallow_expansion({'site/a.js': Counter({'x': 1})}, before))
        self.assertEqual(['site/a.js: comment baseline grew by 1 occurrence(s)'],
                         check_comments.disallow_expansion({'site/a.js': Counter({'x': 1, 'y': 1})}, before))

    def test_protected_sources_stay_outside_the_ratchet(self):
        for path in ('packages/pstack-agent-harness/file.ts', 'benchmarks/foo/fixtures/data.py',
                     'skills/foo/vendor/file.js', 'skills/super-diagram-design/tool.py',
                     'skills/super-archify/renderers/shared/svg-bake.mjs'):
            with self.subTest(path=path):
                self.assertEqual(([], 0), check_comments.scan_source(path, '# fixture\n'))
