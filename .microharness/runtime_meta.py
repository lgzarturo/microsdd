"""Metadatos de runtime, perfiles integrados y frontmatter YAML compartidos por sdd.py e installer.py."""
from __future__ import annotations

import os
import re

AGENT_NAMES = ('lider', 'autor', 'implementador', 'revisor')
ADAPTER_NAMES = ('claude-code', 'agents-md', 'git-hooks')
DEFAULT_ADAPTER = 'claude-code'
AGENT_ENV_VARS = (
    'CLAUDECODE',
    'CODEX_CLI',
    'CODEX_SANDBOX',
    'GEMINI_CLI',
    'CURSOR_AGENT',
    'OPENCODE',
    'WINDSURF_AGENT',
    'MICROSDD_AGENT_SESSION',
)
DEFAULT_MODEL = 'claude-opus-5-5'  # perfil default probado; catálogo activo abajo
DEFAULT_EFFORT = 'medium'
DEFAULT_PROFILE_ID = 'opus-5-5-medium'
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
PROFILE_STATUSES = ('probado', 'experimental')

# Solo opus-5-5-medium está verificado en la práctica (eval-esfuerzo.md no ejecutado).
# Catálogo alineado con los modelos activos de Claude (noviembre 2026):
# Fable 5.2 (default high), Opus 5.5 (default medium), Sonnet 5.5 (default high), Haiku 5.5 (default medium).
BUILTIN_PROFILES = {
    DEFAULT_PROFILE_ID: {
        'status': 'probado',
        'model': DEFAULT_MODEL,
        'effort': DEFAULT_EFFORT,
    },
    'opus-5-5-high': {
        'status': 'experimental',
        'model': 'claude-opus-5-5',
        'effort': 'high',
    },
    'fable-5-2-high': {
        'status': 'experimental',
        'model': 'claude-fable-5-2',
        'effort': 'high',
    },
    'sonnet-5-5-high': {
        'status': 'experimental',
        'model': 'claude-sonnet-5-5',
        'effort': 'high',
    },
    'sonnet-5-5-medium': {
        'status': 'experimental',
        'model': 'claude-sonnet-5-5',
        'effort': 'medium',
    },
    'haiku-5-5-medium': {
        'status': 'experimental',
        'model': 'claude-haiku-5-5',
        'effort': 'medium',
    },
    'hybrid-opus-sonnet': {
        'status': 'experimental',
        'model': 'claude-opus-5-5',
        'effort': 'medium',
        'agents': {
            'implementador': {'model': 'claude-sonnet-5-5', 'effort': 'high'},
            'revisor': {'model': 'claude-opus-5-5', 'effort': 'high'},
        },
    },
    'hybrid-fable-opus': {
        'status': 'experimental',
        'model': 'claude-opus-5-5',
        'effort': 'medium',
        'agents': {
            'autor': {'model': 'claude-fable-5-2', 'effort': 'high'},
            'revisor': {'model': 'claude-fable-5-2', 'effort': 'high'},
        },
    },
}

FRONTMATTER_RE = re.compile(r'\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)', re.DOTALL)


def clone_profile(prof: dict) -> dict:
    cloned = {k: v for k, v in prof.items() if k != 'agents'}
    if 'agents' in prof:
        cloned['agents'] = {role: dict(ov) for role, ov in prof['agents'].items()}
    return cloned


def parse_frontmatter(text: str) -> dict[str, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line[0].isspace() or line.lstrip().startswith('#'):
            continue
        if ':' not in line:
            continue
        key, _, value = line.partition(':')
        fields[key.strip()] = value.strip()
    return fields


def unquote_yaml_scalar(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def apply_frontmatter_fields(text: str, updates: dict[str, str]) -> str:
    """Actualiza o inserta claves de frontmatter YAML mínimo (una línea por clave)."""
    match = FRONTMATTER_RE.match(text)
    if match:
        body = text[match.end():]
        lines = match.group(1).splitlines()
    else:
        body = text
        lines = []
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        if ':' in line and not line[0].isspace():
            key = line.partition(':')[0].strip()
            if key in updates:
                new_lines.append(f'{key}: {updates[key]}')
                seen.add(key)
                continue
        new_lines.append(line)
    for key, value in updates.items():
        if key not in seen:
            new_lines.append(f'{key}: {value}')
    return '---\n' + '\n'.join(new_lines) + '\n---\n' + body


def detect_agent_env(env: dict[str, str] | None = None) -> str | None:
    """Devuelve la primera variable de sesión de agente presente en env, o None."""
    target_env = os.environ if env is None else env
    for var in AGENT_ENV_VARS:
        if var in target_env:
            return var
    return None
