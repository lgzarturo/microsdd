"""Pruebas de Fase 2: puerta Clarify-First (open_questions/marcadores) y entorno determinista."""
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

spec = importlib.util.spec_from_file_location('sdd_phase2', SDD_PATH)
sdd = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(sdd)


class FakeStdin:
    def __init__(self, tty: bool = True):
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


class Phase2Base(unittest.TestCase):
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

    def _seed_task(self, slug: str = 'clarify-ok', *, drop_open_questions: bool = False):
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.new(slug)
        folder = self.root / 'spec' / slug
        data = sdd.load(folder / 'spec.json')
        data['title'] = 'Fase 2'
        data['scope']['allowed_paths'] = ['src/**', 'tests/**']
        data['testing']['commands'] = [[sys.executable, '-m', 'unittest', 'discover', '-s', 'tests']]
        if drop_open_questions:
            data['requirements'].pop('open_questions', None)
        sdd.dump(folder / 'spec.json', data)
        (folder / 'requerimientos.md').write_text(
            '# QUÉ\nWHEN ejecuta, THE sistema SHALL responder.\nAC-01: ok.\n## Fuera\nNada.\n',
            encoding='utf-8')
        (folder / 'plan.md').write_text(
            '# CÓMO\nCambio mínimo.\n## Contratos e invariantes deterministas\nEntrada y salida fijas.\n',
            encoding='utf-8')
        (folder / 'tareas.md').write_text('# PASOS\n- [ ] T01 (AC-01): implementar.\n', encoding='utf-8')
        (self.root / 'tests').mkdir(exist_ok=True)
        (self.root / 'tests' / 'test_ok.py').write_text(
            'import unittest\n\n\nclass Ok(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n',
            encoding='utf-8')
        return folder


class ClarifyGateTests(Phase2Base):
    def test_new_generates_open_questions_and_determinism_sections(self):
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.new('nueva-spec')
        folder = self.root / 'spec' / 'nueva-spec'
        spec_data = sdd.load(folder / 'spec.json')
        self.assertEqual(spec_data['requirements']['open_questions'], [])
        reqs = (folder / 'requerimientos.md').read_text(encoding='utf-8')
        plan = (folder / 'plan.md').read_text(encoding='utf-8')
        self.assertIn('## Dudas abiertas y supuestos', reqs)
        self.assertIn('## Contratos e invariantes deterministas', plan)

    def test_legacy_spec_without_open_questions_remains_valid(self):
        self._seed_task('legacy', drop_open_questions=True)
        self.assertEqual(sdd.validate('legacy'), [])

    def test_blocking_open_question_blocks_validate_and_approve_until_answered(self):
        folder = self._seed_task('q-block')
        data = sdd.load(folder / 'spec.json')
        data['requirements']['open_questions'] = [
            {'id': 'Q-01', 'question': '¿Formato de salida JSON o texto?', 'blocking': True, 'answer': None},
        ]
        sdd.dump(folder / 'spec.json', data)
        errs = sdd.validate('q-block')
        self.assertTrue(any('Duda bloqueante sin resolver (Q-01)' in e for e in errs), errs)
        with self.assertRaisesRegex(ValueError, 'Duda bloqueante sin resolver'):
            with contextlib.redirect_stdout(io.StringIO()):
                sdd.approve('q-block', 'spec', 'Humano', 'aprobado')

        # Espacio en blanco sigue bloqueando.
        data['requirements']['open_questions'][0]['answer'] = '   '
        sdd.dump(folder / 'spec.json', data)
        self.assertTrue(any('Duda bloqueante sin resolver (Q-01)' in e for e in sdd.validate('q-block')))

        # Responder desbloquea validate y approve.
        data['requirements']['open_questions'][0]['answer'] = 'JSON compacto'
        data['requirements']['open_questions'][0]['resolved_by'] = 'Humano'
        sdd.dump(folder / 'spec.json', data)
        self.assertEqual(sdd.validate('q-block'), [])
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('q-block', 'spec', 'Humano', 'aprobado tras clarificar')

    def test_blocking_defaults_to_true_and_non_blocking_passes_without_answer(self):
        folder = self._seed_task('q-default')
        data = sdd.load(folder / 'spec.json')
        data['requirements']['open_questions'] = [
            {'id': 'Q-01', 'question': '¿Incluir log verbose?'},
        ]
        sdd.dump(folder / 'spec.json', data)
        self.assertTrue(any('Duda bloqueante sin resolver (Q-01)' in e for e in sdd.validate('q-default')))

        data['requirements']['open_questions'][0]['blocking'] = False
        sdd.dump(folder / 'spec.json', data)
        self.assertEqual(sdd.validate('q-default'), [])

    def test_open_questions_schema_validation_rejects_malformed_entries(self):
        bad_cases = [
            ('no-lista', 'requirements.open_questions debe ser una lista'),
            ([123], 'debe ser un objeto'),
            ([{'id': 'Q-01', 'question': 'ok', 'extra': 1}], 'claves no admitidas'),
            ([{'id': '', 'question': 'ok'}], 'id debe ser una cadena no vacía'),
            ([{'id': 'Q-01', 'question': 'a'}, {'id': 'Q-01', 'question': 'b'}], 'id duplicado: Q-01'),
            ([{'id': 'Q-01', 'question': '   '}], 'question debe ser una cadena no vacía'),
            ([{'id': 'Q-01', 'question': 'ok', 'blocking': 'si'}], 'blocking debe ser booleano'),
            ([{'id': 'Q-01', 'question': 'ok', 'answer': 42}], 'answer debe ser una cadena o null'),
            ([{'id': 'Q-01', 'question': 'ok', 'resolved_by': 9}], 'resolved_by debe ser una cadena o null'),
        ]
        folder = self._seed_task('q-bad')
        for value, needle in bad_cases:
            with self.subTest(value=value):
                data = sdd.load(folder / 'spec.json')
                data['requirements']['open_questions'] = value
                errs = sdd.open_questions_errors(data)
                self.assertTrue(any(needle in e for e in errs), (value, errs))

    def test_unresolved_markdown_markers_block_validate_and_approve_case_insensitive(self):
        folder = self._seed_task('markers')
        for filename, marker in (
            ('requerimientos.md', '[duda] falta definir código HTTP'),
            ('plan.md', '[SUPUESTO SIN CONFIRMAR] usar caché en memoria'),
            ('tareas.md', '[por clarificar] orden de migración'),
            ('plan.md', '[tbd] firma pública'),
        ):
            with self.subTest(filename=filename, marker=marker):
                target = folder / filename
                original = target.read_text(encoding='utf-8')
                target.write_text(original + f'\n- {marker}\n', encoding='utf-8')
                errs = sdd.validate('markers')
                self.assertTrue(any('dudas o supuestos sin resolver' in e for e in errs), errs)
                with self.assertRaisesRegex(ValueError, 'dudas o supuestos sin resolver'):
                    with contextlib.redirect_stdout(io.StringIO()):
                        sdd.approve('markers', 'spec', 'Humano', 'ok')
                target.write_text(original, encoding='utf-8')

    def test_closed_task_ignores_open_questions_and_markers(self):
        folder = self._seed_task('closed-ok')
        self._commit('seed')
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve('closed-ok', 'spec', 'Humano', 'ok')
            self.assertEqual(sdd.validate('closed-ok', run=True), [])
            sdd.record_verification('closed-ok')
            sdd.review('closed-ok', 'APROBADO', 'ok')
            sdd.approve('closed-ok', 'close', 'Humano', 'cerrar')
        data = sdd.load(folder / 'spec.json')
        data['requirements']['open_questions'] = [{'id': 'Q-99', 'question': 'sin respuesta'}]
        sdd.dump(folder / 'spec.json', data)
        plan = folder / 'plan.md'
        plan.write_text(plan.read_text(encoding='utf-8') + '\n[TBD] nota histórica\n', encoding='utf-8')
        self.assertEqual(sdd.open_questions_errors(data), [])
        errs = sdd.validate('closed-ok', scope=False)
        self.assertFalse(any('Duda bloqueante' in e or 'dudas o supuestos' in e for e in errs), errs)

    def test_route_correction_classifies_open_question_errors(self):
        r1 = sdd.route_correction('Duda bloqueante sin resolver (Q-01): formato')
        self.assertEqual(r1['layer'], 'humano')
        self.assertEqual(r1['function'], 'open_questions_errors')
        r2 = sdd.route_correction('plan.md contiene dudas o supuestos sin resolver ([DUDA])')
        self.assertEqual(r2['layer'], 'estatico')
        self.assertEqual(r2['function'], 'open_questions_errors')


class DeterministicEnvTests(Phase2Base):
    def _write_env_assert_test(self, *, expect_deterministic: bool) -> None:
        if expect_deterministic:
            body = (
                "import os, unittest\n\n"
                "class EnvTest(unittest.TestCase):\n"
                "    def test_env(self):\n"
                "        self.assertEqual(os.environ.get('PYTHONHASHSEED'), '0')\n"
                "        self.assertEqual(os.environ.get('TZ'), 'UTC')\n"
                "        self.assertEqual(os.environ.get('NO_COLOR'), '1')\n"
            )
        else:
            body = (
                "import os, unittest\n\n"
                "class EnvTest(unittest.TestCase):\n"
                "    def test_env(self):\n"
                "        self.assertEqual(os.environ.get('PYTHONHASHSEED'), '123')\n"
                "        self.assertEqual(os.environ.get('TZ'), 'America/Mexico_City')\n"
                "        self.assertEqual(os.environ.get('NO_COLOR'), 'custom')\n"
            )
        (self.root / 'tests' / 'test_ok.py').write_text(body, encoding='utf-8')

    def test_config_rejects_non_bool_deterministic_env(self):
        (self.root / '.microharness' / 'config.json').write_text(
            json.dumps({'deterministic_env': 'true'}), encoding='utf-8')
        with self.assertRaises(ValueError):
            sdd.config()

    def test_validate_run_applies_deterministic_env_by_default(self):
        self._seed_task('det-on')
        self._write_env_assert_test(expect_deterministic=True)
        self._commit('seed')
        with mock.patch.dict(os.environ, {
            'PYTHONHASHSEED': '123',
            'TZ': 'America/Mexico_City',
            'NO_COLOR': 'custom',
        }):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                errs = sdd.validate('det-on', run=True)
                self.assertEqual(errs, [])
                sdd.record_verification('det-on')
        ver = sdd.load(sdd.MEMORY)['tasks']['det-on']['verification']
        self.assertIs(ver['deterministic_env'], True)
        self.assertEqual(sdd.memory_integrity(sdd.load(sdd.MEMORY)), [])

    def test_validate_run_inherits_parent_env_when_deterministic_env_false(self):
        (self.root / '.microharness' / 'config.json').write_text(
            json.dumps({'deterministic_env': False}), encoding='utf-8')
        self._seed_task('det-off')
        self._write_env_assert_test(expect_deterministic=False)
        self._commit('seed')
        with mock.patch.dict(os.environ, {
            'PYTHONHASHSEED': '123',
            'TZ': 'America/Mexico_City',
            'NO_COLOR': 'custom',
        }):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                errs = sdd.validate('det-off', run=True)
                self.assertEqual(errs, [])
                sdd.record_verification('det-off')
        ver = sdd.load(sdd.MEMORY)['tasks']['det-off']['verification']
        self.assertIs(ver['deterministic_env'], False)


if __name__ == '__main__':
    unittest.main()
