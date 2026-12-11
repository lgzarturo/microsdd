"""Pruebas de Fase 4: detección de stack/estilo, lint init no invasivo, init --detect y pretool."""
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
DETECT_PATH = REPO / '.microharness' / 'project_detect.py'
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


sdd = _load('sdd_phase4', SDD_PATH)
detect = _load('detect_phase4', DETECT_PATH)
hook = _load('hook_phase4', HOOK_PATH)
bench = _load('bench_phase4', BENCH_PATH)
installer = _load('installer_phase4', INSTALLER_PATH)
worktree = _load('worktree_phase4', WORKTREE_PATH)


class FakeStdin:
    def __init__(self, tty: bool = True):
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


class DetectPackagingTests(unittest.TestCase):
    def test_project_detect_registered_in_all_manifests(self):
        rel = '.microharness/project_detect.py'
        self.assertIn(rel, installer.MANIFEST)
        self.assertEqual(installer.MANIFEST[rel], rel)
        self.assertIn(rel, bench.HARNESS_FILES)
        self.assertIn(rel, worktree.WORKTREE_SYNC_FILES)
        self.assertIn(rel, hook.HARNESS_EDITABLE)


class Phase4RepoBase(unittest.TestCase):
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

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory


class StackAndStyleDetectionTests(Phase4RepoBase):
    def test_detects_all_five_ecosystems_and_existing_linters(self):
        (self.root / 'pyproject.toml').write_text('[project]\nname="x"\n[tool.ruff]\nline-length=88\n', encoding='utf-8')
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'app.py').write_text('def f():\n    return "hi"\n', encoding='utf-8')
        (self.root / 'tsconfig.json').write_text('{}\n', encoding='utf-8')
        (self.root / 'src' / 'web.ts').write_text("export const x = 'ok';\n", encoding='utf-8')
        (self.root / 'go.mod').write_text('module example.com/x\n', encoding='utf-8')
        (self.root / 'main.go').write_text('package main\nfunc main() {\n\tprintln(1)\n}\n', encoding='utf-8')
        (self.root / 'Cargo.toml').write_text('[package]\nname="x"\n', encoding='utf-8')
        (self.root / 'src' / 'lib.rs').write_text('pub fn f() -> i32 {\n    1\n}\n', encoding='utf-8')
        (self.root / 'build.gradle.kts').write_text('plugins { kotlin("jvm") }\n', encoding='utf-8')
        (self.root / 'App.kt').write_text('fun main() {\n    println(1)\n}\n', encoding='utf-8')
        (self.root / 'eslint.config.mjs').write_text('export default [];\n', encoding='utf-8')

        prof = detect.detect_project(self.root)
        self.assertEqual(prof['stacks'], ['python', 'js-ts', 'go', 'rust', 'kotlin'])
        self.assertTrue(prof['has_typescript'])
        self.assertIn('pyproject.toml:[tool.ruff]', prof['existing_configs']['python'])
        self.assertIn('eslint.config.mjs', prof['existing_configs']['js-ts'])
        self.assertIn(['go', 'test', './...'], prof['suggested_testing_commands'])
        self.assertIn(['cargo', 'test'], prof['suggested_testing_commands'])

    def test_infer_code_style_deterministically(self):
        (self.root / 'src').mkdir()
        # 2 espacios, CRLF, comillas dobles, sin punto y coma, <= 80 chars.
        (self.root / 'src' / 'index.js').write_bytes(
            b'function hello(name) {\r\n'
            b'  const msg = "hola"\r\n'
            b'  if (name) {\r\n'
            b'    return msg\r\n'
            b'  }\r\n'
            b'  return "mundo"\r\n'
            b'}\r\n'
        )
        prof = detect.detect_project(self.root)
        st = prof['style']
        self.assertEqual(prof['stacks'], ['js-ts'])
        self.assertFalse(prof['has_typescript'])
        self.assertEqual(st['eol'], 'crlf')
        self.assertEqual(st['indent_style'], 'space')
        self.assertEqual(st['indent_size'], 2)
        self.assertEqual(st['line_length'], 80)
        self.assertEqual(st['quote_style']['js-ts'], 'double')
        self.assertFalse(st['semicolons'])
        # Repetir produce exactamente el mismo dict.
        self.assertEqual(detect.detect_project(self.root)['style'], st)


class LintInitAndHookTests(Phase4RepoBase):
    def test_lint_init_dry_run_and_apply_calibrated_and_non_invasive(self):
        (self.root / 'pyproject.toml').write_text('[project]\nname="app"\n', encoding='utf-8')
        (self.root / 'app.py').write_text("def greet():\n    return 'hola'\n", encoding='utf-8')
        (self.root / 'package.json').write_text('{"name":"web"}\n', encoding='utf-8')
        (self.root / 'web.ts').write_text("export const a = 'x';\n", encoding='utf-8')
        (self.root / 'go.mod').write_text('module example.com/app\n', encoding='utf-8')
        (self.root / 'Cargo.toml').write_text('[package]\nname="r"\n', encoding='utf-8')
        (self.root / 'build.gradle.kts').write_text('kotlin()\n', encoding='utf-8')

        # dry-run no escribe nada.
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = sdd.cmd_lint_init(apply=False)
        self.assertEqual(rc, 0)
        self.assertIn('Simulación (--dry-run)', out.getvalue())
        self.assertFalse((self.root / '.editorconfig').exists())
        self.assertFalse((self.root / 'ruff.toml').exists())

        # apply crea archivos calibrados.
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = sdd.cmd_lint_init(apply=True)
        self.assertEqual(rc, 0)
        ec = (self.root / '.editorconfig').read_text(encoding='utf-8')
        self.assertIn('ktlint_code_style = intellij_idea', ec)
        ruff = (self.root / 'ruff.toml').read_text(encoding='utf-8')
        self.assertIn('quote-style = "single"', ruff)
        biome = json.loads((self.root / 'biome.json').read_text(encoding='utf-8'))
        self.assertEqual(biome['javascript']['formatter']['quoteStyle'], 'single')
        self.assertTrue((self.root / '.golangci.yml').is_file())
        self.assertTrue((self.root / 'rustfmt.toml').is_file())

        # Segunda corrida: respeta todo lo existente sin sobrescribir.
        (self.root / 'ruff.toml').write_text('# custom ruff\n', encoding='utf-8')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = sdd.cmd_lint_init(apply=True)
        self.assertEqual(rc, 0)
        self.assertEqual((self.root / 'ruff.toml').read_text(encoding='utf-8'), '# custom ruff\n')
        self.assertIn('[conservar] .editorconfig', out.getvalue())
        self.assertIn('[omitir] ruff.toml', out.getvalue())

    def test_lint_init_respects_existing_eslint_and_skips_biome(self):
        (self.root / 'eslint.config.mjs').write_text('export default [];\n', encoding='utf-8')
        (self.root / 'index.js').write_text('const x = 1;\n', encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()):
            rc = sdd.cmd_lint_init(apply=True)
        self.assertEqual(rc, 0)
        self.assertTrue((self.root / '.editorconfig').is_file())
        self.assertFalse((self.root / 'biome.json').exists())

    def test_lint_init_apply_requires_human_terminal_and_hook_blocks_apply(self):
        (self.root / 'app.py').write_text('x = 1\n', encoding='utf-8')
        with mock.patch.dict(os.environ, {'CLAUDECODE': '1'}):
            with self.assertRaises(ValueError):
                sdd.cmd_lint_init(apply=True)
        with mock.patch.object(sys, 'stdin', FakeStdin(False)):
            with self.assertRaises(ValueError):
                sdd.cmd_lint_init(apply=True)

        # pretool.py deniega --apply a todos, permite dry-run y restringe detect --write-profile a lider.
        for agent in ('lider', 'autor', 'implementador'):
            deny = hook.run({
                'agent_type': agent, 'tool_name': 'Bash', 'cwd': str(self.root),
                'tool_input': {'command': 'python .microharness/sdd.py lint init --apply'},
            })
            self.assertIsNotNone(deny, agent)
            allow = hook.run({
                'agent_type': agent, 'tool_name': 'Bash', 'cwd': str(self.root),
                'tool_input': {'command': 'python .microharness/sdd.py lint init --dry-run'},
            })
            self.assertIsNone(allow, agent)
            allow_det = hook.run({
                'agent_type': agent, 'tool_name': 'Bash', 'cwd': str(self.root),
                'tool_input': {'command': 'python .microharness/sdd.py detect --json'},
            })
            self.assertIsNone(allow_det, agent)

        self.assertIsNone(hook.run({
            'agent_type': 'lider', 'tool_name': 'Bash', 'cwd': str(self.root),
            'tool_input': {'command': 'python .microharness/sdd.py detect --write-profile'},
        }))
        self.assertIsNotNone(hook.run({
            'agent_type': 'autor', 'tool_name': 'Bash', 'cwd': str(self.root),
            'tool_input': {'command': 'python .microharness/sdd.py detect --write-profile'},
        }))


class InitDetectAndNewTests(Phase4RepoBase):
    def test_init_detect_enriches_only_new_docs_and_new_uses_profile(self):
        (self.root / 'app.py').write_text('def ok():\n    return 1\n', encoding='utf-8')
        (self.root / 'docs').mkdir()
        (self.root / 'docs' / 'AGENT.md').write_text('# AGENT propio\n\nConservar.\n', encoding='utf-8')

        with contextlib.redirect_stdout(io.StringIO()):
            sdd.ensure_init(detect=True)

        # docs/AGENT.md previo se conserva intacto; docs/convenciones.md recién creado recibe Stack detectado.
        self.assertEqual((self.root / 'docs' / 'AGENT.md').read_text(encoding='utf-8'), '# AGENT propio\n\nConservar.\n')
        conv = (self.root / 'docs' / 'convenciones.md').read_text(encoding='utf-8')
        self.assertIn('## Stack detectado', conv)
        self.assertIn('python', conv)
        profile_path = self.root / '.microharness' / 'project-profile.json'
        self.assertTrue(profile_path.is_file())

        # Simula que ruff está disponible en el perfil para verificar pre-poblado de validation.checks en new().
        prof = sdd.load(profile_path)
        prof['suggested_validation_checks'] = [
            {'kind': 'lint', 'command': ['ruff', 'check'], 'scope_mode': 'changed',
             'extensions': ['.py'], 'available': True},
            {'kind': 'typecheck', 'command': ['mypy', '.'], 'scope_mode': 'project', 'available': False},
        ]
        sdd.dump(profile_path, prof)

        with contextlib.redirect_stdout(io.StringIO()):
            sdd.new('con-perfil')
        spec_data = sdd.load(self.root / 'spec' / 'con-perfil' / 'spec.json')
        self.assertEqual(spec_data['testing']['commands'], [['python', '-m', 'unittest']])
        self.assertEqual(spec_data['validation'], {
            'checks': [{'kind': 'lint', 'command': ['ruff', 'check'], 'scope_mode': 'changed', 'extensions': ['.py']}],
            'diff_hygiene': True,
        })
        self.assertEqual(sdd.docs_placeholder_errors(), [])


if __name__ == '__main__':
    unittest.main()
