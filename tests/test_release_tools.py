"""Pruebas de sdd.py release prepare y release tag (R-01..R-07)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SDD_PATH = REPO / '.microharness' / 'sdd.py'

spec = importlib.util.spec_from_file_location('sdd_release_tools', SDD_PATH)
sdd = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(sdd)


class ReleaseToolsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.old_root, self.old_memory = sdd.ROOT, sdd.MEMORY
        sdd.ROOT = self.root
        sdd.MEMORY = self.root / '.microharness' / 'memory.json'
        self.addCleanup(self._restore)
        env = mock.patch.dict(os.environ, {'GIT_CEILING_DIRECTORIES': str(self.root.parent)})
        env.start()
        self.addCleanup(env.stop)
        self._init_repo()

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def _git(self, *args: str) -> str:
        res = subprocess.run(
            ['git', *args], cwd=self.root, check=True, capture_output=True, text=True, encoding='utf-8'
        )
        return res.stdout

    def _init_repo(self):
        self._git('init', '-b', 'main', '-q')
        self._git('config', 'user.email', 't@e.com')
        self._git('config', 'user.name', 'T')
        (self.root / '.microharness').mkdir()
        (self.root / '.microharness' / 'sdd.py').write_text("__version__ = '1.7.0'\n", encoding='utf-8')
        (self.root / '.microharness' / 'metrics.py').write_text("HARNESS_VERSION = '1.7.0'\n", encoding='utf-8')
        (self.root / 'pyproject.toml').write_text('[project]\nname = "microsdd"\nversion = "1.7.0"\n', encoding='utf-8')
        (self.root / 'CHANGELOG.md').write_text('# Registro de cambios\n\n## [1.7.0] - 2026-11-28\n\n### Añadido\n- base\n', encoding='utf-8')
        (self.root / '.microharness' / 'memory.json').write_text(json.dumps(sdd.EMPTY_MEMORY, indent=2) + '\n', encoding='utf-8')
        self._git('add', '-A')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'chore(release): v1.7.0')
        self._git('tag', '-a', 'v1.7.0', '-m', 'MicroSDD 1.7.0')
        (self.root / 'app.py').write_text('x = 1\n', encoding='utf-8')
        self._git('add', 'app.py')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'feat(core): agrega funcion nueva')
        (self.root / 'app.py').write_text('x = 2\n', encoding='utf-8')
        self._git('add', 'app.py')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'fix(hook): corrige caso borde')

    def _seed_release_task(self, slug: str = 'release-v1-8-0', *, state: str = 'proceso', closed: bool = False):
        folder = self.root / 'spec' / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'spec.json').write_text(json.dumps({'id': slug, 'state': state}, indent=2) + '\n', encoding='utf-8')
        (folder / 'requerimientos.md').write_text('# QUÉ\n', encoding='utf-8')
        (folder / 'plan.md').write_text('# CÓMO\n', encoding='utf-8')
        (folder / 'tareas.md').write_text('# PASOS\n', encoding='utf-8')
        mem = sdd.load(sdd.MEMORY)
        mem['tasks'][slug] = {
            'approvals': {
                'spec': {'by': 'Humano', 'at': '2026-11-29T00:00:00+00:00', 'fingerprint': 'x'},
                'close': {'by': 'lider', 'at': '2026-11-29T00:01:00+00:00'} if closed else None,
            },
            'events': [],
        }
        sdd.dump(sdd.MEMORY, mem)

    def test_invalid_versions_rejected_and_prerelease_accepted(self):
        for bad in ('1.2', 'v1.2.0', '1.2.0-beta.1', '1.8.0-rc.0', ''):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    sdd.release_prepare(bad)
                with self.assertRaises(ValueError):
                    sdd.release_tag(bad)
        self._seed_release_task('release-v1-8-0-rc-1', state='proceso')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            sdd.release_prepare('1.8.0-rc.1')
        self.assertIn("1.8.0-rc.1", (self.root / '.microharness' / 'sdd.py').read_text(encoding='utf-8'))

    def test_prepare_preconditions_branch_dirty_state_and_existing_tag(self):
        self._seed_release_task()
        # Árbol sucio fuera de spec/<slug>/
        (self.root / 'app.py').write_text('dirty\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            sdd.release_prepare('1.8.0')
        (self.root / 'app.py').write_text('x = 2\n', encoding='utf-8')

        # Estado distinto de proceso
        (self.root / 'spec' / 'release-v1-8-0' / 'spec.json').write_text(
            json.dumps({'id': 'release-v1-8-0', 'state': 'pendiente'}), encoding='utf-8')
        with self.assertRaises(ValueError):
            sdd.release_prepare('1.8.0')
        (self.root / 'spec' / 'release-v1-8-0' / 'spec.json').write_text(
            json.dumps({'id': 'release-v1-8-0', 'state': 'proceso'}), encoding='utf-8')

        # Otra tarea también en proceso
        (self.root / 'spec' / 'otra').mkdir()
        (self.root / 'spec' / 'otra' / 'spec.json').write_text(
            json.dumps({'id': 'otra', 'state': 'proceso'}), encoding='utf-8')
        with self.assertRaises(ValueError):
            sdd.release_prepare('1.8.0')
        (self.root / 'spec' / 'otra' / 'spec.json').unlink()
        (self.root / 'spec' / 'otra').rmdir()

        # Tag existente
        self._seed_release_task('release-v1-7-0', state='proceso')
        (self.root / 'spec' / 'release-v1-8-0' / 'spec.json').write_text(
            json.dumps({'id': 'release-v1-8-0', 'state': 'terminado'}), encoding='utf-8')
        with self.assertRaises(ValueError):
            sdd.release_prepare('1.7.0')

        # Rama distinta de main
        self._git('checkout', '-q', '-b', 'otra-rama')
        with self.assertRaises(ValueError):
            sdd.release_prepare('1.8.0')

    def test_prepare_updates_changelog_and_version_files_without_commit_or_tag(self):
        self._seed_release_task('release-v1-8-0', state='proceso')
        head_before = self._git('rev-parse', 'HEAD')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            sdd.release_prepare('1.8.0')
        self.assertEqual(self._git('rev-parse', 'HEAD'), head_before)
        self.assertEqual(self._git('tag', '--list', 'v1.8.0').strip(), '')
        cl = (self.root / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertIn('## [1.8.0] - ', cl)
        self.assertIn('### Añadido\n- `core`: agrega funcion nueva', cl)
        self.assertIn('### Corregido\n- `hook`: corrige caso borde', cl)
        self.assertLess(cl.index('## [1.8.0]'), cl.index('## [1.7.0]'))
        self.assertIn("__version__ = '1.8.0'", (self.root / '.microharness' / 'sdd.py').read_text(encoding='utf-8'))
        self.assertIn("HARNESS_VERSION = '1.8.0'", (self.root / '.microharness' / 'metrics.py').read_text(encoding='utf-8'))
        self.assertIn('version = "1.8.0"', (self.root / 'pyproject.toml').read_text(encoding='utf-8'))
        # Re-ejecutar con sección ya existente falla
        with self.assertRaises(ValueError):
            sdd.release_prepare('1.8.0')

    def test_tag_requires_clean_closed_matching_version_and_does_not_push(self):
        self._seed_release_task('release-v1-8-0', state='proceso', closed=False)
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.release_prepare('1.8.0')
        # Aún sucio y en proceso -> falla
        with self.assertRaises(ValueError):
            sdd.release_tag('1.8.0')

        # Cerrar y commitear con __version__ desajustada primero
        (self.root / '.microharness' / 'sdd.py').write_text("__version__ = '1.7.0'\n", encoding='utf-8')
        (self.root / 'spec' / 'release-v1-8-0' / 'spec.json').write_text(
            json.dumps({'id': 'release-v1-8-0', 'state': 'terminado'}), encoding='utf-8')
        self._seed_release_task('release-v1-8-0', state='terminado', closed=True)
        self._git('add', '-A')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'chore(release): v1.8.0')
        with self.assertRaises(ValueError):
            sdd.release_tag('1.8.0')

        # Fijar versión 1.8.0 y sin close approval -> falla
        (self.root / '.microharness' / 'sdd.py').write_text("__version__ = '1.8.0'\n", encoding='utf-8')
        self._seed_release_task('release-v1-8-0', state='terminado', closed=False)
        self._git('add', '-A')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'chore(release): bump')
        with self.assertRaises(ValueError):
            sdd.release_tag('1.8.0')

        # Con close approval + limpio + versión exacta -> crea tag anotado
        self._seed_release_task('release-v1-8-0', state='terminado', closed=True)
        self._git('add', '-A')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'chore(release): close')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            sdd.release_tag('1.8.0')
        text = out.getvalue()
        self.assertIn('MicroSDD 1.8.0', text)
        self.assertIn('git push origin v1.8.0', text)
        self.assertEqual(self._git('tag', '--list', 'v1.8.0').strip(), 'v1.8.0')


if __name__ == '__main__':
    unittest.main()
