"""Pruebas Hardening 1.8.0: matching anclado, rdd_max_files en archivos nuevos, casefold y paridad."""
from __future__ import annotations

import contextlib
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
PATHS_PATH = REPO / '.microharness' / 'paths.py'
SDD_PATH = REPO / '.microharness' / 'sdd.py'
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'
INSTALLER_PATH = REPO / 'src' / 'microsdd' / 'installer.py'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


paths = _load('paths_h180', PATHS_PATH)
sdd = _load('sdd_h180', SDD_PATH)
hook = _load('hook_h180', HOOK_PATH)
installer = _load('installer_h180', INSTALLER_PATH)


class RootAnchoredMatchingTests(unittest.TestCase):
    def test_blocks_suffix_leaks_and_supports_recursive_globstar(self):
        cases = [
            ('README.md', ['README.md'], True),
            ('bench/README.md', ['README.md'], False),
            ('src/a.py', ['src/**'], True),
            ('src/pkg/sub/a.py', ['src/**'], True),
            ('evil/src/a.py', ['src/**'], False),
            ('src/a.py', ['src/*.py'], True),
            ('sub/src/a.py', ['src/*.py'], False),
            ('src/a/b/c.py', ['src/**/*.py'], True),
            ('src/c.py', ['src/**/*.py'], True),
            ('other/c.py', ['src/**/*.py'], False),
            ('src/test_x.py', ['**/test_*.py'], True),
            ('test_x.py', ['**/test_*.py'], True),
        ]
        fallback = sdd._inline_paths_fallback()
        for rel, patterns, expected in cases:
            with self.subTest(rel=rel, patterns=patterns):
                self.assertEqual(paths.path_allowed(rel, patterns), expected)
                self.assertEqual(sdd.path_allowed(rel, patterns), expected)
                self.assertEqual(fallback.path_allowed(rel, patterns), expected)
                self.assertEqual(hook.path_in_patterns(rel, patterns, casefold=False), expected)

    def test_casefold_windows_root_anchored(self):
        self.assertTrue(paths.path_allowed('Src/Pkg/A.py', ['src/**'], case_insensitive=True))
        self.assertFalse(paths.path_allowed('Evil/Src/A.py', ['src/**'], case_insensitive=True))
        self.assertFalse(paths.path_allowed('Src/A.py', ['src/**'], case_insensitive=False))


class RddMaxFilesNewFilesAndCasefoldTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / '.microharness').mkdir()
        self.old_root, self.old_memory = sdd.ROOT, sdd.MEMORY
        sdd.ROOT = self.root
        sdd.MEMORY = self.root / '.microharness' / 'memory.json'
        self.addCleanup(self._restore)
        env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
        self._env_cm = mock.patch.dict(os.environ, env, clear=True)
        self._env_cm.start()
        self.addCleanup(self._env_cm.stop)
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'config', 'user.email', 't@e.com'], cwd=self.root, check=True)
        subprocess.run(['git', 'config', 'user.name', 'T'], cwd=self.root, check=True)

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def _seed_and_approve(self, slug='tarea', *, rdd_max_files=2):
        (self.root / '.microharness' / 'config.json').write_text(
            json.dumps({'rdd_max_files': rdd_max_files, 'rdd_max_lines': 1000, 'odd_rewrite_percent': 100}),
            encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.new(slug)
        folder = self.root / 'spec' / slug
        data = sdd.load(folder / 'spec.json')
        data['title'] = 'Hardening 1.8.0'
        data['scope']['allowed_paths'] = ['src/**']
        data['testing']['commands'] = [[sys.executable, '-m', 'unittest']]
        sdd.dump(folder / 'spec.json', data)
        (folder / 'requerimientos.md').write_text(
            '# QUÉ\nWHEN x, THE y SHALL z.\nAC-01: ok.\n## Fuera\nNada.\n', encoding='utf-8')
        (folder / 'plan.md').write_text('# CÓMO\nHacer.\n', encoding='utf-8')
        (folder / 'tareas.md').write_text('# PASOS\n- [ ] T01 (AC-01): hacer.\n', encoding='utf-8')
        (self.root / 'src').mkdir(exist_ok=True)
        (self.root / 'src' / 'base.py').write_text('x = 1\n', encoding='utf-8')
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True, capture_output=True)
        subprocess.run(['git', 'commit', '-m', 'seed'], cwd=self.root, check=True, capture_output=True)
        with contextlib.redirect_stdout(io.StringIO()):
            nid_out = io.StringIO()
        with contextlib.redirect_stdout(nid_out):
            sdd.note('apruebo', None, None, 'ok', for_task=slug, for_phase='spec')
        nid = sdd.load(sdd.MEMORY)['project']['observations'][-1]['id']
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve(slug, 'spec', 'Humano', f'@note:{nid}')

    def _write(self, agent, rel, content='x = 1\n', tool='Write'):
        return hook.run({
            'agent_type': agent,
            'tool_name': tool,
            'cwd': str(self.root),
            'tool_input': {'file_path': str(self.root / rel), 'content': content},
        })

    def test_rdd_max_files_counts_newly_created_untracked_files(self):
        self._seed_and_approve(rdd_max_files=2)
        # Primer archivo nuevo (1/2)
        self.assertIsNone(self._write('implementador', 'src/n1.py', 'a = 1\n'))
        (self.root / 'src' / 'n1.py').write_text('a = 1\n', encoding='utf-8')
        # Reedición del mismo archivo nuevo via Edit no consume otro cupo (sigue 1/2)
        self.assertIsNone(hook.run({
            'agent_type': 'implementador',
            'tool_name': 'Edit',
            'cwd': str(self.root),
            'tool_input': {'file_path': str(self.root / 'src' / 'n1.py'),
                           'old_string': 'a = 1', 'new_string': 'a = 2'},
        }))
        # Segundo archivo nuevo vacío (line_delta == 0 igual debe quedar registrado: 2/2)
        self.assertIsNone(self._write('implementador', 'src/n2.py', ''))
        (self.root / 'src' / 'n2.py').write_text('', encoding='utf-8')
        # Tercer archivo nuevo supera rdd_max_files=2 -> DENEGADO
        reason = self._write('implementador', 'src/n3.py', 'c = 3\n')
        self.assertIsNotNone(reason)
        self.assertIn('rdd_max_files=2', reason)
        rt = json.loads((self.root / '.microharness' / 'rdd_runtime.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(rt['tasks']['tarea']['files']), ['src/n1.py', 'src/n2.py'])

    def test_windows_casefold_protects_reserved_paths(self):
        self._seed_and_approve(rdd_max_files=10)
        with mock.patch.object(hook, 'paths_casefold', return_value=True):
            for forbidden in ('Claude.md', 'DOCS/AGENT.md', '.Claude/settings.json', 'Spec/tarea/plan.md'):
                with self.subTest(path=forbidden):
                    reason = self._write('implementador', forbidden)
                    self.assertIsNotNone(reason)
                    self.assertIn('políticas', reason)
            # Autor también bloqueado en scripts bajo DOCS/
            reason_exec = self._write('autor', 'DOCS/evil.py', 'print(1)\n')
            self.assertIsNotNone(reason_exec)
            self.assertIn('ejecutables', reason_exec)

    def test_msg_protected_mentions_current_subcommands(self):
        msg = hook.msg_protected()
        for cmd in ('correct', 'corrections', 'doctor', 'symbols'):
            self.assertIn(cmd, msg)


class BuiltinProfilesParityTests(unittest.TestCase):
    def test_installer_and_sdd_builtin_profiles_match(self):
        self.assertEqual(set(sdd.BUILTIN_PROFILES), set(installer.BUILTIN_PROFILES))
        for pid, s_prof in sdd.BUILTIN_PROFILES.items():
            i_prof = installer.BUILTIN_PROFILES[pid]
            with self.subTest(profile=pid):
                self.assertEqual(i_prof['model'], s_prof['model'])
                self.assertEqual(i_prof['effort'], s_prof['effort'])
                self.assertEqual(i_prof.get('agents'), s_prof.get('agents'))


if __name__ == '__main__':
    unittest.main()
