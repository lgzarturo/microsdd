"""Pruebas adversariales Core Hardening 1.7.0 (fail-closed hook/Git/shell/paths)."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'
SCRIPT = REPO / '.microharness' / 'sdd.py'
PATHS = REPO / '.microharness' / 'paths.py'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeStdin:
    def __init__(self, tty=True):
        self.tty = tty

    def isatty(self):
        return self.tty


class CoreHardeningBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hook = load('hook_core_hardening_170', HOOK_PATH)
        cls.sdd = load('sdd_core_hardening_170', SCRIPT)
        cls.paths = load('paths_core_hardening_170', PATHS)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / '.microharness').mkdir()
        self.old_root, self.old_memory = self.sdd.ROOT, self.sdd.MEMORY
        self.sdd.ROOT = self.root
        self.sdd.MEMORY = self.root / '.microharness' / 'memory.json'
        self.addCleanup(self._restore)
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        self._env_cm = mock.patch.dict(os.environ, env, clear=True)
        self._env_cm.start()
        self.addCleanup(self._env_cm.stop)
        self._stdin_cm = mock.patch.object(sys, 'stdin', FakeStdin(True))
        self._stdin_cm.start()
        self.addCleanup(self._stdin_cm.stop)
        subprocess.run(['git', 'init'], cwd=self.root, check=True, capture_output=True)
        subprocess.run(['git', 'config', 'user.email', 't@example.com'], cwd=self.root,
                       check=True, capture_output=True)
        subprocess.run(['git', 'config', 'user.name', 't'], cwd=self.root, check=True,
                       capture_output=True)

    def _restore(self):
        self.sdd.ROOT, self.sdd.MEMORY = self.old_root, self.old_memory

    def write_config(self, raw=None, **kwargs):
        path = self.root / '.microharness' / 'config.json'
        if raw is not None:
            path.write_text(raw, encoding='utf-8')
        else:
            path.write_text(json.dumps(kwargs), encoding='utf-8')

    def git_add_commit(self, message='init'):
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True, capture_output=True)
        subprocess.run(['git', 'commit', '-m', message], cwd=self.root, check=True,
                       capture_output=True)

    def seed_task(self, slug='tarea', paths=None):
        with contextlib.redirect_stdout(io.StringIO()):
            self.sdd.new(slug)
        folder = self.root / 'spec' / slug
        data = self.sdd.load(folder / 'spec.json')
        data['title'] = 'T'
        data['scope']['allowed_paths'] = paths or ['src/**']
        data['testing']['protected_tests'] = ['tests/t.py']
        data['testing']['commands'] = [[sys.executable, '-m', 'unittest', 'discover', '-s', 'pruebas']]
        data['method'] = {'primary': 'SDD', 'optional': ['ODD', 'RDD'],
                          'notes': 'ODD; RDD'}
        self.sdd.dump(folder / 'spec.json', data)
        (folder / 'requerimientos.md').write_text(
            '# QUÉ\nWHEN x, THE y SHALL z.\nAC-01: ok.\n## Fuera de alcance\nNada.\n',
            encoding='utf-8')
        (folder / 'plan.md').write_text('# CÓMO\nHacer.\n', encoding='utf-8')
        (folder / 'tareas.md').write_text('# PASOS\n- [ ] T01 (AC-01): hacer.\n', encoding='utf-8')
        (self.root / 'src').mkdir(exist_ok=True)
        (self.root / 'src' / 'a.py').write_text(
            'a = 1\n# keep\n# more\n# lines\n# here\n', encoding='utf-8')
        (self.root / 'tests').mkdir(exist_ok=True)
        (self.root / 'tests' / 't.py').write_text('x = 1\n', encoding='utf-8')
        self.git_add_commit('seed')
        return folder

    def approve_spec(self, slug='tarea'):
        with contextlib.redirect_stdout(io.StringIO()):
            self.sdd.approve(slug, 'spec', 'Humano', 'apruebo')

    def impl_edit(self, rel, tool='Edit', **extra):
        path = self.root / rel
        inputs = {'file_path': str(path)}
        inputs.update(extra)
        return self.hook.run({
            'agent_type': 'implementador',
            'tool_name': tool,
            'cwd': str(self.root),
            'tool_input': inputs,
        })

    def run_hook_script(self, event):
        return subprocess.run(
            [sys.executable, str(HOOK_PATH)],
            input=json.dumps(event),
            capture_output=True, text=True, encoding='utf-8', timeout=30,
        )


class FailClosedMemoryReceiptTests(CoreHardeningBase):
    def test_ac01_no_memory_denies(self):
        self.seed_task()
        # Spec en proceso sin memoria (borrar memory tras seed deja estado inconsistente).
        data = self.sdd.load(self.root / 'spec' / 'tarea' / 'spec.json')
        data['state'] = 'proceso'
        self.sdd.dump(self.root / 'spec' / 'tarea' / 'spec.json', data)
        mem = self.root / '.microharness' / 'memory.json'
        if mem.exists():
            mem.unlink()
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNotNone(reason)
        self.assertRegex(reason.lower(), r'memoria')

    def test_ac01_corrupt_memory_denies(self):
        self.seed_task()
        self.approve_spec()
        (self.root / '.microharness' / 'memory.json').write_text('{no-json', encoding='utf-8')
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNotNone(reason)
        self.assertRegex(reason.lower(), r'memoria')

    def test_ac02_missing_receipt_denies(self):
        self.seed_task()
        self.approve_spec()
        mem = self.sdd.load(self.sdd.MEMORY)
        mem['tasks']['tarea']['receipt'] = None
        self.sdd.dump(self.sdd.MEMORY, mem)
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNotNone(reason)
        self.assertRegex(reason.lower(), r'recibo')

    def test_ac02_empty_allowed_paths_denies(self):
        self.seed_task()
        self.approve_spec()
        mem = self.sdd.load(self.sdd.MEMORY)
        mem['tasks']['tarea']['receipt']['allowed_paths'] = []
        self.sdd.dump(self.sdd.MEMORY, mem)
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNotNone(reason)
        self.assertRegex(reason.lower(), r'recibo')

    def test_ac02_bad_digest_denies(self):
        self.seed_task()
        self.approve_spec()
        mem = self.sdd.load(self.sdd.MEMORY)
        mem['tasks']['tarea']['receipt']['digest'] = '0' * 64
        self.sdd.dump(self.sdd.MEMORY, mem)
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNotNone(reason)
        self.assertRegex(reason.lower(), r'digest|recibo')

    def test_ac02_valid_receipt_allows_by_abstention(self):
        self.write_config(odd_rewrite_percent=100, rdd_max_lines=10000)
        self.seed_task()
        self.approve_spec()
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNone(reason)


class FailClosedConfigTests(CoreHardeningBase):
    def test_ac03_invalid_json_config_denies(self):
        self.seed_task()
        self.approve_spec()
        self.write_config(raw='{broken')
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        self.assertIsNotNone(reason)
        self.assertRegex(reason.lower(), r'config')

    def test_ac03_absent_config_uses_defaults(self):
        self.seed_task()
        self.approve_spec()
        cfg_path = self.root / '.microharness' / 'config.json'
        if cfg_path.exists():
            cfg_path.unlink()
        # Con defaults, odd_rewrite puede bloquear edits grandes; usar Edit mínimo.
        reason = self.impl_edit('src/a.py', tool='Edit', old_string='a = 1', new_string='a = 2')
        # Puede ser None (OK) o kill switch por líneas; no debe ser config inválida.
        if reason is not None:
            self.assertNotRegex(reason.lower(), r'configuraci')


class AbstainAllowTests(CoreHardeningBase):
    def test_ac04_lider_bash_stdout_empty(self):
        result = self.run_hook_script({
            'agent_type': 'lider',
            'tool_name': 'Bash',
            'cwd': str(self.root),
            'tool_input': {'command': 'git status'},
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '')


class SharedPathsTests(CoreHardeningBase):
    def test_ac05_matching_aligned(self):
        patterns = ['src/**', 'tests/test_x.py']
        for rel in ('src/a.py', 'src/pkg/b.py', 'tests/test_x.py'):
            with self.subTest(rel=rel):
                self.assertEqual(
                    self.sdd.path_allowed(rel, patterns),
                    self.paths.path_allowed(rel, patterns),
                )
                self.assertTrue(self.paths.path_allowed(rel, patterns))
        self.assertFalse(self.paths.path_allowed('extra/x.py', patterns))
        self.assertEqual(
            self.hook.path_in_patterns('src/a.py', patterns, casefold=False),
            self.paths.path_allowed('src/a.py', patterns),
        )


class GitPropagateTests(CoreHardeningBase):
    def test_ac06_diff_files_raises_on_git_failure(self):
        self.seed_task()
        with mock.patch.object(self.sdd.subprocess, 'run') as mocked:
            mocked.return_value = subprocess.CompletedProcess(
                args=['git'], returncode=128, stdout='', stderr='fatal')
            with self.assertRaises(RuntimeError) as ctx:
                self.sdd.diff_files()
            self.assertIn('git', str(ctx.exception).lower())

    def test_ac06_validate_reports_git_failure(self):
        self.seed_task()
        self.approve_spec()
        real_run = subprocess.run

        def flaky(cmd, **kwargs):
            if isinstance(cmd, list) and cmd[:2] == ['git', 'diff']:
                return subprocess.CompletedProcess(cmd, 128, stdout='', stderr='fatal')
            return real_run(cmd, **kwargs)

        with mock.patch.object(self.sdd.subprocess, 'run', side_effect=flaky):
            errors = self.sdd.validate('tarea', scope=True)
        self.assertTrue(any('git' in e.lower() for e in errors), errors)


class ShellUnparseableTests(CoreHardeningBase):
    def test_ac07_dollar_denied(self):
        for agent in ('lider', 'autor', 'implementador'):
            with self.subTest(agent=agent):
                reason = self.hook.check_shell('echo $HOME', cwd=str(self.root), agent=agent)
                self.assertIsNotNone(reason)
                self.assertIn('analizable', reason.lower())

    def test_ac07_backticks_denied(self):
        reason = self.hook.check_shell('echo `id`', cwd=str(self.root), agent='lider')
        self.assertIsNotNone(reason)


class CiWorkflowTests(unittest.TestCase):
    def test_ac08_triggers(self):
        text = (REPO / '.github' / 'workflows' / 'tests.yml').read_text(encoding='utf-8')
        self.assertIn('workflow_dispatch', text)
        self.assertIn('pull_request', text)
        self.assertIn('push', text)
        self.assertIn('main', text)


if __name__ == '__main__':
    unittest.main()
