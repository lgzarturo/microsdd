"""Regresión de las acciones que usaban Node 20 en CI."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github/workflows'


def actions(path):
    return dict(re.findall(r'uses:\s+([\w/-]+)@([^\s]+)', path.read_text(encoding='utf-8')))


class ActionsNode24Test(unittest.TestCase):
    def test_verified_revisions_and_template(self):
        ci = actions(WORKFLOWS / 'tests.yml')
        bench = actions(WORKFLOWS / 'bench-baseline.yml')
        self.assertEqual(ci, actions(ROOT / 'assets/ci-matrix-windows.yml'))
        for name in ('actions/checkout', 'actions/setup-python'):
            self.assertEqual(ci[name], bench[name])
        for name in ('actions/checkout', 'actions/setup-python', 'astral-sh/setup-uv',
                     'actions/setup-node', 'actions/upload-artifact'):
            with self.subTest(action=name):
                self.assertRegex((ci | bench)[name], r'^[0-9a-f]{40}$')

    def test_benchmark_node_version(self):
        body = (WORKFLOWS / 'bench-baseline.yml').read_text(encoding='utf-8')
        self.assertRegex(body, r"""(?m)^\s*node-version:\s*['"]?24['"]?\s*$""")
