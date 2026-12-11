"""Pruebas de Fase 3: validation.checks, parsers multi-stack, higiene del diff, fitness y seal multi-lenguaje."""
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
VAL_PATH = REPO / '.microharness' / 'validation.py'
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'
BENCH_PATH = REPO / '.microharness' / 'bench.py'
INSTALLER_PATH = REPO / 'src' / 'microsdd' / 'installer.py'
WORKTREE_PATH = REPO / 'src' / 'microsdd' / 'worktree.py'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


sdd = _load('sdd_phase3', SDD_PATH)
val = _load('val_phase3', VAL_PATH)
hook = _load('hook_phase3', HOOK_PATH)
bench = _load('bench_phase3', BENCH_PATH)
installer = _load('installer_phase3', INSTALLER_PATH)
worktree = _load('worktree_phase3', WORKTREE_PATH)


class FakeStdin:
    def __init__(self, tty: bool = True):
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


class ValidationPackagingTests(unittest.TestCase):
    def test_validation_module_registered_in_all_manifests(self):
        rel = '.microharness/validation.py'
        self.assertIn(rel, installer.MANIFEST)
        self.assertEqual(installer.MANIFEST[rel], rel)
        self.assertIn(rel, bench.HARNESS_FILES)
        self.assertIn(rel, worktree.WORKTREE_SYNC_FILES)
        self.assertIn(rel, hook.HARNESS_EDITABLE)


class Phase3RepoBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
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
        self._stdin_cm = mock.patch.object(sys, 'stdin', FakeStdin(True))
        self._stdin_cm.start()
        self.addCleanup(self._stdin_cm.stop)
        self._git('init', '-q')
        self._git('config', 'user.email', 'test@example.com')
        self._git('config', 'user.name', 'Test')
        self._git('config', 'core.autocrlf', 'false')

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def _git(self, *args: str) -> str:
        r = subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True, text=True)
        return r.stdout

    def _commit(self, msg: str = 'base') -> None:
        self._git('add', '-A')
        self._git('-c', 'commit.gpgsign=false', 'commit', '-q', '--no-verify', '-m', msg)

    def _seed_task(self, slug: str = 'p3-task', *, allowed_paths: list[str] | None = None):
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.new(slug)
        folder = self.root / 'spec' / slug
        data = sdd.load(folder / 'spec.json')
        data['title'] = 'Fase 3'
        data['scope']['allowed_paths'] = allowed_paths or ['src/**', 'tests/**', 'tools/**']
        data['testing']['commands'] = [[sys.executable, '-m', 'unittest', 'discover', '-s', 'tests']]
        sdd.dump(folder / 'spec.json', data)
        (folder / 'requerimientos.md').write_text(
            '# QUÉ\nWHEN ejecuta, THE sistema SHALL validar.\nAC-01: ok.\n## Fuera\nNada.\n',
            encoding='utf-8')
        (folder / 'plan.md').write_text('# CÓMO\nMínimo.\n', encoding='utf-8')
        (folder / 'tareas.md').write_text('# PASOS\n- [ ] T01 (AC-01): paso.\n', encoding='utf-8')
        (self.root / 'tests').mkdir(exist_ok=True)
        (self.root / 'tests' / 'test_ok.py').write_text(
            'import unittest\n\n\nclass Ok(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n',
            encoding='utf-8')
        return folder


class ValidationChecksAndRunnersTests(Phase3RepoBase):
    def test_validation_schema_checks_and_whitelist(self):
        folder = self._seed_task('val-schema')
        bad_cases = [
            ('no-obj', 'validation debe ser un objeto'),
            ({'extra': 1}, 'claves no admitidas'),
            ({'diff_hygiene': 'si'}, 'diff_hygiene debe ser booleano'),
            ({'checks': 'ruff'}, 'checks debe ser una lista'),
            ({'checks': ['x']}, 'debe ser un objeto'),
            ({'checks': [{'kind': 'lint', 'command': ['ruff', 'check'], 'x': 1}]}, 'claves no admitidas'),
            ({'checks': [{'kind': 'unknown', 'command': ['ruff', 'check']}]}, 'kind debe ser uno de'),
            ({'checks': [{'kind': 'lint', 'command': []}]}, 'arreglo no vacío'),
            ({'checks': [{'kind': 'lint', 'command': ['sh', '-c', 'x']}]}, 'fuera de la lista blanca'),
            ({'checks': [{'kind': 'lint', 'command': ['ruff', 'check'], 'scope_mode': 'all'}]}, 'scope_mode'),
            ({'checks': [{'kind': 'lint', 'command': ['ruff', 'check'], 'extensions': ['py']}]}, 'extensions'),
        ]
        for value, needle in bad_cases:
            with self.subTest(value=value):
                data = sdd.load(folder / 'spec.json')
                data['validation'] = value
                sdd.dump(folder / 'spec.json', data)
                errs = sdd.validate('val-schema')
                self.assertTrue(any(needle in e for e in errs), (value, errs))

        # Prefijos permitidos integrados pasan validación estática.
        data = sdd.load(folder / 'spec.json')
        data['validation'] = {
            'diff_hygiene': True,
            'checks': [
                {'kind': 'lint', 'command': ['ruff', 'check'], 'scope_mode': 'changed', 'extensions': ['.py']},
                {'kind': 'typecheck', 'command': ['tsc', '--noEmit']},
                {'kind': 'lint', 'command': ['golangci-lint', 'run']},
                {'kind': 'lint', 'command': ['./gradlew', 'ktlintCheck']},
            ],
        }
        sdd.dump(folder / 'spec.json', data)
        self.assertEqual(sdd.validate('val-schema'), [])

    def test_validation_checks_run_without_min_tests_parallel_and_changed_scope(self):
        folder = self._seed_task('val-run')
        tools = self.root / 'tools'
        tools.mkdir()
        (tools / 'lint_ok.py').write_text(
            "import sys\nprint('LINT_ARGS:' + '|'.join(sys.argv[1:]))\n", encoding='utf-8')
        (tools / 'type_ok.py').write_text(
            "import sys\nprint('TYPE_OK')\n", encoding='utf-8')
        (tools / 'lint_fail.py').write_text(
            "import sys\nprint('BAD_STYLE', file=sys.stderr)\nsys.exit(2)\n", encoding='utf-8')
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'a.py').write_text('X = 1\n', encoding='utf-8')
        (self.root / 'src' / 'b.ts').write_text('export const x = 1;\n', encoding='utf-8')
        self._commit('seed')

        # Autoriza los scripts locales en allowed_test_commands.
        mem = sdd.load(sdd.MEMORY)
        mem['project']['allowed_test_commands'] = [
            ['python', 'tools/lint_ok.py'],
            ['python', 'tools/type_ok.py'],
            ['python', 'tools/lint_fail.py'],
        ]
        sdd.dump(sdd.MEMORY, mem)

        # Modifica solo src/a.py (y src/b.ts con otra extensión).
        (self.root / 'src' / 'a.py').write_text('X = 2\n', encoding='utf-8')
        (self.root / 'src' / 'b.ts').write_text('export const x = 2;\n', encoding='utf-8')

        data = sdd.load(folder / 'spec.json')
        data['validation'] = {
            'checks': [
                {'kind': 'lint', 'command': [sys.executable, 'tools/lint_ok.py'],
                 'scope_mode': 'changed', 'extensions': ['.py']},
                {'kind': 'typecheck', 'command': [sys.executable, 'tools/type_ok.py'],
                 'scope_mode': 'project'},
                {'kind': 'format', 'command': [sys.executable, 'tools/lint_ok.py'],
                 'scope_mode': 'changed', 'extensions': ['.go']},
            ],
        }
        sdd.dump(folder / 'spec.json', data)

        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            errs = sdd.validate('val-run', run=True)
        self.assertEqual(errs, [])
        text = out.getvalue()
        # lint_ok solo recibió src/a.py (no src/b.ts), type_ok corrió, y el check .go se omitió limpiamente.
        self.assertIn('LINT_ARGS:src/a.py', text)
        self.assertNotIn('src/b.ts', text)
        self.assertIn('TYPE_OK', text)
        self.assertIn('OMITIDO (sin archivos modificados):', text)

        # Si un check falla, validate(run=True) reporta fallo.
        data['validation']['checks'] = [
            {'kind': 'lint', 'command': [sys.executable, 'tools/lint_fail.py']},
        ]
        sdd.dump(folder / 'spec.json', data)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            errs_fail = sdd.validate('val-run', run=True)
        self.assertTrue(any('Comando de validación falló (2)' in e for e in errs_fail), errs_fail)

    def test_gofmt_l_non_empty_stdout_fails_check(self):
        folder = self._seed_task('gofmt-check')
        data = sdd.load(folder / 'spec.json')
        data['validation'] = {'checks': [{'kind': 'format', 'command': ['gofmt', '-l', '.']}]}
        sdd.dump(folder / 'spec.json', data)
        self._commit('seed')

        real_run = subprocess.run

        def fake_run(cmd, **kwargs):
            if cmd and cmd[0] == 'git':
                return real_run(cmd, **kwargs)
            if cmd[:2] == ['gofmt', '-l']:
                return subprocess.CompletedProcess(cmd, 0, stdout=b'src/main.go\n', stderr=b'')
            return subprocess.CompletedProcess(cmd, 0, stdout=b'Ran 1 test in 0.0s\n\nOK\n', stderr=b'')

        with mock.patch.object(sdd.subprocess, 'run', fake_run), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            errs = sdd.validate('gofmt-check', run=True)
        self.assertTrue(any('gofmt -l detectó archivos sin formatear' in e for e in errs), errs)

    def test_extended_tests_ran_parsers_across_ecosystems(self):
        cases = [
            ('cargo single', 'test result: ok. 7 passed; 0 failed; 0 ignored; 0 measured', 7),
            ('cargo workspace', 'test result: ok. 3 passed; 0 failed\ntest result: ok. 4 passed; 0 failed', 7),
            ('vitest', ' Test Files  2 passed (2)\n      Tests  11 passed (11)\n', 11),
            ('vitest with skip', ' Tests  1 skipped | 9 passed (10)\n', 9),
            ('jest', 'Test Suites: 1 passed, 1 total\nTests:       14 passed, 14 total\n', 14),
            ('node test', '# tests 5\n# pass 5\n# fail 0\n', 5),
            ('phpunit', 'OK (12 tests, 24 assertions)\n', 12),
            ('pest', '  Tests:  8 passed (16 assertions)\n', 8),
            ('rspec', '15 examples, 0 failures\n', 15),
            ('dotnet', 'Passed!  - Failed: 0, Passed: 6, Skipped: 0, Total: 6\n', 6),
            ('gradle', '9 tests completed, 0 failed\n', 9),
            ('crlf vitest', 'Tests  4 passed (4)\r\n', 4),
        ]
        for label, out, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(sdd.tests_ran(out), expected)


class DiffHygieneTests(Phase3RepoBase):
    def test_detects_merge_conflicts_secrets_and_nul_bytes(self):
        folder = self._seed_task('hygiene')
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'doc.md').write_text('Titulo\n=======\nTexto\n', encoding='utf-8')
        (self.root / 'src' / 'asset.bin').write_bytes(b'\x00\x01\x02')
        self._commit('seed')
        # Ni ======= aislado en markdown ni .bin legítimo deben disparar falsos positivos.
        (self.root / 'src' / 'doc.md').write_text('Titulo\n=======\nTexto actualizado\n', encoding='utf-8')
        (self.root / 'src' / 'asset.bin').write_bytes(b'\x00\x01\x03')
        self.assertEqual(sdd.validate('hygiene'), [])

        # Conflicto real.
        (self.root / 'src' / 'conf.py').write_text(
            '<<<<<<< HEAD\nx = 1\n=======\nx = 2\n>>>>>>> feat\n', encoding='utf-8')
        errs = sdd.validate('hygiene')
        self.assertTrue(any('marcadores de conflicto' in e for e in errs), errs)
        (self.root / 'src' / 'conf.py').unlink()

        # Secreto de alta confianza.
        (self.root / 'src' / 'sec.ts').write_text(
            'const k = "AKIA1234567890ABCDEF";\n', encoding='utf-8')
        errs = sdd.validate('hygiene')
        self.assertTrue(any('posible secreto' in e for e in errs), errs)
        (self.root / 'src' / 'sec.ts').unlink()

        # Byte NUL en archivo de código.
        (self.root / 'src' / 'corrupt.py').write_bytes(b'x = 1\x00\n')
        errs = sdd.validate('hygiene')
        self.assertTrue(any('bytes NUL' in e for e in errs), errs)

        # diff_hygiene: false desactiva la comprobación.
        data = sdd.load(folder / 'spec.json')
        data['validation'] = {'diff_hygiene': False}
        sdd.dump(folder / 'spec.json', data)
        self.assertEqual(sdd.validate('hygiene'), [])


class MultiLangFitnessAndSealTests(Phase3RepoBase):
    def test_fitness_evaluates_max_lines_across_languages_and_excludes_tests(self):
        folder = self._seed_task('fit-multi')
        data = sdd.load(folder / 'spec.json')
        data['testing']['fitness'] = {'enabled': True, 'max_lines': 5}
        sdd.dump(folder / 'spec.json', data)
        (self.root / 'src').mkdir()
        for rel in ('src/app.ts', 'src/main.go', 'src/lib.rs', 'src/App.kt', 'src/index.php'):
            (self.root / rel).write_text('line\n' * 6, encoding='utf-8')
        # Archivos de test multi-lenguaje excluidos por defecto.
        for rel in ('src/app.test.ts', 'src/main_test.go', 'src/AppTest.kt', 'src/UserTest.php'):
            (self.root / rel).write_text('line\n' * 10, encoding='utf-8')
        errs = sdd.validate('fit-multi')
        for rel in ('src/app.ts', 'src/main.go', 'src/lib.rs', 'src/App.kt', 'src/index.php'):
            self.assertTrue(any(f'Fitness: {rel}:1 <archivo> líneas 6 > límite 5' in e for e in errs), (rel, errs))
        for rel in ('src/app.test.ts', 'src/main_test.go', 'src/AppTest.kt', 'src/UserTest.php'):
            self.assertFalse(any(rel in e for e in errs), (rel, errs))

    def test_seal_counts_assertions_for_ts_go_rust_kotlin_php_and_blocks_reduction(self):
        folder = self._seed_task('seal-multi')
        samples = {
            'tests/app.test.ts': (
                '// expect(fake).toBe(1);\n'
                '/* assert.equal(1, 2); */\n'
                'expect(real).toBe(1);\n'
                'assert.strictEqual(a, b);\n',
                2,
                'expect(real).toBe(1);\n',
            ),
            'tests/main_test.go': (
                '// t.Error("ignored")\n'
                't.Errorf("bad %v", err)\n'
                'require.NoError(t, err)\n',
                2,
                't.Errorf("bad %v", err)\n',
            ),
            'tests/lib_test.rs': (
                '// assert_eq!(1, 2);\n'
                'assert!(ok);\n'
                'assert_eq!(a, b);\n'
                'assert_ne!(a, c);\n',
                3,
                'assert!(ok);\n',
            ),
            'tests/AppTest.kt': (
                '// assertEquals(1, 2)\n'
                'assertEquals(1, x)\n'
                'assertTrue(ok)\n',
                2,
                'assertEquals(1, x)\n',
            ),
            'tests/UserTest.php': (
                '// $this->assertTrue(false);\n'
                '$this->assertSame(1, $x);\n'
                'expect($res)->toBeTrue();\n',
                2,
                '$this->assertSame(1, $x);\n',
            ),
        }
        for rel, (initial, _count, _reduced) in samples.items():
            (self.root / rel).write_text(initial, encoding='utf-8')
        data = sdd.load(folder / 'spec.json')
        data['testing']['protected_tests'] = list(samples)
        sdd.dump(folder / 'spec.json', data)
        self._commit('seed')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('seal-multi', 'spec', 'Humano', 'ok')
            sdd.seal('seal-multi', 'lider', 'baseline multi-lenguaje')

        mem = sdd.load(sdd.MEMORY)
        sealed_counts = mem['tasks']['seal-multi']['sealed_assertions']
        for rel, (_initial, expected_count, _reduced) in samples.items():
            self.assertEqual(sealed_counts[rel], expected_count, rel)

        # Reducir aserciones en tests/lib_test.rs sin nota seal-reduce falla.
        (self.root / 'tests/lib_test.rs').write_text(samples['tests/lib_test.rs'][2], encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Reducción de aserciones: tests/lib_test.rs: anterior 3, actual 1'):
            with contextlib.redirect_stdout(io.StringIO()):
                sdd.seal('seal-multi', 'lider', 're-sellar sin nota')


if __name__ == '__main__':
    unittest.main()
