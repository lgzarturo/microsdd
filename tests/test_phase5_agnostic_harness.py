"""Pruebas de Fase 5: arnés agnóstico al agente (policy.py, guard y adaptadores)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SDD_PATH = REPO / '.microharness' / 'sdd.py'
POLICY_PATH = REPO / '.microharness' / 'policy.py'
RMETA_PATH = REPO / '.microharness' / 'runtime_meta.py'
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'
BENCH_PATH = REPO / '.microharness' / 'bench.py'
INSTALLER_PATH = REPO / 'src' / 'microsdd' / 'installer.py'
WORKTREE_PATH = REPO / 'src' / 'microsdd' / 'worktree.py'
FAKE_UV = [sys.executable, '-c', 'print("uv 0.0.0")']


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


sdd = _load('sdd_phase5', SDD_PATH)
policy = _load('policy_phase5', POLICY_PATH)
rmeta = _load('rmeta_phase5', RMETA_PATH)
hook = _load('hook_phase5', HOOK_PATH)
bench = _load('bench_phase5', BENCH_PATH)
installer = _load('installer_phase5', INSTALLER_PATH)
worktree = _load('worktree_phase5', WORKTREE_PATH)


class FakeStdin:
    def __init__(self, tty: bool = True):
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


def _clean_agent_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in rmeta.AGENT_ENV_VARS}


def _setup_git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', 'init', '-q', str(path)], check=True)
    subprocess.run(['git', '-C', str(path), 'config', 'user.email', 'test@example.com'], check=True)
    subprocess.run(['git', '-C', str(path), 'config', 'user.name', 'Tester'], check=True)
    return path


def _make_active_spec(root: Path, slug: str, allowed_paths: list[str], *,
                      sealed_tests: dict[str, str] | None = None) -> None:
    sdd_old_root, sdd_old_memory = sdd.ROOT, sdd.MEMORY
    try:
        sdd.ROOT = root
        sdd.MEMORY = root / '.microharness' / 'memory.json'
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.ensure_init()
            sdd.new(slug)
        spec_dir = root / 'spec' / slug
        spec_json = json.loads((spec_dir / 'spec.json').read_text(encoding='utf-8'))
        spec_json['title'] = 'Guard demo'
        spec_json['scope']['allowed_paths'] = allowed_paths
        spec_json['testing']['commands'] = [['python', '-m', 'unittest', 'discover', '-s', 'tests']]
        if sealed_tests:
            spec_json['testing']['protected_tests'] = sorted(sealed_tests)
        (spec_dir / 'spec.json').write_text(
            json.dumps(spec_json, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        (spec_dir / 'requerimientos.md').write_text(
            '# QUÉ\nWHEN valida, THE sistema SHALL controlar cambios.\nAC-01: ok.\n## Fuera\nNada.\n',
            encoding='utf-8')
        (spec_dir / 'plan.md').write_text('# CÓMO\nCambio mínimo.\n', encoding='utf-8')
        (spec_dir / 'tareas.md').write_text('# PASOS\n- [ ] T01 (AC-01): editar src/ok.py.\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(root), 'add', 'spec', 'docs', '.microharness'], check=True)
        subprocess.run(['git', '-C', str(root), 'commit', '-q', '-m', 'chore: spec base'], check=True)
        with contextlib.redirect_stdout(io.StringIO()):
            sdd.approve(slug, 'spec', 'Humano', 'ok')
        if sealed_tests:
            mem = json.loads(sdd.MEMORY.read_text(encoding='utf-8'))
            mem['tasks'][slug]['sealed_tests'] = dict(sealed_tests)
            sdd.MEMORY.write_text(json.dumps(mem, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(root), 'add', 'spec', '.microharness/memory.json'], check=True)
        subprocess.run(['git', '-C', str(root), 'commit', '-q', '-m', 'chore: approve spec'], check=True)
    finally:
        sdd.ROOT, sdd.MEMORY = sdd_old_root, sdd_old_memory


class PolicyPackagingTests(unittest.TestCase):
    def test_policy_registered_in_all_manifests(self):
        rel = '.microharness/policy.py'
        self.assertIn(rel, installer.CORE_MANIFEST)
        self.assertIn(rel, installer.MANIFEST)
        self.assertEqual(installer.MANIFEST[rel], rel)
        self.assertIn(rel, bench.HARNESS_FILES)
        self.assertIn(rel, worktree.WORKTREE_SYNC_FILES)
        self.assertIn(rel, hook.HARNESS_EDITABLE)
        self.assertIn(rel, policy.HARNESS_EDITABLE)
        self.assertIn(rel, sdd.CORE_PATHS)
        pyproject_text = (REPO / 'pyproject.toml').read_text(encoding='utf-8')
        self.assertIn(rel, pyproject_text)


class PolicyAndHookParityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = _setup_git_repo(Path(self.tmp.name).resolve() / 'repo')
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'app.py').write_text('x = 1\n', encoding='utf-8')

    def test_canonical_agnostic_events_match_claude_hook(self):
        self.assertEqual(
            policy.evaluate_tool_call({'role': 'revisor', 'action': 'edit', 'path': 'src/app.py', 'cwd': str(self.root)}),
            'El revisor es solo lectura.',
        )
        self.assertIsNone(policy.evaluate_tool_call({
            'role': 'lider', 'action': 'shell',
            'command': 'python3 .microharness/sdd.py doctor --json', 'cwd': str(self.root),
        }))
        self.assertIsNotNone(policy.evaluate_tool_call({
            'role': 'desconocido', 'action': 'write', 'path': 'src/new.py', 'cwd': str(self.root),
        }))
        proc = subprocess.run(
            [sys.executable, str(HOOK_PATH)],
            input=json.dumps({'agent_type': 'revisor', 'tool_name': 'Edit', 'tool_input': {'file_path': 'a.py'}}),
            capture_output=True, text=True, encoding='utf-8', cwd=REPO,
        )
        self.assertEqual(proc.returncode, 0)
        payload = json.loads(proc.stdout)['hookSpecificOutput']
        self.assertEqual(payload['permissionDecision'], 'deny')
        self.assertIn('solo lectura', payload['permissionDecisionReason'])

    def test_handoff_read_only_and_retry_reserved_to_leader(self):
        handoff = 'python .microharness/sdd.py handoff demo'
        retry = 'python .microharness/sdd.py retry demo --reason causa'
        for role in ('lider', 'autor', 'implementador', 'revisor'):
            for command, permitted in ((handoff, True), (retry, role == 'lider')):
                with self.subTest(role=role, command=command):
                    reason = policy.evaluate_tool_call({'role': role, 'action': 'shell',
                                                        'command': command, 'cwd': str(self.root)})
                    self.assertEqual(reason is None, permitted, reason)

    def test_pretool_supports_mock_patch_on_module(self):
        with mock.patch.object(hook, 'resolve_edit_rel', return_value=('src/app.py', None)):
            reason = hook.run({
                'agent_type': 'lider', 'tool_name': 'Edit',
                'tool_input': {'file_path': 'src/app.py'}, 'cwd': str(self.root),
            })
        self.assertIsNotNone(reason)
        self.assertIn('El líder no modifica código', reason)


class SddGuardAndMultiProviderGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = _setup_git_repo(Path(self.tmp.name).resolve() / 'repo')
        for rel in ('.microharness/sdd.py', '.microharness/paths.py', '.microharness/runtime_meta.py',
                    '.microharness/validation.py', '.microharness/project_detect.py', '.microharness/policy.py'):
            dst = self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / rel, dst)
        (self.root / 'src').mkdir()
        (self.root / 'src' / 'ok.py').write_text('def ok():\n    return 1\n', encoding='utf-8')
        (self.root / 'src' / 'outside.py').write_text('x = 0\n', encoding='utf-8')
        (self.root / 'tests').mkdir()
        test_file = self.root / 'tests' / 'test_ok.py'
        test_file.write_text('import unittest\n', encoding='utf-8')
        self.seal_digest = policy.file_digest(test_file)
        subprocess.run(['git', '-C', str(self.root), 'add', 'src/ok.py', 'src/outside.py', 'tests/test_ok.py'], check=True)
        subprocess.run(['git', '-C', str(self.root), 'commit', '-q', '-m', 'chore: init repo'], check=True)
        self.old_root, self.old_memory = sdd.ROOT, sdd.MEMORY
        sdd.ROOT = self.root
        sdd.MEMORY = self.root / '.microharness' / 'memory.json'
        self.addCleanup(self._restore)
        self._env_cm = mock.patch.dict(os.environ, _clean_agent_env(), clear=True)
        self._env_cm.start()
        self.addCleanup(self._env_cm.stop)
        self._stdin_cm = mock.patch.object(sys, 'stdin', FakeStdin(True))
        self._stdin_cm.start()
        self.addCleanup(self._stdin_cm.stop)

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def test_guard_cli_action_modes(self):
        sdd_script = str(self.root / '.microharness' / 'sdd.py')
        deny = subprocess.run(
            [sys.executable, sdd_script, 'guard', '--role', 'revisor', '--action', 'edit', '--path', 'src/ok.py', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(deny.returncode, 1)
        data = json.loads(deny.stdout)
        self.assertEqual((data['ok'], data['decision']), (False, 'deny'))

        allow = subprocess.run(
            [sys.executable, sdd_script, 'guard', '--role', 'lider', '--action', 'shell',
             '--cmd', 'python3 .microharness/sdd.py doctor --json', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(allow.returncode, 0, allow.stderr)
        data_ok = json.loads(allow.stdout)
        self.assertEqual((data_ok['ok'], data_ok['decision']), (True, 'allow'))

    def test_guard_staged_diff_blocks_out_of_scope_sealed_and_hygiene(self):
        _make_active_spec(
            self.root, 'demo-guard', ['src/ok.py'],
            sealed_tests={'tests/test_ok.py': self.seal_digest},
        )
        sdd_script = str(self.root / '.microharness' / 'sdd.py')

        # 1) Cambio permitido dentro de alcance
        (self.root / 'src' / 'ok.py').write_text('def ok():\n    return 2\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', 'src/ok.py'], check=True)
        clean = subprocess.run(
            [sys.executable, sdd_script, 'guard', '--diff', '--staged', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.assertTrue(json.loads(clean.stdout)['ok'])

        # 2) Cambio fuera de alcance
        (self.root / 'src' / 'outside.py').write_text('x = 9\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', 'src/outside.py'], check=True)
        bad_scope = subprocess.run(
            [sys.executable, sdd_script, 'guard', '--diff', '--staged', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(bad_scope.returncode, 1)
        self.assertIn('Fuera del recibo RDD', bad_scope.stdout)
        subprocess.run(['git', '-C', str(self.root), 'reset', '-q', 'HEAD', 'src/outside.py'], check=True)

        # 3) Manipulación de test sellado
        (self.root / 'tests' / 'test_ok.py').write_text('# altered\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', 'tests/test_ok.py'], check=True)
        bad_seal = subprocess.run(
            [sys.executable, sdd_script, 'guard', '--diff', '--staged', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(bad_seal.returncode, 1)
        self.assertIn('test sellado cambió', bad_seal.stdout)
        subprocess.run(['git', '-C', str(self.root), 'reset', '-q', 'HEAD', 'tests/test_ok.py'], check=True)

        # 4) Marcador de conflicto detectado por diff_hygiene en staged
        (self.root / 'src' / 'ok.py').write_text('<<<<<<< HEAD\na\n=======\nb\n>>>>>>> branch\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', 'src/ok.py'], check=True)
        bad_hygiene = subprocess.run(
            [sys.executable, sdd_script, 'guard', '--diff', '--staged', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(bad_hygiene.returncode, 1)
        self.assertIn('Higiene diff', bad_hygiene.stdout)

    def test_multi_provider_human_gate(self):
        base_env = _clean_agent_env()
        for var in ('CLAUDECODE', 'CODEX_CLI', 'GEMINI_CLI', 'CURSOR_AGENT',
                    'OPENCODE', 'MICROSDD_AGENT_SESSION'):
            with self.subTest(var=var), mock.patch.dict(os.environ, {**base_env, var: '1'}, clear=True):
                msg = installer.human_gate('off')
                self.assertIsNotNone(msg)
                self.assertIn(var, msg)
                with self.assertRaises(ValueError) as ctx:
                    sdd.require_human_terminal('seal')
                self.assertIn(var, str(ctx.exception))

    def test_config_adapters_validation(self):
        cfg_path = self.root / '.microharness' / 'config.json'
        cfg_path.write_text(json.dumps({'adapters': ['agents-md', 'git-hooks']}), encoding='utf-8')
        self.assertEqual(sdd.config()['adapters'], ['agents-md', 'git-hooks'])
        cfg_path.write_text(json.dumps({'adapters': ['unknown-agent']}), encoding='utf-8')
        with self.assertRaises(ValueError):
            sdd.config()


class InstallerAdaptersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.home = self.base / 'home'
        self.home.mkdir()
        self.repo = _setup_git_repo(self.base / 'repo')
        self._env_cm = mock.patch.dict(os.environ, _clean_agent_env(), clear=True)
        self._env_cm.start()
        self.addCleanup(self._env_cm.stop)
        self._stdin_cm = mock.patch.object(sys, 'stdin', FakeStdin(True))
        self._stdin_cm.start()
        self.addCleanup(self._stdin_cm.stop)

    def _run_install(self, repo: Path, *, uv=None, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = installer.install(REPO, repo, uv=FAKE_UV if uv is None else uv, home=self.home, **kwargs)
        return code, out.getvalue()

    def test_generated_contract_preserves_manual_checks_and_git_authority(self):
        rendered = installer.render_agents_microsdd().decode('utf-8')
        for required in ('handoff <slug>', 'checkout actual', 'guard --role',
                         'guard --diff --staged', 'commit-check', 'hook efectivo'):
            with self.subTest(required=required):
                self.assertIn(required, rendered)

    def test_status_reports_only_effective_microsdd_hooks(self):
        code, output = self._run_install(self.repo, adapters=['agents-md', 'git-hooks'])
        self.assertEqual(code, 0, output)
        hook_file = self.repo / '.microharness' / 'hooks' / 'pre-commit'
        hook_file.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(installer.status(REPO, self.repo), 0)
        self.assertIn('hook pre-commit: sin cobertura MicroSDD', out.getvalue())
        self.assertIn('hook commit-msg: efectivo', out.getvalue())

    def test_agents_md_adapter_without_uv_and_clean_uninstall(self):
        (self.repo / 'AGENTS.md').write_text('# Reglas propias\n', encoding='utf-8')
        # Con uv fallido/ausente: agents-md no llama check_uv y se instala limpio.
        broken_uv = [sys.executable, '-c', 'import sys; sys.exit(1)']
        code, output = self._run_install(self.repo, uv=broken_uv, adapters=['agents-md'])
        self.assertEqual(code, 0, output)
        self.assertTrue((self.repo / 'AGENTS.microsdd.md').is_file())
        agents_text = (self.repo / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertTrue(agents_text.startswith('# Reglas propias\n'))
        self.assertIn('<!-- microsdd:begin -->', agents_text)
        self.assertFalse((self.repo / '.claude').exists())
        self.assertFalse((self.repo / 'CLAUDE.md').exists())

        # doctor pasa con 0 archivos .claude/ y detecta agents-md
        doc = subprocess.run(
            [sys.executable, str(self.repo / '.microharness' / 'sdd.py'), 'doctor', '--json'],
            cwd=self.repo, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(doc.returncode, 0, doc.stdout + doc.stderr)
        doc_data = json.loads(doc.stdout)
        self.assertTrue(doc_data['ok'])
        self.assertEqual(doc_data['adapters'], ['agents-md'])

        # Idempotencia en segunda instalación
        code2, output2 = self._run_install(self.repo, adapters=['agents-md'])
        self.assertEqual(code2, 0, output2)
        self.assertEqual((self.repo / 'AGENTS.md').read_text(encoding='utf-8').count('<!-- microsdd:begin -->'), 1)

        # Uninstall restaura AGENTS.md y elimina AGENTS.microsdd.md
        out_un = io.StringIO()
        with contextlib.redirect_stdout(out_un):
            code_un = installer.uninstall(REPO, self.repo)
        self.assertEqual(code_un, 0, out_un.getvalue())
        self.assertEqual((self.repo / 'AGENTS.md').read_text(encoding='utf-8'), '# Reglas propias\n')
        self.assertFalse((self.repo / 'AGENTS.microsdd.md').exists())

    def test_git_hooks_adapter_real_commit_toggle_and_uninstall(self):
        code, output = self._run_install(self.repo, adapters=['git-hooks'])
        self.assertEqual(code, 0, output)
        pre_commit = self.repo / '.microharness' / 'hooks' / 'pre-commit'
        commit_msg = self.repo / '.microharness' / 'hooks' / 'commit-msg'
        self.assertTrue(pre_commit.is_file())
        self.assertTrue(commit_msg.is_file())
        if os.name != 'nt':
            self.assertTrue(pre_commit.stat().st_mode & stat.S_IXUSR)
            self.assertTrue(commit_msg.stat().st_mode & stat.S_IXUSR)
        self.assertEqual(installer._git_config_get_hooks_path(self.repo), '.microharness/hooks')

        (self.repo / 'src').mkdir()
        (self.repo / 'src' / 'a.py').write_text('x = 1\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(self.repo), 'add', 'src/a.py'], check=True)
        hook_env = {**os.environ, 'MICROSDD_PYTHON': sys.executable}
        bad = subprocess.run(
            ['git', '-C', str(self.repo), 'commit', '-m', 'mensaje invalido'],
            env=hook_env, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertNotEqual(bad.returncode, 0)
        good = subprocess.run(
            ['git', '-C', str(self.repo), 'commit', '-m', 'feat(core): add a.py'],
            env=hook_env, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(good.returncode, 0, good.stderr)

        # off / on restaura y reaplica core.hooksPath
        out_off = io.StringIO()
        with contextlib.redirect_stdout(out_off):
            self.assertEqual(installer.toggle(REPO, self.repo, False), 0)
        self.assertIsNone(installer._git_config_get_hooks_path(self.repo))
        out_on = io.StringIO()
        with contextlib.redirect_stdout(out_on):
            self.assertEqual(installer.toggle(REPO, self.repo, True), 0)
        self.assertEqual(installer._git_config_get_hooks_path(self.repo), '.microharness/hooks')

        # uninstall limpia hooks y core.hooksPath
        out_un = io.StringIO()
        with contextlib.redirect_stdout(out_un):
            self.assertEqual(installer.uninstall(REPO, self.repo), 0)
        self.assertIsNone(installer._git_config_get_hooks_path(self.repo))
        self.assertFalse(pre_commit.exists())

    def test_git_hooks_preserves_custom_hooks_path_without_force(self):
        installer._git_config_set_hooks_path(self.repo, '.githooks-custom')
        code, output = self._run_install(self.repo, adapters=['git-hooks'])
        self.assertEqual(code, 0, output)
        self.assertIn('AVISO: core.hooksPath ya apunta', output)
        self.assertEqual(installer._git_config_get_hooks_path(self.repo), '.githooks-custom')
        record = json.loads((self.repo / '.microharness' / 'install.json').read_text(encoding='utf-8'))
        self.assertFalse(record['git_hooks']['managed'])

    def test_all_adapters_install_status_doctor_and_uninstall(self):
        code, output = self._run_install(self.repo, adapters=['all'])
        self.assertEqual(code, 0, output)
        out_st = io.StringIO()
        with contextlib.redirect_stdout(out_st):
            st_code = installer.status(REPO, self.repo)
        self.assertEqual(st_code, 0)
        st_txt = out_st.getvalue()
        self.assertTrue(st_txt.startswith('estado: activo'))
        self.assertIn('adapters: claude-code, agents-md, git-hooks', st_txt)

        doc = subprocess.run(
            [sys.executable, str(self.repo / '.microharness' / 'sdd.py'), 'doctor', '--json'],
            cwd=self.repo, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(doc.returncode, 0, doc.stdout + doc.stderr)
        doc_data = json.loads(doc.stdout)
        self.assertTrue(doc_data['ok'])
        self.assertEqual(doc_data['adapters'], ['claude-code', 'agents-md', 'git-hooks'])

        out_un = io.StringIO()
        with contextlib.redirect_stdout(out_un):
            self.assertEqual(installer.uninstall(REPO, self.repo), 0)
        self.assertFalse((self.repo / 'AGENTS.microsdd.md').exists())
        self.assertFalse((self.repo / 'AGENTS.md').exists())
        self.assertFalse((self.repo / 'CLAUDE.md').exists())
        self.assertIsNone(installer._git_config_get_hooks_path(self.repo))


if __name__ == '__main__':
    unittest.main()
