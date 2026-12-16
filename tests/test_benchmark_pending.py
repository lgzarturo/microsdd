"""Contrato sin red del benchmark manual."""
import json
import unittest
from pathlib import Path

from scripts.benchmark_pending import pending_cells, verify_progress

ROOT = Path(__file__).resolve().parents[1]


def report(*states, **flags):
    return dict(schema='microsdd-bench-report/v1', cells=[
        dict(taskId='a', variant='base', repetition=i, pending=state)
        for i, state in enumerate(states)
    ], **flags)


class BenchmarkPendingTest(unittest.TestCase):
    def test_complete_report_skips_paid_steps(self):
        self.assertEqual(pending_cells(report(False)), [])
        baseline = ROOT / 'bench/baseline/bench-report.sanitized.json'
        prior = json.loads(baseline.read_text(encoding='utf-8'))
        self.assertEqual(len(pending_cells(prior)), sum(c['pending'] for c in prior['cells']))

    def test_dynamic_selection(self):
        self.assertEqual(pending_cells(report(False, True)), [
            dict(taskId='a', variant='base', repetition=1)])

    def test_invalid_inputs(self):
        duplicate = report(True, True)
        duplicate['cells'][1]['repetition'] = 0
        for invalid in ({}, report(), report('false'), duplicate):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                pending_cells(invalid)

    def test_progress(self):
        verify_progress(report(True), report(False), 0)
        verify_progress(report(True, True), report(False, True, topeAlcanzado=True), 1)

    def test_reject_errors_and_regressions(self):
        for result, code in [(report(False, True), 0), (report(False), 0),
                             (report(True, False), 0), (report(False, False), 1),
                             (report(False, False, aborted=True), 0),
                             (report(False, False, topeAlcanzado=True, aborted=True), 1),
                             (report(False, False), 2)]:
            with self.subTest(result=result, code=code), self.assertRaises(ValueError):
                verify_progress(report(False, True), result, code)

    def test_workflow_scope(self):
        workflow = (ROOT / '.github/workflows/bench-baseline.yml').read_text(encoding='utf-8')
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn('environment: benchmark', workflow)
        self.assertIn('cancel-in-progress: false', workflow)
        self.assertIn('needs.inspect.outputs.pending', workflow)
        secrets = [line for line in workflow.splitlines() if 'secrets.OPENROUTER_API_KEY' in line]
        self.assertEqual(len(secrets), 3)
        self.assertTrue(all(line.startswith('          OPENROUTER_API_KEY:') for line in secrets))
