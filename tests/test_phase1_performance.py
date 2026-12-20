"""Pruebas de Fase 1: runtime_meta compartido, snapshot Git O(1), reutilización de verificación y caché RDD en hook."""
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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SDD_PATH = REPO / '.microharness' / 'sdd.py'
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'
RUNTIME_META_PATH = REPO / '.microharness' / 'runtime_meta.py'
BENCH_PATH = REPO / '.microharness' / 'bench.py'
INSTALLER_PATH = REPO / 'src' / 'microsdd' / 'installer.py'
WORKTREE_PATH = REPO / 'src' / 'microsdd' / 'worktree.py'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


sdd = _load('sdd_phase1', SDD_PATH)
hook = _load('hook_phase1', HOOK_PATH)
runtime_meta = _load('runtime_meta_phase1', RUNTIME_META_PATH)
bench = _load('bench_phase1', BENCH_PATH)
installer = _load('installer_phase1', INSTALLER_PATH)
worktree = _load('worktree_phase1', WORKTREE_PATH)


class FakeStdin:
    def __init__(self, tty: bool = True):
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


class RuntimeMetaParityTests(unittest.TestCase):
    def test_sdd_and_installer_share_runtime_meta_contracts(self):
        self.assertEqual(sdd.BUILTIN_PROFILES, runtime_meta.BUILTIN_PROFILES)
        self.assertEqual(installer.BUILTIN_PROFILES, runtime_meta.BUILTIN_PROFILES)
        self.assertEqual(sdd.AGENT_NAMES, installer.AGENT_NAMES)
        self.assertEqual(sdd.EFFORTS, installer.EFFORTS)
        self.assertEqual(sdd.DEFAULT_MODEL, installer.DEFAULT_MODEL)
        self.assertEqual(sdd.DEFAULT_EFFORT, installer.DEFAULT_EFFORT)
        self.assertEqual(sdd.DEFAULT_PROFILE_ID, installer.DEFAULT_PROFILE_ID)
        sample = '---\nname: lider\nmodel: a\neffort: low\n---\nCuerpo\n'
        updated = installer.apply_frontmatter_fields(sample, {'model': 'b', 'effort': 'high'})
        self.assertEqual(sdd.apply_frontmatter_fields(sample, {'model': 'b', 'effort': 'high'}), updated)
        self.assertEqual(sdd.parse_frontmatter(updated), installer.parse_frontmatter(updated))

    def test_runtime_meta_registered_in_all_manifests(self):
        rel = '.microharness/runtime_meta.py'
        self.assertIn(rel, installer.MANIFEST)
        self.assertEqual(installer.MANIFEST[rel], rel)
        self.assertIn(rel, bench.HARNESS_FILES)
        self.assertIn(rel, worktree.WORKTREE_SYNC_FILES)
        self.assertIn(rel, hook.HARNESS_EDITABLE)


class Phase1RepoBase(unittest.TestCase):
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

    def _seed_task(self, slug: str = 't-perf', *, fitness: bool = False,
                   commands: list[list[str]] | None = None, allowed_paths: list[str] | None = None):
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.new(slug)
        folder = self.root / 'spec' / slug
        data = sdd.load(folder / 'spec.json')
        data['title'] = 'Prueba Fase 1'
        data['scope']['allowed_paths'] = allowed_paths or ['src/**', 'tests/**']
        data['testing']['commands'] = commands or [[sys.executable, '-m', 'unittest', 'discover', '-s', 'tests']]
        data['testing']['fitness']['enabled'] = fitness
        sdd.dump(folder / 'spec.json', data)
        (folder / 'requerimientos.md').write_text(
            '# QUÉ\nWHEN ejecuta, THE sistema SHALL pasar.\nAC-01: ok.\n## Fuera\nNada.\n', encoding='utf-8')
        (folder / 'plan.md').write_text('# CÓMO\nCambio mínimo.\n', encoding='utf-8')
        (folder / 'tareas.md').write_text('# PASOS\n- [ ] T01 (AC-01): paso.\n', encoding='utf-8')
        (self.root / 'tests').mkdir(exist_ok=True)
        (self.root / 'tests' / 'test_ok.py').write_text(
            'import unittest\n\n\nclass OkTest(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n',
            encoding='utf-8')
        return folder


class GitSnapshotTests(Phase1RepoBase):
    def test_validate_uses_constant_bounded_git_calls_for_many_files(self):
        (self.root / 'src').mkdir()
        for i in range(12):
            (self.root / 'src' / f'mod_{i:02d}.py').write_text(f'def fn_{i}(x):\n    return x + {i}\n', encoding='utf-8')
        self._seed_task('snap-many', fitness=True)
        self._commit('seed')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('snap-many', 'spec', 'Humano', 'aprobada')

        # Modifica los 12 archivos rastreados y agrega 2 untracked + 1 binario.
        for i in range(12):
            (self.root / 'src' / f'mod_{i:02d}.py').write_text(
                f'def fn_{i}(x):\n    y = x + {i}\n    return y * 2\n', encoding='utf-8')
        (self.root / 'src' / 'nuevo_1.py').write_text('def n1():\n    return 1\n', encoding='utf-8')
        (self.root / 'src' / 'nuevo_2.py').write_text('def n2():\n    return 2\n', encoding='utf-8')
        (self.root / 'src' / 'blob.bin').write_bytes(b'\x00\x01\x02\xff')

        real = subprocess.run
        git_calls: list[list[str]] = []

        def spy(*args, **kwargs):
            cmd = list(args[0] if args else kwargs['args'])
            if cmd and cmd[0] == 'git':
                git_calls.append(cmd)
            return real(*args, **kwargs)

        with mock.patch.object(sdd.subprocess, 'run', spy):
            errors = sdd.validate('snap-many')

        self.assertEqual(errors, [])
        self.assertLessEqual(len(git_calls), 8, git_calls)

        # Verifica que fitness y untracked sí detectan violaciones reales y no hay caché obsoleto entre llamadas.
        (self.root / 'src' / 'nuevo_1.py').write_text(
            'def mala(a, b, c, d, e):\n    return a + b + c + d + e\n', encoding='utf-8')
        errors_after = sdd.validate('snap-many')
        self.assertTrue(any('Fitness: src/nuevo_1.py' in e and 'parámetros 5 > límite 4' in e for e in errors_after),
                        errors_after)

    def test_file_line_delta_inside_snapshot_matches_modified_tracked_and_untracked(self):
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'a.py').write_text('a = 1\nb = 2\n', encoding='utf-8')
        (self.root / 'src' / 'sin_cambios.py').write_text('c = 3\n', encoding='utf-8')
        self._commit('base')
        (self.root / 'src' / 'a.py').write_text('a = 1\nb = 2\nc = 3\nd = 4\n', encoding='utf-8')
        (self.root / 'src' / 'nuevo.py').write_text('x = 1\ny = 2\nz = 3\n', encoding='utf-8')
        with sdd.git_snapshot_scope():
            self.assertEqual(sdd.file_line_delta('src/a.py'), (2, 0))
            self.assertEqual(sdd.file_line_delta('src/sin_cambios.py'), (0, 0))
            self.assertEqual(sdd.file_line_delta('src/nuevo.py'), (3, 0))
            self.assertEqual(sdd.file_line_delta('src/no_existe.py'), (0, 0))


class VerificationReuseOnCloseTests(Phase1RepoBase):
    def _setup_ready_to_close(self, slug: str = 'cierre-fast'):
        (self.root / 'src').mkdir(exist_ok=True)
        (self.root / 'src' / 'app.py').write_text('VAL = 1\n', encoding='utf-8')
        self._seed_task(slug)
        self._commit('base')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve(slug, 'spec', 'Humano', 'ok')
            errs = sdd.validate(slug, run=True)
            self.assertEqual(errs, [])
            sdd.record_verification(slug)
            sdd.review(slug, 'APROBADO', 'todo en verde')

    def test_environment_drift_at_close_runs_the_runner_again(self):
        self._setup_ready_to_close('env-drift')
        (self.root / '.microharness' / 'config.json').write_text(
            '{"deterministic_env": false}', encoding='utf-8')
        with mock.patch.object(sdd.subprocess, 'run', wraps=subprocess.run) as runner, \
                contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('env-drift', 'close', 'Humano', 'cierre')
        self.assertEqual(sum('unittest' in call.args[0] for call in runner.call_args_list), 1)

    def test_legacy_receipt_at_close_runs_the_runner_again(self):
        self._setup_ready_to_close('legacy-receipt')
        memory = sdd.load(sdd.MEMORY)
        task = memory['tasks']['legacy-receipt']
        task['verification'] = {key: task['verification'][key]
                                for key in ('fingerprint', 'at', 'deterministic_env')}
        sdd.dump(sdd.MEMORY, memory)
        with mock.patch.object(sdd.subprocess, 'run', wraps=subprocess.run) as runner, \
                contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('legacy-receipt', 'close', 'Humano', 'cierre')
        self.assertEqual(sum('unittest' in call.args[0] for call in runner.call_args_list), 1)

    def test_failed_close_replaces_the_prior_green_result(self):
        self._setup_ready_to_close('fail-close')
        original = subprocess.run

        def fail_runner(args, **kwargs):
            if 'unittest' in args:
                return subprocess.CompletedProcess(args, 7, b'', b'Fallo transitorio\n')
            return original(args, **kwargs)

        with mock.patch.object(sdd.subprocess, 'run', side_effect=fail_runner), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'Puerta de calidad fallida'):
                sdd.approve('fail-close', 'close', 'Humano', 'cierre', force_run=True)
            with self.assertRaisesRegex(ValueError, 'Puerta de calidad fallida'):
                sdd.approve('fail-close', 'close', 'Humano', 'cierre')
        self.assertFalse((self.root / 'spec' / 'fail-close' / 'testigo.md').exists())

    def test_config_rejects_invalid_reverify_and_ttl(self):
        for bad in (
            {'reverify_on_close': 'yes'},
            {'reverify_on_close': 1},
            {'verification_ttl_s': -1},
            {'verification_ttl_s': True},
            {'verification_ttl_s': 86401},
        ):
            (self.root / '.microharness' / 'config.json').write_text(json.dumps(bad), encoding='utf-8')
            with self.assertRaises(ValueError, msg=f'Debe rechazar {bad}'):
                sdd.config()
        (self.root / '.microharness' / 'config.json').write_text(
            json.dumps({'reverify_on_close': False, 'verification_ttl_s': 0}), encoding='utf-8')
        cfg = sdd.config()
        self.assertFalse(cfg['reverify_on_close'])
        self.assertEqual(cfg['verification_ttl_s'], 0)

    def test_approve_close_reuses_fresh_verification_by_default(self):
        self._setup_ready_to_close('fast-ok')
        real = subprocess.run
        test_runs: list[list[str]] = []

        def spy(*args, **kwargs):
            cmd = list(args[0] if args else kwargs['args'])
            if 'unittest' in cmd:
                test_runs.append(cmd)
            return real(*args, **kwargs)

        with mock.patch.object(sdd.subprocess, 'run', spy), contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('fast-ok', 'close', 'Humano', 'cierre')

        self.assertEqual(test_runs, [])
        mem = sdd.load(sdd.MEMORY)
        close_ev = [e for e in mem['tasks']['fast-ok']['events'] if e.get('event') == 'aprobación_close'][-1]
        self.assertTrue(close_ev.get('verification_reused'))

    def test_approve_close_still_runs_static_gates_when_reusing_verification(self):
        self._setup_ready_to_close('fast-static')
        spec_path = self.root / 'spec' / 'fast-static' / 'spec.json'
        # Cambia un archivo fuera de allowed_paths (no cambia code_fingerprint dentro del scope, pero falla alcance).
        (self.root / 'fuera.py').write_text('x = 1\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Puerta de calidad fallida: Archivo modificado fuera de scope'):
            with contextlib.redirect_stdout(io.StringIO()):
                sdd.approve('fast-static', 'close', 'Humano', 'cierre')
        self.assertEqual(sdd.load(spec_path)['state'], 'proceso')

    def test_reverify_on_close_true_forces_test_rerun(self):
        self._setup_ready_to_close('strict-reverify')
        (self.root / '.microharness' / 'config.json').write_text(
            json.dumps({'reverify_on_close': True}), encoding='utf-8')
        real = subprocess.run
        test_runs: list[list[str]] = []

        def spy(*args, **kwargs):
            cmd = list(args[0] if args else kwargs['args'])
            if 'unittest' in cmd:
                test_runs.append(cmd)
            return real(*args, **kwargs)

        with mock.patch.object(sdd.subprocess, 'run', spy), contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('strict-reverify', 'close', 'Humano', 'cierre')

        self.assertEqual(len(test_runs), 1)
        mem = sdd.load(sdd.MEMORY)
        close_ev = [e for e in mem['tasks']['strict-reverify']['events'] if e.get('event') == 'aprobación_close'][-1]
        self.assertFalse(close_ev.get('verification_reused'))

    def test_expired_verification_ttl_reruns_tests(self):
        self._setup_ready_to_close('expired-ttl')
        mem = sdd.load(sdd.MEMORY)
        old_ts = (datetime.now(timezone.utc) - timedelta(seconds=1200)).isoformat(timespec='seconds')
        mem['tasks']['expired-ttl']['verification']['at'] = old_ts
        sdd.dump(sdd.MEMORY, mem)

        real = subprocess.run
        test_runs: list[list[str]] = []

        def spy(*args, **kwargs):
            cmd = list(args[0] if args else kwargs['args'])
            if 'unittest' in cmd:
                test_runs.append(cmd)
            return real(*args, **kwargs)

        with mock.patch.object(sdd.subprocess, 'run', spy), contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('expired-ttl', 'close', 'Humano', 'cierre')

        self.assertEqual(len(test_runs), 1)

    def test_cli_approve_close_force_run_reruns_tests(self):
        self._setup_ready_to_close('cli-force')
        real = subprocess.run
        test_runs: list[list[str]] = []

        def spy(*args, **kwargs):
            cmd = list(args[0] if args else kwargs['args'])
            if 'unittest' in cmd:
                test_runs.append(cmd)
            return real(*args, **kwargs)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sdd.subprocess, 'run', spy), \
                mock.patch.object(sys, 'argv', [
                    'sdd.py', 'approve', 'cli-force', 'close',
                    '--by', 'Humano', '--evidence', 'ok', '--force-run',
                ]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sdd.main()
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(len(test_runs), 1)


class PretoolRuntimeCacheTests(Phase1RepoBase):
    def _setup_receipt_with_n_files(self, count: int = 20) -> str:
        slug = 'hook-cache'
        (self.root / 'src').mkdir(exist_ok=True)
        for i in range(count):
            (self.root / 'src' / f'f{i:02d}.py').write_text(
                f'# modulo {i}\nA = 1\nB = 2\nC = 3\nVAL = {i}\n', encoding='utf-8')
        self._seed_task(slug, allowed_paths=['src/**'])
        self._commit('base')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve(slug, 'spec', 'Humano', 'ok')
        return slug

    def _edit_call(self, rel: str, old: str, new: str) -> str | None:
        return hook.run({
            'agent_type': 'implementador',
            'tool_name': 'Edit',
            'cwd': str(self.root),
            'tool_input': {
                'file_path': str(self.root / rel),
                'old_string': old,
                'new_string': new,
            },
        })

    def test_stat_cache_avoids_rehashing_and_invalidates_edited_file(self):
        slug = self._setup_receipt_with_n_files(20)
        digest_calls: list[str] = []
        real_digest = hook.file_digest

        def spy_digest(p: Path) -> str:
            digest_calls.append(p.relative_to(self.root).as_posix())
            return real_digest(p)

        write_calls = 0
        real_write = hook._write_runtime_atomic

        def spy_write(path: Path, data: dict) -> None:
            nonlocal write_calls
            write_calls += 1
            return real_write(path, data)

        with mock.patch.object(hook, 'file_digest', spy_digest), \
                mock.patch.object(hook, '_write_runtime_atomic', spy_write):
            res1 = self._edit_call('src/f00.py', 'VAL = 0', 'VAL = 100')
            self.assertIsNone(res1)
            self.assertEqual(len(digest_calls), 20)
            self.assertEqual(write_calls, 1)

            # Simula la escritura que ocurre tras PreToolUse sin cambiar necesariamente mtime grueso.
            (self.root / 'src' / 'f00.py').write_text(
                '# modulo 0\nA = 1\nB = 2\nC = 3\nVAL = 100\n', encoding='utf-8')

            rt = json.loads((self.root / '.microharness' / 'rdd_runtime.json').read_text(encoding='utf-8'))
            entry = rt['tasks'][slug]
            self.assertNotIn('src/f00.py', entry['stat_cache'])
            self.assertIn('src/f01.py', entry['stat_cache'])

            digest_calls.clear()
            write_calls = 0
            res2 = self._edit_call('src/f01.py', 'VAL = 1', 'VAL = 101')
            self.assertIsNone(res2)
            # Solo f00.py (invalidado en la llamada anterior) se re-hashea; los otros 19 usan caché.
            self.assertEqual(digest_calls, ['src/f00.py'])
            self.assertEqual(write_calls, 1)

    def test_stat_cache_invalidates_when_receipt_digest_changes(self):
        slug = self._setup_receipt_with_n_files(5)
        self.assertIsNone(self._edit_call('src/f00.py', 'VAL = 0', 'VAL = 10'))
        mem = sdd.load(sdd.MEMORY)
        # Simula re-aprobación con nuevo recibo (mismo archivo, nuevo contenido base).
        (self.root / 'src' / 'f01.py').write_text('VAL = 999\n', encoding='utf-8')
        self._commit('update f01')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve(slug, 'spec', 'Humano', 'reaprobar')
        new_digest = sdd.load(sdd.MEMORY)['tasks'][slug]['receipt']['digest']
        self.assertNotEqual(new_digest, mem['tasks'][slug]['receipt']['digest'])

        # Coloca un stat_cache falso con el digest viejo para confirmar descarte completo.
        rt_path = self.root / '.microharness' / 'rdd_runtime.json'
        rt_path.write_text(json.dumps({
            'tasks': {
                slug: {
                    'lines': 0,
                    'files': [],
                    'receipt_digest': mem['tasks'][slug]['receipt']['digest'],
                    'stat_cache': {'src/f01.py': [0, 0, 'bad']},
                }
            }
        }), encoding='utf-8')

        digest_calls: list[str] = []
        real_digest = hook.file_digest

        def spy_digest(p: Path) -> str:
            digest_calls.append(p.name)
            return real_digest(p)

        with mock.patch.object(hook, 'file_digest', spy_digest):
            self.assertIsNone(self._edit_call('src/f02.py', 'VAL = 2', 'VAL = 20'))
        self.assertEqual(len(digest_calls), 5)


if __name__ == '__main__':
    unittest.main()
