"""Pruebas de catálogo de modelos actuales, overrides por rol, contrato de skills y doctor."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SDD_PATH = REPO / '.microharness' / 'sdd.py'
HOOK_PATH = REPO / '.claude' / 'hooks' / 'pretool.py'
BENCH_PATH = REPO / '.microharness' / 'bench.py'
PRICING_PATH = REPO / '.microharness' / 'pricing.json'
INSTALLER_PATH = REPO / 'src' / 'microsdd' / 'installer.py'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


sdd = _load('sdd_skills_models', SDD_PATH)
hook = _load('hook_skills_models', HOOK_PATH)
installer = _load('installer_skills_models', INSTALLER_PATH)
bench = _load('bench_skills_models', BENCH_PATH)

FAKE_UV = [sys.executable, '-c', 'print("uv 0.0.0")']


class CurrentModelsCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_root, self.old_memory = sdd.ROOT, sdd.MEMORY
        sdd.ROOT = Path(self.tmp.name)
        sdd.MEMORY = sdd.ROOT / '.microharness' / 'memory.json'
        self.addCleanup(self._restore)
        sdd.MEMORY.parent.mkdir(parents=True)
        sdd.dump(sdd.MEMORY, json.loads(json.dumps(sdd.EMPTY_MEMORY)))

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def _write_config(self, data: dict) -> None:
        (sdd.MEMORY.parent / 'config.json').write_text(
            json.dumps(data, indent=2), encoding='utf-8')

    def test_builtin_profiles_cover_current_claude_lineup(self):
        expected = {
            'opus-5-5-medium': ('probado', 'claude-opus-5-5', 'medium'),
            'opus-5-5-high': ('experimental', 'claude-opus-5-5', 'high'),
            'fable-5-2-high': ('experimental', 'claude-fable-5-2', 'high'),
            'sonnet-5-5-high': ('experimental', 'claude-sonnet-5-5', 'high'),
            'sonnet-5-5-medium': ('experimental', 'claude-sonnet-5-5', 'medium'),
            'haiku-5-5-medium': ('experimental', 'claude-haiku-5-5', 'medium'),
            'hybrid-opus-sonnet': ('experimental', 'claude-opus-5-5', 'medium'),
            'hybrid-fable-opus': ('experimental', 'claude-opus-5-5', 'medium'),
        }
        for pid, (status, model, effort) in expected.items():
            with self.subTest(profile=pid):
                self.assertIn(pid, sdd.BUILTIN_PROFILES)
                prof = sdd.BUILTIN_PROFILES[pid]
                self.assertEqual((prof['status'], prof['model'], prof['effort']),
                                 (status, model, effort))
                self.assertIn(pid, installer.BUILTIN_PROFILES)

    def test_select_fable_5_2_profile(self):
        self._write_config({'profile': 'fable-5-2-high'})
        cfg = sdd.config()
        self.assertEqual(cfg['model'], 'claude-fable-5-2')
        self.assertEqual(cfg['effort'], 'high')
        self.assertEqual(cfg['profile_status'], 'experimental')
        for role in sdd.AGENT_NAMES:
            self.assertEqual(cfg['agent_runtime'][role],
                             {'model': 'claude-fable-5-2', 'effort': 'high'})

    def test_hybrid_profile_sets_per_agent_runtime(self):
        self._write_config({'profile': 'hybrid-opus-sonnet'})
        cfg = sdd.config()
        self.assertEqual(cfg['model'], 'claude-opus-5-5')
        self.assertEqual(cfg['effort'], 'medium')
        self.assertEqual(cfg['profile_status'], 'experimental')
        self.assertEqual(cfg['agent_runtime']['lider'], {'model': 'claude-opus-5-5', 'effort': 'medium'})
        self.assertEqual(cfg['agent_runtime']['autor'], {'model': 'claude-opus-5-5', 'effort': 'medium'})
        self.assertEqual(cfg['agent_runtime']['implementador'],
                         {'model': 'claude-sonnet-5-5', 'effort': 'high'})
        self.assertEqual(cfg['agent_runtime']['revisor'],
                         {'model': 'claude-opus-5-5', 'effort': 'high'})

    def test_top_level_agents_override_and_downgrade_probado(self):
        self._write_config({
            'profile': 'opus-5-5-medium',
            'agents': {
                'implementador': {'model': 'claude-sonnet-5-5', 'effort': 'high'},
            },
        })
        cfg = sdd.config()
        self.assertEqual(cfg['profile_status'], 'experimental')
        self.assertEqual(cfg['agent_runtime']['implementador'],
                         {'model': 'claude-sonnet-5-5', 'effort': 'high'})
        self.assertEqual(cfg['agent_runtime']['lider'],
                         {'model': 'claude-opus-5-5', 'effort': 'medium'})

    def test_invalid_agent_overrides_rejected(self):
        cases = [
            {'agents': {'desconocido': {'model': 'claude-sonnet-5-5'}}},
            {'agents': {'lider': {}}},
            {'agents': {'lider': {'model': ''}}},
            {'agents': {'lider': {'effort': 'ultra'}}},
            {'agents': {'lider': {'extra': 'x'}}},
            {'agents': 'lider'},
        ]
        for bad in cases:
            with self.subTest(bad=bad):
                self._write_config(bad)
                with self.assertRaises(ValueError):
                    sdd.config()

    def test_runtime_alignment_validates_per_agent_frontmatter(self):
        self._write_config({'profile': 'hybrid-opus-sonnet'})
        (sdd.ROOT / '.claude' / 'agents').mkdir(parents=True)
        (sdd.ROOT / '.claude' / 'settings.json').write_text(
            json.dumps({'agent': 'lider', 'model': 'claude-opus-5-5', 'effortLevel': 'medium'}),
            encoding='utf-8')
        # Todos con opus/medium -> debe fallar en implementador y revisor.
        for name in sdd.AGENT_NAMES:
            (sdd.ROOT / '.claude' / 'agents' / f'{name}.md').write_text(
                f'---\nname: {name}\nmodel: claude-opus-5-5\neffort: medium\n---\nBody\n',
                encoding='utf-8')
        errors = sdd.runtime_alignment_errors()
        joined = '\n'.join(errors)
        self.assertIn('implementador.md', joined)
        self.assertIn('claude-sonnet-5-5', joined)
        self.assertIn('revisor.md', joined)
        # Al alinear ambos, pasa sin errores.
        (sdd.ROOT / '.claude' / 'agents' / 'implementador.md').write_text(
            '---\nname: implementador\nmodel: claude-sonnet-5-5\neffort: high\n---\nBody\n',
            encoding='utf-8')
        (sdd.ROOT / '.claude' / 'agents' / 'revisor.md').write_text(
            '---\nname: revisor\nmodel: claude-opus-5-5\neffort: high\n---\nBody\n',
            encoding='utf-8')
        self.assertEqual(sdd.runtime_alignment_errors(), [])

    def test_pricing_json_contains_current_anthropic_lineup(self):
        pricing = json.loads(PRICING_PATH.read_text(encoding='utf-8'))
        by_id = {e['modelId']: e for e in pricing['entries']}
        for mid in ('claude-fable-5-2', 'claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5'):
            self.assertIn(mid, by_id)
        self.assertEqual(by_id['claude-fable-5-2']['input'], 8)
        self.assertEqual(by_id['claude-fable-5-2']['output'], 40)
        self.assertEqual(by_id['claude-fable-5-2']['cacheRead'], 0.2)


class InstallerPerAgentRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name).resolve()
        self.home = base / 'home'
        self.home.mkdir()
        self.repo = base / 'repo'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)

    def test_install_and_uninstall_hybrid_profile(self):
        mh = self.repo / '.microharness'
        mh.mkdir(parents=True)
        (mh / 'config.json').write_text(
            json.dumps({'profile': 'hybrid-opus-sonnet'}), encoding='utf-8')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = installer.install(REPO, self.repo, uv=FAKE_UV, home=self.home)
        self.assertEqual(code, 0, out.getvalue())
        settings = json.loads((self.repo / '.claude' / 'settings.json').read_text(encoding='utf-8'))
        self.assertEqual(settings['model'], 'claude-opus-5-5')
        self.assertEqual(settings['effortLevel'], 'medium')
        impl_fm = sdd.parse_frontmatter(
            (self.repo / '.claude' / 'agents' / 'implementador.md').read_text(encoding='utf-8'))
        rev_fm = sdd.parse_frontmatter(
            (self.repo / '.claude' / 'agents' / 'revisor.md').read_text(encoding='utf-8'))
        self.assertEqual((impl_fm['model'], impl_fm['effort']), ('claude-sonnet-5-5', 'high'))
        self.assertEqual((rev_fm['model'], rev_fm['effort']), ('claude-opus-5-5', 'high'))
        # Uninstall no debe reportar conflictos falsos por frontmatter alineado al perfil.
        uout = io.StringIO()
        with contextlib.redirect_stdout(uout):
            ucode = installer.uninstall(REPO, self.repo)
        self.assertEqual(ucode, 0, uout.getvalue())


class SkillValidationAndDoctorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_root, self.old_memory = sdd.ROOT, sdd.MEMORY
        sdd.ROOT = Path(self.tmp.name)
        sdd.MEMORY = sdd.ROOT / '.microharness' / 'memory.json'
        self.addCleanup(self._restore)
        sdd.MEMORY.parent.mkdir(parents=True)
        sdd.dump(sdd.MEMORY, json.loads(json.dumps(sdd.EMPTY_MEMORY)))

    def _restore(self):
        sdd.ROOT, sdd.MEMORY = self.old_root, self.old_memory

    def _write_skill(self, slug: str, content: str, refs: dict[str, str] | None = None) -> Path:
        folder = sdd.ROOT / '.claude' / 'skills' / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'SKILL.md').write_text(content, encoding='utf-8')
        for rel, text in (refs or {}).items():
            p = folder / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding='utf-8')
        return folder

    def test_real_repo_skills_and_doctor_pass(self):
        old_root, old_mem = sdd.ROOT, sdd.MEMORY
        sdd.ROOT, sdd.MEMORY = REPO, REPO / '.microharness' / 'memory.json'
        try:
            self.assertEqual(sdd.skill_validation_errors(), [])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = sdd.cmd_doctor(as_json=True)
            self.assertEqual(code, 0, buf.getvalue())
            data = json.loads(buf.getvalue())
            self.assertTrue(data['ok'])
            self.assertEqual(data['profile'], 'opus-5-5-medium')
            names = [sk['name'] for sk in data['skills']]
            self.assertIn('sdd', names)
            self.assertIn('sdd-security', names)
        finally:
            sdd.ROOT, sdd.MEMORY = old_root, old_mem

    def test_valid_custom_skill_with_references_and_fork_revisor(self):
        self._write_skill(
            'audit-extra',
            '---\n'
            'name: audit-extra\n'
            'description: Auditoría acotada de prueba.\n'
            'argument-hint: "[ruta]"\n'
            'disable-model-invocation: true\n'
            'context: fork\n'
            'agent: revisor\n'
            'effort: high\n'
            'allowed-tools:\n'
            '  - Read\n'
            '  - Grep\n'
            '---\n'
            'Lee `references/reglas.md` antes de comenzar.\n',
            refs={'references/reglas.md': '# Reglas\n'},
        )
        self.assertEqual(sdd.skill_validation_errors(), [])

    def test_skill_validation_rejects_broken_contracts(self):
        # Falta SKILL.md
        (sdd.ROOT / '.claude' / 'skills' / 'vacia').mkdir(parents=True)
        errs = sdd.skill_validation_errors()
        self.assertTrue(any('falta' in e and 'SKILL.md' in e for e in errs), errs)

        # Limpia y prueba casos específicos
        (sdd.ROOT / '.claude' / 'skills' / 'vacia').rmdir()
        self._write_skill(
            'mala',
            '---\n'
            'name: otro-nombre\n'
            'description:\n'
            'unknown_key: 1\n'
            'disable-model-invocation: maybe\n'
            'effort: ultra\n'
            'context: side\n'
            'agent: Explore\n'
            '---\n'
            'Ver `references/no-existe.md`.\n',
        )
        errs = sdd.skill_validation_errors()
        joined = '\n'.join(errs)
        for expected in (
            'coincidir con el directorio',
            'description',
            'claves de frontmatter no admitidas',
            'disable-model-invocation',
            'effort=',
            'context=',
            'incompatible con pretool.py',
            'referencia inexistente',
        ):
            self.assertIn(expected, joined)

    def test_hook_allows_doctor_subcommand(self):
        for role in ('lider', 'autor', 'implementador'):
            with self.subTest(role=role):
                reason = hook.run({
                    'agent_type': role,
                    'tool_name': 'Bash',
                    'cwd': str(REPO),
                    'tool_input': {'command': 'python .microharness/sdd.py doctor --json'},
                })
                self.assertIsNone(reason)

    def test_bench_harness_files_includes_paths_and_security_skill(self):
        self.assertIn('.microharness/paths.py', bench.HARNESS_FILES)
        self.assertIn('.claude/skills/sdd-security/SKILL.md', bench.HARNESS_FILES)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'treat'
            bench.install_harness(dest, REPO)
            proc = subprocess.run(
                [sys.executable, str(dest / '.claude' / 'hooks' / 'pretool.py')],
                input=json.dumps({'agent_type': 'revisor', 'tool_name': 'Edit', 'tool_input': {}}),
                capture_output=True, text=True, encoding='utf-8', cwd=dest,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn('solo lectura', proc.stdout)


if __name__ == '__main__':
    unittest.main()
