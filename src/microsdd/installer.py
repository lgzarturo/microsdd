"""Instalador por proyecto de MicroSDD for Claude Opus 5.5 (solo biblioteca estándar)."""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

try:
    from microsdd.worktree import worktree_sync
except ImportError:  # carga directa del archivo (p. ej. tests/test_installer.py)
    _wt = Path(__file__).resolve().parent / 'worktree.py'
    _spec = importlib.util.spec_from_file_location('_microsdd_worktree', _wt)
    _mod = importlib.util.module_from_spec(_spec)
    assert _spec.loader is not None
    _spec.loader.exec_module(_mod)
    worktree_sync = _mod.worktree_sync

NAME = 'MicroSDD for Claude Opus 5.5'
PAYLOAD = Path(__file__).resolve().parent / 'payload'
# Única fuente del manifiesto: ruta en el payload -> ruta en el destino.
# pyproject.toml lo replica explícitamente; la prueba AC-10 verifica la coherencia.
CLAUDE_MANIFEST = {
    '.claude/agents/lider.md': '.claude/agents/lider.md',
    '.claude/agents/autor.md': '.claude/agents/autor.md',
    '.claude/agents/implementador.md': '.claude/agents/implementador.md',
    '.claude/agents/revisor.md': '.claude/agents/revisor.md',
    '.claude/hooks/pretool.py': '.claude/hooks/pretool.py',
    '.claude/skills/sdd/SKILL.md': '.claude/skills/sdd/SKILL.md',
    '.claude/skills/sdd-security/SKILL.md': '.claude/skills/sdd-security/SKILL.md',
    '.claude/skills/sdd-security/references/patrones-peligrosos.md': (
        '.claude/skills/sdd-security/references/patrones-peligrosos.md'
    ),
    '.claude/skills/sdd-security/references/herramientas-bloqueo.md': (
        '.claude/skills/sdd-security/references/herramientas-bloqueo.md'
    ),
    'CLAUDE.md': 'CLAUDE.microsdd.md',
    '.claude/settings.json': '.claude/settings.json',
}
CORE_MANIFEST = {
    '.microharness/sdd.py': '.microharness/sdd.py',
    '.microharness/paths.py': '.microharness/paths.py',
    '.microharness/runtime_meta.py': '.microharness/runtime_meta.py',
    '.microharness/validation.py': '.microharness/validation.py',
    '.microharness/project_detect.py': '.microharness/project_detect.py',
    '.microharness/policy.py': '.microharness/policy.py',
    '.microharness/python.sh': '.microharness/python.sh',
    '.microharness/python.ps1': '.microharness/python.ps1',
    '.microharness/python.cmd': '.microharness/python.cmd',
}
MANIFEST = {**CLAUDE_MANIFEST, **CORE_MANIFEST}
AGENTS_MICROSDD = 'AGENTS.microsdd.md'
AGENTS_MD = 'AGENTS.md'
GIT_HOOKS_DIR = '.microharness/hooks'
GIT_HOOK_PRE_COMMIT = '.microharness/hooks/pre-commit'
GIT_HOOK_COMMIT_MSG = '.microharness/hooks/commit-msg'
# Solo con microsdd install --with-metrics (no van en MANIFEST ni en instalación por defecto).
METRICS_MANIFEST = {
    '.microharness/metrics.py': '.microharness/metrics.py',
    '.microharness/pricing.json': '.microharness/pricing.json',
    '.microharness/bench.py': '.microharness/bench.py',
}
METRICS_HOOK_EVENTS = ('SubagentStop', 'SessionEnd')
GITIGNORE_METRICS = '.microharness/metrics/'
SETTINGS = '.claude/settings.json'
SETTINGS_LOCAL = '.claude/settings.local.json'
SETTINGS_LOCAL_DEFAULTS = {
    'claudeMdExcludes': ['~/.claude/CLAUDE.md'],
    'plansDirectory': 'docs/plans',
}
LEGACY_SETTINGS = '.claude/settings.microsdd.json'
INSTALL_RECORD = '.microharness/install.json'
MERGE_KEYS = ('agent', 'model', 'effortLevel')
INIT_FILES = ('docs/AGENT.md', 'docs/arquitectura.md', 'docs/convenciones.md',
              'docs/especificaciones.md', '.microharness/memory.json')
AGENT_REL_PATHS = (
    '.claude/agents/lider.md',
    '.claude/agents/autor.md',
    '.claude/agents/implementador.md',
    '.claude/agents/revisor.md',
)
def _load_runtime_meta():
    for candidate in (
            PAYLOAD / '.microharness' / 'runtime_meta.py',
            Path(__file__).resolve().parents[2] / '.microharness' / 'runtime_meta.py',
    ):
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location('_microsdd_runtime_meta_inst', candidate)
            if spec is not None and spec.loader is not None:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    raise RuntimeError('No se pudo cargar .microharness/runtime_meta.py')


_rmeta = _load_runtime_meta()
AGENT_NAMES = _rmeta.AGENT_NAMES
ADAPTER_NAMES = getattr(_rmeta, 'ADAPTER_NAMES', ('claude-code', 'agents-md', 'git-hooks'))
DEFAULT_ADAPTER = getattr(_rmeta, 'DEFAULT_ADAPTER', 'claude-code')
AGENT_ENV_VARS = getattr(_rmeta, 'AGENT_ENV_VARS', ('CLAUDECODE',))
detect_agent_env = _rmeta.detect_agent_env
DEFAULT_MODEL = _rmeta.DEFAULT_MODEL
DEFAULT_EFFORT = _rmeta.DEFAULT_EFFORT
DEFAULT_PROFILE_ID = _rmeta.DEFAULT_PROFILE_ID
EFFORTS = _rmeta.EFFORTS
BUILTIN_PROFILES = _rmeta.BUILTIN_PROFILES
FRONTMATTER_RE = _rmeta.FRONTMATTER_RE
parse_frontmatter = _rmeta.parse_frontmatter
apply_frontmatter_fields = _rmeta.apply_frontmatter_fields
BEGIN = '<!-- microsdd:begin -->'
END = '<!-- microsdd:end -->'
BLOCK = (BEGIN,
         f'## {NAME}',
         '',
         f'Este repositorio usa {NAME}: micro arnés SDD por proyecto, agnóstico al stack y basado en el',
         'código de este repositorio. No es una configuración global de `~/.claude`.',
         '',
         '@CLAUDE.microsdd.md',
         END)
AGENTS_BLOCK = (
    BEGIN,
    f'## {NAME}',
    '',
    f'Este repositorio usa {NAME}: micro arnés SDD por proyecto, agnóstico al stack y al agente.',
    '',
    f'Lee y sigue el contrato operativo en `{AGENTS_MICROSDD}`, `docs/` y `.microharness/memory.json`.',
    END,
)


def normalize_adapters(raw: list[str] | None) -> list[str]:
    if not raw:
        return [DEFAULT_ADAPTER]
    chosen: set[str] = set()
    for item in raw:
        for part in str(item).split(','):
            name = part.strip().lower()
            if not name:
                raise ValueError('ERROR: nombre de adaptador vacío en --adapter.')
            if name == 'all':
                chosen.update(ADAPTER_NAMES)
                continue
            if name not in ADAPTER_NAMES:
                raise ValueError(
                    f'ERROR: adaptador desconocido {name!r} '
                    f'(admitidos: {", ".join(ADAPTER_NAMES)}, all).')
            chosen.add(name)
    return [name for name in ADAPTER_NAMES if name in chosen] or [DEFAULT_ADAPTER]


def render_agents_microsdd() -> bytes:
    lines = (
        '# MicroSDD: contrato agnóstico al agente',
        '',
        'MicroSDD es un micro arnés SDD (*Spec-Driven Development*) por proyecto, sin dependencias externas.',
        'Las reglas en Markdown guían al agente; la verificación real corre en `.microharness/sdd.py` y `.microharness/policy.py`.',
        '',
        '## Roles y fronteras',
        '',
        '- `lider`: coordina el flujo, escribe solo `docs/` y `spec/` (sin código ejecutable en ellos) y registra dictámenes/cierres.',
        '- `autor`: especifica y actualiza únicamente `spec/<slug>/{spec.json,requerimientos.md,plan.md,tareas.md}`.',
        '- `implementador`: edita código autorizado en el recibo RDD (`receipt.allowed_paths`) con cambios quirúrgicos (ODD).',
        '- `revisor`: inspecciona el diff y los AC de forma independiente y coteja el recibo vigente del líder.',
        '',
        '## Reglas operativas obligatorias',
        '',
        '1. Resuelve consultas con las lecturas pertinentes. Para estado usa `microsdd status`; reserva `doctor` para diagnóstico, estado parcial o desalineación.',
        '2. **Clarificar antes de actuar**: no apruebes ni implementes una spec con `requirements.open_questions` bloqueantes sin respuesta ni marcadores `[DUDA]`, `[POR CLARIFICAR]`, `[TBD]`.',
        '3. Antes de editar o ejecutar un comando en nombre de un rol, valida con `python .microharness/sdd.py guard --role <rol> --action <edit|write|shell> ...`.',
        '4. Usa el checkout actual o el indicado. Registra las restricciones de entrega en la spec. Solo confirma si el programador lo autoriza, con stage por rutas.',
        '5. Nunca modifiques `.microharness/memory.json` ni `.microharness/config.json` directamente ni deshabilites comprobaciones.',
        '6. Para un commit autorizado valida stage con `guard --diff --staged` y mensaje con `commit-check`. Omite cada comprobación manual únicamente si `microsdd status` confirma el hook efectivo correspondiente para este checkout y el commit los ejecutará.',
        '',
        '## CLI portable',
        '',
        '- Multiplataforma: `python .microharness/sdd.py <subcomando>` (Unix/macOS también `sh .microharness/python.sh .microharness/sdd.py ...`).',
        '- El responsable de la spec ejecuta `check <slug>` antes de pedir aprobación. Tras `approve <slug> spec`, lee los archivos de la fase y usa `handoff <slug>` para retomar. Con lease vigente el líder puede sellar y cerrar; el modo estricto exige terminal humana externa.',
        '- El líder ejecuta `check <slug> --run --compact`, entrega el recibo al revisor independiente, registra el dictamen con `review` y tramita `approve <slug> close`. Usa `retry` para registrar una pasada de corrección.',
        '- Utilidades: `detect`, `lint init [--dry-run|--apply]`, `doctor [--json]`, `guard`.',
        '',
    )
    return '\n'.join(lines).encode('utf-8')


def _render_pre_commit_hook() -> bytes:
    lines = (
        '#!/bin/sh',
        '# Hook pre-commit de MicroSDD: valida cambios staged con sdd.py guard --diff --staged.',
        'set -eu',
        'ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"',
        'exec sh "$ROOT/.microharness/python.sh" "$ROOT/.microharness/sdd.py" guard --diff --staged',
        '',
    )
    return '\n'.join(lines).encode('utf-8')


def _render_commit_msg_hook() -> bytes:
    lines = (
        '#!/bin/sh',
        '# Hook commit-msg de MicroSDD: valida la primera linea con sdd.py commit-check.',
        'set -eu',
        'ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"',
        'MSG_FILE="${1:?falta archivo de mensaje de commit}"',
        'SUBJECT="$(head -n 1 "$MSG_FILE" | tr -d \'\\r\')"',
        'case "$SUBJECT" in',
        '    Merge\\ *|Revert\\ \\"*|fixup!\\ *|squash!\\ *) exit 0 ;;',
        'esac',
        'exec sh "$ROOT/.microharness/python.sh" "$ROOT/.microharness/sdd.py" commit-check "$SUBJECT"',
        '',
    )
    return '\n'.join(lines).encode('utf-8')


def _git_config_get_hooks_path(target: Path) -> str | None:
    res = subprocess.run(
        ['git', '-C', str(target), 'config', '--local', '--get', 'core.hooksPath'],
        capture_output=True, text=True, errors='replace',
    )
    if res.returncode != 0:
        return None
    val = res.stdout.strip()
    return val or None


def _effective_hooks(target: Path) -> dict[str, bool]:
    expected = {'pre-commit': _render_pre_commit_hook(), 'commit-msg': _render_commit_msg_hook()}
    coverage = dict.fromkeys(expected, False)
    try:
        res = subprocess.run(['git', '-C', str(target), 'rev-parse', '--git-path', 'hooks'],
                             capture_output=True, text=True, errors='replace')
        if res.returncode != 0:
            return coverage
        directory = target / res.stdout.strip()
        for name, content in expected.items():
            hook = directory / name
            coverage[name] = (hook.is_file() and os.access(hook, os.X_OK) and hook.read_bytes() == content)
    except OSError:
        return coverage
    return coverage


def _git_config_set_hooks_path(target: Path, value: str) -> None:
    subprocess.run(
        ['git', '-C', str(target), 'config', '--local', 'core.hooksPath', value],
        check=True, capture_output=True, text=True, errors='replace',
    )


def _git_config_unset_hooks_path(target: Path) -> None:
    subprocess.run(
        ['git', '-C', str(target), 'config', '--local', '--unset-all', 'core.hooksPath'],
        capture_output=True, text=True, errors='replace',
    )


def version() -> str:
    try:
        return metadata.version('microsdd')
    except metadata.PackageNotFoundError:
        return 'dev'


def banner() -> str:
    return (f'{NAME} {version()}\n'
            'ALERTA: micro arnés por proyecto; no es un arnés global y no modifica ~/.claude.\n')


def _apply_agent_override_dict(runtime: dict[str, tuple[str, str]], raw: object) -> None:
    if not isinstance(raw, dict):
        return
    for role, entry in raw.items():
        if role not in runtime or not isinstance(entry, dict):
            continue
        cur_m, cur_e = runtime[role]
        if isinstance(entry.get('model'), str) and entry['model'].strip():
            cur_m = entry['model'].strip()
        if entry.get('effort') in EFFORTS:
            cur_e = entry['effort']
        runtime[role] = (cur_m, cur_e)


def target_agent_runtimes(target: Path) -> tuple[str, str, dict[str, tuple[str, str]]]:
    """(model, effort, {rol: (model, effort)}) desde config.json del destino o defaults."""
    path = Path(target) / '.microharness' / 'config.json'
    model, effort = DEFAULT_MODEL, DEFAULT_EFFORT
    profile_agents: dict = {}
    top_agents: dict = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as err:
            raise ValueError(f'.microharness/config.json: ilegible ({err})') from err
        if not isinstance(data, dict):
            raise ValueError('.microharness/config.json: debe ser un objeto JSON')
        profiles = {k: copy.deepcopy(v) for k, v in BUILTIN_PROFILES.items()}
        user_profiles = data.get('profiles')
        if isinstance(user_profiles, dict):
            for name, prof in user_profiles.items():
                if isinstance(name, str) and name.strip() and isinstance(prof, dict):
                    profiles[name.strip()] = prof
        pid = data.get('profile')
        if isinstance(pid, str) and pid.strip() and pid.strip() in profiles:
            chosen = profiles[pid.strip()]
            if isinstance(chosen, dict):
                if isinstance(chosen.get('model'), str) and chosen['model'].strip():
                    model = chosen['model'].strip()
                if chosen.get('effort') in EFFORTS:
                    effort = chosen['effort']
                if isinstance(chosen.get('agents'), dict):
                    profile_agents = chosen['agents']
        if isinstance(data.get('model'), str) and data['model'].strip():
            model = data['model'].strip()
        if data.get('effort') in EFFORTS:
            effort = data['effort']
        if isinstance(data.get('agents'), dict):
            top_agents = data['agents']
    agents = {role: (model, effort) for role in AGENT_NAMES}
    _apply_agent_override_dict(agents, profile_agents)
    _apply_agent_override_dict(agents, top_agents)
    return model, effort, agents


def target_runtime(target: Path) -> tuple[str, str]:
    """Modelo y esfuerzo efectivos desde config.json del destino (fuente de verdad) o defaults."""
    model, effort, _ = target_agent_runtimes(target)
    return model, effort


def _agent_role_from_rel(rel: str) -> str | None:
    if rel in AGENT_REL_PATHS:
        return Path(rel).stem
    return None


def payload_with_runtime(source: Path, rel: str, model: str, effort: str, *,
                         agent_runtimes: dict[str, tuple[str, str]] | None = None) -> bytes:
    raw = (source / rel).read_bytes()
    if rel == SETTINGS:
        data = json.loads(raw.decode('utf-8'))
        if data.get('model') == model and data.get('effortLevel') == effort:
            return raw
        data['model'] = model
        data['effortLevel'] = effort
        return dump_json(data)
    if rel in AGENT_REL_PATHS:
        role = _agent_role_from_rel(rel)
        role_model, role_effort = (
            agent_runtimes[role] if (agent_runtimes and role in agent_runtimes) else (model, effort)
        )
        text = raw.decode('utf-8')
        fields = parse_frontmatter(text)
        if fields.get('model') == role_model and fields.get('effort') == role_effort:
            return raw
        return apply_frontmatter_fields(text, {'model': role_model, 'effort': role_effort}).encode('utf-8')
    return raw


def filter_path(value: str, prefix: str, base_prefix: str) -> str:
    """Quita del PATH los directorios bin/Scripts del entorno aislado (uvx) cuando prefix != base_prefix."""
    if prefix == base_prefix:
        return value
    excluded = {os.path.normcase(os.path.normpath(os.path.join(prefix, d))) for d in ('bin', 'Scripts')}
    kept = [p for p in value.split(os.pathsep)
            if p and os.path.normcase(os.path.normpath(p)) not in excluded]
    return os.pathsep.join(kept)


def remediation(problem: str) -> str:
    lines = [f'ERROR: {problem}. MicroSDD requiere uv ejecutable en el PATH '
             '(el hook se ejecuta con "uv run" en forma exec).', 'Opciones:']
    if sys.platform == 'win32':
        lines += ['  - Se exige uv.exe: los shims .cmd/.bat no sirven en forma exec.',
                  '  - powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
                  '  - winget install astral-sh.uv']
    elif sys.platform == 'darwin':
        lines += ['  - brew install uv', '  - curl -LsSf https://astral.sh/uv/install.sh | sh']
    else:
        lines += ['  - curl -LsSf https://astral.sh/uv/install.sh | sh']
    return '\n'.join(lines)


def check_uv(uv: list[str] | None) -> str | None:
    if uv is None:
        search = filter_path(os.environ.get('PATH', ''), sys.prefix, sys.base_prefix)
        found = shutil.which('uv.exe' if sys.platform == 'win32' else 'uv', path=search)
        if not found:
            return remediation('no se encontró uv en el PATH')
        uv = [found]
    try:
        result = subprocess.run([*uv, '--version'], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as err:
        return remediation(f'uv no se pudo ejecutar ({err})')
    if result.returncode != 0:
        return remediation(f'uv --version falló (código {result.returncode})')
    return None


def same_path(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def check_target(target: Path, home: Path) -> str | None:
    if same_path(target, home):
        return 'ERROR: el destino es el directorio home; MicroSDD se instala por repositorio.'
    claude = home / '.claude'
    if any(same_path(p, claude) for p in (target, *target.resolve().parents)):
        return 'ERROR: el destino está bajo ~/.claude; MicroSDD no es un arnés global.'
    try:
        result = subprocess.run(['git', '-C', str(target), 'rev-parse', '--show-toplevel'],
                                capture_output=True, text=True, errors='replace')
    except OSError:
        return 'ERROR: git no está disponible en el PATH.'
    if result.returncode != 0:
        return f'ERROR: {target} no es un repositorio Git.'
    if not same_path(Path(result.stdout.strip()), target):
        return f'ERROR: el destino debe ser la raíz del repositorio ({result.stdout.strip()}).'
    return None


def _append_block_bytes(existing: bytes | None, block_lines: tuple[str, ...],
                        prefix_lines: list[str] | None = None) -> bytes:
    if existing is None:
        lines = list(prefix_lines or []) + list(block_lines)
        return ('\n'.join(lines) + '\n').encode('utf-8')
    eol = b'\r\n' if existing.count(b'\r\n') * 2 > existing.count(b'\n') else b'\n'
    block = eol.join(line.encode('utf-8') for line in block_lines) + eol
    if not existing:
        return block
    separator = eol if existing.endswith(b'\n') else eol + eol
    return existing + separator + block


def registry_block(existing: bytes | None, agents: bool) -> bytes:
    prefix = ['@AGENTS.md', ''] if agents else []
    return _append_block_bytes(existing, BLOCK, prefix)


def agents_registry_block(existing: bytes | None) -> bytes:
    return _append_block_bytes(existing, AGENTS_BLOCK)


def load_settings(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_bytes().decode('utf-8'))
    except ValueError as err:
        raise ValueError(f'{SETTINGS} no es JSON válido ({err})') from err
    if not isinstance(data, dict):
        raise ValueError(f'la raíz de {SETTINGS} no es un objeto')
    hooks = data.get('hooks', {})
    if not isinstance(hooks, dict):
        raise ValueError(f'«hooks» de {SETTINGS} no es un objeto')
    if not isinstance(hooks.get('PreToolUse', []), list):
        raise ValueError(f'«hooks.PreToolUse» de {SETTINGS} no es una lista')
    return data


def dump_json(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode('utf-8')


def load_settings_local(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except ValueError as err:
        raise ValueError(f"{SETTINGS_LOCAL} no es JSON válido ({err})") from err
    if not isinstance(data, dict):
        raise ValueError(f"la raíz de {SETTINGS_LOCAL} no es un objeto")
    return data


def merge_settings_local(current: dict | None) -> tuple[dict, list[str]]:
    new = {} if current is None else copy.deepcopy(current)
    added = []
    for key, value in SETTINGS_LOCAL_DEFAULTS.items():
        if key not in new:
            new[key] = copy.deepcopy(value)
            added.append(key)
    return new, added


def fingerprint(entry) -> str:
    return hashlib.sha256(json.dumps(entry, sort_keys=True).encode('utf-8')).hexdigest()


def metrics_hook_entry(event_name: str) -> dict:
    """Hook async para SubagentStop / SessionEnd (§1.3 microsdd)."""
    return {
        'hooks': [{
            'type': 'command',
            'command': 'uv',
            'args': [
                'run', '--no-project', '--quiet', '--python', '>=3.10',
                '${CLAUDE_PROJECT_DIR}/.microharness/metrics.py', 'hook', event_name,
            ],
            'async': True,
            'timeout': 60,
        }]
    }


def merge(current: dict, payload: dict, *, with_metrics: bool = False) -> tuple[dict, dict]:
    new = copy.deepcopy(current)
    keys = {}
    for key in MERGE_KEYS:
        if key not in new or (key == 'agent' and new[key] == payload[key]):
            keys[key] = {'previous_absent': True}
        elif new[key] != payload[key]:
            keys[key] = {'previous': new[key]}
        new[key] = payload[key]
    entry = payload['hooks']['PreToolUse'][0]
    pre = new.setdefault('hooks', {}).setdefault('PreToolUse', [])
    if entry not in pre:
        pre.append(copy.deepcopy(entry))
    metrics_hooks: dict[str, str] = {}
    if with_metrics:
        for event_name in METRICS_HOOK_EVENTS:
            hook_entry = metrics_hook_entry(event_name)
            bucket = new.setdefault('hooks', {}).setdefault(event_name, [])
            if hook_entry not in bucket:
                bucket.append(copy.deepcopy(hook_entry))
            metrics_hooks[event_name] = fingerprint(hook_entry)
    return new, {'keys': keys, 'hook': fingerprint(entry), 'metrics_hooks': metrics_hooks}


def unmerge(current: dict, record: dict) -> dict:
    new = copy.deepcopy(current)
    for key, info in record.get('keys', {}).items():
        if info.get('previous_absent'):
            new.pop(key, None)
        else:
            new[key] = info['previous']
    hooks = new.get('hooks')
    if record.get('hook') and isinstance(hooks, dict) and 'PreToolUse' in hooks:
        hooks['PreToolUse'] = [e for e in hooks['PreToolUse'] if fingerprint(e) != record['hook']]
        if not hooks['PreToolUse']:
            del hooks['PreToolUse']
    metrics_hooks = record.get('metrics_hooks') or {}
    if metrics_hooks and isinstance(hooks, dict):
        for event_name, fp in metrics_hooks.items():
            if event_name not in hooks:
                continue
            hooks[event_name] = [e for e in hooks[event_name] if fingerprint(e) != fp]
            if not hooks[event_name]:
                del hooks[event_name]
    if isinstance(hooks, dict) and not hooks:
        del new['hooks']
    return new


def ensure_gitignore_metrics(target: Path) -> bool:
    """Añade `.microharness/metrics/` a .gitignore si falta. Devuelve True si escribió."""
    path = target / '.gitignore'
    line = GITIGNORE_METRICS
    existing = path.read_text(encoding='utf-8') if path.is_file() else ''
    lines = existing.splitlines()
    if line in lines or any(x.strip() == line for x in lines):
        return False
    suffix = '' if not existing or existing.endswith('\n') else '\n'
    path.write_text(existing + suffix + line + '\n', encoding='utf-8')
    return True


def backup(path: Path) -> None:
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    shutil.copyfile(path, path.with_name(f'{path.name}.bak.{stamp}'))


def write_settings(path: Path, data: dict) -> None:
    if path.is_file():
        backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dump_json(data))


def read_record(target: Path) -> dict | None:
    path = target / INSTALL_RECORD
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_bytes().decode('utf-8'))
        if not isinstance(record, dict) or not isinstance(record.get('settings'), dict):
            raise ValueError('falta «settings»')
    except ValueError as err:
        raise ValueError(f'{INSTALL_RECORD} no es válido ({err})') from err
    return record


def write_record(target: Path, record: dict) -> None:
    path = target / INSTALL_RECORD
    data = dump_json(record)
    if not path.is_file() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _marked_md_record(label: str | None, content: bytes | None, before: bytes,
                      prev_info: dict | None) -> dict | None:
    if label == 'crear' and content is not None:
        return {'mode': 'created', 'text': content.decode('utf-8')}
    if label == 'anexar registro' and content is not None:
        return {'mode': 'appended', 'text': content[len(before):].decode('utf-8')}
    return prev_info


def install_record(actions, previous: dict | None, applied: dict, claude_before: bytes,
                   settings_local_added: list[str] | None = None,
                   with_metrics: bool = False,
                   *,
                   adapters: list[str] | None = None,
                   agents_before: bytes = b'',
                   git_hooks_info: dict | None = None) -> dict:
    selected = normalize_adapters(adapters)
    has_claude = 'claude-code' in selected
    labels = {dst: (label, content) for label, dst, _, content in actions}
    old = (previous or {}).get('settings', {})
    if has_claude:
        c_label, c_content = labels.get('CLAUDE.md', ('sin cambios', None))
        claude_md = _marked_md_record(c_label, c_content, claude_before, (previous or {}).get('claude_md'))
        prev_local = (previous or {}).get('settings_local') or {}
        local_label, _ = labels.get(SETTINGS_LOCAL, ('sin cambios', None))
        keys_added = list(prev_local.get('keys_added') or [])
        if local_label == 'crear':
            keys_added = list(SETTINGS_LOCAL_DEFAULTS.keys())
        elif local_label == 'fusionar':
            for key in (settings_local_added or []):
                if key not in keys_added:
                    keys_added.append(key)
        settings_local = {
            'created': bool(prev_local.get('created')) or local_label == 'crear',
            'keys_added': keys_added,
        }
        s_label = labels.get(SETTINGS, ('sin cambios', None))[0]
        settings = {
            'created': s_label == 'crear' or bool(old.get('created')),
            'enabled': True,
            'keys': {**applied['keys'], **old.get('keys', {})},
            'hook': applied['hook'],
        }
        if with_metrics or applied.get('metrics_hooks') or old.get('metrics_hooks'):
            settings['metrics_hooks'] = applied.get('metrics_hooks') or old.get('metrics_hooks') or {}
    else:
        claude_md = (previous or {}).get('claude_md')
        settings_local = (previous or {}).get('settings_local') or {'created': False, 'keys_added': []}
        settings = old if old else {'created': False, 'enabled': False, 'keys': {}, 'hook': None}
    record = {
        'schema_version': 1,
        'adapters': selected,
        'settings': settings,
        'settings_local': settings_local,
        'claude_md': claude_md,
        'with_metrics': bool(with_metrics or (previous or {}).get('with_metrics')),
    }
    if 'agents-md' in selected:
        a_label, a_content = labels.get(AGENTS_MD, ('sin cambios', None))
        record['agents_md'] = _marked_md_record(a_label, a_content, agents_before, (previous or {}).get('agents_md'))
    elif previous and 'agents_md' in previous:
        record['agents_md'] = previous['agents_md']
    if 'git-hooks' in selected and git_hooks_info is not None:
        record['git_hooks'] = git_hooks_info
    elif previous and 'git_hooks' in previous:
        record['git_hooks'] = previous['git_hooks']
    return record


def _plan_generated_file(actions: list, current: Path, dst: str, expected: bytes, force: bool) -> None:
    if not current.exists():
        actions.append(('crear', dst, None, expected))
    elif current.read_bytes() == expected:
        actions.append(('sin cambios', dst, None, None))
    else:
        actions.append(('actualizar' if force else 'conflicto', dst, None, expected if force else None))


def plan(source: Path, target: Path, force: bool,
         with_metrics: bool = False,
         adapters: list[str] | None = None) -> list[tuple[str, str, Path | None, bytes | None]]:
    selected = normalize_adapters(adapters)
    has_claude = 'claude-code' in selected
    actions = []
    model, effort, agent_runtimes = target_agent_runtimes(target)
    items = (list(CLAUDE_MANIFEST.items()) if has_claude else []) + list(CORE_MANIFEST.items())
    if with_metrics:
        items += list(METRICS_MANIFEST.items())
    for src, dst in items:
        data = payload_with_runtime(source, src, model, effort, agent_runtimes=agent_runtimes)
        current = target / dst
        if dst == SETTINGS:
            if not current.is_file():
                if with_metrics:
                    merged, _ = merge({}, json.loads(data.decode('utf-8')), with_metrics=True)
                    actions.append(('crear', dst, None, dump_json(merged)))
                elif data != (source / src).read_bytes():
                    actions.append(('crear', dst, None, data))
                else:
                    actions.append(('crear', dst, source / src, None))
            else:
                existing = load_settings(current)
                merged, _ = merge(existing or {}, json.loads(data.decode('utf-8')),
                                  with_metrics=with_metrics)
                if merged == existing:
                    actions.append(('sin cambios', dst, None, None))
                else:
                    actions.append(('fusionar', dst, None, dump_json(merged)))
            continue
        if dst in AGENT_REL_PATHS and current.is_file() and not force:
            # Alinea model/effort solo si el cuerpo del agente coincide con el payload.
            if current.read_bytes() == data:
                actions.append(('sin cambios', dst, None, None))
            else:
                current_text = current.read_text(encoding='utf-8')
                source_text = data.decode('utf-8')
                cur_match = FRONTMATTER_RE.match(current_text)
                src_match = FRONTMATTER_RE.match(source_text)
                if (cur_match and src_match
                        and current_text[cur_match.end():] == source_text[src_match.end():]):
                    role = _agent_role_from_rel(dst)
                    role_model, role_effort = agent_runtimes.get(role, (model, effort))
                    updated = apply_frontmatter_fields(
                        current_text, {'model': role_model, 'effort': role_effort}
                    ).encode('utf-8')
                    actions.append(('sin cambios', dst, None, None) if updated == current.read_bytes()
                                   else ('fusionar', dst, None, updated))
                else:
                    actions.append(('conflicto', dst, source / src, None))
        elif not current.exists():
            actions.append(('crear', dst, None, data) if data != (source / src).read_bytes()
                           else ('crear', dst, source / src, None))
        elif current.read_bytes() == data:
            actions.append(('sin cambios', dst, None, None))
        else:
            actions.append(('actualizar' if force else 'conflicto', dst,
                            None if force else source / src, data if force else None))
    if has_claude:
        claude = target / 'CLAUDE.md'
        has_agents = (target / AGENTS_MD).is_file() or ('agents-md' in selected)
        if not claude.exists():
            actions.append(('crear', 'CLAUDE.md', None, registry_block(None, has_agents)))
        elif BEGIN.encode('utf-8') in claude.read_bytes():
            actions.append(('sin cambios', 'CLAUDE.md', None, None))
        else:
            actions.append(('anexar registro', 'CLAUDE.md', None, registry_block(claude.read_bytes(), False)))
        local = target / SETTINGS_LOCAL
        current_local = load_settings_local(local)
        merged_local, added_local = merge_settings_local(current_local)
        if current_local is None:
            actions.append(('crear', SETTINGS_LOCAL, None, dump_json(merged_local)))
        elif added_local:
            actions.append(('fusionar', SETTINGS_LOCAL, None, dump_json(merged_local)))
        else:
            actions.append(('sin cambios', SETTINGS_LOCAL, None, None))
    if 'agents-md' in selected:
        _plan_generated_file(actions, target / AGENTS_MICROSDD, AGENTS_MICROSDD, render_agents_microsdd(), force)
        agents_path = target / AGENTS_MD
        if not agents_path.exists():
            actions.append(('crear', AGENTS_MD, None, agents_registry_block(None)))
        elif BEGIN.encode('utf-8') in agents_path.read_bytes():
            actions.append(('sin cambios', AGENTS_MD, None, None))
        else:
            actions.append(('anexar registro', AGENTS_MD, None, agents_registry_block(agents_path.read_bytes())))
    if 'git-hooks' in selected:
        _plan_generated_file(actions, target / GIT_HOOK_PRE_COMMIT, GIT_HOOK_PRE_COMMIT,
                             _render_pre_commit_hook(), force)
        _plan_generated_file(actions, target / GIT_HOOK_COMMIT_MSG, GIT_HOOK_COMMIT_MSG,
                             _render_commit_msg_hook(), force)
    return actions


def install(source: Path, target: Path, *, uv: list[str] | None, home: Path,
            force: bool = False, dry_run: bool = False, with_metrics: bool = False,
            adapters: list[str] | None = None) -> int:
    reconfigure = getattr(sys.stdout, 'reconfigure', None)
    if reconfigure:
        reconfigure(errors='replace')
    print(banner())
    try:
        selected = normalize_adapters(adapters)
    except ValueError as err:
        print(err)
        return 1
    has_claude = 'claude-code' in selected
    target = Path(target)
    error = check_target(target, Path(home))
    if error:
        print(error)
        return 1
    target = target.resolve()
    if has_claude:
        error = check_uv(uv)
        if error:
            print(error)
            return 1
    status_proc = subprocess.run(['git', '--no-optional-locks', '-C', str(target), 'status', '--porcelain'],
                                 capture_output=True, text=True, errors='replace')
    if status_proc.stdout.strip():
        print('ADVERTENCIA: el árbol de trabajo tiene cambios sin confirmar; se continúa.')
    source = Path(source)
    if with_metrics:
        missing = [src for src in METRICS_MANIFEST if not (source / src).is_file()]
        if missing:
            print('ERROR: --with-metrics requiere ' + ', '.join(missing) + '; no se escribió nada.')
            return 1
    try:
        actions = plan(source, target, force, with_metrics=with_metrics, adapters=selected)
        previous = read_record(target)
    except ValueError as err:
        print(f'ERROR: {err}; no se escribió nada.')
        return 1
    print('Adaptadores: ' + ', '.join(selected))
    print('Plan:')
    for label, dst, _, _ in actions:
        print(f'  [{label}] {dst}')
    if with_metrics:
        print('  [opción] --with-metrics: metrics.py, pricing.json, hooks SubagentStop/SessionEnd')
    conflicts = [dst for label, dst, _, _ in actions if label == 'conflicto']
    if conflicts:
        print('ERROR: archivos propios modificados (conflicto); no se escribió nada. '
              'Usa --force para sobrescribir solo archivos propios del arnés.')
        return 1
    if dry_run:
        print('Simulación (--dry-run): no se escribió nada.')
        return 0
    if has_claude:
        model, effort = target_runtime(target)
        _, applied = merge(load_settings(target / SETTINGS) or {},
                           json.loads(payload_with_runtime(source, SETTINGS, model, effort)),
                           with_metrics=with_metrics)
        _local_data = load_settings_local(target / SETTINGS_LOCAL)
        _, local_added = merge_settings_local(_local_data)
    else:
        applied = {'keys': {}, 'hook': None, 'metrics_hooks': {}}
        local_added = []
    claude = target / 'CLAUDE.md'
    claude_before = claude.read_bytes() if claude.is_file() else b''
    agents_path = target / AGENTS_MD
    agents_before = agents_path.read_bytes() if agents_path.is_file() else b''
    exec_targets = ('.microharness/sdd.py', '.microharness/metrics.py', GIT_HOOK_PRE_COMMIT, GIT_HOOK_COMMIT_MSG)
    for label, dst, src, content in actions:
        if label == 'sin cambios':
            continue
        path = target / dst
        path.parent.mkdir(parents=True, exist_ok=True)
        if label == 'fusionar':
            backup(path)
        if content is not None:
            path.write_bytes(content)
        else:
            shutil.copyfile(src, path)
        if dst in exec_targets and os.name != 'nt':
            path.chmod(path.stat().st_mode | 0o111)
    if with_metrics:
        ensure_gitignore_metrics(target)
    git_hooks_info: dict | None = None
    if 'git-hooks' in selected:
        prev_gh = (previous or {}).get('git_hooks') or {}
        current_hp = _git_config_get_hooks_path(target)
        if current_hp is None or current_hp == GIT_HOOKS_DIR:
            _git_config_set_hooks_path(target, GIT_HOOKS_DIR)
            git_hooks_info = {
                'managed': True,
                'enabled': True,
                'previous_hooks_path': prev_gh.get('previous_hooks_path'),
            }
        elif force:
            _git_config_set_hooks_path(target, GIT_HOOKS_DIR)
            git_hooks_info = {
                'managed': True,
                'enabled': True,
                'previous_hooks_path': current_hp,
            }
        else:
            print(
                f"AVISO: core.hooksPath ya apunta a '{current_hp}'; no se sobrescribió. "
                f'Encadena {GIT_HOOK_PRE_COMMIT} y {GIT_HOOK_COMMIT_MSG} o usa --force.'
            )
            git_hooks_info = {
                'managed': False,
                'enabled': False,
                'previous_hooks_path': current_hp,
            }
    write_record(target, install_record(
        actions, previous, applied, claude_before,
        settings_local_added=local_added,
        with_metrics=with_metrics,
        adapters=selected,
        agents_before=agents_before,
        git_hooks_info=git_hooks_info,
    ))
    init = subprocess.run([sys.executable, '.microharness/sdd.py', 'init'], cwd=target, capture_output=True)
    if init.returncode != 0:
        print(f'ERROR: .microharness/sdd.py init falló (código {init.returncode}).')
        return 1
    for line in init.stdout.decode('utf-8', errors='replace').splitlines():
        if line.startswith('AVISO:'):
            print(line)
    if has_claude:
        smoke = subprocess.run([sys.executable, '.claude/hooks/pretool.py'], cwd=target, capture_output=True,
                               input=b'{"agent_type": "revisor", "tool_name": "Edit", "tool_input": {}}')
        if b'deny' not in smoke.stdout or b'solo lectura' not in smoke.stdout:
            print('ERROR: el smoke test del hook no produjo "deny" por "solo lectura"; '
                  'revisa .claude/hooks/pretool.py.')
            return 1
        print('Smoke test del hook: revisor + Edit -> deny (correcto).')
        if (target / LEGACY_SETTINGS).is_file():
            print(f'AVISO: {LEGACY_SETTINGS} es obsoleto (Claude Code no lo lee) y {SETTINGS} ya se fusionó; '
                  'bórralo o quítalo con microsdd uninstall.')
    else:
        smoke = subprocess.run(
            [sys.executable, '.microharness/sdd.py', 'guard', '--role', 'revisor', '--action', 'edit', '--path', 'a.py'],
            cwd=target, capture_output=True,
        )
        if smoke.returncode == 0 or b'solo lectura' not in (smoke.stderr + smoke.stdout):
            print('ERROR: el smoke test de guard no bloqueó revisor + edit por "solo lectura"; '
                  'revisa .microharness/policy.py.')
            return 1
        print('Smoke test de guard: revisor + edit -> deny (correcto).')
    written_local = any(label != 'sin cambios' and dst == SETTINGS_LOCAL for label, dst, _, _ in actions)
    files = ([dst for label, dst, _, _ in actions if not (dst == SETTINGS_LOCAL and label == 'sin cambios')]
             + [f for f in INIT_FILES if (target / f).is_file()]
             + [INSTALL_RECORD])
    if written_local:
        print(f'AVISO: {SETTINGS_LOCAL} es local (suele ignorarse en git); se incluyó en git add si se escribió.')
    print('Próximos pasos:')
    print('  git add ' + ' '.join(files))
    print('  claude' if has_claude else '  python .microharness/sdd.py doctor')
    return 0


def toggle(source: Path, target: Path, enable: bool) -> int:
    target = Path(target)
    path = target / SETTINGS
    try:
        record = read_record(target)
        current = load_settings(path)
    except ValueError as err:
        print(f'ERROR: {err}; no se escribió nada.')
        return 1
    if record is None:
        print(f'ERROR: no existe {INSTALL_RECORD}; instala primero con microsdd install. No se escribió nada.')
        return 1
    installed_adapters = record.get('adapters') or [DEFAULT_ADAPTER]
    has_claude = 'claude-code' in installed_adapters
    state = dict(record['settings'])
    if has_claude:
        if enable:
            model, effort = target_runtime(target)
            payload = json.loads(payload_with_runtime(Path(source), SETTINGS, model, effort))
            with_metrics = bool((record or {}).get('with_metrics'))
            new, applied = merge(current or {}, payload, with_metrics=with_metrics)
            state = {**state, 'enabled': True, 'keys': {**applied['keys'], **state.get('keys', {})},
                     'hook': applied['hook']}
            if applied.get('metrics_hooks'):
                state['metrics_hooks'] = applied['metrics_hooks']
        else:
            new = None if current is None else unmerge(current, state)
            state = {**state, 'enabled': False, 'keys': {}, 'hook': None}
        if new is not None and new != current:
            write_settings(path, new)
    updated_record = {**record, 'settings': state}
    gh_info = dict(record.get('git_hooks') or {})
    if 'git-hooks' in installed_adapters and gh_info.get('managed'):
        prev_hp = gh_info.get('previous_hooks_path')
        if enable:
            _git_config_set_hooks_path(target, GIT_HOOKS_DIR)
            gh_info['enabled'] = True
        else:
            if prev_hp:
                _git_config_set_hooks_path(target, prev_hp)
            elif _git_config_get_hooks_path(target) == GIT_HOOKS_DIR:
                _git_config_unset_hooks_path(target)
            gh_info['enabled'] = False
        updated_record['git_hooks'] = gh_info
    write_record(target, updated_record)
    word = 'activado' if enable else 'desactivado'
    if has_claude:
        print(f'MicroSDD {word} en {SETTINGS}; reinicia la sesión de Claude Code.')
    else:
        print(f'MicroSDD {word} (adaptadores: {", ".join(installed_adapters)}).')
    return 0


def status(source: Path, target: Path) -> int:
    target = Path(target)
    try:
        current = load_settings(target / SETTINGS) or {}
    except ValueError as err:
        print(f'ERROR: {err}.')
        return 1
    record: dict | None = None
    try:
        record = read_record(target)
    except ValueError:
        record = None
    installed_adapters = (record.get('adapters') if record else None) or []
    has_agents_md = (target / AGENTS_MICROSDD).is_file()
    has_git_hooks = (target / GIT_HOOK_PRE_COMMIT).is_file()
    coverage = _effective_hooks(target) if 'git-hooks' in installed_adapters or has_git_hooks else None
    claude_mode = ('claude-code' in installed_adapters) or not (has_agents_md or has_git_hooks or installed_adapters)
    if claude_mode:
        entry = json.loads((Path(source) / SETTINGS).read_bytes())['hooks']['PreToolUse'][0]
        agent = current.get('agent') == 'lider'
        hook = entry in current.get('hooks', {}).get('PreToolUse', [])
        print('estado: ' + ('activo' if agent and hook else 'parcial' if agent or hook else 'inactivo'))
        for key in MERGE_KEYS:
            print(f'{key}: {json.dumps(current.get(key), ensure_ascii=False)}')
        print('hook PreToolUse: ' + ('presente' if hook else 'ausente'))
    else:
        agents_ok = (not ('agents-md' in installed_adapters or has_agents_md)) or (
            has_agents_md and (target / AGENTS_MD).is_file()
            and BEGIN.encode('utf-8') in (target / AGENTS_MD).read_bytes()
        )
        gh_ok = coverage is None or all(coverage.values())
        all_ok = agents_ok and gh_ok
        any_ok = (has_agents_md if ('agents-md' in installed_adapters or has_agents_md) else False) or (
            has_git_hooks if ('git-hooks' in installed_adapters or has_git_hooks) else False
        )
        print('estado: ' + ('activo' if all_ok else 'parcial' if any_ok else 'inactivo'))
    if installed_adapters and installed_adapters != [DEFAULT_ADAPTER]:
        print('adapters: ' + ', '.join(installed_adapters))
        if 'agents-md' in installed_adapters or has_agents_md:
            am_ok = has_agents_md and (target / AGENTS_MD).is_file() and (
                BEGIN.encode('utf-8') in (target / AGENTS_MD).read_bytes()
            )
            print('agents-md: ' + ('activo' if am_ok else 'parcial' if has_agents_md else 'inactivo'))
        if 'git-hooks' in installed_adapters or has_git_hooks:
            hooks_path = _git_config_get_hooks_path(target) if (target / '.git').exists() else None
            gh_state = (
                'activo' if coverage and all(coverage.values())
                else 'parcial' if has_git_hooks
                else 'inactivo'
            )
            print(f'git-hooks: {gh_state} (core.hooksPath={hooks_path or "unset"})')
    for name, active in (coverage or {}).items():
        print(f'hook {name}: ' + ('efectivo' if active else 'sin cobertura MicroSDD'))
    return 0


def restore_marked_md(target: Path, rel: str, info: dict | None) -> None:
    path = target / rel
    if not path.is_file():
        return
    data = path.read_bytes()
    text = (info or {}).get('text', '').encode('utf-8')
    if info and info.get('mode') == 'created' and data == text:
        path.unlink()
        print(f'  [eliminar] {rel}')
    elif text and data.endswith(text):
        path.write_bytes(data[:-len(text)])
        print(f'  [restaurar] {rel}')
    elif BEGIN.encode('utf-8') in data:
        start = data.index(BEGIN.encode('utf-8'))
        end = data.find(END.encode('utf-8'), start)
        if end < 0:
            print(f'AVISO: {rel} tiene {BEGIN} sin {END}; no se modificó.')
            return
        rest = data[end + len(END):]
        for eol in (b'\r\n', b'\n'):
            if rest.startswith(eol):
                rest = rest[len(eol):]
                break
        path.write_bytes(data[:start] + rest)
        print(f'AVISO: {rel} cambió tras la instalación; solo se quitó el bloque de registro. Revísalo.')


def restore_claude_md(target: Path, info: dict | None) -> None:
    restore_marked_md(target, 'CLAUDE.md', info)


def uninstall(source: Path, target: Path, force: bool = False) -> int:
    target = Path(target)
    settings = target / SETTINGS
    try:
        record = read_record(target)
        current = load_settings(settings)
    except ValueError as err:
        print(f'ERROR: {err}; no se escribió nada.')
        return 1
    if record is None:
        print(f'ERROR: no existe {INSTALL_RECORD}; no se sabe qué instaló MicroSDD. No se escribió nada.')
        return 1
    try:
        u_model, u_effort, u_agents = target_agent_runtimes(target)
    except ValueError:
        u_model, u_effort, u_agents = DEFAULT_MODEL, DEFAULT_EFFORT, None
    installed_adapters = record.get('adapters') or [DEFAULT_ADAPTER]
    has_claude = ('claude-code' in installed_adapters) or bool((record.get('settings') or {}).get('hook'))
    items = (list(CLAUDE_MANIFEST.items()) if has_claude else []) + list(CORE_MANIFEST.items())
    own, conflicts = [], []
    for src, dst in items:
        path = target / dst
        if dst == SETTINGS or not path.is_file():
            continue
        own.append((dst, path))
        raw_bytes = (Path(source) / src).read_bytes()
        aligned_bytes = payload_with_runtime(
            Path(source), src, u_model, u_effort, agent_runtimes=u_agents)
        cur_bytes = path.read_bytes()
        if cur_bytes not in (raw_bytes, aligned_bytes):
            conflicts.append(dst)
    generated_checks: list[tuple[str, bytes]] = []
    if 'agents-md' in installed_adapters or (target / AGENTS_MICROSDD).is_file():
        generated_checks.append((AGENTS_MICROSDD, render_agents_microsdd()))
    if 'git-hooks' in installed_adapters or (target / GIT_HOOK_PRE_COMMIT).is_file():
        generated_checks.append((GIT_HOOK_PRE_COMMIT, _render_pre_commit_hook()))
        generated_checks.append((GIT_HOOK_COMMIT_MSG, _render_commit_msg_hook()))
    for dst, expected in generated_checks:
        path = target / dst
        if not path.is_file():
            continue
        own.append((dst, path))
        if path.read_bytes() != expected:
            conflicts.append(dst)
    for dst in conflicts:
        print(f'  [conflicto] {dst}')
    if conflicts and not force:
        print('ERROR: archivos propios modificados (conflicto); no se escribió nada. '
              'Usa --force para eliminarlos igualmente.')
        return 1
    state = record['settings']
    if has_claude and current is not None:
        new = unmerge(current, state) if state.get('enabled') else current
        if state.get('created') and not new:
            settings.unlink()
            print(f'  [eliminar] {SETTINGS}')
        elif new != current:
            write_settings(settings, new)
            print(f'  [restaurar] {SETTINGS}')
    for dst, path in own:
        path.unlink()
        print(f'  [eliminar] {dst}')
    hooks_dir = target / GIT_HOOKS_DIR
    if hooks_dir.is_dir():
        try:
            hooks_dir.rmdir()
        except OSError:
            pass
    if record.get('with_metrics'):
        for dst in METRICS_MANIFEST.values():
            path = target / dst
            if path.is_file():
                path.unlink()
                print(f'  [eliminar] {dst}')
    if has_claude:
        legacy = target / LEGACY_SETTINGS
        if legacy.is_file():
            legacy.unlink()
            print(f'  [eliminar] {LEGACY_SETTINGS}')
        local_info = record.get('settings_local') or {}
        local_path = target / SETTINGS_LOCAL
        if local_path.is_file() and local_info:
            try:
                before = load_settings_local(local_path) or {}
            except ValueError:
                before = None
            if before is not None:
                after = dict(before)
                for key in local_info.get('keys_added', []):
                    after.pop(key, None)
                if not after and local_info.get('created'):
                    local_path.unlink()
                    print(f'  [eliminar] {SETTINGS_LOCAL}')
                elif after != before:
                    local_path.write_bytes(dump_json(after))
                    print(f'  [restaurar] {SETTINGS_LOCAL}')
        restore_claude_md(target, record.get('claude_md'))
    if 'agents-md' in installed_adapters or record.get('agents_md'):
        restore_marked_md(target, AGENTS_MD, record.get('agents_md'))
    gh_info = record.get('git_hooks') or {}
    if gh_info.get('managed'):
        prev_hp = gh_info.get('previous_hooks_path')
        if prev_hp:
            _git_config_set_hooks_path(target, prev_hp)
        elif _git_config_get_hooks_path(target) == GIT_HOOKS_DIR:
            _git_config_unset_hooks_path(target)
    (target / INSTALL_RECORD).unlink()
    print(f'  [eliminar] {INSTALL_RECORD}')
    print('MicroSDD desinstalado; se conservan docs/, spec/ y .microharness/memory.json. Revisa git status.')
    return 0


def human_gate(command: str) -> str | None:
    detected_env = detect_agent_env()
    if detected_env is not None or sys.stdin is None or not sys.stdin.isatty():
        env_detail = f' ({detected_env} definido)' if detected_env else ' (CLAUDECODE definido o stdin sin TTY)'
        return (f'ERROR: microsdd {command} solo lo ejecuta el humano en una terminal interactiva, fuera de '
                f'Claude Code o sesión de agente{env_detail}; no se escribió nada.')
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='microsdd', description=f'{NAME}: instalador por proyecto.')
    sub = parser.add_subparsers(dest='command', required=True)
    target_help = 'Raíz del repositorio destino (por defecto: actual).'
    cmd = sub.add_parser('install', help='Instala MicroSDD en la raíz de un repositorio Git.')
    cmd.add_argument('--target', default='.', help=target_help)
    cmd.add_argument('--dry-run', action='store_true', help='Muestra el plan sin escribir.')
    cmd.add_argument('--force', action='store_true', help='Sobrescribe solo archivos propios del arnés.')
    cmd.add_argument('--with-metrics', action='store_true',
                     help='Instala metrics.py, pricing.json y hooks SubagentStop/SessionEnd (async).')
    cmd.add_argument('--adapter', action='append', dest='adapters',
                     help='Adaptador(es): claude-code (defecto), agents-md, git-hooks o all.')
    cmd = sub.add_parser('uninstall', help=f'Quita MicroSDD según {INSTALL_RECORD} (solo el humano).')
    cmd.add_argument('--target', default='.', help=target_help)
    cmd.add_argument('--force', action='store_true', help='Elimina también archivos propios modificados.')
    for name, text in (('on', f'Reaplica MicroSDD en {SETTINGS} (solo el humano).'),
                       ('off', f'Retira MicroSDD de {SETTINGS} (solo el humano).'),
                       ('status', f'Informa si MicroSDD está activo, inactivo o parcial en {SETTINGS}.')):
        sub.add_parser(name, help=text).add_argument('--target', default='.', help=target_help)
    wt = sub.add_parser('worktree', help='Sincroniza arnés y docs hacia un git worktree (solo el humano).')
    wt_sub = wt.add_subparsers(dest='worktree_command', required=True)
    sync = wt_sub.add_parser('sync', help='Copia lanzadores, sdd.py y docs/ al worktree.')
    sync.add_argument('ruta', help='Raíz del worktree destino.')
    sync.add_argument('--source', default='.', help='Checkout origen con .microharness/ y docs/.')
    sync.add_argument('--with-memory', action='store_true',
                      help='Copia .microharness/memory.json del origen (copia; nunca symlink).')
    args = parser.parse_args(argv)
    if args.command == 'install':
        return install(PAYLOAD, Path(args.target), uv=None, home=Path.home(),
                       force=args.force, dry_run=args.dry_run, with_metrics=args.with_metrics,
                       adapters=args.adapters)
    if args.command == 'worktree':
        if args.worktree_command != 'sync':
            parser.error('subcomando worktree no reconocido')
        error = human_gate('worktree sync')
        if error:
            print(error)
            return 1
        return worktree_sync(Path(args.source), Path(args.ruta), with_memory=args.with_memory)
    if args.command != 'status':
        error = human_gate(args.command)
        if error:
            print(error)
            return 1
    target = Path(args.target).resolve()
    if args.command == 'status':
        return status(PAYLOAD, target)
    if args.command == 'uninstall':
        return uninstall(PAYLOAD, target, force=args.force)
    return toggle(PAYLOAD, target, args.command == 'on')
