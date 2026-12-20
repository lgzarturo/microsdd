#!/usr/bin/env python3
"""MicroSDD: validaciones locales sin dependencias. No ejecuta Claude ni autentica al humano."""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
MEMORY = ROOT / '.microharness' / 'memory.json'
DOCS = ('AGENT.md', 'arquitectura.md', 'convenciones.md', 'especificaciones.md')
# Nombres antiguos (compatibilidad): init avisa y no duplica ni mueve archivos del usuario.
LEGACY_DOCS = {'convenciones.md': 'convensiones.md', 'especificaciones.md': 'specificaciones.md'}
TASK_FILES = ('spec.json', 'requerimientos.md', 'plan.md', 'tareas.md')
STATES = ('pendiente', 'proceso', 'terminado')
SLUG_RE = re.compile(r'^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$')
COMMIT_RE = re.compile(r'^(feat|fix|docs|test|refactor|perf|chore)(\([a-z0-9][a-z0-9-]*\))?(!)?: [^\n]{1,72}$')
__version__ = '1.10.0'
SUBJECT_RE = re.compile(r'^([a-z]+)(\([^)]*\))?(!)?: ')
FINAL_TAG_RE = re.compile(r'^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')
RELEASE_VERSION_RE = re.compile(r'^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-rc\.[1-9][0-9]*)?$')
LOCK_TIMEOUT = 10.0
DEFAULT_ODD_MAX_RETRIES = 3
DEFAULT_ODD_REWRITE_PERCENT = 80
DEFAULT_RDD_MAX_FILES = 20
DEFAULT_RDD_MAX_LINES = 500
DEFAULT_REVERIFY_ON_CLOSE = False
DEFAULT_VERIFICATION_TTL_S = 900
DEFAULT_DETERMINISTIC_ENV = True
DETERMINISTIC_ENV_VARS = {'PYTHONHASHSEED': '0', 'TZ': 'UTC', 'NO_COLOR': '1'}
UNRESOLVED_SPEC_MARKERS = ('[DUDA]', '[SUPUESTO SIN CONFIRMAR]', '[POR CLARIFICAR]', '[TBD]')
OPEN_QUESTION_KEYS = frozenset({'id', 'question', 'blocking', 'answer', 'resolved_by'})


def _inline_runtime_meta_fallback():
    """Fallback si sdd.py se ejecuta aislado sin runtime_meta.py hermano."""
    frontmatter_re = re.compile(r'\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)', re.DOTALL)
    profiles = {
        'opus-5-5-medium': {'status': 'probado', 'model': 'claude-opus-5-5', 'effort': 'medium'},
        'opus-5-5-high': {'status': 'experimental', 'model': 'claude-opus-5-5', 'effort': 'high'},
        'fable-5-2-high': {'status': 'experimental', 'model': 'claude-fable-5-2', 'effort': 'high'},
        'sonnet-5-5-high': {'status': 'experimental', 'model': 'claude-sonnet-5-5', 'effort': 'high'},
        'sonnet-5-5-medium': {'status': 'experimental', 'model': 'claude-sonnet-5-5', 'effort': 'medium'},
        'haiku-5-5-medium': {'status': 'experimental', 'model': 'claude-haiku-5-5', 'effort': 'medium'},
        'hybrid-opus-sonnet': {
            'status': 'experimental', 'model': 'claude-opus-5-5', 'effort': 'medium',
            'agents': {
                'implementador': {'model': 'claude-sonnet-5-5', 'effort': 'high'},
                'revisor': {'model': 'claude-opus-5-5', 'effort': 'high'},
            },
        },
        'hybrid-fable-opus': {
            'status': 'experimental', 'model': 'claude-opus-5-5', 'effort': 'medium',
            'agents': {
                'autor': {'model': 'claude-fable-5-2', 'effort': 'high'},
                'revisor': {'model': 'claude-fable-5-2', 'effort': 'high'},
            },
        },
    }

    def clone_profile(prof: dict) -> dict:
        cloned = {k: v for k, v in prof.items() if k != 'agents'}
        if 'agents' in prof:
            cloned['agents'] = {role: dict(ov) for role, ov in prof['agents'].items()}
        return cloned

    def parse_fm(text: str) -> dict[str, str]:
        m = frontmatter_re.match(text)
        if not m:
            return {}
        out: dict[str, str] = {}
        for line in m.group(1).splitlines():
            if not line.strip() or line[0].isspace() or line.lstrip().startswith('#') or ':' not in line:
                continue
            k, _, v = line.partition(':')
            out[k.strip()] = v.strip()
        return out

    def unquote(val: str) -> str:
        return val[1:-1] if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"') else val

    def apply_fm(text: str, updates: dict[str, str]) -> str:
        m = frontmatter_re.match(text)
        body, lines = (text[m.end():], m.group(1).splitlines()) if m else (text, [])
        seen, new_lines = set(), []
        for line in lines:
            if ':' in line and not line[0].isspace():
                k = line.partition(':')[0].strip()
                if k in updates:
                    new_lines.append(f'{k}: {updates[k]}')
                    seen.add(k)
                    continue
            new_lines.append(line)
        for k, v in updates.items():
            if k not in seen:
                new_lines.append(f'{k}: {v}')
        return '---\n' + '\n'.join(new_lines) + '\n---\n' + body

    def detect_agent(env=None):
        target_env = os.environ if env is None else env
        for var in ('CLAUDECODE', 'CODEX_CLI', 'CODEX_SANDBOX', 'GEMINI_CLI',
                    'CURSOR_AGENT', 'OPENCODE', 'WINDSURF_AGENT', 'MICROSDD_AGENT_SESSION'):
            if var in target_env:
                return var
        return None

    return type('runtime_meta_fallback', (), {
        'AGENT_NAMES': ('lider', 'autor', 'implementador', 'revisor'),
        'ADAPTER_NAMES': ('claude-code', 'agents-md', 'git-hooks'),
        'DEFAULT_ADAPTER': 'claude-code',
        'AGENT_ENV_VARS': (
            'CLAUDECODE', 'CODEX_CLI', 'CODEX_SANDBOX', 'GEMINI_CLI',
            'CURSOR_AGENT', 'OPENCODE', 'WINDSURF_AGENT', 'MICROSDD_AGENT_SESSION',
        ),
        'DEFAULT_MODEL': 'claude-opus-5-5',
        'DEFAULT_EFFORT': 'medium',
        'DEFAULT_PROFILE_ID': 'opus-5-5-medium',
        'EFFORTS': ('low', 'medium', 'high', 'xhigh', 'max'),
        'PROFILE_STATUSES': ('probado', 'experimental'),
        'BUILTIN_PROFILES': profiles,
        'FRONTMATTER_RE': frontmatter_re,
        'clone_profile': staticmethod(clone_profile),
        'parse_frontmatter': staticmethod(parse_fm),
        'unquote_yaml_scalar': staticmethod(unquote),
        'apply_frontmatter_fields': staticmethod(apply_fm),
        'detect_agent_env': staticmethod(detect_agent),
    })()


def _load_runtime_meta_mod():
    path = Path(__file__).resolve().parent / 'runtime_meta.py'
    if not path.is_file():
        return _inline_runtime_meta_fallback()
    spec = importlib.util.spec_from_file_location('_microsdd_runtime_meta', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'No se pudo cargar {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_rmeta = _load_runtime_meta_mod()
DEFAULT_MODEL = _rmeta.DEFAULT_MODEL
DEFAULT_EFFORT = _rmeta.DEFAULT_EFFORT
DEFAULT_PROFILE_ID = _rmeta.DEFAULT_PROFILE_ID
EFFORTS = _rmeta.EFFORTS
PROFILE_STATUSES = _rmeta.PROFILE_STATUSES
BUILTIN_PROFILES = _rmeta.BUILTIN_PROFILES
AGENT_NAMES = _rmeta.AGENT_NAMES
ADAPTER_NAMES = getattr(_rmeta, 'ADAPTER_NAMES', ('claude-code', 'agents-md', 'git-hooks'))
DEFAULT_ADAPTER = getattr(_rmeta, 'DEFAULT_ADAPTER', 'claude-code')
AGENT_ENV_VARS = getattr(_rmeta, 'AGENT_ENV_VARS', ('CLAUDECODE',))
detect_agent_env = _rmeta.detect_agent_env
FRONTMATTER_RE = _rmeta.FRONTMATTER_RE
_clone_profile = _rmeta.clone_profile
parse_frontmatter = _rmeta.parse_frontmatter
_unquote_yaml_scalar = _rmeta.unquote_yaml_scalar
apply_frontmatter_fields = _rmeta.apply_frontmatter_fields
SKILL_FRONTMATTER_KEYS = frozenset({
    'name', 'description', 'argument-hint', 'disable-model-invocation',
    'user-invocable', 'allowed-tools', 'model', 'effort', 'context', 'agent', 'hooks',
})
SKILL_BOOL_KEYS = frozenset({'disable-model-invocation', 'user-invocable'})
SKILL_CONTEXTS = ('fork', 'inline')
SKILL_REF_RE = re.compile(r'references/[A-Za-z0-9._/-]+')
NOTE_EVIDENCE_MAX_AGE_S = 1800
NOTE_REF_RE = re.compile(r'^@note:([a-zA-Z0-9_-]+)$')
NOTE_IN_CMD_RE = re.compile(r'@note:[a-zA-Z0-9_-]+')
NOTE_PHASES = ('spec', 'close', 'seal', 'seal-reduce', 'allow-test', 'odd-retry', 'rewrite-core')
_LOCK_DEPTH = 0
CORE_SHRINK_MAX_NET = 100
CORE_PATHS = ('.microharness/sdd.py', '.microharness/policy.py', '.claude/hooks/pretool.py')
RELEASE_PATH_EXACT = frozenset({
    'CHANGELOG.md', 'pyproject.toml', 'assets/proceso-versionado.md', '.microharness/sdd.py',
})
# Resúmenes de runners: unittest (pases reales), pytest, bun y Maven.
UNITTEST_RAN_RE = re.compile(r'^Ran (\d+) tests? in', re.M)
# \r? tolera resúmenes capturados en Windows (CRLF); ver unittest_counts.
UNITTEST_OK_RE = re.compile(r'^OK(?: \((.*)\))?\r?$', re.M)
UNITTEST_NOT_PASSED_RE = re.compile(r'(?:skipped|expected failures)=(\d+)')
TEST_COUNT_RES = (
    re.compile(r'\b(\d+) passed\b'),
    re.compile(r'^[ \t]*(\d+) pass\b', re.M),
    re.compile(r'Tests run: (\d+)'),
)
GO_OK_RE = re.compile(r'^ok[ \t]+\S+', re.M)
DOCS_TABLE_TEMPLATE = (
    '# {title}\n\n'
    '| Regla | Capa | Función |\n'
    '| --- | --- | --- |\n'
    '| Recibo de check --run antes de review APROBADO | verificacion | record_verification / review |\n'
    '| Pases reales (unittest sin solo skipped) | estatico | tests_ran / unittest_counts |\n'
    '| Encogimiento del núcleo > 100 líneas netas | estatico | core_shrink_errors |\n'
    '| Tope RDD por diff de alcance | estatico | rdd_diff_line_errors |\n'
    '| Versión mezclada con cambio de función | estatico | version_mix_errors |\n'
    '| docs/ sin placeholder | estatico | docs_placeholder_errors |\n'
)
CORRECTION_ROUTES = (
    ('verificación', 'verificacion', 'review', 'check --run'),
    ('recibo de verificación', 'verificacion', 'review', 'check --run'),
    ('pases reales', 'estatico', 'tests_ran', 'check --run'),
    ('al menos', 'verificacion', 'tests_ran', 'check --run'),
    ('Encogimiento del núcleo', 'estatico', 'core_shrink_errors',
     'note --fact … --for-task <slug> --for-phase rewrite-core'),
    ('rdd_max_lines', 'estatico', 'rdd_diff_line_errors',
     'editar .microharness/config.json (humano)'),
    ('líneas añadidas de alcance', 'estatico', 'rdd_diff_line_errors',
     'editar .microharness/config.json (humano)'),
    ('__version__', 'estatico', 'version_mix_errors', 'separar release del cambio de función'),
    ('placeholder', 'estatico', 'docs_placeholder_errors', 'rellenar docs/ con tabla regla|capa|función'),
    ('Pendiente de inspección', 'estatico', 'docs_placeholder_errors',
     'rellenar docs/ con tabla regla|capa|función'),
    ('Duda bloqueante', 'humano', 'open_questions_errors',
     'clarificar con el humano y registrar answer en spec.json + note --decision'),
    ('dudas o supuestos sin resolver', 'estatico', 'open_questions_errors',
     'clarificar con el humano y eliminar marcadores de duda'),
    ('Higiene diff', 'estatico', 'diff_hygiene_errors',
     'resolver conflictos/secretos/binarios antes de check'),
    ('Comando de validación fuera de la lista blanca', 'estatico', 'validation_config_errors',
     'allow-test-command o usar prefijo admitido'),
)


def _inline_validation_fallback():
    """Fallback mínimo si sdd.py se ejecuta aislado sin validation.py hermano."""
    return type('validation_fallback', (), {
        'QUALITY_COMMANDS': (),
        'EXTRA_TEST_COMMANDS': (),
        'FITNESS_GENERIC_EXTS': (),
        'parse_extra_test_counts': staticmethod(lambda _out: []),
        'validation_config_errors': staticmethod(lambda _s, _a, _fn: []),
        'diff_hygiene_errors': staticmethod(lambda _r, _c, _p, _fn: []),
        'measure_generic_lines': staticmethod(lambda _d: 0),
        'count_assertions_non_python': staticmethod(lambda _t, _r: None),
    })()


def _load_validation_mod():
    path = Path(__file__).resolve().parent / 'validation.py'
    if not path.is_file():
        return _inline_validation_fallback()
    spec = importlib.util.spec_from_file_location('_microsdd_validation', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'No se pudo cargar {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_val = _load_validation_mod()


def _inline_detect_fallback():
    """Fallback mínimo si sdd.py se ejecuta aislado sin project_detect.py hermano."""
    empty = {
        'schema_version': 1, 'stacks': [], 'has_typescript': False,
        'existing_configs': {}, 'available_tools': {}, 'style': {},
        'suggested_testing_commands': [], 'suggested_validation_checks': [],
    }
    return type('detect_fallback', (), {
        'detect_project': staticmethod(lambda _r: dict(empty)),
        'plan_lint_init': staticmethod(lambda _r, _p, stacks_filter=None: {
            'entries': [], 'install_hints': [], 'suggested_validation_checks': [],
        }),
        'apply_lint_init': staticmethod(lambda _r, _pl: []),
    })()


def _load_detect_mod():
    path = Path(__file__).resolve().parent / 'project_detect.py'
    if not path.is_file():
        return _inline_detect_fallback()
    spec = importlib.util.spec_from_file_location('_microsdd_detect', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'No se pudo cargar {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_detect = _load_detect_mod()


def _load_policy_mod():
    path = Path(__file__).resolve().parent / 'policy.py'
    if not path.is_file():
        raise RuntimeError(f'No se pudo cargar {path}')
    spec = importlib.util.spec_from_file_location('_microsdd_policy', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'No se pudo cargar {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# Lista blanca de prefijos de argv para testing.commands y mutation.command (comparación exacta de tokens).
TEST_COMMANDS = (
    ('python', '-m', 'unittest'), ('python3', '-m', 'unittest'), ('python', '-m', 'pytest'),
    ('python3', '-m', 'pytest'), ('pytest',), ('npm', 'test'), ('pnpm', 'test'), ('yarn', 'test'),
    ('bun', 'test'), ('go', 'test'), ('cargo', 'test'), ('mvn', 'test'), ('./mvnw', 'test'),
    ('gradle', 'test'), ('./gradlew', 'test'), ('mutmut', 'run'),
) + tuple(_val.EXTRA_TEST_COMMANDS)
# Campos vigilados de cada tarea abierta en HEAD y tipos de evento nuevo que justifican su cambio.
INTEGRITY_FIELDS = (
    (('approvals', 'spec'), ('aprobación_spec',)),
    (('approvals', 'close'), ('aprobación_close', 'aprobación_spec')),
    (('witness',), ('aprobación_close',)),
    (('sealed_tests',), ('sellado_tests',)),
    (('sealed_assertions',), ('sellado_tests',)),
    (('review',), ('revisión', 'aprobación_spec')),
    (('review_fingerprint',), ('revisión', 'aprobación_spec')),
    (('review_base',), ('revisión', 'aprobación_spec')),
    (('verification',), ('verificación', 'aprobación_spec')),
    (('iterations',), ('revisión', 'aprobación_spec')),
    (('odd_retries',), ('reintento_odd', 'reintentos_agotados', 'aprobación_spec')),
    (('receipt',), ('aprobación_spec',)),
)
FITNESS_DEFAULTS = {'max_params': 4, 'max_complexity': 10, 'max_lines': 250}
FITNESS_TEST_PATTERNS = (
    '**/test_*.py', '**/*_test.py', '**/conftest.py', 'tests/**',
    '**/*.test.*', '**/*.spec.*', '**/*_test.go', '**/*Test.kt', '**/*Test.java', '**/*Test.php',
)
FITNESS_MEASURE_LIMITS = {'líneas': 'max_lines', 'parámetros': 'max_params', 'complejidad': 'max_complexity'}
# Nodos que suman 1 a la complejidad; por nombre porque ast.match_case no existe antes de Python 3.10.
FITNESS_BRANCH_NODES = ('If', 'IfExp', 'For', 'AsyncFor', 'While', 'ExceptHandler', 'match_case')
FITNESS_ANALYSIS_ERRORS = (OSError, SyntaxError, ValueError, RecursionError, MemoryError)
SYMBOL_TEST_FILES = frozenset({'conftest.py'})
SYMBOL_TEST_DIRS = frozenset({'tests', 'test'})
SYMBOL_NOISE_DIRS = frozenset({
    '__pycache__', 'node_modules', 'venv', 'env', 'site-packages', 'build', 'dist',
})
EMPTY_MEMORY = {
    'schema_version': 1,
    'project': {'observations': [], 'decisions': [], 'progress': [], 'discoveries': []},
    'tasks': {},
}

try:
    import metrics as _metrics_mod
except ImportError:
    _metrics_mod = None


def emit(event: str, **fields) -> None:
    """Emite telemetría si `.microharness/metrics.py` está instalado; no-op si falta."""
    if _metrics_mod is None:
        return
    try:
        _metrics_mod.emit(event, **fields)
    except Exception:
        return


def _example_sdd_command(suffix: str) -> str:
    if os.name == 'nt':
        return f'python .microharness\\sdd.py {suffix}'
    return f'sh .microharness/python.sh .microharness/sdd.py {suffix}'


def dump(path: Path, data: dict) -> None:
    # Escritura atómica: temporal en el mismo directorio, fsync y os.replace.
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f'.{path.name}.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            mode = stat.S_IMODE(path.stat().st_mode)
        else:
            umask = os.umask(0)
            os.umask(umask)
            mode = 0o666 & ~umask
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    if os.name != 'nt':
        with contextlib.suppress(OSError):
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


@contextlib.contextmanager
def memory_lock():
    # Lock exclusivo y reentrante sobre <directorio de MEMORY>/memory.lock para las mutaciones de memoria.
    global _LOCK_DEPTH
    if _LOCK_DEPTH > 0:
        _LOCK_DEPTH += 1
        try:
            yield
        finally:
            _LOCK_DEPTH -= 1
        return
    lock = MEMORY.parent / 'memory.lock'
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, 'a+b') as handle:
        if os.name == 'nt':
            # msvcrt.locking bloquea el byte 0: el archivo debe tener al menos un byte.
            handle.seek(0, os.SEEK_END)
            if handle.tell() < 1:
                handle.write(b'\0')
                handle.flush()
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                if os.name == 'nt':
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise ValueError(f'No se pudo obtener {lock} en {LOCK_TIMEOUT:g} s: otro proceso de sdd.py '
                                     'está modificando la memoria; reintenta.')
                time.sleep(0.05)
        _LOCK_DEPTH = 1
        try:
            yield
        finally:
            _LOCK_DEPTH = 0
            if os.name == 'nt':
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def task_dir(slug: str) -> Path:
    if not SLUG_RE.fullmatch(slug):
        raise ValueError('Slug inválido: usa minúsculas, números y guiones; empieza con letra.')
    return ROOT / 'spec' / slug


def task_files(slug: str) -> tuple[Path, dict, dict]:
    path = task_dir(slug)
    return path, load(path / 'spec.json'), load(MEMORY)


def _positive_int(data: dict, key: str, lo: int, hi: int) -> None:
    if key not in data:
        return
    val = data[key]
    if type(val) is not int or isinstance(val, bool) or not lo <= val <= hi:
        raise ValueError(f'.microharness/config.json: {key} debe ser un entero entre {lo} y {hi}')


def _validate_agent_overrides(raw: object, tag: str) -> dict[str, dict[str, str]]:
    if not isinstance(raw, dict):
        raise ValueError(f'{tag} debe ser un objeto por rol ({", ".join(AGENT_NAMES)})')
    unknown_roles = sorted(set(raw) - set(AGENT_NAMES))
    if unknown_roles:
        raise ValueError(f'{tag}: roles no admitidos: {", ".join(unknown_roles)}')
    normalized: dict[str, dict[str, str]] = {}
    for role, entry in raw.items():
        rtag = f'{tag}.{role}'
        if not isinstance(entry, dict) or not entry:
            raise ValueError(f'{rtag} debe ser un objeto con model y/o effort')
        unknown_keys = sorted(set(entry) - {'model', 'effort'})
        if unknown_keys:
            raise ValueError(f'{rtag}: claves no admitidas: {", ".join(unknown_keys)}')
        out: dict[str, str] = {}
        if 'model' in entry:
            model = entry['model']
            if not (isinstance(model, str) and model.strip()):
                raise ValueError(f'{rtag}: model debe ser una cadena no vacía')
            out['model'] = model.strip()
        if 'effort' in entry:
            effort = entry['effort']
            if effort not in EFFORTS:
                raise ValueError(f'{rtag}: effort debe ser uno de: {", ".join(EFFORTS)}')
            out['effort'] = effort
        normalized[role] = out
    return normalized


def _validate_profile_entry(name: str, prof: object) -> dict:
    tag = f'.microharness/config.json: profiles.{name}'
    if not isinstance(prof, dict):
        raise ValueError(f'{tag} debe ser un objeto')
    unknown = sorted(set(prof) - {'status', 'model', 'effort', 'agents'})
    if unknown:
        raise ValueError(f'{tag}: claves no admitidas: {", ".join(unknown)}')
    status = prof.get('status')
    if status not in PROFILE_STATUSES:
        raise ValueError(f'{tag}: status debe ser uno de: {", ".join(PROFILE_STATUSES)}')
    model = prof.get('model')
    if not (isinstance(model, str) and model.strip()):
        raise ValueError(f'{tag}: model debe ser una cadena no vacía')
    effort = prof.get('effort')
    if effort not in EFFORTS:
        raise ValueError(f'{tag}: effort debe ser uno de: {", ".join(EFFORTS)}')
    entry = {'status': status, 'model': model.strip(), 'effort': effort}
    if 'agents' in prof:
        entry['agents'] = _validate_agent_overrides(prof['agents'], f'{tag}.agents')
    return entry


def _effective_agent_runtime(base_model: str, base_effort: str,
                             *override_layers: dict[str, dict[str, str]] | None) -> dict[str, dict[str, str]]:
    runtime = {role: {'model': base_model, 'effort': base_effort} for role in AGENT_NAMES}
    for layer in override_layers:
        if not layer:
            continue
        for role, ov in layer.items():
            if role not in runtime:
                continue
            if 'model' in ov:
                runtime[role]['model'] = ov['model']
            if 'effort' in ov:
                runtime[role]['effort'] = ov['effort']
    return runtime


def profile_status_for(model: str, effort: str, profiles: dict,
                       agent_runtime: dict[str, dict[str, str]] | None = None) -> str:
    effective = agent_runtime if agent_runtime is not None else _effective_agent_runtime(model, effort)
    for prof in profiles.values():
        if prof.get('status') != 'probado':
            continue
        if prof.get('model') != model or prof.get('effort') != effort:
            continue
        expected = _effective_agent_runtime(prof['model'], prof['effort'], prof.get('agents'))
        if effective == expected:
            return 'probado'
    return 'experimental'


def config() -> dict:
    # Configuración humana opcional junto a memory.json; fuente de verdad de model/effort y overrides por rol.
    path = MEMORY.parent / 'config.json'
    cfg = {
        'model': DEFAULT_MODEL,
        'effort': DEFAULT_EFFORT,
        'profile': DEFAULT_PROFILE_ID,
        'profiles': {k: _clone_profile(v) for k, v in BUILTIN_PROFILES.items()},
        'profile_status': 'probado',
        'agents': {},
        'agent_runtime': _effective_agent_runtime(DEFAULT_MODEL, DEFAULT_EFFORT),
        'agent_may_approve': True,
        'odd_max_retries': DEFAULT_ODD_MAX_RETRIES,
        'odd_rewrite_percent': DEFAULT_ODD_REWRITE_PERCENT,
        'rdd_max_files': DEFAULT_RDD_MAX_FILES,
        'rdd_max_lines': DEFAULT_RDD_MAX_LINES,
        'reverify_on_close': DEFAULT_REVERIFY_ON_CLOSE,
        'verification_ttl_s': DEFAULT_VERIFICATION_TTL_S,
        'deterministic_env': DEFAULT_DETERMINISTIC_ENV,
    }
    data: dict = {}
    top_agents: dict[str, dict[str, str]] = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as e:
            raise ValueError(f'.microharness/config.json: JSON inválido ({e})') from None
        if not isinstance(data, dict):
            raise ValueError('.microharness/config.json: debe ser un objeto JSON')
        allowed = {
            'model', 'effort', 'profile', 'profiles', 'agents', 'adapters', 'agent_may_approve',
            'odd_max_retries', 'odd_rewrite_percent', 'rdd_max_files', 'rdd_max_lines',
            'reverify_on_close', 'verification_ttl_s', 'deterministic_env', 'metrics',
        }
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValueError(f'.microharness/config.json: claves no admitidas: {", ".join(unknown)}')
        if 'model' in data and not (isinstance(data['model'], str) and data['model'].strip()):
            raise ValueError('.microharness/config.json: model debe ser una cadena no vacía')
        if 'effort' in data and data['effort'] not in EFFORTS:
            raise ValueError(f'.microharness/config.json: effort debe ser uno de: {", ".join(EFFORTS)}')
        if 'profile' in data and not (isinstance(data['profile'], str) and data['profile'].strip()):
            raise ValueError('.microharness/config.json: profile debe ser una cadena no vacía')
        if 'agents' in data:
            top_agents = _validate_agent_overrides(data['agents'], '.microharness/config.json: agents')
        if 'adapters' in data:
            raw_adapters = data['adapters']
            if not isinstance(raw_adapters, list) or not raw_adapters:
                raise ValueError('.microharness/config.json: adapters debe ser una lista no vacía')
            seen_adapters: set[str] = set()
            for item in raw_adapters:
                if not isinstance(item, str) or item not in ADAPTER_NAMES:
                    raise ValueError(
                        f'.microharness/config.json: adaptador inválido {item!r} '
                        f'(admitidos: {", ".join(ADAPTER_NAMES)})')
                if item in seen_adapters:
                    raise ValueError(f'.microharness/config.json: adaptador duplicado: {item}')
                seen_adapters.add(item)
            cfg['adapters'] = list(raw_adapters)
        if 'agent_may_approve' in data and not isinstance(data['agent_may_approve'], bool):
            raise ValueError('.microharness/config.json: agent_may_approve debe ser un booleano')
        if 'reverify_on_close' in data and not isinstance(data['reverify_on_close'], bool):
            raise ValueError('.microharness/config.json: reverify_on_close debe ser un booleano')
        if 'deterministic_env' in data and not isinstance(data['deterministic_env'], bool):
            raise ValueError('.microharness/config.json: deterministic_env debe ser un booleano')
        if 'metrics' in data:
            if not isinstance(data['metrics'], dict):
                raise ValueError('.microharness/config.json: metrics debe ser un objeto')
            metrics_allowed = {'local_dir', 'privacy'}
            metrics_unknown = sorted(set(data['metrics']) - metrics_allowed)
            if metrics_unknown:
                raise ValueError(
                    f'.microharness/config.json: metrics claves no admitidas: {", ".join(metrics_unknown)}')
            if 'local_dir' in data['metrics'] and not isinstance(data['metrics']['local_dir'], bool):
                raise ValueError('.microharness/config.json: metrics.local_dir debe ser un booleano')
            if 'privacy' in data['metrics'] and data['metrics']['privacy'] not in ('standard', 'strict'):
                raise ValueError('.microharness/config.json: metrics.privacy debe ser standard|strict')
        _positive_int(data, 'odd_max_retries', 1, 10)
        _positive_int(data, 'odd_rewrite_percent', 50, 100)
        _positive_int(data, 'rdd_max_files', 1, 200)
        _positive_int(data, 'rdd_max_lines', 1, 10000)
        _positive_int(data, 'verification_ttl_s', 0, 86400)
        if 'profiles' in data:
            if not isinstance(data['profiles'], dict) or not data['profiles']:
                raise ValueError('.microharness/config.json: profiles debe ser un objeto no vacío')
            merged = {k: _clone_profile(v) for k, v in BUILTIN_PROFILES.items()}
            for name, prof in data['profiles'].items():
                if not (isinstance(name, str) and name.strip()):
                    raise ValueError('.microharness/config.json: nombre de profile inválido')
                merged[name.strip()] = _validate_profile_entry(name.strip(), prof)
            cfg['profiles'] = merged
        for key in ('agent_may_approve', 'odd_max_retries', 'odd_rewrite_percent',
                    'rdd_max_files', 'rdd_max_lines', 'reverify_on_close', 'verification_ttl_s',
                    'deterministic_env', 'metrics'):
            if key in data:
                cfg[key] = data[key]
    profiles = cfg['profiles']
    pid = data['profile'].strip() if 'profile' in data else DEFAULT_PROFILE_ID
    if pid not in profiles:
        raise ValueError(f'.microharness/config.json: profile {pid!r} no existe en profiles '
                         f'(disponibles: {", ".join(sorted(profiles))})')
    chosen = profiles[pid]
    cfg['profile'] = pid
    if 'model' in data:
        cfg['model'] = data['model'].strip()
    else:
        cfg['model'] = chosen['model']
    if 'effort' in data:
        cfg['effort'] = data['effort']
    else:
        cfg['effort'] = chosen['effort']
    profile_agents = chosen.get('agents') or {}
    merged_overrides: dict[str, dict[str, str]] = {}
    for role in AGENT_NAMES:
        ov: dict[str, str] = {}
        if role in profile_agents:
            ov.update(profile_agents[role])
        if role in top_agents:
            ov.update(top_agents[role])
        if ov:
            merged_overrides[role] = ov
    cfg['agents'] = merged_overrides
    cfg['agent_runtime'] = _effective_agent_runtime(cfg['model'], cfg['effort'], profile_agents, top_agents)
    cfg['profile_status'] = profile_status_for(cfg['model'], cfg['effort'], profiles, cfg['agent_runtime'])
    return cfg


def runtime_alignment_errors(cfg: dict | None = None) -> list[str]:
    """Compara config (fuente de verdad) con settings.json y frontmatter de agentes.

    Si el árbol no tiene arnés runtime (ni settings ni agentes), no reporta errores:
    típico en raíces temporales de prueba. Con arnés parcial o completo, exige alineación.
    """
    cfg = config() if cfg is None else cfg
    expected_model = cfg['model']
    expected_effort = cfg['effort']
    agent_runtime = cfg.get('agent_runtime') or _effective_agent_runtime(expected_model, expected_effort)
    settings_path = ROOT / '.claude' / 'settings.json'
    agent_paths = {name: ROOT / '.claude' / 'agents' / f'{name}.md' for name in AGENT_NAMES}
    if not settings_path.is_file() and not any(p.is_file() for p in agent_paths.values()):
        return []
    errors: list[str] = []
    if settings_path.is_file():
        try:
            settings = json.loads(settings_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as err:
            errors.append(f'Alineación runtime: .claude/settings.json ilegible ({err})')
        else:
            if not isinstance(settings, dict):
                errors.append('Alineación runtime: .claude/settings.json debe ser un objeto')
            else:
                if settings.get('model') != expected_model:
                    errors.append(
                        f"Alineación runtime: .claude/settings.json model={settings.get('model')!r} "
                        f'(esperado {expected_model!r} desde .microharness/config.json)')
                if settings.get('effortLevel') != expected_effort:
                    errors.append(
                        f"Alineación runtime: .claude/settings.json effortLevel={settings.get('effortLevel')!r} "
                        f'(esperado {expected_effort!r} desde .microharness/config.json)')
    else:
        errors.append('Alineación runtime: falta .claude/settings.json')
    for name, path in agent_paths.items():
        if not path.is_file():
            errors.append(f'Alineación runtime: falta .claude/agents/{name}.md')
            continue
        try:
            fields = parse_frontmatter(path.read_text(encoding='utf-8'))
        except OSError as err:
            errors.append(f'Alineación runtime: .claude/agents/{name}.md ilegible ({err})')
            continue
        role_model = agent_runtime[name]['model']
        role_effort = agent_runtime[name]['effort']
        if fields.get('model') != role_model:
            errors.append(
                f"Alineación runtime: .claude/agents/{name}.md model={fields.get('model')!r} "
                f'(esperado {role_model!r} desde .microharness/config.json)')
        if fields.get('effort') != role_effort:
            errors.append(
                f"Alineación runtime: .claude/agents/{name}.md effort={fields.get('effort')!r} "
                f'(esperado {role_effort!r} desde .microharness/config.json)')
    return errors


def discover_skills() -> list[dict]:
    """Inspecciona .claude/skills/*/SKILL.md (solo lectura) para doctor y diagnóstico."""
    skills_dir = ROOT / '.claude' / 'skills'
    if not skills_dir.is_dir():
        return []
    found: list[dict] = []
    for entry in sorted(skills_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith(('.', '__')):
            continue
        skill_md = entry / 'SKILL.md'
        if not skill_md.is_file():
            found.append({'dir': entry.name, 'present': False})
            continue
        try:
            text = skill_md.read_text(encoding='utf-8')
        except OSError:
            found.append({'dir': entry.name, 'present': False})
            continue
        fields = parse_frontmatter(text)
        found.append({
            'dir': entry.name,
            'present': True,
            'name': _unquote_yaml_scalar(fields.get('name', '')),
            'description': _unquote_yaml_scalar(fields.get('description', '')),
            'argument_hint': _unquote_yaml_scalar(fields.get('argument-hint', '')) or None,
            'disable_model_invocation': fields.get('disable-model-invocation', '').lower() == 'true',
            'model': _unquote_yaml_scalar(fields.get('model', '')) or None,
            'effort': _unquote_yaml_scalar(fields.get('effort', '')) or None,
            'context': _unquote_yaml_scalar(fields.get('context', '')) or None,
            'agent': _unquote_yaml_scalar(fields.get('agent', '')) or None,
        })
    return found


def skill_validation_errors() -> list[str]:
    """Valida contrato estructural y compatibilidad fail-closed de .claude/skills/*/SKILL.md."""
    skills_dir = ROOT / '.claude' / 'skills'
    if not skills_dir.is_dir():
        return []
    errors: list[str] = []
    for entry in sorted(skills_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith(('.', '__')):
            continue
        slug = entry.name
        tag = f'Skill {slug}'
        if not slug.isascii() or not SLUG_RE.fullmatch(slug):
            errors.append(f'{tag}: nombre de directorio inválido (usa slug ASCII minúsculas y guiones)')
        skill_md = entry / 'SKILL.md'
        if not skill_md.is_file():
            errors.append(f'{tag}: falta .claude/skills/{slug}/SKILL.md')
            continue
        try:
            text = skill_md.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError) as err:
            errors.append(f'{tag}: SKILL.md ilegible ({err})')
            continue
        match = FRONTMATTER_RE.match(text)
        if not match:
            errors.append(f'{tag}: falta frontmatter YAML (--- ... ---) en SKILL.md')
            continue
        fields = parse_frontmatter(text)
        unknown = sorted(set(fields) - SKILL_FRONTMATTER_KEYS)
        if unknown:
            errors.append(f'{tag}: claves de frontmatter no admitidas: {", ".join(unknown)}')
        name = _unquote_yaml_scalar(fields.get('name', '')).strip()
        if not name:
            errors.append(f'{tag}: falta clave name en frontmatter')
        elif name != slug:
            errors.append(f'{tag}: name={name!r} debe coincidir con el directorio {slug!r}')
        desc = _unquote_yaml_scalar(fields.get('description', '')).strip()
        if not desc:
            errors.append(f'{tag}: falta clave description no vacía en frontmatter')
        for bkey in SKILL_BOOL_KEYS:
            if bkey in fields and fields[bkey].strip().lower() not in ('true', 'false'):
                errors.append(f'{tag}: {bkey} debe ser true o false')
        if 'effort' in fields:
            eff = _unquote_yaml_scalar(fields['effort']).strip()
            if eff not in EFFORTS:
                errors.append(f'{tag}: effort={eff!r} inválido; usa uno de: {", ".join(EFFORTS)}')
        if 'model' in fields and not _unquote_yaml_scalar(fields['model']).strip():
            errors.append(f'{tag}: model no puede estar vacío')
        if 'context' in fields:
            ctx = _unquote_yaml_scalar(fields['context']).strip()
            if ctx not in SKILL_CONTEXTS:
                errors.append(f'{tag}: context={ctx!r} inválido; usa uno de: {", ".join(SKILL_CONTEXTS)}')
        if 'agent' in fields:
            ag = _unquote_yaml_scalar(fields['agent']).strip()
            if ag not in AGENT_NAMES:
                errors.append(
                    f'{tag}: agent={ag!r} incompatible con pretool.py fail-closed '
                    f'(usa uno de: {", ".join(AGENT_NAMES)})')
        body = text[match.end():].strip()
        if not body:
            errors.append(f'{tag}: el cuerpo de SKILL.md no puede estar vacío')
        for ref in sorted(set(SKILL_REF_RE.findall(body))):
            cleaned = ref.rstrip('.,;:)]')
            try:
                norm_ref = normalized_rel(cleaned)
            except ValueError:
                errors.append(f'{tag}: referencia insegura {cleaned!r}')
                continue
            if not (entry / norm_ref).is_file():
                errors.append(f'{tag}: referencia inexistente {norm_ref} en .claude/skills/{slug}/')
    return errors


def clear_rdd_runtime(slug: str | None = None) -> None:
    """Borra el contador local de líneas del kill switch (no versionado)."""
    path = MEMORY.parent / 'rdd_runtime.json'
    if not path.is_file():
        return
    if slug is None:
        try:
            path.unlink()
        except OSError:
            pass
        return
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        try:
            path.unlink()
        except OSError:
            pass
        return
    tasks = data.get('tasks') if isinstance(data, dict) else None
    if isinstance(tasks, dict) and slug in tasks:
        del tasks[slug]
        if tasks:
            dump(path, data)
        else:
            try:
                path.unlink()
            except OSError:
                pass


def normalize_project(memory: dict) -> dict:
    """Garantiza progress/discoveries vacíos sin borrar datos existentes."""
    project = memory.setdefault('project', {})
    if not isinstance(project, dict):
        raise ValueError('memory.json: project debe ser un objeto')
    project.setdefault('observations', [])
    project.setdefault('decisions', [])
    project.setdefault('progress', [])
    project.setdefault('discoveries', [])
    return memory


def _format_detected_docs_section(profile: dict) -> str:
    stacks = ', '.join(profile.get('stacks') or []) or 'ninguno detectado'
    style = profile.get('style') or {}
    existing = [
        f'{k}: {", ".join(v)}'
        for k, v in sorted((profile.get('existing_configs') or {}).items()) if v
    ]
    existing_line = '; '.join(existing) if existing else 'ninguna'
    return (
        '\n## Stack detectado\n\n'
        f'- **Stacks:** {stacks}\n'
        f'- **Configuraciones previas:** {existing_line}\n'
        f'- **Estilo inferido:** EOL `{style.get("eol", "lf")}`, '
        f'indentación `{style.get("indent_style", "space")}` ({style.get("indent_size", 4)}), '
        f'línea máx. `{style.get("line_length", 100)}`\n'
    )


@memory_lock()
def ensure_init(detect: bool = False) -> None:
    (ROOT / 'docs').mkdir(exist_ok=True)
    (ROOT / 'spec').mkdir(exist_ok=True)
    created_docs: set[str] = set()
    for doc in DOCS:
        p = ROOT / 'docs' / doc
        old = LEGACY_DOCS.get(doc)
        if old and (ROOT / 'docs' / old).exists():
            if p.exists():
                print(f'AVISO: existen docs/{old} y docs/{doc}; fusiona el contenido en docs/{doc} '
                      f'y elimina docs/{old}')
            else:
                print(f'AVISO: docs/{old} usa el nombre antiguo; no se crea docs/{doc}. '
                      f'Migra con: git mv docs/{old} docs/{doc}')
        elif not p.exists():
            title = doc.removesuffix('.md')
            p.write_text(DOCS_TABLE_TEMPLATE.format(title=title), encoding='utf-8')
            created_docs.add(doc)
    if not MEMORY.exists():
        dump(MEMORY, json.loads(json.dumps(EMPTY_MEMORY)))
    else:
        memory = load(MEMORY)
        before = json.dumps(memory, sort_keys=True, ensure_ascii=False)
        normalize_project(memory)
        after = json.dumps(memory, sort_keys=True, ensure_ascii=False)
        if before != after:
            dump(MEMORY, memory)
    clear_rdd_runtime()
    if detect:
        profile = _detect.detect_project(ROOT)
        dump(MEMORY.parent / 'project-profile.json', profile)
        section = _format_detected_docs_section(profile)
        for doc in ('AGENT.md', 'convenciones.md'):
            if doc in created_docs:
                doc_path = ROOT / 'docs' / doc
                doc_path.write_text(doc_path.read_text(encoding='utf-8') + section, encoding='utf-8')
    print('Contexto inicializado, sin sobrescribir documentación existente.')


def _profile_defaults_for_new(memory: dict) -> tuple[list[list[str]], dict | None]:
    profile_path = MEMORY.parent / 'project-profile.json'
    if not profile_path.is_file():
        return [], None
    try:
        prof = load(profile_path)
    except (OSError, ValueError):
        return [], None
    if not isinstance(prof, dict):
        return [], None
    allowed_tests, _ = allowed_test_commands(memory)
    allowed_quality = list(_val.QUALITY_COMMANDS) + allowed_tests[len(TEST_COMMANDS):]
    testing_cmds = [
        cmd for cmd in prof.get('suggested_testing_commands', [])
        if isinstance(cmd, list) and command_allowed(cmd, allowed_tests)
    ]
    checks = []
    for chk in prof.get('suggested_validation_checks', []):
        if not isinstance(chk, dict) or not chk.get('available'):
            continue
        cmd = chk.get('command')
        if not command_allowed(cmd, allowed_quality):
            continue
        entry = {k: chk[k] for k in ('kind', 'command', 'scope_mode', 'extensions') if k in chk}
        checks.append(entry)
    validation = {'checks': checks, 'diff_hygiene': True} if checks else None
    return testing_cmds, validation


@memory_lock()
def new(slug: str) -> None:
    cfg = config()
    ensure_init()
    path = task_dir(slug)
    if path.exists():
        raise ValueError('Ya existe una especificación con ese nombre.')
    path.mkdir(parents=True)
    memory = normalize_project(load(MEMORY))
    suggested_tests, suggested_validation = _profile_defaults_for_new(memory)
    spec = {
        'schema_version': 1,
        'id': slug,
        'title': 'POR DEFINIR',
        'state': 'pendiente',
        'model': cfg['model'],
        'effort': cfg['effort'],
        **({'profile_status': 'experimental'} if cfg.get('profile_status') == 'experimental' else {}),
        'max_iterations': 2,
        'operation': {'restrictions': []},
        'method': {'primary': 'SDD', 'optional': [], 'notes': ''},
        'scope': {'allowed_paths': [], 'excluded': []},
        'requirements': {'acceptance_ids': ['AC-01'], 'preconditions': [], 'open_questions': []},
        'testing': {
            'strategy': 'tdd',
            'commands': suggested_tests,
            'protected_tests': [],
            'mutation': {'enabled': False, 'command': [], 'reason': 'Activar solo si hay lógica crítica y herramienta existente.'},
            'fitness': {'enabled': False, **FITNESS_DEFAULTS},
        },
        **({'validation': suggested_validation} if suggested_validation is not None else {}),
    }
    dump(path / 'spec.json', spec)
    (path / 'requerimientos.md').write_text(
        '# QUÉ: requisitos\n\n## Objetivo\n[PENDIENTE]\n\n## Precondiciones\n[PENDIENTE]\n\n'
        '## Requisitos EARS\n- REQ-01: WHEN [evento], THE [sistema] SHALL [conducta observable].\n\n'
        '## Criterios de aceptación\n- AC-01: [entrada, acción y salida esperada verificables].\n\n'
        '## Fuera de alcance\n[PENDIENTE]\n\n'
        '## Dudas abiertas y supuestos\n'
        '- Ninguna (registra cualquier ambigüedad bloqueante en spec.json: requirements.open_questions antes de aprobar).\n',
        encoding='utf-8')
    (path / 'plan.md').write_text(
        '# CÓMO: diseño mínimo\n\n## Situación comprobada\n[PENDIENTE]\n\n'
        '## Decisión y justificación\n[PENDIENTE]\n\n## Invariantes y riesgos\n[PENDIENTE]\n\n'
        '## Contratos e invariantes deterministas\n'
        '- Firmas/entradas/salidas observables, bordes y criterios de reproducibilidad.\n',
        encoding='utf-8')
    (path / 'tareas.md').write_text('# PASOS: trabajo verificable\n\n- [ ] T01 (AC-01): [prueba o cambio mínimo concreto].\n'
                                   '- [ ] T02 (AC-01): [ejecutar verificación y comprobar resultado].\n', encoding='utf-8')
    memory['tasks'][slug] = {
        'approvals': {'spec': None, 'close': None},
        'witness': None,
        'sealed_tests': {},
        'review': None,
        'review_fingerprint': None,
        'iterations': 0,
        'odd_retries': 0,
        'receipt': None,
        'events': [{'at': now(), 'event': 'creada'}],
    }
    dump(MEMORY, memory)
    emit('task.start', taskId=slug, source={'usage': 'harness', 'reliability': 'medium'})
    print(f'Tarea creada: spec/{slug}/ (4 archivos).')


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def spec_fingerprint(path: Path, spec: dict) -> str:
    # Firma de contenido; el campo de estado no cambia el contrato funcional.
    stable = {k: v for k, v in spec.items() if k != 'state'}
    canonical = json.dumps(stable, sort_keys=True, ensure_ascii=False).encode('utf-8')
    digest = hashlib.sha256(canonical)
    for name in ('requerimientos.md', 'plan.md', 'tareas.md'):
        digest.update(name.encode('utf-8') + b'\x00')
        digest.update((path / name).read_bytes().replace(b'\r\n', b'\n'))
    return digest.hexdigest()


def _inline_paths_fallback():
    """Misma API que paths.py si el archivo aún no está en el árbol (fixtures/legacy)."""
    import fnmatch

    def normalized_rel(raw: str) -> str:
        raw = raw.replace('\\', '/')
        path = PurePosixPath(raw)
        if path.is_absolute() or '..' in path.parts or raw.strip() != raw or not raw:
            raise ValueError(f'Ruta insegura: {raw!r}')
        return str(path)

    def _match_segments(r_parts: tuple[str, ...], p_parts: tuple[str, ...]) -> bool:
        memo: dict[tuple[int, int], bool] = {}
        nr, np = len(r_parts), len(p_parts)

        def dp(i: int, j: int) -> bool:
            key = (i, j)
            if key in memo:
                return memo[key]
            if j == np:
                res = i == nr
            elif p_parts[j] == '**':
                res = dp(i, j + 1) or (i < nr and dp(i + 1, j))
            elif i < nr and fnmatch.fnmatchcase(r_parts[i], p_parts[j]):
                res = dp(i + 1, j + 1)
            else:
                res = False
            memo[key] = res
            return res

        return dp(0, 0)

    def path_allowed(relative: str, patterns: list[str], *, case_insensitive: bool = False) -> bool:
        relative = normalized_rel(relative)
        rel_cmp = relative.casefold() if case_insensitive else relative
        r_parts = PurePosixPath(rel_cmp).parts
        for pattern in patterns:
            if not isinstance(pattern, str):
                continue
            try:
                pat = normalized_rel(pattern)
            except ValueError:
                continue
            pat_cmp = pat.casefold() if case_insensitive else pat
            if _match_segments(r_parts, PurePosixPath(pat_cmp).parts):
                return True
        return False

    return type('paths_fallback', (), {
        'normalized_rel': staticmethod(normalized_rel),
        'path_allowed': staticmethod(path_allowed),
    })()


def _load_paths_mod():
    path = Path(__file__).resolve().parent / 'paths.py'
    if not path.is_file():
        return _inline_paths_fallback()
    spec = importlib.util.spec_from_file_location('_microsdd_paths', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'No se pudo cargar {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_paths = _load_paths_mod()
normalized_rel = _paths.normalized_rel
path_allowed = _paths.path_allowed


_ACTIVE_GIT_SNAPSHOT = None


class _GitSnapshot:
    """Caché scoped por invocación para evitar subprocesos git redundantes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._git_ok_val: bool | None = None
        self._has_head_val: bool | None = None
        self._diff_files_val: list[str] | None = None
        self._tracked_files_val: list[str] | None = None
        self._numstat_val: dict[str, tuple[int, int]] | None = None
        self._head_blobs: dict[str, bytes | None] = {}
        self._head_memory_cache: dict[str, str | Exception] = {}

    def git_ok(self) -> bool:
        if self._git_ok_val is None:
            if (self.root / '.git').exists():
                self._git_ok_val = True
            else:
                self._git_ok_val = subprocess.run(
                    ['git', 'rev-parse', '--is-inside-work-tree'],
                    cwd=self.root, capture_output=True, text=True).returncode == 0
        return self._git_ok_val

    def has_head(self) -> bool:
        if self._has_head_val is None:
            if not self.git_ok():
                self._has_head_val = False
            else:
                self._has_head_val = subprocess.run(
                    ['git', 'rev-parse', '--verify', 'HEAD'],
                    cwd=self.root, capture_output=True, text=True).returncode == 0
        return self._has_head_val

    def diff_files(self) -> list[str]:
        if self._diff_files_val is None:
            if not self.git_ok():
                self._diff_files_val = []
            else:
                files: set[str] = set()
                if self.has_head():
                    files.update(n for n in _run_git(['git', 'diff', '--name-only', '-z', 'HEAD']).split('\0') if n)
                files.update(n for n in _run_git(
                    ['git', 'ls-files', '-z', '--others', '--exclude-standard']).split('\0') if n)
                self._diff_files_val = sorted(files)
        return list(self._diff_files_val)

    def tracked_files(self) -> list[str]:
        if self._tracked_files_val is None:
            if not self.git_ok():
                self._tracked_files_val = []
            else:
                self._tracked_files_val = sorted(n for n in _run_git(['git', 'ls-files', '-z']).split('\0') if n)
        return list(self._tracked_files_val)

    def numstat(self) -> dict[str, tuple[int, int]]:
        if self._numstat_val is None:
            stats: dict[str, tuple[int, int]] = {}
            if self.git_ok() and self.has_head():
                r = subprocess.run(
                    ['git', 'diff', '--no-renames', '--numstat', '-z', 'HEAD'],
                    cwd=self.root, capture_output=True, check=False)
                if r.returncode == 0 and r.stdout:
                    for raw in r.stdout.split(b'\0'):
                        if not raw:
                            continue
                        parts = raw.decode('utf-8', errors='replace').split('\t', 2)
                        if len(parts) < 3:
                            continue
                        added_s, deleted_s, rel_path = parts
                        if added_s == '-' or deleted_s == '-':
                            stats[rel_path] = (0, 0)
                        else:
                            stats[rel_path] = (int(added_s), int(deleted_s))
            self._numstat_val = stats
        return self._numstat_val

    def _fallback_head_blob(self, relative: str) -> bytes | None:
        show = subprocess.run(
            ['git', 'show', f'HEAD:{relative}'], cwd=self.root,
            capture_output=True, check=False)
        return show.stdout if show.returncode == 0 else None

    def preload_head_blobs(self, relatives: list[str]) -> None:
        missing = [r for r in dict.fromkeys(relatives) if r not in self._head_blobs]
        if not missing:
            return
        if not self.git_ok() or not self.has_head():
            for rel in missing:
                self._head_blobs[rel] = None
            return
        payload = ''.join(f'HEAD:{rel}\n' for rel in missing).encode('utf-8')
        proc = subprocess.run(
            ['git', 'cat-file', '--batch'], input=payload,
            cwd=self.root, capture_output=True, check=False)
        if proc.returncode != 0:
            for rel in missing:
                self._head_blobs[rel] = self._fallback_head_blob(rel)
            return
        out = proc.stdout
        pos = 0
        total = len(out)
        parsed: dict[str, bytes | None] = {}
        try:
            for rel in missing:
                nl = out.find(b'\n', pos)
                if nl < 0:
                    raise ValueError('batch truncated')
                header = out[pos:nl]
                pos = nl + 1
                if header.endswith(b' missing') or header.endswith(b' ambiguous'):
                    parsed[rel] = None
                    continue
                parts = header.rsplit(b' ', 2)
                if len(parts) != 3:
                    raise ValueError('unexpected batch header')
                _oid, obj_type, size_b = parts
                size = int(size_b)
                if pos + size + 1 > total:
                    raise ValueError('batch payload truncated')
                content = out[pos:pos + size]
                pos += size + 1
                parsed[rel] = content if obj_type == b'blob' else None
        except (ValueError, IndexError):
            for rel in missing:
                self._head_blobs[rel] = self._fallback_head_blob(rel)
            return
        self._head_blobs.update(parsed)

    def head_blob(self, relative: str) -> bytes | None:
        if relative not in self._head_blobs:
            self.preload_head_blobs([relative])
        return self._head_blobs.get(relative)

    def head_memory_text(self, rel_mem: str) -> str:
        if rel_mem not in self._head_memory_cache:
            try:
                self._head_memory_cache[rel_mem] = git('show', f'HEAD:{rel_mem}')
            except (UnicodeDecodeError, ValueError, OSError) as err:
                self._head_memory_cache[rel_mem] = err
        cached = self._head_memory_cache[rel_mem]
        if isinstance(cached, BaseException):
            raise cached
        return cached


def _current_git_snapshot() -> _GitSnapshot | None:
    snap = _ACTIVE_GIT_SNAPSHOT
    if snap is not None and snap.root == ROOT:
        return snap
    return None


@contextlib.contextmanager
def git_snapshot_scope():
    """Activa un snapshot Git reutilizable durante la operación actual (reentrante)."""
    global _ACTIVE_GIT_SNAPSHOT
    prev = _ACTIVE_GIT_SNAPSHOT
    if prev is not None and prev.root == ROOT:
        yield prev
        return
    snap = _GitSnapshot(ROOT)
    _ACTIVE_GIT_SNAPSHOT = snap
    try:
        yield snap
    finally:
        _ACTIVE_GIT_SNAPSHOT = prev


def _git_ok() -> bool:
    snap = _current_git_snapshot()
    if snap is not None:
        return snap.git_ok()
    if (ROOT / '.git').exists():
        return True
    return subprocess.run(
        ['git', 'rev-parse', '--is-inside-work-tree'],
        cwd=ROOT, capture_output=True, text=True).returncode == 0


def _git_has_head() -> bool:
    snap = _current_git_snapshot()
    if snap is not None:
        return snap.has_head()
    return subprocess.run(
        ['git', 'rev-parse', '--verify', 'HEAD'],
        cwd=ROOT, capture_output=True, text=True).returncode == 0


def _run_git(command: list[str]) -> str:
    r = subprocess.run(command, cwd=ROOT, capture_output=True, encoding='utf-8', check=False)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or '').strip()[:200]
        raise RuntimeError(
            f'git falló ({r.returncode}) en {" ".join(command)}'
            + (f': {detail}' if detail else ''))
    return r.stdout


def diff_files() -> list[str]:
    snap = _current_git_snapshot()
    if snap is not None:
        return snap.diff_files()
    if not _git_ok():
        return []
    files: set[str] = set()
    if _git_has_head():
        files.update(n for n in _run_git(['git', 'diff', '--name-only', '-z', 'HEAD']).split('\0') if n)
    files.update(n for n in _run_git(
        ['git', 'ls-files', '-z', '--others', '--exclude-standard']).split('\0') if n)
    return sorted(files)


def tracked_files() -> list[str]:
    """Archivos rastreados por Git en la raíz (sin untracked)."""
    snap = _current_git_snapshot()
    if snap is not None:
        return snap.tracked_files()
    if not _git_ok():
        return []
    return sorted(n for n in _run_git(['git', 'ls-files', '-z']).split('\0') if n)


def build_receipt(patterns: list[str]) -> dict:
    """Recibo RDD: huella de alcance + hash de archivos rastreados que coinciden."""
    files: dict[str, str] = {}
    with git_snapshot_scope():
        tracked = tracked_files()
    for relative in tracked:
        try:
            if not path_allowed(relative, patterns):
                continue
        except ValueError:
            continue
        target = ROOT / relative
        if target.is_file():
            files[relative] = hash_file(target)
    payload = {'allowed_paths': list(patterns), 'files': files}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    return {'at': now(), 'allowed_paths': list(patterns), 'files': files, 'digest': digest}


def code_fingerprint(patterns: list[str]) -> str:
    # Sello reproducible del diff; no sustituye revisión del contenido.
    h = hashlib.sha256()
    for filename in diff_files():
        if path_allowed(filename, patterns):
            h.update(filename.encode('utf-8') + b'\x00')
            p = ROOT / filename
            h.update(p.read_bytes() if p.is_file() else b'<deleted>')
    return h.hexdigest()


def _normalize_runner_output(output: str) -> str:
    """Unifica CRLF/CR de capturas Windows antes de parsear resúmenes de runners."""
    return (output or '').replace('\r\n', '\n').replace('\r', '\n')


def unittest_counts(output: str) -> tuple[int, int] | None:
    """(pases reales, tests_run) del último resumen unittest, o None si no hay Ran."""
    output = _normalize_runner_output(output)
    ran = UNITTEST_RAN_RE.findall(output)
    if not ran:
        return None
    tests_run = int(ran[-1])
    oks = UNITTEST_OK_RE.findall(output)
    if not oks:
        return 0, tests_run
    not_passed = sum(int(n) for n in UNITTEST_NOT_PASSED_RE.findall(oks[-1]))
    return max(0, tests_run - not_passed), tests_run


def tests_ran(output: str) -> int | None:
    """Pases reales (unittest) u otros resúmenes reconocidos; None si no hay señal."""
    output = _normalize_runner_output(output)
    uc = unittest_counts(output)
    if uc is not None:
        return uc[0]
    counts = [int(m[-1]) for m in (r.findall(output) for r in TEST_COUNT_RES) if m]
    go = len(GO_OK_RE.findall(output))
    if go:
        counts.append(go)
    counts.extend(_val.parse_extra_test_counts(output))
    return max(counts) if counts else None


def is_release_path(relative: str) -> bool:
    return relative in RELEASE_PATH_EXACT or relative.startswith('historial/')


def docs_placeholder_errors() -> list[str]:
    errors: list[str] = []
    for doc in DOCS:
        path = ROOT / 'docs' / doc
        if not path.is_file():
            continue
        text = path.read_text(encoding='utf-8').strip()
        body = re.sub(r'\A# .+\n+', '', text).strip()
        if body == 'Pendiente de inspección.' or text == 'Pendiente de inspección.':
            errors.append(
                f'docs/{doc} sigue siendo placeholder; documenta regla|capa|función')
    return errors


def file_line_delta(relative: str) -> tuple[int, int]:
    """(añadidas, eliminadas) de una ruta respecto a HEAD; untracked cuenta todo como añadido."""
    target = ROOT / relative
    snap = _current_git_snapshot()
    if snap is not None:
        if not snap.git_ok():
            return 0, 0
        if snap.has_head():
            stats = snap.numstat()
            if relative in stats:
                return stats[relative]
            if snap.head_blob(relative) is not None:
                return 0, 0
        if not target.is_file():
            return 0, 0
        lines = target.read_text(encoding='utf-8', errors='replace').splitlines()
        return len(lines), 0
    if not (ROOT / '.git').exists() and subprocess.run(
            ['git', 'rev-parse', '--is-inside-work-tree'], cwd=ROOT,
            capture_output=True, text=True).returncode != 0:
        return 0, 0
    head = subprocess.run(
        ['git', 'show', f'HEAD:{relative}'], cwd=ROOT,
        capture_output=True, check=False)
    if head.returncode != 0:
        if not target.is_file():
            return 0, 0
        lines = target.read_text(encoding='utf-8', errors='replace').splitlines()
        return len(lines), 0
    num = subprocess.run(
        ['git', 'diff', '--numstat', 'HEAD', '--', relative], cwd=ROOT,
        capture_output=True, text=True, encoding='utf-8', check=False)
    if num.returncode != 0 or not num.stdout.strip():
        return 0, 0
    parts = num.stdout.strip().split('\t')
    if len(parts) < 2 or parts[0] == '-' or parts[1] == '-':
        return 0, 0
    return int(parts[0]), int(parts[1])


def find_rewrite_core_note(memory: dict, slug: str, relative: str) -> str | None:
    project = memory.get('project', {})
    observations = project.get('observations', []) if isinstance(project, dict) else []
    if not isinstance(observations, list):
        return None
    now_ts = datetime.now(timezone.utc)
    for obs in observations:
        if not isinstance(obs, dict) or obs.get('id') is None:
            continue
        if obs.get('used_at') is not None:
            continue
        if obs.get('for_phase') != 'rewrite-core' or obs.get('for_task') != slug:
            continue
        blob = f"{obs.get('fact', '')}\n{obs.get('evidence', '')}"
        if relative not in blob:
            continue
        try:
            created = datetime.fromisoformat(obs['at'])
        except (KeyError, TypeError, ValueError):
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if (now_ts - created).total_seconds() > NOTE_EVIDENCE_MAX_AGE_S:
            continue
        return obs['id']
    return None


def core_shrink_errors(slug: str, memory: dict) -> tuple[list[str], list[str]]:
    """Errores de encogimiento y ids de notas rewrite-core a consumir si el check pasa."""
    errors: list[str] = []
    note_ids: list[str] = []
    snap = _current_git_snapshot()
    if snap is not None and snap.git_ok() and snap.has_head():
        stats = snap.numstat()
        missing = [r for r in CORE_PATHS if r not in stats]
        if missing:
            snap.preload_head_blobs(missing)
    for relative in CORE_PATHS:
        added, deleted = file_line_delta(relative)
        net_removed = deleted - added
        if net_removed <= CORE_SHRINK_MAX_NET:
            continue
        note_id = find_rewrite_core_note(memory, slug, relative)
        if note_id:
            note_ids.append(note_id)
            continue
        errors.append(
            f'Encogimiento del núcleo: {relative} quita {net_removed} líneas netas '
            f'(máx. {CORE_SHRINK_MAX_NET}); usa note --for-phase rewrite-core que nombre el archivo')
    return errors, note_ids


def rdd_diff_line_errors(spec: dict) -> list[str]:
    if spec.get('state') == 'terminado':
        return []
    patterns = spec.get('scope', {}).get('allowed_paths', [])
    if not patterns:
        return []
    limit = config()['rdd_max_lines']
    total = 0
    try:
        changed = diff_files()
    except RuntimeError as err:
        return [str(err)]
    candidates: list[str] = []
    for relative in changed:
        try:
            if not path_allowed(relative, patterns):
                continue
        except ValueError:
            continue
        candidates.append(relative)
    snap = _current_git_snapshot()
    if snap is not None and snap.git_ok() and snap.has_head() and candidates:
        stats = snap.numstat()
        missing = [r for r in candidates if r not in stats]
        if missing:
            snap.preload_head_blobs(missing)
    for relative in candidates:
        added, _deleted = file_line_delta(relative)
        total += added
    if total > limit:
        return [f'líneas añadidas de alcance {total} > rdd_max_lines={limit}']
    return []


def version_mix_errors() -> list[str]:
    relative = '.microharness/sdd.py'
    target = ROOT / relative
    if not target.is_file():
        return []
    snap = _current_git_snapshot()
    if snap is not None:
        head_bytes = snap.head_blob(relative)
        if head_bytes is None:
            return []
    else:
        head = subprocess.run(
            ['git', 'show', f'HEAD:{relative}'], cwd=ROOT,
            capture_output=True, check=False)
        if head.returncode != 0:
            return []
        head_bytes = head.stdout
    try:
        head_text = head_bytes.decode('utf-8')
    except UnicodeDecodeError:
        return []
    work_text = target.read_text(encoding='utf-8')
    head_ver = re.search(r"^__version__ = '([^']*)'", head_text, re.M)
    work_ver = re.search(r"^__version__ = '([^']*)'", work_text, re.M)
    if not head_ver or not work_ver or head_ver.group(1) == work_ver.group(1):
        return []
    try:
        changed = diff_files()
    except RuntimeError as err:
        return [str(err)]
    mixed = []
    for f in changed:
        if f == relative or is_release_path(f):
            continue
        # Mismo ruido que ignora el alcance: no son cambio de función.
        if f.startswith(('spec/', 'docs/')) or f in ('CLAUDE.md',):
            continue
        if f.startswith('.microharness/') and f not in CORE_PATHS:
            continue
        mixed.append(f)
    if mixed:
        return [
            f'__version__ cambió junto a rutas de función: {", ".join(mixed[:5])}; '
            f'separa el release del cambio de función'
        ]
    return []


def pending_rewrite_notes(slug: str) -> list[str]:
    try:
        _path, _spec, memory = task_files(slug)
    except (OSError, ValueError, KeyError):
        return []
    _errors, note_ids = core_shrink_errors(slug, memory)
    return note_ids


@memory_lock()
def record_verification(slug: str, identity: dict | None = None, errors: list[str] | None = None,
                        log: str | None = None) -> None:
    """Registra el resultado comprobado por el arnés, sin exponer el entorno."""
    _reject_if_memory_corrupt()
    path, spec, memory = task_files(slug)
    if spec.get('state') == 'terminado':
        return
    current = verification_identity(path, spec, config())
    if identity is not None and identity != current:
        errors = [*(errors or []), 'La spec, el código o el entorno cambiaron durante la verificación.']
    identity = current if identity is None else identity
    result = {**identity, 'at': now(), 'passed': not errors}
    if errors:
        result['failure'] = ' '.join(errors[0].split())[:300]
    if log:
        result['log'] = log
    task = memory['tasks'][slug]
    task['verification'] = result
    task['events'].append({'event': 'verificación', **result})
    dump(MEMORY, memory)
    if identity != current:
        raise ValueError(errors[-1])


@memory_lock()
def consume_rewrite_notes(slug: str, note_ids: list[str]) -> None:
    if not note_ids:
        return
    memory = load(MEMORY)
    for note_id in note_ids:
        consume_note(memory, note_id, for_phase='rewrite-core', for_task=slug)
    dump(MEMORY, memory)


def route_correction(message: str) -> dict:
    text = (message or '').strip()
    for needle, layer, function, nxt in CORRECTION_ROUTES:
        if needle.lower() in text.lower():
            return {
                'class': needle,
                'layer': layer,
                'function': function,
                'next': nxt,
            }
    return {
        'class': 'desconocida',
        'layer': 'humano',
        'function': None,
        'next': None,
    }


def cmd_correct(message: str | None) -> None:
    payload = route_correction(message or '')
    print(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))


def detect_installed_adapters() -> list[str]:
    """Detecta qué adaptadores de arnés están presentes en el repositorio."""
    found: set[str] = set()
    install_path = MEMORY.parent / 'install.json'
    if install_path.is_file():
        try:
            record = json.loads(install_path.read_text(encoding='utf-8'))
            if isinstance(record, dict) and isinstance(record.get('adapters'), list):
                for item in record['adapters']:
                    if item in ADAPTER_NAMES:
                        found.add(item)
        except (OSError, ValueError):
            pass
    if (ROOT / '.claude' / 'settings.json').is_file() or (ROOT / '.claude' / 'hooks' / 'pretool.py').is_file():
        found.add('claude-code')
    if (ROOT / 'AGENTS.microsdd.md').is_file():
        found.add('agents-md')
    if (ROOT / '.microharness' / 'hooks' / 'pre-commit').is_file():
        found.add('git-hooks')
    return [name for name in ADAPTER_NAMES if name in found]


def cmd_doctor(as_json: bool = False) -> int:
    """Diagnóstico de solo lectura: config, modelos/perfiles, adaptadores, runtime, skills, docs y memoria."""
    errors: list[str] = []
    cfg: dict | None = None
    with git_snapshot_scope():
        try:
            cfg = config()
        except ValueError as err:
            errors.append(str(err))
        if cfg is not None:
            errors.extend(runtime_alignment_errors(cfg))
        errors.extend(skill_validation_errors())
        errors.extend(docs_placeholder_errors())
        if MEMORY.is_file():
            try:
                errors.extend(memory_integrity(load(MEMORY)))
            except (OSError, ValueError) as err:
                errors.append(f'Memoria ilegible: {err}')
        skills = discover_skills()
    adapters = detect_installed_adapters()
    payload = {
        'ok': not errors,
        'version': __version__,
        'adapters': adapters,
        'profile': cfg['profile'] if cfg else None,
        'profile_status': cfg['profile_status'] if cfg else None,
        'model': cfg['model'] if cfg else None,
        'effort': cfg['effort'] if cfg else None,
        'agent_runtime': cfg['agent_runtime'] if cfg else {},
        'builtin_profiles': sorted(BUILTIN_PROFILES),
        'skills': skills,
        'errors': errors,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not errors else 1
    print(f'MicroSDD {__version__} · doctor')
    print('Adaptadores detectados: ' + (', '.join(adapters) if adapters else '(ninguno)'))
    if cfg is not None:
        print(f"Perfil activo: {cfg['profile']} ({cfg['profile_status']}) -> "
              f"{cfg['model']} / {cfg['effort']}")
        for role in AGENT_NAMES:
            rt = cfg['agent_runtime'][role]
            print(f"  agente {role}: {rt['model']} / {rt['effort']}")
        print('Perfiles integrados: ' + ', '.join(sorted(BUILTIN_PROFILES)))
    if skills:
        for sk in skills:
            if not sk.get('present'):
                print(f"  skill {sk['dir']}: falta SKILL.md")
                continue
            mode = 'on-demand' if sk.get('disable_model_invocation') else 'auto+manual'
            extra = f" ({sk['model'] or 'hereda'}/{sk['effort'] or 'hereda'})"
            print(f"  skill /{sk.get('name') or sk['dir']}: {mode}{extra}")
    else:
        print('Skills: (ninguna en .claude/skills/)')
    if errors:
        for err in errors:
            print('ERROR:', err, file=sys.stderr)
        return 1
    print('OK: configuración, runtime, skills, docs y memoria coherentes.')
    return 0


def _symbol_doc(node: ast.AST) -> str | None:
    doc = ast.get_docstring(node)
    if not doc:
        return None
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return None


def _symbol_callable(node: ast.FunctionDef | ast.AsyncFunctionDef) -> dict:
    sig = f'({ast.unparse(node.args)})'
    if node.returns is not None:
        sig += f' -> {ast.unparse(node.returns)}'
    entry: dict = {'name': node.name, 'signature': sig}
    doc = _symbol_doc(node)
    if doc:
        entry['doc'] = doc
    if isinstance(node, ast.AsyncFunctionDef):
        entry['async'] = True
    return entry


def _symbol_class(node: ast.ClassDef) -> dict:
    entry: dict = {'name': node.name}
    bases = [ast.unparse(b) for b in node.bases]
    if bases:
        entry['bases'] = bases
    doc = _symbol_doc(node)
    if doc:
        entry['doc'] = doc
    fields: list[str] = []
    methods: list[dict] = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            name = item.target.id
            if not name.startswith('_'):
                fields.append(f'{name}: {ast.unparse(item.annotation)}')
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not item.name.startswith('_') or item.name == '__init__':
                methods.append(_symbol_callable(item))
    if fields:
        entry['fields'] = fields
    if methods:
        entry['methods'] = methods
    return entry


def symbols_of(data: bytes, relative: str) -> dict | None:
    """Extrae mapa compacto de clases y funciones públicas de nivel módulo (solo lectura)."""
    tree = ast.parse(data, filename=relative)
    classes: list[dict] = []
    functions: list[dict] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith('_'):
            classes.append(_symbol_class(node))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith('_'):
            functions.append(_symbol_callable(node))
    if not classes and not functions:
        return None
    entry: dict = {'path': relative}
    if classes:
        entry['classes'] = classes
    if functions:
        entry['functions'] = functions
    return entry


def _symbol_excluded(relative: str, base: str | None) -> bool:
    rel_path = PurePosixPath(relative)
    if base and base != '.':
        try:
            sub = rel_path.relative_to(PurePosixPath(base))
        except ValueError:
            return True
        if not sub.parts:
            return False  # Archivo pedido explícitamente nunca se excluye.
        parts = sub.parts
    else:
        parts = rel_path.parts
    for d in parts[:-1]:
        if d.startswith('.') or d in SYMBOL_TEST_DIRS:
            return True
    name = parts[-1]
    low = name.lower()
    if name.startswith('.') or low in SYMBOL_TEST_FILES or low.startswith('test_') or low.endswith('_test.py'):
        return True
    return False


def _symbol_listing(base: str, tracked: list[str] | None) -> list[str]:
    if tracked is not None:
        if base in ('', '.'):
            candidates = list(tracked)
        else:
            prefix = base + '/'
            candidates = [p for p in tracked if p == base or p.startswith(prefix)]
        out: list[str] = []
        for rel in candidates:
            if not rel.lower().endswith('.py'):
                continue
            target = ROOT / rel
            if target.is_symlink():
                continue
            if _symbol_excluded(rel, base):
                continue
            out.append(rel)
        return out
    start = ROOT if base in ('', '.') else ROOT / base
    if start.is_symlink() and base in ('', '.'):
        return []
    if start.is_file():
        rel = base
        return [rel] if (rel.lower().endswith('.py') and not start.is_symlink()) else []
    if not start.is_dir():
        return []
    out = []
    for folder, dirs, files in os.walk(start):
        dirs[:] = sorted(
            d for d in dirs
            if not d.startswith('.') and d not in SYMBOL_NOISE_DIRS
            and not (Path(folder) / d).is_symlink()
        )
        for name in sorted(files):
            if not name.lower().endswith('.py'):
                continue
            fpath = Path(folder) / name
            if fpath.is_symlink():
                continue
            rel = fpath.relative_to(ROOT).as_posix()
            if _symbol_excluded(rel, base):
                continue
            out.append(rel)
    return out


def symbols(paths: list[str] | None = None) -> dict:
    """Genera mapa JSON compacto de la superficie pública Python (experimental, solo lectura)."""
    bases: list[str] = []
    if not paths:
        bases = ['.']
    else:
        for raw in paths:
            norm = normalized_rel(raw)
            target = ROOT / norm
            if not target.exists():
                raise ValueError(f'No existe la ruta: {norm}')
            bases.append(norm)
    tracked: list[str] | None = None
    try:
        res = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=False)
        if res.returncode == 0:
            tracked = [os.fsdecode(b) for b in res.stdout.split(b'\x00') if b]
    except OSError:
        tracked = None
    source = 'git' if tracked is not None else 'filesystem'
    selected: set[str] = set()
    for base in bases:
        selected.update(_symbol_listing(base, tracked))
    files: list[dict] = []
    errors: list[dict] = []
    for rel in sorted(selected):
        target = ROOT / rel
        try:
            data = target.read_bytes()
            entry = symbols_of(data, rel)
            if entry is not None:
                files.append(entry)
        except FITNESS_ANALYSIS_ERRORS as err:
            msg = getattr(err, 'strerror', None) or str(err)
            errors.append({'path': rel, 'error': msg})
    return {'source': source, 'files': files, 'errors': errors}


def cmd_corrections(since: str) -> None:
    """Tasa de restauración en since..HEAD; solo lectura sobre un repo git."""
    log = git('log', '--format=%H\t%s', f'{since}..HEAD')
    rows = [line.split('\t', 1) for line in log.splitlines() if '\t' in line]
    restore_re = re.compile(r'restaur|restore|revert|quita bump', re.I)
    restores = sum(1 for _h, s in rows if restore_re.search(s))
    fix_after_feat = 0
    # Pares feat→fix consecutivos sobre el mismo prefijo de asunto entre paréntesis.
    for i in range(len(rows) - 1):
        _h1, s1 = rows[i]
        _h2, s2 = rows[i + 1]
        m1 = re.match(r'^feat(\([^)]*\))?:', s1)
        m2 = re.match(r'^fix(\([^)]*\))?:', s2)
        if m1 and m2 and (m1.group(1) or '') == (m2.group(1) or ''):
            fix_after_feat += 1
    total = max(len(rows), 1)
    rate = (restores + fix_after_feat) / total
    print(json.dumps({
        'since': since,
        'commits': len(rows),
        'restores': restores,
        'fixAfterFeat': fix_after_feat,
        'rate': round(rate, 4),
    }, ensure_ascii=False, separators=(',', ':')))


def allowed_test_commands(memory: dict) -> tuple[list[tuple[str, ...]], list[str]]:
    allowed, errors = list(TEST_COMMANDS), []
    project = memory.get('project', {})
    if not isinstance(project, dict) or 'allowed_test_commands' not in project:
        return allowed, errors
    extra = project['allowed_test_commands']
    if not isinstance(extra, list):
        return allowed, [f'project.allowed_test_commands inválido: {extra}']
    for entry in extra:
        if isinstance(entry, list) and entry and all(isinstance(x, str) and x for x in entry):
            allowed.append(tuple(entry))
        else:
            errors.append(f'project.allowed_test_commands inválido: {entry}')
    return allowed, errors


def command_allowed(command, allowed: list[tuple[str, ...]]) -> bool:
    if not isinstance(command, list) or not command:
        return False
    argv = ['python', *command[1:]] if command[0] == sys.executable else command
    return any(tuple(argv[:len(p)]) == p for p in allowed)


def echo(data: bytes, stream) -> None:
    if not data:
        return
    buffer = getattr(stream, 'buffer', None)
    if buffer is None:
        stream.write(data.decode('utf-8', 'replace'))
    else:
        stream.flush()
        buffer.write(data)
        buffer.flush()


def _field(task, path: tuple[str, ...]):
    for key in path:
        task = task.get(key) if isinstance(task, dict) else None
    return task


def memory_integrity(memory: dict) -> list[str]:
    # Detección relativa a HEAD: no impide editar memory.json; quien confirma fija la nueva base.
    snap = _current_git_snapshot()
    try:
        rel_mem = MEMORY.relative_to(ROOT).as_posix()
        raw: str | None = snap.head_memory_text(rel_mem) if snap is not None else git('show', f'HEAD:{rel_mem}')
    except UnicodeDecodeError:
        raw = None  # Existe en HEAD pero no es UTF-8 válido: ilegible, no «no aplica».
    except (ValueError, OSError):
        return []  # Sin repositorio, sin commits o sin memoria en HEAD: no aplica.
    try:
        base_tasks = json.loads(raw).get('tasks') if raw is not None else None
    except (ValueError, AttributeError):
        base_tasks = None
    if not isinstance(base_tasks, dict):
        return ['Integridad de memoria: .microharness/memory.json: memoria versionada en HEAD ilegible; '
                'confirma una memoria válida']
    work_tasks = memory.get('tasks') if isinstance(memory.get('tasks'), dict) else {}
    errors: list[str] = []
    for slug, base in base_tasks.items():
        tag = f'Integridad de memoria: {slug}:'
        if slug not in work_tasks:
            if (ROOT / 'spec' / slug).is_dir():
                errors.append(f'{tag} tarea eliminada de la memoria')
            continue
        work = work_tasks[slug]
        if _field(base, ('approvals', 'close')) is not None:
            if work != base:
                errors.append(f'{tag} tarea cerrada modificada')
            spec_path = ROOT / 'spec' / slug / 'spec.json'
            if spec_path.is_file():
                try:
                    state = load(spec_path).get('state')
                except (OSError, ValueError, AttributeError):
                    state = None
                if state != 'terminado':
                    errors.append(f'{tag} tarea cerrada reabierta (spec.json no está en terminado)')
            continue
        base_events = _field(base, ('events',))
        base_events = base_events if isinstance(base_events, list) else []
        work_events = _field(work, ('events',))
        new_events: set = set()
        if not isinstance(work_events, list) or work_events[:len(base_events)] != base_events:
            errors.append(f'{tag} events: se borraron, alteraron o reordenaron eventos confirmados')
        else:
            new_events = {e.get('event') for e in work_events[len(base_events):] if isinstance(e, dict)}
        for path, kinds in INTEGRITY_FIELDS:
            if _field(work, path) != _field(base, path) and not new_events.intersection(kinds):
                errors.append(f'{tag} {".".join(path)} cambió sin evento {" o ".join(kinds)}')
    return errors


def _fitness_patterns_valid(patterns: object) -> bool:
    if not isinstance(patterns, list):
        return False
    try:
        return all(isinstance(p, str) and normalized_rel(p) != '.' for p in patterns)
    except ValueError:
        return False


def fitness_config_errors(fitness: object) -> list[str]:
    if not isinstance(fitness, dict):
        return ['testing.fitness debe ser un objeto']
    errors: list[str] = []
    unknown = sorted(set(fitness) - {'enabled', 'test_patterns', *FITNESS_DEFAULTS})
    if unknown:
        errors.append(f'testing.fitness: claves no admitidas: {", ".join(unknown)}')
    if type(fitness.get('enabled')) is not bool:
        errors.append('testing.fitness.enabled debe ser booleano')
    for limit in FITNESS_DEFAULTS:
        if limit in fitness and (type(fitness[limit]) is not int or fitness[limit] < 1):
            errors.append(f'testing.fitness.{limit} debe ser un entero mayor o igual a 1')
    if not _fitness_patterns_valid(fitness.get('test_patterns', [])):
        errors.append('testing.fitness.test_patterns debe ser una lista de rutas relativas')
    return errors


def _fitness_params(args: ast.arguments) -> int:
    positional = [*args.posonlyargs, *args.args]
    total = len(positional) + len(args.kwonlyargs) + bool(args.vararg) + bool(args.kwarg)
    return total - bool(positional and positional[0].arg in ('self', 'cls'))


def _complexity(node: ast.AST) -> int:
    """Suma de decisiones en `node`, sin entrar en funciones anidadas (se miden aparte)."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return 0
    if isinstance(node, ast.BoolOp):
        own = len(node.values) - 1
    elif isinstance(node, ast.comprehension):
        own = 1 + len(node.ifs)
    else:
        own = int(type(node).__name__ in FITNESS_BRANCH_NODES)
    return own + sum(_complexity(child) for child in ast.iter_child_nodes(node))


def _measure_functions(node: ast.AST, prefix: str = '') -> list[tuple[int, str, int, int]]:
    found: list[tuple[int, str, int, int]] = []
    for child in ast.iter_child_nodes(node):
        inner = prefix
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inner = f'{prefix}{child.name}.'
            complexity = 1 + sum(_complexity(statement) for statement in child.body)
            found.append((child.lineno, prefix + child.name, _fitness_params(child.args), complexity))
        elif isinstance(child, ast.ClassDef):
            inner = f'{prefix}{child.name}.'
        found.extend(_measure_functions(child, inner))
    return found


def measure_python(data: bytes) -> tuple[int, list[tuple[int, str, int, int]]]:
    """Devuelve (líneas físicas, [(línea, nombre, parámetros, complejidad), …]) en orden de línea."""
    pieces = re.split(rb'\r\n|\r|\n', data)
    return len(pieces) - (pieces[-1] == b''), _measure_functions(ast.parse(data))


def _fitness_rows(data: bytes) -> list[tuple[int, str, str, int]]:
    """Filas (línea, función, medida, valor) en el orden en que se informan."""
    lines, functions = measure_python(data)
    rows = [(1, '<archivo>', 'líneas', lines)]
    for line, name, params, complexity in functions:
        rows += [(line, name, 'parámetros', params), (line, name, 'complejidad', complexity)]
    return rows


def _fitness_is_target(relative: str) -> bool:
    low = relative.lower()
    return low.endswith('.py') or Path(low).suffix in _val.FITNESS_GENERIC_EXTS


def _fitness_rows_for(relative: str, data: bytes) -> list[tuple[int, str, str, int]]:
    if relative.lower().endswith('.py'):
        return _fitness_rows(data)
    return [(1, '<archivo>', 'líneas', _val.measure_generic_lines(data))]


def _fitness_base(relative: str) -> dict[tuple[str, str], int]:
    """Mayor valor en HEAD por (función, medida); vacío si no hay versión analizable."""
    snap = _current_git_snapshot()
    if snap is not None:
        head_bytes = snap.head_blob(relative)
        if head_bytes is None:
            return {}
    else:
        show = subprocess.run(['git', 'show', f'HEAD:{relative}'], cwd=ROOT, capture_output=True, check=False)
        if show.returncode:
            return {}
        head_bytes = show.stdout
    try:
        rows = _fitness_rows_for(relative, head_bytes)
    except FITNESS_ANALYSIS_ERRORS:
        return {}
    base: dict[tuple[str, str], int] = {}
    for _, name, measure, value in rows:
        base[name, measure] = max(base.get((name, measure), 0), value)
    return base


def _fitness_file_errors(relative: str, limits: dict) -> list[str]:
    try:
        rows = _fitness_rows_for(relative, (ROOT / relative).read_bytes())
    except FITNESS_ANALYSIS_ERRORS as err:
        return [f'Fitness: {relative}: no se pudo analizar: {err}']
    base = _fitness_base(relative)
    errors: list[str] = []
    for line, name, measure, value in rows:
        limit = limits[FITNESS_MEASURE_LIMITS[measure]]
        if value > limit and value > base.get((name, measure), 0):
            errors.append(f'Fitness: {relative}:{line} {name} {measure} {value} > límite {limit}')
    return errors


def fitness_errors(spec: dict) -> list[str]:
    testing = spec.get('testing', {})
    fitness = testing.get('fitness', {'enabled': False})
    # Una configuración inválida ya la informa fitness_config_errors.
    if fitness_config_errors(fitness) or not fitness['enabled']:
        return []
    patterns = spec['scope']['allowed_paths']
    test_patterns = fitness.get('test_patterns', FITNESS_TEST_PATTERNS)
    protected = {normalized_rel(p) for p in testing.get('protected_tests', [])}
    limits = {**FITNESS_DEFAULTS, **fitness}
    errors: list[str] = []
    try:
        changed = diff_files()
    except RuntimeError as err:
        return [str(err)]
    candidates = [
        relative for relative in changed
        if (_fitness_is_target(relative) and path_allowed(relative, patterns)
            and (ROOT / relative).is_file() and relative not in protected
            and not path_allowed(relative, test_patterns))
    ]
    snap = _current_git_snapshot()
    if snap is not None and candidates:
        snap.preload_head_blobs(candidates)
    for relative in candidates:
        errors.extend(_fitness_file_errors(relative, limits))
    return errors


def open_questions_errors(spec: dict) -> list[str]:
    """Valida requirements.open_questions y bloquea dudas bloqueantes sin respuesta."""
    if spec.get('state') == 'terminado':
        return []
    reqs = spec.get('requirements', {})
    if not isinstance(reqs, dict):
        return ['requirements debe ser un objeto']
    if 'open_questions' not in reqs:
        return []
    raw = reqs.get('open_questions')
    if not isinstance(raw, list):
        return ['requirements.open_questions debe ser una lista de objetos']
    errors: list[str] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw):
        tag = f'requirements.open_questions[{idx}]'
        if not isinstance(item, dict):
            errors.append(f'{tag} debe ser un objeto')
            continue
        unknown = sorted(set(item) - OPEN_QUESTION_KEYS)
        if unknown:
            errors.append(f'{tag}: claves no admitidas: {", ".join(unknown)}')
        qid = item.get('id')
        qid_ok = isinstance(qid, str) and bool(qid.strip())
        if not qid_ok:
            errors.append(f'{tag}.id debe ser una cadena no vacía')
        elif qid in seen_ids:
            errors.append(f'{tag}.id duplicado: {qid}')
        else:
            seen_ids.add(qid)
        question = item.get('question')
        q_ok = isinstance(question, str) and bool(question.strip())
        if not q_ok:
            errors.append(f'{tag}.question debe ser una cadena no vacía')
        blocking = item.get('blocking', True)
        blocking_ok = isinstance(blocking, bool)
        if 'blocking' in item and not blocking_ok:
            errors.append(f'{tag}.blocking debe ser booleano')
        answer = item.get('answer')
        ans_ok = answer is None or isinstance(answer, str)
        if not ans_ok:
            errors.append(f'{tag}.answer debe ser una cadena o null')
        resolved_by = item.get('resolved_by')
        if resolved_by is not None and not isinstance(resolved_by, str):
            errors.append(f'{tag}.resolved_by debe ser una cadena o null')
        if qid_ok and q_ok and blocking_ok and ans_ok and blocking:
            if not (isinstance(answer, str) and answer.strip()):
                errors.append(f'Duda bloqueante sin resolver ({qid}): {question.strip()}')
    return errors


def _build_run_env(cfg: dict) -> dict[str, str] | None:
    if not cfg.get('deterministic_env', DEFAULT_DETERMINISTIC_ENV):
        return None
    return {**os.environ, **DETERMINISTIC_ENV_VARS}


def _head() -> str | None:
    if not _git_has_head():
        return None
    return git('rev-parse', 'HEAD').strip()


def verification_identity(path: Path, spec: dict, cfg: dict, run_env: dict | None = None) -> dict:
    env = run_env if run_env is not None else (_build_run_env(cfg) or dict(os.environ))
    testing = spec.get('testing', {})
    commands = list(testing.get('commands', []))
    mutation = testing.get('mutation', {})
    if mutation.get('enabled'):
        commands.append(mutation.get('command'))
    commands.extend(check.get('command') for check in spec.get('validation', {}).get('checks', []))
    runners = {}
    search_path = os.pathsep.join(str(ROOT / part) for part in env.get('PATH', os.defpath).split(os.pathsep))
    for exe in {sys.executable, *(cmd[0] for cmd in commands if cmd)}:
        name = sys.executable if exe in ('python', 'python3') else exe
        resolved = shutil.which(name, path=search_path) if Path(name).name == name else None
        candidate = (ROOT / (resolved or name)).resolve()
        try:
            info = candidate.stat()
            runners[exe] = [str(candidate), info.st_size, info.st_mtime_ns]
        except OSError:
            runners[exe] = [str(candidate)]
    volatile = {'PWD', 'OLDPWD', '_', 'SHLVL', 'CODEX_THREAD_ID', 'CODEX_TOOL_CALL_ID', 'CODEX_SESSION_ID',
                'CLAUDE_CODE_SESSION_ID', 'CLAUDE_ENV_FILE'}
    effective = {key: value for key, value in env.items() if key not in volatile}
    context = (str(ROOT.resolve()), sys.version, runners, effective)
    return {
        'fingerprint': code_fingerprint(spec['scope']['allowed_paths']),
        'spec_fingerprint': spec_fingerprint(path, spec),
        'base': _head(),
        'execution': hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest(),
        'deterministic_env': cfg['deterministic_env'],
    }


def outside_scope(paths: list[str], patterns: list[str]) -> list[str]:
    return [path for path in paths if path != 'CLAUDE.md'
            and not path.startswith(('spec/', 'docs/', '.microharness/'))
            and not path_allowed(path, patterns)]


def _validate_static(slug: str, scope: bool = True) -> tuple[list[str], dict, dict, dict]:
    cfg = config()
    path, s, memory = task_files(slug)
    errors: list[str] = []
    for name in TASK_FILES:
        if not (path / name).is_file():
            errors.append(f'Falta spec/{slug}/{name}')
    for entry in sorted(path.iterdir()):
        if not entry.name.isascii():
            errors.append(f'Nombre de archivo no ASCII en spec/{slug}/: {entry.name}')
    if errors:
        return errors, {}, s, cfg
    errors.extend(memory_integrity(memory))
    errors.extend(runtime_alignment_errors(cfg))
    errors.extend(skill_validation_errors())
    if s.get('id') != slug or s.get('schema_version') != 1:
        errors.append('ID o versión de spec.json incorrectos')
    if s.get('state') not in STATES:
        errors.append('Estado fuera de la máquina de tres estados')
    if s.get('state') != 'terminado' and s.get('model') != cfg['model']:
        errors.append(f"El modelo de spec.json ({s.get('model')}) no coincide con el configurado ({cfg['model']}) en .microharness/config.json")
    if s.get('effort') not in EFFORTS:
        errors.append(f'Effort inválido; usa uno de: {", ".join(EFFORTS)}')
    if type(s.get('max_iterations')) is not int or not 1 <= s['max_iterations'] <= 3:
        errors.append('max_iterations debe estar entre 1 y 3')
    operation = s.get('operation', {})
    restrictions = operation.get('restrictions', []) if isinstance(operation, dict) else None
    if not isinstance(restrictions, list) or any(not isinstance(item, str) or not item.strip()
                                                for item in restrictions):
        errors.append('operation.restrictions debe ser una lista de restricciones no vacías')
    method = s.get('method', {})
    if method.get('primary') != 'SDD' or any(x not in ('RDD', 'ODD') for x in method.get('optional', [])):
        errors.append('SDD obligatorio; opcionales: RDD, ODD')
    if method.get('optional') and not method.get('notes', '').strip():
        errors.append('Define el significado operativo de RDD/ODD si se activa')
    patterns = s.get('scope', {}).get('allowed_paths', [])
    if not isinstance(patterns, list) or not patterns:
        errors.append('Define un alcance reducido en scope.allowed_paths')
    else:
        for pattern in patterns:
            try:
                normalized_rel(pattern)
            except ValueError as e:
                errors.append(str(e))
    reqs = (path / 'requerimientos.md').read_text(encoding='utf-8')
    tasks = (path / 'tareas.md').read_text(encoding='utf-8')
    design = (path / 'plan.md').read_text(encoding='utf-8')
    ids = s.get('requirements', {}).get('acceptance_ids', [])
    if not ids or len(ids) != len(set(ids)) or not all(re.fullmatch(r'AC-\d{2,}', a) for a in ids):
        errors.append('Se requieren acceptance_ids únicos AC-01, AC-02...')
    for a in ids:
        if a not in reqs or a not in tasks:
            errors.append(f'{a} debe estar presente en requerimientos.md y tareas.md')
    errors.extend(open_questions_errors(s))
    for doc, content in [('requerimientos.md', reqs), ('plan.md', design), ('tareas.md', tasks)]:
        if '[PENDIENTE]' in content or '[evento]' in content or '[entrada' in content or '[prueba o cambio' in content:
            errors.append(f'{doc} conserva marcadores de plantilla')
        if s.get('state') != 'terminado':
            lowered = content.lower()
            for marker in UNRESOLVED_SPEC_MARKERS:
                if marker.lower() in lowered:
                    errors.append(f'{doc} contiene dudas o supuestos sin resolver ({marker}); clarifica antes de aprobar')
    if not re.search(r'\b(WHEN|WHILE|IF)\b.+\b(SHALL|THEN)\b', reqs, re.I):
        errors.append('Falta al menos un requisito EARS verificable')
    testing = s.get('testing', {})
    if testing.get('strategy') not in ('tdd', 'after'):
        errors.append('testing.strategy debe ser tdd o after')
    if not testing.get('commands'):
        errors.append('Define al menos un comando de pruebas como arreglo de argumentos')
    for cmd in testing.get('commands', []):
        if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x for x in cmd):
            errors.append('Comando de pruebas inválido; usa ["python", "-m", "unittest"]')
    mutation = testing.get('mutation', {})
    if mutation.get('enabled') and not mutation.get('command'):
        errors.append('Mutation testing activado sin comando')
    if s.get('state') != 'terminado':
        allowed, invalid = allowed_test_commands(memory)
        errors.extend(invalid)
        for cmd in testing.get('commands', []):
            if isinstance(cmd, list) and cmd and all(isinstance(x, str) and x for x in cmd) \
                    and not command_allowed(cmd, allowed):
                errors.append(f'Comando de pruebas fuera de la lista blanca: {cmd}')
        if mutation.get('enabled') and mutation.get('command') \
                and not command_allowed(mutation['command'], allowed):
            errors.append(f'Comando de mutación fuera de la lista blanca: {mutation["command"]}')
        if 'fitness' in testing:
            errors.extend(fitness_config_errors(testing['fitness']))
        allowed_quality = list(_val.QUALITY_COMMANDS) + allowed[len(TEST_COMMANDS):]
        errors.extend(_val.validation_config_errors(s, allowed_quality, command_allowed))
    min_tests = testing.get('min_tests', 1)
    if type(min_tests) is not int or min_tests < 1:
        errors.append('testing.min_tests debe ser un entero mayor o igual a 1')
    if slug not in memory.get('tasks', {}):
        errors.append('No existe memoria para la tarea')
    else:
        task_memory = memory['tasks'][slug]
        if s.get('state') != 'terminado':
            for file, expected in task_memory.get('sealed_tests', {}).items():
                try:
                    target = ROOT / normalized_rel(file)
                    if not target.is_file() or hash_file(target) != expected:
                        errors.append(f'Test sellado modificado: {file}; requiere autorización y nuevo sello')
                except ValueError as e:
                    errors.append(str(e))
        if s.get('state') in ('proceso', 'terminado'):
            prior = task_memory.get('approvals', {}).get('spec')
            if not prior:
                errors.append('No consta aprobación humana de especificación')
            elif prior.get('fingerprint') != spec_fingerprint(path, s):
                errors.append('Especificación alterada después de aprobación; se requiere reaprobación')
            elif s['state'] == 'proceso' and prior.get('checkout') not in (None, str(ROOT.resolve())):
                errors.append('Checkout incompatible con la aprobación de la spec; verifica el contrato local')
        if s.get('state') == 'terminado' and not task_memory.get('approvals', {}).get('close'):
            errors.append('No consta aprobación humana de cierre')
    if scope and patterns:
        try:
            changed = diff_files()
        except RuntimeError as err:
            errors.append(str(err))
            changed = []
        errors.extend(f'Archivo modificado fuera de scope: {filename}' for filename in outside_scope(changed, patterns))
        val_cfg = s.get('validation') if isinstance(s.get('validation'), dict) else {}
        if s.get('state') != 'terminado' and val_cfg.get('diff_hygiene', True) is True:
            errors.extend(_val.diff_hygiene_errors(ROOT, changed, patterns, path_allowed))
    if scope and patterns and s.get('state') != 'terminado':
        errors.extend(fitness_errors(s))
    errors.extend(docs_placeholder_errors())
    if scope and s.get('state') != 'terminado':
        errors.extend(version_mix_errors())
        shrink_errs, _rewrite_notes = core_shrink_errors(slug, memory)
        errors.extend(shrink_errs)
        errors.extend(rdd_diff_line_errors(s))
    return errors, testing, s, cfg


def _exec_quality_check(item: tuple[list[str], bool, dict[str, str] | None]):
    cmd, is_gofmt_l, run_env = item
    try:
        outcome = subprocess.run(cmd, cwd=ROOT, env=run_env, check=False, timeout=300, capture_output=True)
        return cmd, is_gofmt_l, outcome, None
    except (OSError, subprocess.TimeoutExpired) as err:
        return cmd, is_gofmt_l, None, err


def _report_output(outcome, logs: list[bytes] | None, failed: bool) -> None:
    if logs is None:
        echo(outcome.stdout, sys.stdout)
        echo(outcome.stderr, sys.stderr)
        return
    title = f'EJECUTADO ({outcome.returncode}): {" ".join(outcome.args)}\n'.encode('utf-8', 'replace')
    output = title + outcome.stdout + b'\n' + outcome.stderr
    sensitive = {value.encode('utf-8', 'surrogateescape') for key, value in os.environ.items()
                 if len(value) >= 8 and re.search(r'KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL', key, re.I)}
    for value in sorted(sensitive, key=len, reverse=True):
        output = output.replace(value, b'[oculto]')
    logs.append(output)
    if failed:
        echo(output[-1600:], sys.stderr)
    else:
        print('RESULTADO: OK')


def _run_validation_checks(spec: dict, run_env: dict[str, str] | None,
                           logs: list[bytes] | None = None) -> list[str]:
    val_cfg = spec.get('validation')
    checks = val_cfg.get('checks') if isinstance(val_cfg, dict) else None
    if not isinstance(checks, list) or not checks:
        return []
    patterns = spec.get('scope', {}).get('allowed_paths', [])
    needs_changed = any(chk.get('scope_mode', 'project') == 'changed' for chk in checks)
    changed: list[str] = []
    if needs_changed:
        try:
            changed = diff_files()
        except RuntimeError as err:
            return [str(err)]
    ready: list[tuple[list[str], bool, dict[str, str] | None]] = []
    for chk in checks:
        cmd = list(chk['command'])
        if chk.get('scope_mode', 'project') == 'changed':
            exts = {e.lower() for e in chk['extensions']} if 'extensions' in chk else None
            targets = [
                rel for rel in changed
                if path_allowed(rel, patterns) and (ROOT / rel).is_file()
                and (exts is None or Path(rel).suffix.lower() in exts)
            ]
            if not targets:
                print('OMITIDO (sin archivos modificados):', ' '.join(cmd), flush=True)
                continue
            cmd.extend(targets)
        is_gofmt_l = len(cmd) >= 2 and cmd[0] == 'gofmt' and cmd[1] == '-l'
        if cmd[0] in ('python', 'python3'):
            cmd = [sys.executable, *cmd[1:]]
        ready.append((cmd, is_gofmt_l, run_env))
    if not ready:
        return []
    if len(ready) >= 2:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(ready))) as pool:
            results = list(pool.map(_exec_quality_check, ready))
    else:
        results = [_exec_quality_check(ready[0])]
    errors: list[str] = []
    for cmd, is_gofmt_l, outcome, err in results:
        print('EJECUTANDO:', ' '.join(cmd), flush=True)
        if err is not None:
            errors.append(f'No se pudo ejecutar {cmd}: {err}')
            continue
        assert outcome is not None
        bad_format = is_gofmt_l and bool(outcome.stdout.strip())
        _report_output(outcome, logs, bool(outcome.returncode) or bad_format)
        if outcome.returncode:
            errors.append(f'Comando de validación falló ({outcome.returncode}): {cmd}')
        elif bad_format:
            errors.append(f'Comando falló (gofmt -l detectó archivos sin formatear): {cmd}')
    return errors


def validate(slug: str, run: bool = False, scope: bool = True, *, record: bool = False,
             compact: bool = False, reuse: bool = False) -> list[str]:
    with git_snapshot_scope():
        errors, testing, s, cfg = _validate_static(slug, scope=scope)
        persist = record and not errors and s.get('state') == 'proceso'
        run_env = (_build_run_env(cfg) or dict(os.environ)) if run and not errors else None
        identity = verification_identity(task_dir(slug), s, cfg, run_env) if persist else None
    logs = [] if compact else None
    if run and persist:
        task = load(MEMORY)['tasks'][slug]
        issue, correction, _used = correction_state(task)
        if issue and not correction:
            errors.append('Hay un fallo pendiente; registra una corrección con retry antes de verificar.')
        elif issue and not correction.get('transient') and all(
                issue.get(key) == value for key, value in identity.items()):
            errors.append('La corrección aún no cambió el código, la spec ni el entorno comprobado.')
        elif reuse and cfg['verification_ttl_s'] > 0 and _verification_reusable(
                task, identity, cfg['verification_ttl_s']):
            print('RESULTADO: verificación vigente reutilizada.')
            run = False
    if run and not errors:
        errors.extend(_run_validation_checks(s, run_env, logs))
        mutation = testing.get('mutation', {})
        min_tests = testing.get('min_tests', 1)
        commands = [(c, True) for c in testing['commands']]
        if mutation.get('enabled'):
            commands.append((mutation['command'], False))
        for command, counted in commands:
            if command[0] in ('python', 'python3'):
                command = [sys.executable, *command[1:]]
            print('EJECUTANDO:', ' '.join(command), flush=True)
            try:
                previous = len(errors)
                outcome = subprocess.run(
                    command, cwd=ROOT, env=run_env, check=False, timeout=300, capture_output=True)
                if outcome.returncode:
                    errors.append(f'Comando falló ({outcome.returncode}): {command}')
                elif counted and s.get('state') != 'terminado':
                    found = tests_ran(outcome.stdout.decode('utf-8', 'replace') + '\n'
                                      + outcome.stderr.decode('utf-8', 'replace'))
                    if found is None or found < min_tests:
                        detected = 'ninguna' if found is None else found
                        errors.append(f'Se requieren al menos {min_tests} pruebas ejecutadas; '
                                      f'detectadas: {detected} en {command}')
                _report_output(outcome, logs, len(errors) != previous)
            except (OSError, subprocess.TimeoutExpired) as e:
                errors.append(f'No se pudo ejecutar {command}: {e}')
        detail = None
        if logs:
            try:
                with tempfile.NamedTemporaryFile(prefix='microsdd-verificacion-', suffix='.log',
                                                 delete=False) as handle:
                    detail = handle.name
                    handle.write(b'\n'.join(logs))
            except OSError as err:
                print(f'No se pudo conservar el detalle local ({err}).', file=sys.stderr)
            else:
                print(f'Detalle local: {detail}')
        if persist:
            record_verification(slug, identity, errors, detail)
    emit(
        'verification',
        taskId=slug,
        verification={
            'gate': 'check-run' if run else 'check',
            'passed': not errors,
            'durationMs': None,
        },
        source={'usage': 'harness', 'reliability': 'high'},
    )
    return errors


@memory_lock()
def run_verification(slug: str, *, scope: bool = True, compact: bool = False,
                     reuse: bool = True) -> list[str]:
    return validate(slug, run=True, scope=scope, record=scope, compact=compact, reuse=reuse)


def require_human_terminal(action: str) -> None:
    """approve/seal/allow-test-command solo en terminal interactiva fuera de sesión de agente."""
    detected_env = detect_agent_env()
    if detected_env is not None or sys.stdin is None or not sys.stdin.isatty():
        if action == 'seal':
            suffix = 'seal <slug> --by <nombre> --evidence <texto|@note:id>'
        elif action == 'approve':
            suffix = 'approve <slug> spec --by <nombre> --evidence <texto|@note:id>'
        elif action == 'allow-test-command':
            suffix = 'allow-test-command <token>... --evidence @note:<id>'
        elif action == 'lint init --apply':
            suffix = 'lint init --apply'
        else:
            suffix = '<subcomando>'
        hint = _example_sdd_command(suffix)
        env_detail = f' (entorno de agente: {detected_env})' if detected_env else ''
        raise ValueError(f'{action} es una decisión humana: ejecútalo tú en una terminal '
                         f'interactiva, fuera de Claude Code o sesión de agente{env_detail} '
                         f'(p. ej. {hint}).')


def note_ref_id(evidence: str) -> str | None:
    m = NOTE_REF_RE.fullmatch((evidence or '').strip())
    return m.group(1) if m else None


def agent_may_approve_enabled() -> bool:
    return bool(config().get('agent_may_approve', True))


def has_active_spec_lease(slug: str) -> bool:
    """True si la spec fue aprobada por el humano, está en proceso y su fingerprint no cambió."""
    try:
        path, spec, memory = task_files(slug)
    except Exception:
        return False
    if spec.get('state') != 'proceso':
        return False
    approval = memory.get('tasks', {}).get(slug, {}).get('approvals', {}).get('spec')
    if not isinstance(approval, dict) or not approval.get('fingerprint'):
        return False
    return (approval['fingerprint'] == spec_fingerprint(path, spec)
            and approval.get('checkout') in (None, str(ROOT.resolve())))


def maybe_require_human_terminal(action: str, evidence: str, slug: str | None = None,
                                 phase: str | None = None, by: str = '') -> None:
    # Autorización inicial (approve spec) y allow-test-command: siempre humano o @note.
    if action == 'allow-test-command' or (action == 'approve' and phase == 'spec'):
        if agent_may_approve_enabled() and note_ref_id(evidence):
            return
        require_human_terminal(action)
        return
    # Loop autónomo: el líder transiciona seal/approve-close con lease íntegro.
    if (action in ('seal', 'approve') and slug and by.strip().lower() == 'lider'
            and agent_may_approve_enabled() and has_active_spec_lease(slug)):
        return
    if agent_may_approve_enabled() and note_ref_id(evidence):
        return
    require_human_terminal(action)


def next_note_id(observations: list) -> str:
    max_n = 0
    for obs in observations:
        if not isinstance(obs, dict):
            continue
        oid = obs.get('id')
        if isinstance(oid, str) and re.fullmatch(r'n[1-9][0-9]*', oid):
            max_n = max(max_n, int(oid[1:]))
    return f'n{max_n + 1}'


def consume_note(memory: dict, note_id: str, for_phase: str, for_task: str | None = None) -> dict:
    project = memory.get('project', {})
    observations = project.get('observations', []) if isinstance(project, dict) else []
    if not isinstance(observations, list):
        raise ValueError(f'Nota {note_id} no existe.')
    target = None
    for obs in observations:
        if isinstance(obs, dict) and obs.get('id') == note_id:
            target = obs
            break
    if target is None:
        raise ValueError(f'Nota {note_id} no existe.')
    if target.get('used_at') is not None:
        raise ValueError(f'Nota {note_id} ya fue consumida.')
    if target.get('for_phase') != for_phase:
        raise ValueError(f'Nota {note_id} no corresponde a la fase {for_phase}.')
    if for_task is not None and target.get('for_task') != for_task:
        raise ValueError(f'Nota {note_id} no corresponde a la tarea {for_task}.')
    try:
        created = datetime.fromisoformat(target['at'])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f'Nota {note_id} sin marca de tiempo válida.') from None
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - created).total_seconds()
    if age > NOTE_EVIDENCE_MAX_AGE_S:
        raise ValueError(f'Nota {note_id} expirada (máx. {NOTE_EVIDENCE_MAX_AGE_S} s).')
    target['used_at'] = now()
    return target


def _reject_if_memory_corrupt() -> None:
    """No mutar memory si la integridad vs HEAD ya falla (H2)."""
    if not MEMORY.is_file():
        return
    try:
        memory = load(MEMORY)
    except (OSError, ValueError):
        return
    errors = memory_integrity(memory)
    if errors:
        raise ValueError('Memoria corrupta o alterada; no se escribe: ' + '; '.join(errors))


def write_witness(path: Path, spec: dict, task_mem: dict) -> dict:
    """Genera spec/<slug>/testigo.md con la evidencia quirúrgica y devuelve su sello."""
    slug = spec['id']
    patterns = spec.get('scope', {}).get('allowed_paths', [])
    approvals = task_mem.get('approvals', {}) or {}
    spec_app = approvals.get('spec', {}) or {}
    close_app = approvals.get('close', {}) or {}
    receipt = task_mem.get('receipt') or {}
    sealed = task_mem.get('sealed_tests') or {}
    with git_snapshot_scope():
        final_code_fp = code_fingerprint(patterns)
        current_diff = diff_files()

    touched: list[str] = []
    for rel in current_diff:
        try:
            if not path_allowed(rel, patterns):
                continue
        except ValueError:
            continue
        target = ROOT / rel
        current = hash_file(target)[:12] if target.is_file() else 'deleted'
        base = (receipt.get('files', {}).get(rel) or 'new')[:12]
        touched.append(f'- `{rel}`: `{base}` → `{current}`')

    sealed_lines = [f'- `{k}`: `{v[:16]}…`' for k, v in sorted(sealed.items())] \
        or ['- (sin tests protegidos declarados)']
    ac_ids = ', '.join(spec.get('requirements', {}).get('acceptance_ids', []))

    content = (
        f'# Testigo Quirúrgico: {slug}\n\n'
        f'- **Estado:** `terminado`\n'
        f'- **Criterios de Aceptación cubiertos:** {ac_ids}\n'
        f'- **Iteraciones del Loop:** {task_mem.get("iterations", 1)} / {spec.get("max_iterations", 3)} '
        f'(Reintentos ODD: {task_mem.get("odd_retries", 0)})\n\n'
        f'## 1. Sellos Criptográficos (SHA-256)\n'
        f'- **Spec Fingerprint (Contrato Humano):** `{spec_app.get("fingerprint", "N/A")}`\n'
        f'- **Autorización Inicial:** por `{spec_app.get("by", "N/A")}` en `{spec_app.get("at", "N/A")}` '
        f'({spec_app.get("evidence", "")})\n'
        f'- **Recibo RDD Base (`receipt.digest`):** `{receipt.get("digest", "N/A")}`\n'
        f'- **Sello de Código Final (`code_fingerprint`):** `{final_code_fp}`\n'
        f'- **Cierre:** por `{close_app.get("by", "N/A")}` en `{close_app.get("at", "N/A")}` '
        f'({close_app.get("evidence", "")})\n\n'
        f'## 2. Pruebas Selladas (`sealed_tests`)\n'
        + '\n'.join(sealed_lines) + '\n\n'
        f'## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)\n'
        + ('\n'.join(touched) if touched else '- Sin cambios en árbol de trabajo respecto a HEAD') + '\n'
    )
    witness_path = path / 'testigo.md'
    witness_path.write_text(content, encoding='utf-8')
    return {'path': f'spec/{slug}/testigo.md', 'sha256': hash_file(witness_path), 'at': now()}


def _verification_reusable(task_mem: dict, identity: dict, ttl_s: int) -> bool:
    if ttl_s <= 0:
        return False
    ver = task_mem.get('verification')
    if (not isinstance(ver, dict) or ver.get('passed') is not True
            or any(key not in ver or ver[key] != value for key, value in identity.items())):
        return False
    raw_at = ver.get('at')
    if not isinstance(raw_at, str) or not raw_at.strip():
        return False
    try:
        verified_at = datetime.fromisoformat(raw_at)
    except ValueError:
        return False
    if verified_at.tzinfo is None:
        verified_at = verified_at.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - verified_at).total_seconds()
    return -60 <= age <= ttl_s


def _assert_task_authority(path: Path, spec: dict, task: dict) -> None:
    approval = task['approvals'].get('spec') or {}
    if spec['state'] != 'proceso' or approval.get('fingerprint') != spec_fingerprint(path, spec):
        raise ValueError('Se requiere una spec en proceso con aprobación vigente.')
    if approval.get('checkout') not in (None, str(ROOT.resolve())):
        raise ValueError('Checkout incompatible con la aprobación de la spec; verifica el contrato local.')


def correction_state(task: dict) -> tuple[dict | None, dict | None, int]:
    issue, correction, used = None, None, 0
    for index, event in enumerate(task.get('events', [])):
        if not isinstance(event, dict):
            raise ValueError('La memoria contiene un evento inválido.')
        kind = event.get('event')
        if kind == 'aprobación_spec':
            issue, correction, used = None, None, 0
        elif kind in ('verificación', 'revisión'):
            failed = event.get('passed') is False or event.get('verdict') == 'RECHAZADO'
            issue = {**event, 'index': index} if failed else None
            correction = None
        elif kind == 'corrección':
            correction = event
            used += 1
    return issue, correction, used


def _start_correction(task: dict, spec: dict, reason: str, *, transient: bool = False,
                      odd: bool = False) -> bool:
    issue, active, used = correction_state(task)
    if active:
        return False
    if not issue and not odd:
        raise ValueError('No hay un fallo de verificación ni un rechazo pendiente.')
    if used >= spec['max_iterations'] - 1:
        raise ValueError('Presupuesto de correcciones agotado; se requiere una decisión humana.')
    if not reason.strip():
        raise ValueError('Indica el cambio concreto o la condición transitoria resuelta.')
    task['events'].append({'event': 'corrección', 'at': now(), 'reason': ' '.join(reason.split())[:300],
                           'base_attempt': issue['index'] if issue else None, 'transient': transient})
    return True


@memory_lock()
def retry(slug: str, reason: str, *, transient: bool = False) -> None:
    _reject_if_memory_corrupt()
    path, spec, memory = task_files(slug)
    task = memory['tasks'][slug]
    _assert_task_authority(path, spec, task)
    if _start_correction(task, spec, reason, transient=transient):
        dump(MEMORY, memory)
        emit('retry', taskId=slug, loop={'iteration': correction_state(task)[2],
             'retryReason': task['events'][-1]['reason'], 'maxIterations': spec['max_iterations']},
             source={'usage': 'harness', 'reliability': 'high'})
        print('Corrección registrada; verifica tras un cambio relevante.')
    else:
        print('Ya hay una corrección registrada para este intento.')


def handoff(slug: str) -> None:
    with git_snapshot_scope():
        path, spec, memory = task_files(slug)
        failures = memory_integrity(memory)
        if failures:
            raise ValueError('; '.join(failures))
        task = memory['tasks'][slug]
        approval = task['approvals'].get('spec') or {}
        checkout = str(ROOT.resolve())
        base = _head()
        state = spec['state']
        restrictions = spec.get('operation', {}).get('restrictions', [])
        issue, correction, used = correction_state(task)
        budget = spec['max_iterations'] - 1
        ver = task.get('verification') or {}
        ver_status, reason, witness = 'pendiente', '', ''
        changed = []
        if state == 'terminado':
            seal = task.get('witness') or {}
            if seal.get('sha256') and hash_file(path / 'testigo.md') == seal['sha256']:
                action, witness = 'entregar-testigo', f'spec/{slug}/testigo.md'
            else:
                raise ValueError('El testigo de la tarea cerrada no coincide con su sello.')
        elif approval.get('checkout') not in (None, checkout):
            action, reason = 'resolver-checkout', f'Usa {approval["checkout"]} o verifica y autoriza el contrato local.'
        elif approval and approval.get('fingerprint') != spec_fingerprint(path, spec):
            action, reason = 'reaprobar-spec', 'Aclara el cambio y solicita una nueva aprobación de la spec.'
        elif state == 'pendiente' and approval:
            action, reason = 'esperar-decision', 'La tarea fue escalada; registra la decisión del programador.'
        elif state == 'pendiente':
            errors = _validate_static(slug, scope=False)[0]
            action = 'completar-spec' if errors else 'aprobar-spec'
            reason = errors[0] if errors else ('Terminal humana externa (TTY).' if not agent_may_approve_enabled() else '')
        else:
            cfg = config()
            identity = verification_identity(path, spec, cfg)
            paths = diff_files()
            patterns = spec['scope']['allowed_paths']
            changed = [p for p in paths if path_allowed(p, patterns)]
            foreign = outside_scope(paths, patterns)
            pending_seals = set(spec['testing'].get('protected_tests', [])) - set(task.get('sealed_tests', {}))
            fresh = _verification_reusable(task, identity, cfg['verification_ttl_s'] or DEFAULT_VERIFICATION_TTL_S)
            ver_status = 'vigente' if fresh else 'fallida' if ver.get('passed') is False else 'desactualizada' if ver else 'pendiente'
            if foreign:
                action, reason = 'esperar-decision', 'Resuelve las rutas fuera de alcance: ' + ', '.join(foreign)
            elif issue and not correction:
                reason = issue.get('failure') or issue.get('evidence', 'Falta resolver el último fallo.')
                action = 'esperar-decision' if used >= budget else 'corregir'
                if used >= budget:
                    reason = 'Presupuesto agotado. Se requiere decisión del programador. ' + reason
            elif issue and not correction.get('transient') and all(issue.get(k) == v for k, v in identity.items()):
                action, reason = 'implementar', 'Aplica la corrección registrada antes de verificar.'
            elif pending_seals and all((ROOT / normalized_rel(p)).is_file() for p in pending_seals):
                action, reason = 'sellar-pruebas', 'Revisa el RED y registra el sello de los tests protegidos.'
                if not cfg['agent_may_approve']:
                    reason += ' Terminal humana externa (TTY).'
            elif not fresh:
                action = 'verificar' if ver or changed or correction else 'implementar'
            elif (task.get('review') == 'APROBADO' and task.get('review_fingerprint') == identity['fingerprint']
                  and task.get('review_base', identity['base']) == identity['base']):
                action = 'cerrar'
                if not cfg['agent_may_approve']:
                    reason = 'Terminal humana externa (TTY).'
            else:
                action = 'revisar-diff'
            if not approval.get('checkout'):
                reason = ('Aprobación histórica sin checkout registrado; comprueba el contrato local. ' + reason).strip()
    print(f'slug={slug}  estado={state}  checkout={checkout}  base={base or "sin-HEAD"}')
    print(f'contrato=spec/{slug}/  aprobacion={approval.get("evidence", "pendiente")}  '
          f'por={approval.get("by", "-")}  huella-spec={approval.get("fingerprint", "-")}')
    print(f'restricciones={", ".join(restrictions) or "-"}  ac={",".join(spec["requirements"]["acceptance_ids"])}')
    print(f'cambio={",".join(changed) or "-"}  verificacion={ver_status}  '
          f'huella={ver.get("fingerprint", "-")}  verificada-en={ver.get("at", "-")}  '
          f'revision={task.get("review") or "pendiente"}')
    print(f'dictamenes={task["iterations"]}/{spec["max_iterations"]}  correcciones={used}/{budget}  siguiente={action}')
    for key, value in (('motivo', reason), ('detalle-local', ver.get('log')), ('testigo', witness)):
        if value:
            print(f'{key}={" ".join(value.split())[:350]}')


@memory_lock()
def approve(slug: str, phase: str, by: str, evidence: str, *, force_run: bool = False) -> None:
    # Se registra una declaración, no una identidad autenticada. Requiere decisión humana explícita.
    maybe_require_human_terminal('approve', evidence, slug=slug, phase=phase, by=by)
    with git_snapshot_scope():
        _reject_if_memory_corrupt()
        path, spec, memory = task_files(slug)
    if not by.strip() or not evidence.strip():
        raise ValueError('Se requiere autor de aprobación y texto de evidencia explícita.')
    reused_verification = False
    if phase == 'spec':
        if spec['state'] == 'terminado':
            raise ValueError('La tarea terminó; inicia una nueva spec para otro cambio.')
        failures = [e for e in validate(slug, scope=False) if not e.startswith((
            'Especificación alterada después de aprobación', 'Checkout incompatible con la aprobación'))]
        if failures:
            raise ValueError('La spec no es válida: ' + '; '.join(failures))
    if phase == 'close':
        if spec['state'] != 'proceso':
            raise ValueError('Solo puede cerrarse una tarea en proceso.')
        if memory['tasks'][slug].get('review') != 'APROBADO':
            raise ValueError('Falta revisión independiente APROBADO registrada.')
        task = memory['tasks'][slug]
        cfg = config()
        with git_snapshot_scope():
            identity = verification_identity(path, spec, cfg)
        if (task.get('review_fingerprint') != identity['fingerprint']
                or task.get('review_base', identity['base']) != identity['base']):
            raise ValueError('El código cambió después de la revisión: requiere otra revisión.')
        reused_verification = (
            not force_run
            and not cfg['reverify_on_close']
            and _verification_reusable(task, identity, cfg['verification_ttl_s'])
        )
        failures = validate(slug) if reused_verification else run_verification(slug, compact=True, reuse=False)
        if failures:
            raise ValueError('Puerta de calidad fallida: ' + '; '.join(failures))
        memory = load(MEMORY)
        if verification_identity(path, load(path / 'spec.json'), config()) != identity:
            raise ValueError('La spec, el código o el entorno cambiaron antes de cerrar.')
    note_id = note_ref_id(evidence)
    if note_id and agent_may_approve_enabled():
        consume_note(memory, note_id, for_phase=phase, for_task=slug)
    memory['tasks'][slug]['approvals'][phase] = {'by': by, 'evidence': evidence, 'at': now()}
    if phase == 'spec':
        memory['tasks'][slug]['approvals'][phase]['fingerprint'] = spec_fingerprint(path, spec)
        memory['tasks'][slug]['approvals'][phase]['checkout'] = str(ROOT.resolve())
        memory['tasks'][slug]['approvals']['close'] = None
        memory['tasks'][slug]['review'] = None
        memory['tasks'][slug]['review_fingerprint'] = None
        memory['tasks'][slug].pop('review_base', None)
        memory['tasks'][slug]['verification'] = None
        memory['tasks'][slug]['iterations'] = 0
        memory['tasks'][slug]['odd_retries'] = 0
        memory['tasks'][slug]['receipt'] = build_receipt(spec.get('scope', {}).get('allowed_paths', []))
        clear_rdd_runtime(slug)
    event_entry: dict = {'at': now(), 'event': f'aprobación_{phase}', 'by': by}
    if phase == 'close':
        event_entry['verification_reused'] = reused_verification
    memory['tasks'][slug]['events'].append(event_entry)
    if phase == 'spec':
        spec['state'] = 'proceso'
    else:
        memory['tasks'][slug]['witness'] = write_witness(path, spec, memory['tasks'][slug])
        spec['state'] = 'terminado'
    dump(MEMORY, memory)
    dump(path / 'spec.json', spec)
    task = memory['tasks'][slug]
    if phase == 'spec':
        emit('task.start', taskId=slug, loop={
            'iteration': task.get('iterations', 0),
            'retryReason': None,
            'maxIterations': spec.get('max_iterations', 3),
        }, source={'usage': 'harness', 'reliability': 'medium'})
        receipt = memory['tasks'][slug]['receipt']
        print(f'Aprobación declarada registrada (spec). Recibo RDD digest={receipt["digest"][:12]}… '
              f'({len(receipt["files"])} archivos). No es una firma ni autentica al usuario.')
    else:
        emit('task.end', taskId=slug, loop={
            'iteration': task.get('iterations', 0),
            'retryReason': None,
            'maxIterations': spec.get('max_iterations', 3),
        }, outcome={'status': 'done', 'firstTry': task.get('iterations', 0) <= 1},
             source={'usage': 'harness', 'reliability': 'medium'})
        print(f'Aprobación declarada registrada ({phase}). No es una firma ni autentica al usuario.')


@memory_lock()
def review(slug: str, verdict: str, evidence: str) -> None:
    with git_snapshot_scope():
        _reject_if_memory_corrupt()
        path, spec, memory = task_files(slug)
        if spec['state'] != 'proceso' or not memory['tasks'][slug]['approvals']['spec']:
            raise ValueError('La tarea no está en proceso con spec aprobada.')
        if not evidence.strip():
            raise ValueError('Registra evidencia concreta del dictamen.')
        task = memory['tasks'][slug]
        _assert_task_authority(path, spec, task)
        cfg = config()
        identity = verification_identity(path, spec, cfg)
        if verdict == 'APROBADO':
            if not _verification_reusable(task, identity, cfg['verification_ttl_s'] or DEFAULT_VERIFICATION_TTL_S):
                raise ValueError(
                    'Falta recibo de verificación de check --run con la huella actual; '
                    'ejecuta check --run antes de review APROBADO')
        task['iterations'] += 1
        if task['iterations'] > spec['max_iterations']:
            raise ValueError('Se agotó max_iterations; requiere intervención humana.')
        task['review'] = verdict
        task['review_fingerprint'] = identity['fingerprint'] if verdict == 'APROBADO' else None
        task['review_base'] = identity['base'] if verdict == 'APROBADO' else None
    task['events'].append({'at': now(), 'event': 'revisión', 'verdict': verdict,
                           'evidence': evidence, **identity})
    if verdict == 'RECHAZADO' and task['iterations'] >= spec['max_iterations']:
        spec['state'] = 'pendiente'
        task['events'].append({'at': now(), 'event': 'escalado', 'reason': 'Intentos agotados'})
    dump(path / 'spec.json', spec)
    dump(MEMORY, memory)
    print('Revisión registrada.', 'Escalada al humano.' if spec['state'] == 'pendiente' else '')


def record_odd_retry(memory: dict, slug: str, fact: str, evidence: str) -> None:
    """Incrementa reintentos ODD; al llegar al límite registra y aborta."""
    cfg = config()
    limit = cfg['odd_max_retries']
    tasks = memory.setdefault('tasks', {})
    if slug not in tasks:
        raise ValueError(f'No existe memoria para la tarea {slug}')
    task = tasks[slug]
    path = task_dir(slug)
    spec = load(path / 'spec.json')
    if spec['state'] == 'proceso' and 'ODD' in spec.get('method', {}).get('optional', []):
        _assert_task_authority(path, spec, task)
        _start_correction(task, spec, fact, odd=True)
    current = task.get('odd_retries', 0)
    if type(current) is not int:
        current = 0
    current += 1
    task['odd_retries'] = current
    task.setdefault('events', []).append({
        'at': now(), 'event': 'reintento_odd', 'attempt': current, 'limit': limit,
        'fact': fact, 'evidence': evidence,
    })
    if current >= limit:
        task['events'].append({
            'at': now(), 'event': 'reintentos_agotados', 'attempt': current, 'limit': limit,
            'fact': fact, 'evidence': evidence,
        })
        dump(MEMORY, memory)
        raise ValueError(
            f'Límite de reintentos ODD agotado ({current}/{limit}). '
            f'Detén la subtarea y escala al humano; stacktrace registrado en memory.'
        )


@memory_lock()
def note(fact: str | None, decision: str | None, by: str | None, evidence: str,
         for_task: str | None = None, for_phase: str | None = None,
         progress: str | None = None, discovery: str | None = None) -> None:
    # Se registra una declaración, no una identidad autenticada.
    _reject_if_memory_corrupt()
    kinds = [x for x in (fact, decision, progress, discovery) if x is not None]
    if len(kinds) != 1:
        raise ValueError('Indica exactamente uno de --fact, --decision, --progress o --discovery.')
    if decision is not None and by is None:
        raise ValueError('--decision requiere --by.')
    if by is not None and decision is None:
        raise ValueError('--by solo se admite con --decision.')
    if (for_task is None) != (for_phase is None):
        raise ValueError('Indica --for-task y --for-phase juntos, o ninguno.')
    if for_phase is not None and for_phase not in NOTE_PHASES:
        raise ValueError(f'for_phase debe ser uno de: {", ".join(NOTE_PHASES)}')
    if for_task is not None:
        if fact is None:
            raise ValueError('--for-task/--for-phase solo se admiten con --fact.')
        if not SLUG_RE.fullmatch(for_task):
            raise ValueError('Slug inválido: usa minúsculas, números y guiones; empieza con letra.')
    if any(not text.strip() for text in (fact, decision, by, evidence, progress, discovery)
           if text is not None):
        raise ValueError('Los textos de la nota no pueden estar vacíos.')
    if not MEMORY.exists():
        ensure_init()
    memory = normalize_project(load(MEMORY))
    project = memory['project']
    if for_task is not None and (progress is not None or discovery is not None):
        raise ValueError('--for-task/--for-phase no se admiten con --progress ni --discovery.')
    if progress is not None:
        project['progress'].append({'at': now(), 'text': progress, 'evidence': evidence})
        dump(MEMORY, memory)
        print('Progreso registrado en memory.json (project.progress).')
        return
    if discovery is not None:
        project['discoveries'].append({'at': now(), 'text': discovery, 'evidence': evidence})
        dump(MEMORY, memory)
        print('Descubrimiento registrado en memory.json (project.discoveries).')
        return
    if fact is not None:
        if for_phase == 'odd-retry':
            record_odd_retry(memory, for_task, fact, evidence)
            dump(MEMORY, memory)
            attempt = memory['tasks'][for_task]['odd_retries']
            limit = config()['odd_max_retries']
            reason = evidence.strip()
            emit('retry', taskId=for_task, loop={
                'iteration': attempt, 'retryReason': reason, 'maxIterations': limit,
            }, source={'usage': 'harness', 'reliability': 'medium'})
            emit('iteration', taskId=for_task, loop={
                'iteration': attempt, 'retryReason': None, 'maxIterations': limit,
            }, source={'usage': 'harness', 'reliability': 'medium'})
            print(f'Reintento ODD registrado ({attempt}/{limit}).')
            return
        observations = project.setdefault('observations', [])
        entry = {'at': now(), 'fact': fact, 'evidence': evidence}
        if for_task is not None:
            note_id = next_note_id(observations)
            entry.update({'id': note_id, 'for_task': for_task, 'for_phase': for_phase, 'used_at': None})
            observations.append(entry)
            dump(MEMORY, memory)
            print(f'Nota registrada: {note_id}')
            return
        observations.append(entry)
    else:
        project.setdefault('decisions', []).append({'at': now(), 'by': by, 'decision': decision, 'evidence': evidence})
    dump(MEMORY, memory)
    print('Nota registrada en memory.json.' if fact is not None
          else 'Decisión declarada registrada. No es una firma ni autentica al usuario.')


def count_assertions(target: Path, relative: str) -> int:
    """Recuento estático de aserciones de un archivo Python (definición en assets/arnes-completo.md)."""
    try:
        tree = ast.parse(target.read_bytes(), filename=relative)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as err:
        raise ValueError(f'No se pudo analizar {relative}: {err}') from None
    total = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            total += 1
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and isinstance(node.func.value, ast.Name)):
            receiver, attr = node.func.value.id, node.func.attr
            if (receiver == 'self' and (attr.startswith('assert') or attr == 'fail')) \
                    or (receiver == 'pytest' and attr == 'raises'):
                total += 1
    return total


def assertion_reductions(previous: object, counts: dict[str, int], hashes: dict[str, str]) -> list[dict]:
    """Compara los recuentos registrados con los actuales; una ruta retirada cuenta como 0."""
    if not isinstance(previous, dict):
        raise ValueError(f'sealed_assertions inválido: debe ser un objeto, no {previous!r}')
    reductions: list[dict] = []
    for file, before in previous.items():
        if file in hashes and file not in counts:
            continue  # No Python: se sella solo por hash.
        if type(before) is not int or before < 0:
            raise ValueError(f'sealed_assertions inválido: {file}: {before!r} no es un entero >= 0')
        if counts.get(file, 0) < before:
            reductions.append({'file': file, 'previous': before, 'current': counts.get(file, 0)})
    return reductions


@memory_lock()
def seal(slug: str, by: str, evidence: str) -> None:
    maybe_require_human_terminal('seal', evidence, slug=slug, by=by)
    _reject_if_memory_corrupt()
    _, spec, memory = task_files(slug)
    tests = spec['testing']['protected_tests']
    if not tests:
        raise ValueError('No hay testing.protected_tests; selecciona pruebas concretas.')
    if not by.strip() or not evidence.strip():
        raise ValueError('Se requiere identificación declarada y texto de evidencia explícita.')
    hashes: dict[str, str] = {}
    counts: dict[str, int] = {}
    for test in tests:
        relative = normalized_rel(test)
        target = ROOT / relative
        if not target.is_file() or not target.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError(f'No existe test seguro: {relative}')
        hashes[relative] = hash_file(target)
        if relative.lower().endswith('.py'):
            counts[relative] = count_assertions(target, relative)
        else:
            non_py_count = _val.count_assertions_non_python(target, relative)
            if non_py_count is not None:
                counts[relative] = non_py_count
    task = memory['tasks'][slug]
    reductions = assertion_reductions(task.get('sealed_assertions', {}), counts, hashes)
    note_id = note_ref_id(evidence)
    if reductions:
        detail = 'Reducción de aserciones: ' + '; '.join(
            f"{r['file']}: anterior {r['previous']}, actual {r['current']}" for r in reductions)
        if not note_id:
            raise ValueError(f'{detail}. Hace falta una cita literal del humano: un agente debe pedírsela '
                             "y no redactarla. Forma: note --fact … --evidence '<cita humana>' "
                             '--for-task <slug> --for-phase seal-reduce; '
                             'luego seal … --evidence @note:<id>.')
        try:
            consume_note(memory, note_id, for_phase='seal-reduce', for_task=slug)
        except ValueError as err:
            raise ValueError(f'{detail}. {err}') from None
    elif note_id and agent_may_approve_enabled():
        consume_note(memory, note_id, for_phase='seal', for_task=slug)
    task['sealed_tests'] = hashes
    task['sealed_assertions'] = counts
    event = {'at': now(), 'event': 'sellado_tests', 'by': by, 'evidence': evidence, 'files': list(hashes)}
    if reductions:
        event['assertion_reductions'] = reductions
    task['events'].append(event)
    dump(MEMORY, memory)
    emit('verification', taskId=slug, verification={
        'gate': 'seal', 'passed': True, 'durationMs': None,
    }, source={'usage': 'harness', 'reliability': 'high'})
    print(f'{len(hashes)} pruebas selladas. Versiona memory.json y conserva baseline Git protegido.')


@memory_lock()
def allow_test_command(tokens: list[str], evidence: str) -> None:
    maybe_require_human_terminal('allow-test-command', evidence)
    _reject_if_memory_corrupt()
    if not tokens or any(not isinstance(t, str) or not t.strip() for t in tokens):
        raise ValueError('Se requiere al menos un token no vacío.')
    if not MEMORY.exists():
        ensure_init()
    memory = load(MEMORY)
    note_id = note_ref_id(evidence)
    if note_id and agent_may_approve_enabled():
        consume_note(memory, note_id, for_phase='allow-test', for_task=None)
    project = memory.setdefault('project', {})
    allowed = project.setdefault('allowed_test_commands', [])
    if not isinstance(allowed, list):
        raise ValueError('project.allowed_test_commands inválido')
    allowed.append([t.strip() for t in tokens])
    dump(MEMORY, memory)
    print(f'Prefijo autorizado en allowed_test_commands: {[t.strip() for t in tokens]}')


def commit_check(message: str) -> None:
    if not COMMIT_RE.fullmatch(message):
        raise ValueError('Commit no convencional. Ej.: fix(auth): valida expiración del token')
    print('Mensaje Conventional Commit válido (validación sintáctica básica).')


def git(*args: str) -> str:
    result = subprocess.run(['git', '-c', 'core.quotePath=false', *args], cwd=ROOT, capture_output=True,
                            text=True, encoding='utf-8', check=False)
    if result.returncode != 0:
        raise ValueError(f'git {" ".join(args)} falló: {result.stderr.strip()}')
    return result.stdout


def _git_changed_paths() -> list[str]:
    records, changed = iter(git('status', '--porcelain', '-z', '--untracked-files=all').split('\0')), []
    for record in records:
        if record:
            changed.append(record[3:])
            if 'R' in record[:2] or 'C' in record[:2]:
                changed.append(next(records))  # ruta de origen
    return changed


def _release_slug(version: str) -> str:
    if not RELEASE_VERSION_RE.fullmatch(version or ''):
        raise ValueError(
            f'Versión inválida {version!r}: usa X.Y.Z o X.Y.Z-rc.N (N >= 1).'
        )
    return 'release-v' + version.replace('.', '-')


def _tag_exists(tag: str) -> bool:
    return bool(git('tag', '--list', tag).strip())


def _latest_final_tag() -> str | None:
    tags = [t for t in git('tag', '--merged', 'HEAD', '--list', 'v*').split() if FINAL_TAG_RE.match(t)]
    return max(tags, key=lambda t: tuple(map(int, FINAL_TAG_RE.match(t).groups())), default=None)


def _classify_subject(subject: str) -> tuple[str, int]:
    m = SUBJECT_RE.match(subject)
    if m and m.group(3):
        return 'Incompatible', 3
    if m and m.group(1) == 'feat':
        return 'Añadido', 2
    if m and m.group(1) in ('fix', 'perf'):
        return 'Corregido', 1
    return 'Otros', 0


def release_propose() -> None:
    if git('branch', '--show-current').strip() != 'main':
        raise ValueError('release propose exige la rama main.')
    busy = [p.parent.name for p in sorted((ROOT / 'spec').glob('*/spec.json')) if load(p).get('state') == 'proceso']
    if busy:
        raise ValueError(f'Hay tareas en proceso: {", ".join(busy)}.')
    changed = _git_changed_paths()
    outside = [p for p in changed if not p.startswith('spec/') and p not in ('.microharness/memory.json', '.microharness/memory.lock')]
    if outside:
        raise ValueError(f'Árbol con cambios fuera de spec/ y .microharness/memory.json: {", ".join(outside)}')
    base = _latest_final_tag()
    subjects = git('log', '--reverse', '--format=%s', f'{base}..HEAD' if base else 'HEAD').splitlines()
    level, lines = 0, []  # 3 incompatible, 2 añadido, 1 corregido, 0 sin incremento
    for subject in subjects:
        group, rank = _classify_subject(subject)
        lines.append(f'{group}: {subject}')
        level = max(level, rank)
    if not level:
        raise ValueError('Commits sin incremento; no se publica versión.')
    if base:
        x, y, z = map(int, FINAL_TAG_RE.match(base).groups())
        if x == 0:
            level = 2 if level == 3 else 1
        version = {3: f'{x + 1}.0.0', 2: f'{x}.{y + 1}.0', 1: f'{x}.{y}.{z + 1}'}[level]
    else:
        m = re.search(r"^__version__ = '([^']*)'", (ROOT / '.microharness' / 'sdd.py').read_text(encoding='utf-8'), re.M)
        if not m:
            raise ValueError('No se encontró __version__ en .microharness/sdd.py.')
        version = re.sub(r'-rc\.[0-9]+$', '', m.group(1))
    print(f'Último tag: {base or "(ninguno)"}')
    for line in lines: print(line)
    print(f'Versión propuesta: {version}')


def _format_changelog_bullet(subject: str) -> str:
    m = SUBJECT_RE.match(subject)
    if not m:
        return f'- {subject}'
    scope = (m.group(2) or '')[1:-1]
    desc = subject[m.end():].strip()
    return f'- `{scope}`: {desc}' if scope else f'- {desc}'


def _render_changelog_section(version: str, subjects: list[str]) -> str:
    buckets: dict[str, list[str]] = {'Incompatible': [], 'Añadido': [], 'Corregido': [], 'Otros': []}
    for subject in subjects:
        if subject.startswith(('Merge pull request ', 'Merge branch ')):
            continue
        group, _ = _classify_subject(subject)
        buckets[group].append(_format_changelog_bullet(subject))
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    lines = [f'## [{version}] - {today}', '']
    for group in ('Incompatible', 'Añadido', 'Corregido', 'Otros'):
        if not buckets[group]:
            continue
        lines.append(f'### {group}')
        lines.extend(buckets[group])
        lines.append('')
    if len(lines) == 2:
        lines.extend(['### Otros', '- Sin entradas registradas', ''])
    return '\n'.join(lines)


def _bump_version_file(path: Path, pattern: re.Pattern[str], replacement: str) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding='utf-8')
    updated, count = pattern.subn(replacement, text, count=1)
    if count == 0:
        raise ValueError(f'No se encontró patrón de versión en {path.relative_to(ROOT).as_posix()}.')
    if updated != text:
        path.write_text(updated, encoding='utf-8')
    return True


def release_prepare(version: str) -> None:
    """Actualiza CHANGELOG.md y fuentes de versión para X.Y.Z[-rc.N] dentro de su tarea en proceso."""
    slug = _release_slug(version)
    if git('branch', '--show-current').strip() != 'main':
        raise ValueError('release prepare exige la rama main.')
    changed = _git_changed_paths()
    allowed_prefixes = (f'spec/{slug}/',)
    allowed_exact = {'.microharness/memory.json', '.microharness/memory.lock'}
    outside = [p for p in changed if not p.startswith(allowed_prefixes) and p not in allowed_exact]
    if outside:
        raise ValueError(f'Árbol con cambios fuera de spec/{slug}/ y .microharness/memory.json: {", ".join(outside)}')
    busy = sorted(p.parent.name for p in (ROOT / 'spec').glob('*/spec.json') if load(p).get('state') == 'proceso')
    if busy != [slug]:
        raise ValueError(
            f'release prepare exige exactamente la tarea {slug} en proceso (actuales: {", ".join(busy) or "ninguna"}).'
        )
    tag = f'v{version}'
    if _tag_exists(tag):
        raise ValueError(f'El tag {tag} ya existe.')
    changelog = ROOT / 'CHANGELOG.md'
    if not changelog.is_file():
        raise ValueError('Falta CHANGELOG.md en la raíz.')
    cl_text = changelog.read_text(encoding='utf-8')
    if re.search(rf'^## \[{re.escape(version)}\](?:\s|$)', cl_text, re.M):
        raise ValueError(f'CHANGELOG.md ya contiene una sección para [{version}].')
    base = _latest_final_tag()
    subjects = git('log', '--reverse', '--format=%s', f'{base}..HEAD' if base else 'HEAD').splitlines()
    section = _render_changelog_section(version, subjects)
    marker = re.search(r'^## \[', cl_text, re.M)
    if marker:
        new_cl = cl_text[:marker.start()] + section + '\n' + cl_text[marker.start():]
    else:
        sep = '' if not cl_text or cl_text.endswith('\n\n') else ('\n' if cl_text.endswith('\n') else '\n\n')
        new_cl = cl_text + sep + section
    changelog.write_text(new_cl, encoding='utf-8')
    updated = ['CHANGELOG.md']
    if _bump_version_file(ROOT / '.microharness' / 'sdd.py',
                           re.compile(r"^__version__ = '[^']*'", re.M), f"__version__ = '{version}'"):
        updated.append('.microharness/sdd.py')
    if _bump_version_file(ROOT / '.microharness' / 'metrics.py',
                           re.compile(r"^HARNESS_VERSION = '[^']*'", re.M), f"HARNESS_VERSION = '{version}'"):
        updated.append('.microharness/metrics.py')
    if _bump_version_file(ROOT / 'pyproject.toml',
                           re.compile(r'^version = "[^"]*"', re.M), f'version = "{version}"'):
        updated.append('pyproject.toml')
    print(f'Release {version} preparado ({", ".join(updated)}).')
    print('Revisa CHANGELOG.md y las versiones, ejecuta las pruebas y haz commit antes de release tag.')


def release_tag(version: str) -> None:
    """Crea el tag anotado vX.Y.Z[-rc.N] tras cerrar la tarea release-v... sin hacer push."""
    slug = _release_slug(version)
    if git('branch', '--show-current').strip() != 'main':
        raise ValueError('release tag exige la rama main.')
    changed = _git_changed_paths()
    if changed:
        raise ValueError(f'release tag exige árbol limpio (pendientes: {", ".join(changed)}).')
    busy = [p.parent.name for p in sorted((ROOT / 'spec').glob('*/spec.json')) if load(p).get('state') == 'proceso']
    if busy:
        raise ValueError(f'Hay tareas en proceso: {", ".join(busy)}.')
    spec_path = ROOT / 'spec' / slug / 'spec.json'
    if not spec_path.is_file():
        raise ValueError(f'Falta spec/{slug}/spec.json.')
    if load(spec_path).get('state') != 'terminado':
        raise ValueError(f'La tarea {slug} debe estar en estado terminado.')
    memory = load(MEMORY)
    if not memory.get('tasks', {}).get(slug, {}).get('approvals', {}).get('close'):
        raise ValueError(f'Falta aprobación close registrada para {slug} en memory.json.')
    sdd_text = (ROOT / '.microharness' / 'sdd.py').read_text(encoding='utf-8')
    m = re.search(r"^__version__ = '([^']*)'", sdd_text, re.M)
    if not m or m.group(1) != version:
        current = m.group(1) if m else '(ausente)'
        raise ValueError(f'__version__ en .microharness/sdd.py ({current}) no coincide con {version}.')
    tag = f'v{version}'
    if _tag_exists(tag):
        raise ValueError(f'El tag {tag} ya existe.')
    git('tag', '-a', tag, '-m', f'MicroSDD {version}')
    print(git('show', '--stat', tag).rstrip())
    print('Comandos para publicar (requieren autorización humana explícita):')
    print('  git push origin main')
    print(f'  git push origin {tag}')


def _configure_stdio_utf8() -> None:
    """Evita UnicodeDecodeError al capturar --help/--version en Windows (cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, 'reconfigure', None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding='utf-8')
        except (OSError, ValueError, AttributeError):
            continue


def cmd_detect(as_json: bool = False, write_profile: bool = False) -> int:
    """Detecta stack, linters, herramientas y estilo del proyecto (solo lectura salvo --write-profile)."""
    profile = _detect.detect_project(ROOT)
    if write_profile:
        dump(MEMORY.parent / 'project-profile.json', profile)
    if as_json:
        print(json.dumps(profile, ensure_ascii=False, indent=2))
        return 0
    stacks = ', '.join(profile.get('stacks') or []) or '(ninguno)'
    style = profile.get('style') or {}
    print(f'MicroSDD {__version__} · detect')
    print(f'Stacks: {stacks}' + (' (TypeScript)' if profile.get('has_typescript') else ''))
    print(f"Estilo inferido ({style.get('sample_files', 0)} archivos): "
          f"eol={style.get('eol', 'lf')} indent={style.get('indent_style', 'space')}:{style.get('indent_size', 4)} "
          f"line_length={style.get('line_length', 100)}")
    for stack, items in sorted((profile.get('existing_configs') or {}).items()):
        if items:
            print(f'  config {stack}: {", ".join(items)}')
    if profile.get('suggested_testing_commands'):
        print('Tests sugeridos: ' + ', '.join(' '.join(c) for c in profile['suggested_testing_commands']))
    if profile.get('suggested_validation_checks'):
        checks_txt = ', '.join(
            f"{c['kind']}:{' '.join(c['command'])}" + ('' if c.get('available') else ' (no instalado)')
            for c in profile['suggested_validation_checks']
        )
        print('Checks sugeridos: ' + checks_txt)
    if write_profile:
        print('Perfil guardado en .microharness/project-profile.json.')
    return 0


def cmd_lint_init(apply: bool = False, stacks: list[str] | None = None) -> int:
    """Previsualiza o genera configuraciones de linters calibradas al estilo detectado."""
    if apply:
        require_human_terminal('lint init --apply')
    profile = _detect.detect_project(ROOT)
    plan = _detect.plan_lint_init(ROOT, profile, stacks_filter=stacks)
    entries = plan.get('entries') or []
    print('Plan lint init:')
    if not entries:
        print('  (sin configuraciones aplicables para los stacks detectados)')
    for entry in entries:
        tag = {'create': 'crear', 'keep': 'conservar', 'skip': 'omitir'}.get(entry['action'], entry['action'])
        print(f"  [{tag}] {entry['path']} — {entry['reason']}")
    for hint in plan.get('install_hints') or []:
        print(f'AVISO: {hint}')
    if not apply:
        print('Simulación (--dry-run): no se escribió nada.')
        return 0
    created = _detect.apply_lint_init(ROOT, plan)
    print(f'Archivos creados: {", ".join(created)}' if created else 'Sin archivos nuevos por crear.')
    return 0


def cmd_guard(role: str | None = None, action: str | None = None, path: str | None = None,
              cmd: str | None = None, diff: bool = False, staged: bool = False,
              as_json: bool = False) -> int:
    """Evalúa reglas canónicas del arnés sobre una acción puntual o un diff/índice Git."""
    is_diff_mode = bool(diff or staged)
    if is_diff_mode and any(x is not None for x in (action, path, cmd)):
        raise ValueError('guard: usa --diff/--staged o bien --role/--action, no ambos.')
    policy = _load_policy_mod()
    if is_diff_mode:
        errors = list(policy.evaluate_diff_guard(ROOT, role=role, staged_only=bool(staged)))
        if staged and role is None:
            if MEMORY.is_file():
                try:
                    errors.extend(memory_integrity(load(MEMORY)))
                except (OSError, ValueError) as err:
                    errors.append(f'Memoria ilegible: {err}')
            active_specs = policy._find_active_specs(ROOT)
            run_hygiene = True
            if len(active_specs) == 1:
                val_cfg = active_specs[0].get('validation')
                if isinstance(val_cfg, dict) and val_cfg.get('diff_hygiene') is False:
                    run_hygiene = False
            if run_hygiene:
                staged_files, git_err = policy._git_changed_files(ROOT, staged_only=True)
                if not git_err and staged_files:
                    errors.extend(_val.diff_hygiene_errors(ROOT, staged_files, ['**'], lambda _r, _p: True))
        deduped: list[str] = []
        for err in errors:
            if err not in deduped:
                deduped.append(err)
        if as_json:
            print(json.dumps({
                'ok': not deduped,
                'mode': 'diff',
                'staged': bool(staged),
                'role': role,
                'errors': deduped,
            }, ensure_ascii=False, indent=2))
        elif deduped:
            for err in deduped:
                print('ERROR:', err, file=sys.stderr)
        else:
            print('OK: guard diff sin violaciones.')
        return 0 if not deduped else 1

    if not role or not action:
        raise ValueError('guard requiere --diff/--staged o bien --role y --action.')
    act_low = action.strip().lower()
    if act_low in ('edit', 'write', 'multiedit') and not path:
        raise ValueError(f'guard --action {action} requiere --path.')
    if act_low in ('shell', 'bash', 'exec', 'powershell') and not cmd:
        raise ValueError(f'guard --action {action} requiere --cmd.')
    event = {'role': role, 'action': action, 'path': path, 'command': cmd, 'cwd': str(ROOT)}
    reason = policy.evaluate_tool_call(event)
    if as_json:
        print(json.dumps({
            'ok': reason is None,
            'decision': 'allow' if reason is None else 'deny',
            'reason': reason,
        }, ensure_ascii=False, indent=2))
    elif reason is None:
        print('OK: permitido.')
    else:
        print('ERROR:', reason, file=sys.stderr)
    return 0 if reason is None else 1


def main() -> int:
    _configure_stdio_utf8()
    p = argparse.ArgumentParser(description='MicroSDD · validación y memoria, no orquestación LLM')
    p.add_argument('--version', action='version', version=f'MicroSDD {__version__}')
    sub = p.add_subparsers(dest='command', required=True)
    init_p = sub.add_parser('init'); init_p.add_argument('--detect', action='store_true')
    sub.add_parser('new').add_argument('slug')
    check = sub.add_parser('check'); check.add_argument('slug'); check.add_argument('--run', action='store_true'); check.add_argument('--no-scope', action='store_true')
    check.add_argument('--compact', action='store_true', help='Resume la ejecución y conserva el detalle local.')
    sub.add_parser('handoff').add_argument('slug')
    retry_p = sub.add_parser('retry')
    retry_p.add_argument('slug')
    retry_p.add_argument('--reason', required=True)
    retry_p.add_argument('--transient', action='store_true', help='La causa externa del fallo cambió; documenta el cambio.')
    ap = sub.add_parser('approve'); ap.add_argument('slug'); ap.add_argument('phase', choices=('spec', 'close')); ap.add_argument('--by', required=True); ap.add_argument('--evidence', required=True); ap.add_argument('--force-run', action='store_true', help='Re-ejecuta pruebas en approve close aunque el recibo verification siga vigente.')
    rev = sub.add_parser('review'); rev.add_argument('slug'); rev.add_argument('verdict', choices=('APROBADO', 'RECHAZADO')); rev.add_argument('--evidence', required=True)
    se = sub.add_parser('seal'); se.add_argument('slug'); se.add_argument('--by', required=True); se.add_argument('--evidence', required=True)
    no = sub.add_parser('note')
    no.add_argument('--fact')
    no.add_argument('--decision')
    no.add_argument('--progress')
    no.add_argument('--discovery')
    no.add_argument('--by')
    no.add_argument('--evidence', required=True)
    no.add_argument('--for-task')
    no.add_argument('--for-phase', choices=NOTE_PHASES)
    atc = sub.add_parser('allow-test-command'); atc.add_argument('tokens', nargs='+'); atc.add_argument('--evidence', required=True)
    sub.add_parser('commit-check').add_argument('message')
    rel = sub.add_parser('release')
    rel_sub = rel.add_subparsers(dest='action', required=True)
    rel_sub.add_parser('propose')
    rel_sub.add_parser('prepare').add_argument('version')
    rel_sub.add_parser('tag').add_argument('version')
    corr = sub.add_parser('correct'); corr.add_argument('message', nargs='?', default='')
    crep = sub.add_parser('corrections'); crep.add_argument('--since', required=True)
    doc_p = sub.add_parser('doctor'); doc_p.add_argument('--json', action='store_true', dest='as_json')
    det_p = sub.add_parser('detect')
    det_p.add_argument('--json', action='store_true', dest='as_json')
    det_p.add_argument('--write-profile', action='store_true')
    lint_p = sub.add_parser('lint')
    lint_sub = lint_p.add_subparsers(dest='lint_action', required=True)
    lint_init_p = lint_sub.add_parser('init')
    lint_init_p.add_argument('--dry-run', action='store_true')
    lint_init_p.add_argument('--apply', action='store_true')
    lint_init_p.add_argument('--stack', action='append', choices=('python', 'js-ts', 'go', 'rust', 'kotlin'))
    grd_p = sub.add_parser('guard')
    grd_p.add_argument('--role')
    grd_p.add_argument('--action', choices=('edit', 'write', 'shell', 'read'))
    grd_p.add_argument('--path')
    grd_p.add_argument('--cmd')
    grd_p.add_argument('--diff', action='store_true')
    grd_p.add_argument('--staged', action='store_true')
    grd_p.add_argument('--json', action='store_true', dest='as_json')
    sym_p = sub.add_parser('symbols'); sym_p.add_argument('paths', nargs='*', metavar='ruta')
    args = p.parse_args()
    try:
        if args.command in ('approve', 'seal', 'allow-test-command'):
            maybe_require_human_terminal(args.command, getattr(args, 'evidence', '') or '',
                                         slug=getattr(args, 'slug', None),
                                         phase=getattr(args, 'phase', None),
                                         by=getattr(args, 'by', '') or '')
        if args.command == 'init': ensure_init(detect=args.detect)
        elif args.command == 'new': new(args.slug)
        elif args.command == 'handoff': handoff(args.slug)
        elif args.command == 'retry': retry(args.slug, args.reason, transient=args.transient)
        elif args.command == 'check':
            if args.compact and not args.run:
                raise ValueError('--compact requiere --run.')
            failures = (run_verification(args.slug, scope=not args.no_scope, compact=args.compact)
                        if args.run else validate(args.slug, run=False, scope=not args.no_scope))
            if failures:
                for failure in failures: print('ERROR:', failure, file=sys.stderr)
                return 1
            note_ids = pending_rewrite_notes(args.slug)
            consume_rewrite_notes(args.slug, note_ids)
            print('OK: spec, alcance, hashes y' + (' ejecución de pruebas.' if args.run else ' estructura.'))
        elif args.command == 'approve':
            if args.force_run:
                approve(args.slug, args.phase, args.by, args.evidence, force_run=True)
            else:
                approve(args.slug, args.phase, args.by, args.evidence)
        elif args.command == 'review': review(args.slug, args.verdict, args.evidence)
        elif args.command == 'seal': seal(args.slug, args.by, args.evidence)
        elif args.command == 'note':
            note(args.fact, args.decision, args.by, args.evidence, args.for_task, args.for_phase,
                 progress=args.progress, discovery=args.discovery)
        elif args.command == 'allow-test-command': allow_test_command(args.tokens, args.evidence)
        elif args.command == 'commit-check': commit_check(args.message)
        elif args.command == 'release':
            if args.action == 'propose':
                release_propose()
            elif args.action == 'prepare':
                release_prepare(args.version)
            elif args.action == 'tag':
                release_tag(args.version)
        elif args.command == 'correct': cmd_correct(args.message)
        elif args.command == 'corrections': cmd_corrections(args.since)
        elif args.command == 'doctor': return cmd_doctor(as_json=args.as_json)
        elif args.command == 'detect': return cmd_detect(as_json=args.as_json, write_profile=args.write_profile)
        elif args.command == 'lint':
            if args.lint_action == 'init':
                if args.dry_run and args.apply:
                    raise ValueError('Usa --dry-run o --apply, no ambos.')
                return cmd_lint_init(apply=args.apply, stacks=args.stack)
        elif args.command == 'guard':
            return cmd_guard(
                role=args.role, action=args.action, path=args.path, cmd=args.cmd,
                diff=args.diff, staged=args.staged, as_json=args.as_json,
            )
        elif args.command == 'symbols':
            print(json.dumps(symbols(args.paths), separators=(',', ':')))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print('ERROR:', e, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
