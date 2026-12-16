"""Regresiones del reparto de la suite y del presupuesto de entrada de Codex."""

import os
import subprocess
import unittest
from pathlib import Path

from scripts.ci_tests import collect_modules, run_module

ROOT = Path(__file__).resolve().parents[1]


def check_growth(base, candidate, diff):
    if len(candidate) * 10 > len(base) * 11:
        import re
        if not re.search(r'(?m)^\+\s*[-*]? *Context-budget: *\S[^\r\n]{19,}$', diff):
            raise ValueError('Crecimiento superior al 10 % sin justificación nueva en CHANGELOG.md')


class TestCiRunner(unittest.TestCase):
    def test_partition_keeps_each_case(self):
        suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(TestCiRunner),
                                    unittest.defaultTestLoader.loadTestsFromTestCase(TestBudget)])
        expected = [case.id() for group in suite for case in group]
        groups = collect_modules(suite)
        self.assertCountEqual(expected, [name for names in groups.values() for name in names])
        self.assertEqual(len(groups), 1)

    def test_empty_or_duplicated_suite_is_rejected(self):
        case = TestCiRunner('test_partition_keeps_each_case')
        for cases in ([], [case, case]):
            with self.assertRaises(ValueError):
                collect_modules(unittest.TestSuite(cases))

    def test_module_failure_reaches_runner(self):
        module = __name__
        def fail():
            self.fail('fallo intencional')
        broken = unittest.FunctionTestCase(fail)
        from unittest.mock import patch
        with patch('unittest.TestLoader.loadTestsFromName', return_value=unittest.TestSuite([broken])):
            result = run_module((module, [broken.id()]))
        self.assertFalse(result[0])

    def test_inventory_mismatch_fails(self):
        with self.assertRaises(ValueError):
            run_module((__name__, ['missing']))


class TestBudget(unittest.TestCase):
    def test_boundaries_and_explanation(self):
        check_growth(b'a' * 100, b'b' * 110, '')
        for diff in ('', '-Context-budget: esto ya existía en el changelog', '+Context-budget: '):
            with self.assertRaises(ValueError):
                check_growth(b'a' * 100, b'b' * 111, diff)
        check_growth(b'a' * 100, b'b' * 111, '+- Context-budget: se conserva una regla de seguridad crítica')

    def test_pull_request_growth(self):
        sha = os.environ.get('CONTEXT_BASE_SHA')
        if not sha:
            return
        self.assertRegex(sha, r'^[a-f0-9]{40}$')
        def git(*args):
            return subprocess.check_output(['git', *args], cwd=ROOT)
        base = git('show', f'{sha}:AGENTS.md').replace(b'\r\n', b'\n')
        current = (ROOT / 'AGENTS.md').read_bytes().replace(b'\r\n', b'\n')
        diff = git('diff', sha, 'HEAD', '--', 'CHANGELOG.md').decode('utf-8')
        check_growth(base, current, diff)
