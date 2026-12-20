"""Transiciones del flujo local sin depender de una sesión del agente."""
import contextlib
import io
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from unittest import mock

from test_phase1_performance import Phase1RepoBase, sdd


class FlowHandoffTests(Phase1RepoBase):
    slug = 'flujo'

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, 'argv', ['sdd.py', *args]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sdd.main()
        return code, out.getvalue(), err.getvalue()

    def succeed(self, *args):
        code, out, err = self.invoke(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def seed(self):
        folder = self._seed_task(self.slug)
        spec = sdd.load(folder / 'spec.json')
        spec['operation'] = {'restrictions': ['checkout actual', 'sin commit']}
        sdd.dump(folder / 'spec.json', spec)
        (self.root / '.gitignore').write_text('__pycache__/\n', encoding='utf-8')
        self._commit()
        return folder

    def approve_spec(self):
        return self.succeed('approve', self.slug, 'spec', '--by', 'Humano', '--evidence', 'expreso')

    def handoff(self, action):
        output = self.succeed('handoff', self.slug)
        self.assertIn(f'siguiente={action}', output)
        return output

    def test_handoff_recovers_approval_verification_review_and_witness(self):
        folder = self.seed()
        self.handoff('aprobar-spec')
        self.approve_spec()
        output = self.handoff('implementar')
        for value in ('checkout actual', 'sin commit', 'AC-01', 'Humano'):
            self.assertIn(value, output)
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'app.py').write_text('VALUE = 1\n', encoding='utf-8')
        self.assertIn('src/app.py', self.handoff('verificar'))
        self.succeed('check', self.slug, '--run', '--compact')
        files = [sdd.MEMORY, *folder.iterdir()]
        snapshot = [file.read_bytes() for file in files]
        self.assertEqual(self.handoff('revisar-diff'), self.handoff('revisar-diff'))
        self.assertEqual(snapshot, [file.read_bytes() for file in files])
        self.succeed('review', self.slug, 'APROBADO', '--evidence', 'Diff y criterios')
        self.handoff('cerrar')
        memory = sdd.load(sdd.MEMORY)
        verification = memory['tasks'][self.slug]['verification']
        verification['at'] = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        sdd.dump(sdd.MEMORY, memory)
        self.handoff('verificar')
        self.succeed('check', self.slug, '--run')
        self.handoff('cerrar')
        self.succeed('approve', self.slug, 'close', '--by', 'lider', '--evidence', 'Dictamen vigente')
        self.assertIn('testigo.md', self.handoff('entregar-testigo'))

    def test_failure_can_start_only_one_correction_before_review(self):
        self.seed()
        self.approve_spec()
        test_file = self.root / 'tests' / 'test_ok.py'
        test_file.write_text(test_file.read_text(encoding='utf-8').replace('True)', 'False)'),
                             encoding='utf-8')
        code, out, err = self.invoke('check', self.slug, '--run', '--compact')
        self.assertEqual(code, 1, out + err)
        self.assertIn('AssertionError', out + err)
        self.handoff('corregir')
        self.assertEqual(self.invoke('check', self.slug, '--run')[0], 1)
        self.succeed('retry', self.slug, '--reason', 'Corregir aserción')
        self.succeed('retry', self.slug, '--reason', 'Corregir aserción')
        self.assertEqual(self.invoke('check', self.slug, '--run')[0], 1)
        with test_file.open('a', encoding='utf-8') as handle:
            handle.write('\n# Corrección candidata aún en rojo.\n')
        self.assertEqual(self.invoke('check', self.slug, '--run')[0], 1)
        self.assertEqual(self.invoke('retry', self.slug, '--reason', 'Otro intento')[0], 1)
        self.assertEqual(self.handoff('esperar-decision'), self.handoff('esperar-decision'))
        self.assertIn('correcciones=1/1', self.handoff('esperar-decision'))
        self.assertEqual(sdd.load(sdd.MEMORY)['tasks'][self.slug]['iterations'], 0)

    def test_handoff_rejects_drift_and_checkout_copy_at_same_commit(self):
        folder = self.seed()
        self.approve_spec()
        other = self.root / 'otro'
        self._git('worktree', 'add', '--detach', str(other), 'HEAD')
        shutil.copyfile(sdd.MEMORY, other / '.microharness' / 'memory.json')
        shutil.copyfile(folder / 'spec.json', other / 'spec' / self.slug / 'spec.json')
        with mock.patch.object(sdd, 'ROOT', other), \
                mock.patch.object(sdd, 'MEMORY', other / '.microharness' / 'memory.json'):
            self.handoff('resolver-checkout')
        (folder / 'plan.md').write_text('# Cambio tras aprobar\n', encoding='utf-8')
        self.handoff('reaprobar-spec')

    def test_compact_success_does_not_stream_full_runner_output(self):
        self.seed()
        self.approve_spec()
        with (self.root / 'tests' / 'test_ok.py').open('a', encoding='utf-8') as handle:
            handle.write('\nprint("SALIDA DETALLADA DEL RUNNER")\n')
        code, out, err = self.invoke('check', self.slug, '--run', '--compact')
        self.assertEqual(code, 0, out + err)
        self.assertIn('EJECUTANDO:', out)
        self.assertNotIn('SALIDA DETALLADA DEL RUNNER', out + err)
