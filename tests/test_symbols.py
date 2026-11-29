"""Pruebas del comando experimental symbols (spec/symbol-map, AC-01..AC-12)."""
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
SDD_PATH = REPO / '.microharness' / 'sdd.py'
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


sdd = _load('sdd_symbols_ut', SDD_PATH)
hook = _load('hook_symbols_ut', HOOK_PATH)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True, encoding='utf-8')


class SymbolMapTests(unittest.TestCase):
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

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def _write(self, rel: str, content: str | bytes, base: Path | None = None) -> Path:
        p = (base or self.root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_text(content, encoding='utf-8')
        return p

    def _init_git(self, tracked: dict[str, str], base: Path | None = None) -> Path:
        r = base or self.root
        _git(r, 'init', '-q')
        _git(r, 'config', 'user.email', 't@e.com')
        _git(r, 'config', 'user.name', 'T')
        for rel, body in tracked.items():
            self._write(rel, body, base=r)
            _git(r, 'add', '--', rel)
        _git(r, '-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', 'seed')
        return r

    def test_firmas(self):
        cases = [
            ('def f(a, b=1, /, c: int = 2, *args: str, d, e=3, **kw) -> int: pass',
             '(a, b=1, /, c: int=2, *args: str, d, e=3, **kw) -> int'),
            ('def f(*, k): pass', '(*, k)'),
            ('def f(): pass', '()'),
            ('def f(x, y): pass', '(x, y)'),
            ('def f(*a, **b) -> None: pass', '(*a, **b) -> None'),
            ("def f(x: 'Foo' = None) -> 'Bar': pass", "(x: 'Foo'=None) -> 'Bar'"),
        ]
        for src, expected in cases:
            with self.subTest(src=src):
                entry = sdd.symbols_of(src.encode('utf-8'), 'm.py')
                self.assertEqual(entry['functions'][0]['signature'], expected)

    def test_contenido_exacto(self):
        src = (
            'class A(B, m.C, metaclass=M):\n'
            '    """Clase A.\n\n    Más."""\n'
            '    x: int = 1\n    _y: str\n    z = 2\n'
            '    def __init__(self, a): self.a = a\n'
            '    def _p(self): pass\n    def __repr__(self): return ""\n'
            '    async def m(self, *, k=1) -> None: pass\n    class Interna: pass\n'
            'class _P: pass\ndef g(): pass\ndef _h(): pass\n'
            'if True:\n    def cond(): pass\n'
        )
        expected = {
            'path': 'src/m.py',
            'classes': [{
                'name': 'A', 'bases': ['B', 'm.C'], 'doc': 'Clase A.', 'fields': ['x: int'],
                'methods': [
                    {'name': '__init__', 'signature': '(self, a)'},
                    {'name': 'm', 'signature': '(self, *, k=1) -> None', 'async': True},
                ],
            }],
            'functions': [{'name': 'g', 'signature': '()'}],
        }
        self.assertEqual(sdd.symbols_of(src.encode('utf-8'), 'src/m.py'), expected)

    def test_docstrings_y_omisiones(self):
        cases = [
            ('def f():\n    """\n    Hola.\n\n    Más.\n    """\n', {'path': 'a.py', 'functions': [{'name': 'f', 'signature': '()', 'doc': 'Hola.'}]}),
            ('def f():\n    """   """\n', {'path': 'a.py', 'functions': [{'name': 'f', 'signature': '()'}]}),
            ('def f(): pass\n', {'path': 'a.py', 'functions': [{'name': 'f', 'signature': '()'}]}),
            ('class C: pass\n', {'path': 'a.py', 'classes': [{'name': 'C'}]}),
            ('def _p(): pass\n', None),
        ]
        for src, expected in cases:
            with self.subTest(src=src):
                self.assertEqual(sdd.symbols_of(src.encode('utf-8'), 'a.py'), expected)

    def test_seleccion_con_git(self):
        self._init_git({'a.py': 'def a(): pass\n', 'B.PY': 'def b(): pass\n', 'x.txt': 't', 'borrado.py': 'def d(): pass\n'})
        self._write('n.py', 'def n(): pass\n')
        self._write('a.py', 'def a2(): pass\n')
        (self.root / 'borrado.py').unlink()
        try:
            os.symlink(self.root / 'a.py', self.root / 'link.py')
            _git(self.root, 'add', 'link.py')
        except (OSError, NotImplementedError):
            pass
        out = sdd.symbols([])
        self.assertEqual(out['source'], 'git')
        self.assertEqual([f['path'] for f in out['files']], ['B.PY', 'a.py'])
        self.assertEqual(out['files'][1]['functions'][0]['name'], 'a2')
        self.assertEqual([e['path'] for e in out['errors']], ['borrado.py'])

    def test_seleccion_sin_git(self):
        files = {'a.py': 'def a(): pass\n', 'pkg/b.py': 'def b(): pass\n', '.oculto/o.py': 'def o(): pass\n',
                 '__pycache__/c.py': 'def c(): pass\n', 'venv/v.py': 'def v(): pass\n',
                 'build/b.py': 'def b2(): pass\n', 'node_modules/n.py': 'def n(): pass\n'}
        for rel, body in files.items():
            self._write(rel, body)
        for label, cm in [('sin repo', mock.MagicMock()), ('git ausente', mock.patch('subprocess.run', side_effect=FileNotFoundError))]:
            with self.subTest(label=label), cm:
                out = sdd.symbols([])
                self.assertEqual(out['source'], 'filesystem')
                self.assertEqual([f['path'] for f in out['files']], ['a.py', 'pkg/b.py'])

    def test_exclusiones_relativas(self):
        files = {'src/a.py': 'def a(): pass\n', 'tests/t.py': 'def t(): pass\n', 'pkg/tests/t.py': 'def pt(): pass\n',
                 'src/test_x.py': 'def tx(): pass\n', 'src/x_test.py': 'def xt(): pass\n',
                 'src/conftest.py': 'def cf(): pass\n', '.interno/i.py': 'def i(): pass\n'}
        for mode in ('git', 'filesystem'):
            r = self.root / 'tests' / 'repo' / mode
            r.mkdir(parents=True)
            sdd.ROOT = r
            if mode == 'git':
                self._init_git(files, base=r)
            else:
                for k, v in files.items():
                    self._write(k, v, base=r)
            with self.subTest(mode=mode):
                self.assertEqual([f['path'] for f in sdd.symbols([])['files']], ['src/a.py'])
                for arg, expected in [('tests', ['tests/t.py']), ('pkg/tests', ['pkg/tests/t.py']),
                                      ('src/test_x.py', ['src/test_x.py']), ('.interno', ['.interno/i.py'])]:
                    self.assertEqual([f['path'] for f in sdd.symbols([arg])['files']], expected)

    def test_rutas(self):
        self._init_git({'src/a.py': 'def a(): pass\n', 'srcx/a.py': 'def x(): pass\n', 'x.txt': 'hi\n'})
        self._write('n.py', 'def n(): pass\n')
        self.assertEqual([f['path'] for f in sdd.symbols(['src'])['files']], ['src/a.py'])
        self.assertEqual([f['path'] for f in sdd.symbols(['src', 'src/a.py'])['files']], ['src/a.py'])
        self.assertEqual(sdd.symbols(['x.txt'])['files'], [])
        self.assertEqual(sdd.symbols(['n.py'])['files'], [])
        for bad in ('no-existe', '../x', str(self.root / 'abs.py')):
            with self.subTest(bad=bad), mock.patch.object(sys, 'argv', ['sdd.py', 'symbols', bad]):
                out_buf, err_buf = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                    code = sdd.main()
                self.assertEqual(code, 1)
                self.assertEqual(out_buf.getvalue(), '')
                self.assertIn('ERROR:', err_buf.getvalue())

    def test_no_analizables(self):
        self._init_git({'bad.py': 'def (:\n', 'ok.py': 'def ok(): pass\n', 'borrado.py': 'def d(): pass\n'})
        self._write('nulo.py', b'x = "\x00"\n')
        self._write('lat.py', b'\xff\xfe\n')
        _git(self.root, 'add', 'nulo.py', 'lat.py')
        (self.root / 'borrado.py').unlink()
        out = sdd.symbols([])
        self.assertEqual([f['path'] for f in out['files']], ['ok.py'])
        self.assertEqual([e['path'] for e in out['errors']], ['bad.py', 'borrado.py', 'lat.py', 'nulo.py'])
        for e in out['errors']:
            self.assertTrue(e['error'])
            if e['path'] == 'borrado.py':
                self.assertNotIn(str(self.root), e['error'])

    def test_determinista(self):
        self._write('z.py', 'def z(): pass\ndef a(): pass\n')
        self._write('a.py', 'def m(): pass\n')
        first = json.dumps(sdd.symbols([]), separators=(',', ':'))
        second = json.dumps(sdd.symbols([]), separators=(',', ':'))
        self.assertEqual(first, second)
        self.assertEqual([fn['name'] for fn in sdd.symbols([])['files'][1]['functions']], ['z', 'a'])

    def test_solo_lectura(self):
        self._init_git({'a.py': 'def a(): pass\n'})
        snap = lambda: {p.relative_to(self.root).as_posix(): p.read_bytes() for p in sorted(self.root.rglob('*')) if p.is_file()}
        before = snap()
        sdd.symbols([])
        self.assertEqual(snap(), before)
        self.assertFalse((self.root / '.microharness' / 'memory.json').exists())
        self.assertFalse((self.root / 'SYMBOL_MAP.json').exists())

    def test_proceso_real(self):
        proc = subprocess.run([sys.executable, str(SDD_PATH), 'symbols', 'src'], cwd=REPO, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        line = proc.stdout.strip()
        self.assertEqual(len(line.splitlines()), 1)
        data = json.loads(line)
        self.assertEqual(data['source'], 'git')
        inst = next(f for f in data['files'] if f['path'] == 'src/microsdd/installer.py')
        self.assertTrue(any(fn['name'] == 'main' for fn in inst['functions']))

    def test_hook(self):
        cases = [
            ('lider', 'sh .microharness/python.sh .microharness/sdd.py symbols', True),
            ('autor', 'python .microharness/sdd.py symbols src tests', True),
            ('implementador', 'python .microharness/sdd.py symbols src tests', True),
            ('implementador', 'python .microharness/sdd.py symbols src; rm -rf src', False),
            ('implementador', 'python .microharness/sdd.py symbols src > x', False),
            ('revisor', 'python .microharness/sdd.py symbols', False),
        ]
        for agent, cmd, ok in cases:
            with self.subTest(agent=agent, cmd=cmd):
                reason = hook.run({'agent_type': agent, 'tool_name': 'Bash', 'cwd': str(REPO), 'tool_input': {'command': cmd}})
                self.assertEqual(reason is None, ok, reason)


if __name__ == '__main__':
    unittest.main()
