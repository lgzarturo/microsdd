"""Validación multi-stack, higiene de diff, parsers de runners y conteo de aserciones (stdlib)."""
from __future__ import annotations

import re
from pathlib import Path

QUALITY_CHECK_KINDS = ('lint', 'format', 'typecheck', 'security', 'custom')
QUALITY_SCOPE_MODES = ('project', 'changed')
QUALITY_CHECK_KEYS = frozenset({'kind', 'command', 'scope_mode', 'extensions'})
VALIDATION_KEYS = frozenset({'checks', 'diff_hygiene'})

QUALITY_COMMANDS = (
    # Python
    ('ruff', 'check'), ('ruff', 'format', '--check'),
    ('python', '-m', 'ruff'), ('python3', '-m', 'ruff'),
    ('mypy',), ('python', '-m', 'mypy'), ('python3', '-m', 'mypy'),
    ('pyright',), ('flake8',), ('black', '--check'),
    # JS / TS
    ('biome', 'check'), ('biome', 'lint'), ('biome', 'format'), ('npx', 'biome'),
    ('eslint',), ('npx', 'eslint'),
    ('prettier', '--check'), ('npx', 'prettier', '--check'),
    ('tsc', '--noEmit'), ('npx', 'tsc', '--noEmit'),
    ('npm', 'run', 'lint'), ('npm', 'run', 'typecheck'),
    ('pnpm', 'run', 'lint'), ('pnpm', 'run', 'typecheck'),
    ('yarn', 'lint'), ('bun', 'run', 'lint'),
    # Go
    ('gofmt', '-l'), ('go', 'vet'), ('golangci-lint', 'run'),
    # Rust
    ('cargo', 'clippy'), ('cargo', 'fmt', '--check'), ('cargo', 'check'),
    # Kotlin / JVM
    ('ktlint',), ('./gradlew', 'ktlintCheck'), ('./gradlew', 'detekt'), ('./gradlew', 'check'),
    ('gradle', 'ktlintCheck'), ('gradle', 'detekt'),
    ('mvn', 'checkstyle:check'), ('./mvnw', 'checkstyle:check'),
    # PHP
    ('phpstan', 'analyse'), ('./vendor/bin/phpstan', 'analyse'), ('./vendor/bin/pint', '--test'),
)

EXTRA_TEST_COMMANDS = (
    ('vitest', 'run'), ('npx', 'vitest', 'run'), ('npx', 'jest'), ('node', '--test'),
    ('rspec',), ('bundle', 'exec', 'rspec'),
    ('phpunit',), ('./vendor/bin/phpunit',), ('./vendor/bin/pest',),
    ('dotnet', 'test'),
)

TEXT_CODE_EXTS = frozenset({
    '.py', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs',
    '.go', '.rs', '.kt', '.kts', '.java', '.php',
    '.json', '.md', '.yml', '.yaml', '.toml',
})

FITNESS_GENERIC_EXTS = (
    '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs',
    '.go', '.rs', '.kt', '.kts', '.java', '.php',
)

ASSERTION_EXTS = (
    '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs',
    '.go', '.rs', '.kt', '.kts', '.php',
)

_CARGO_PASSED_RE = re.compile(r'test result:\s*ok\.\s*(\d+)\s+passed;')
_EXTRA_RUNNER_RES = (
    re.compile(r'^[ \t]*Tests\s+(?:\d+\s+failed\s*\|\s*)?(\d+)\s+passed\b', re.M),
    re.compile(r'^[ \t]*Tests:\s+(?:[^,\n]*,\s*)?(\d+)\s+passed\b', re.M),
    re.compile(r'^[ \t]*#\s*pass\s+(\d+)\b', re.M),
    re.compile(r'\bOK\s*\((\d+)\s+tests?,'),
    re.compile(r'\b(\d+)\s+examples?,\s+0\s+failures\b'),
    re.compile(r'Passed!\s+-\s+Failed:\s+0,\s+Passed:\s+(\d+)\b'),
    re.compile(r'\b(\d+)\s+tests?\s+completed,\s+0\s+failed\b'),
)

_SECRET_PATTERNS = (
    ('clave privada PEM', re.compile(r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----')),
    ('clave AWS', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('token GitHub', re.compile(r'\bghp_[A-Za-z0-9]{36}\b')),
    ('token GitHub PAT', re.compile(r'\bgithub_pat_[A-Za-z0-9_]{22,}\b')),
    ('clave Anthropic', re.compile(r'\bsk-ant-[A-Za-z0-9_-]{20,}\b')),
    ('token Slack', re.compile(r'\bxox[baprs]-[A-Za-z0-9-]{20,}\b')),
)

_JS_ASSERT_RE = re.compile(r'\bexpect\s*\(|\bassert(?:\.\w+)?\s*\(')
_GO_ASSERT_RE = re.compile(
    r'\b(?:t|b)\.(?:Error|Errorf|Fatal|Fatalf|Fail|FailNow)\s*\(|\b(?:assert|require)\.\w+\s*\(')
_RUST_ASSERT_RE = re.compile(r'\bassert(?:_eq|_ne)?!\s*\(')
_KOTLIN_ASSERT_RE = re.compile(
    r'\bassert(?:Equals|NotEquals|True|False|Null|NotNull|Throws|Fails|FailsWith|'
    r'ContentEquals|Same|NotSame|That)?\s*[<(]')
_PHP_ASSERT_RE = re.compile(r'\$this->assert\w+\s*\(|\bexpect\s*\(')

_ASSERT_RE_BY_EXT = {
    '.js': _JS_ASSERT_RE,
    '.jsx': _JS_ASSERT_RE,
    '.ts': _JS_ASSERT_RE,
    '.tsx': _JS_ASSERT_RE,
    '.mjs': _JS_ASSERT_RE,
    '.cjs': _JS_ASSERT_RE,
    '.go': _GO_ASSERT_RE,
    '.rs': _RUST_ASSERT_RE,
    '.kt': _KOTLIN_ASSERT_RE,
    '.kts': _KOTLIN_ASSERT_RE,
    '.php': _PHP_ASSERT_RE,
}


def parse_extra_test_counts(output: str) -> list[int]:
    """Extrae recuentos de pruebas pasadas para runners adicionales sobre salida normalizada."""
    counts: list[int] = []
    cargo = _CARGO_PASSED_RE.findall(output)
    if cargo:
        counts.append(sum(int(n) for n in cargo))
    for pattern in _EXTRA_RUNNER_RES:
        matches = pattern.findall(output)
        if matches:
            counts.append(int(matches[-1]))
    return counts


def validation_config_errors(spec: dict, allowed_quality: list[tuple[str, ...]], command_allowed_fn) -> list[str]:
    """Valida el bloque opcional `validation` (`checks` y `diff_hygiene`) de `spec.json`."""
    if spec.get('state') == 'terminado' or 'validation' not in spec:
        return []
    val = spec.get('validation')
    if not isinstance(val, dict):
        return ['validation debe ser un objeto']
    errors: list[str] = []
    unknown = sorted(set(val) - VALIDATION_KEYS)
    if unknown:
        errors.append(f'validation: claves no admitidas: {", ".join(unknown)}')
    if 'diff_hygiene' in val and not isinstance(val['diff_hygiene'], bool):
        errors.append('validation.diff_hygiene debe ser booleano')
    if 'checks' not in val:
        return errors
    checks = val.get('checks')
    if not isinstance(checks, list):
        return [*errors, 'validation.checks debe ser una lista de objetos']
    for idx, chk in enumerate(checks):
        tag = f'validation.checks[{idx}]'
        if not isinstance(chk, dict):
            errors.append(f'{tag} debe ser un objeto')
            continue
        chk_unknown = sorted(set(chk) - QUALITY_CHECK_KEYS)
        if chk_unknown:
            errors.append(f'{tag}: claves no admitidas: {", ".join(chk_unknown)}')
        kind = chk.get('kind')
        if kind not in QUALITY_CHECK_KINDS:
            errors.append(f'{tag}.kind debe ser uno de: {", ".join(QUALITY_CHECK_KINDS)}')
        cmd = chk.get('command')
        if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x for x in cmd):
            errors.append(f'{tag}.command debe ser un arreglo no vacío de argumentos')
        elif not command_allowed_fn(cmd, allowed_quality):
            errors.append(f'Comando de validación fuera de la lista blanca: {cmd}')
        scope_mode = chk.get('scope_mode', 'project')
        if scope_mode not in QUALITY_SCOPE_MODES:
            errors.append(f'{tag}.scope_mode debe ser uno de: {", ".join(QUALITY_SCOPE_MODES)}')
        if 'extensions' in chk:
            exts = chk.get('extensions')
            if (not isinstance(exts, list) or not exts or not all(
                    isinstance(e, str) and len(e) >= 2 and e.startswith('.')
                    and not any(c.isspace() for c in e) for e in exts)):
                errors.append(f'{tag}.extensions debe ser una lista no vacía de extensiones (.py, .ts, …)')
    return errors


def diff_hygiene_errors(root: Path, changed: list[str], patterns: list[str], path_allowed_fn) -> list[str]:
    """Comprueba conflictos de merge, secretos de alta confianza y NUL bytes en archivos del alcance."""
    errors: list[str] = []
    for rel in changed:
        try:
            if not path_allowed_fn(rel, patterns):
                continue
        except ValueError:
            continue
        target = root / rel
        if not target.is_file():
            continue
        try:
            raw = target.read_bytes()
        except OSError as err:
            errors.append(f'Higiene diff: {rel} ilegible ({err})')
            continue
        ext = Path(rel).suffix.lower()
        if b'\x00' in raw:
            if ext in TEXT_CODE_EXTS:
                errors.append(f'Higiene diff: {rel} contiene bytes NUL (posible archivo binario corrupto)')
            continue
        text = raw.decode('utf-8', errors='replace')
        lines = text.splitlines()
        if (any(line.startswith('<<<<<<< ') for line in lines)
                and any(line == '=======' for line in lines)
                and any(line.startswith('>>>>>>> ') for line in lines)):
            errors.append(f'Higiene diff: {rel} contiene marcadores de conflicto de merge sin resolver')
        for label, pat in _SECRET_PATTERNS:
            if pat.search(text):
                errors.append(f'Higiene diff: {rel} contiene posible secreto de alta confianza ({label})')
    return errors


def measure_generic_lines(data: bytes) -> int:
    """Conteo de líneas físicas compatible con measure_python."""
    pieces = re.split(rb'\r\n|\r|\n', data)
    return len(pieces) - (pieces[-1] == b'')


def _strip_c_style_comments(text: str) -> str:
    """Elimina comentarios `//` y `/* ... */` conservando cadenas literales."""
    out: list[str] = []
    i = 0
    n = len(text)
    quote = ''
    while i < n:
        ch = text[i]
        if quote:
            out.append(ch)
            if ch == '\\' and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = ''
            i += 1
            continue
        if ch in ("'", '"', '`'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == '/' and i + 1 < n:
            nxt = text[i + 1]
            if nxt == '/':
                i += 2
                while i < n and text[i] not in ('\n', '\r'):
                    i += 1
                continue
            if nxt == '*':
                i += 2
                while i + 1 < n and not (text[i] == '*' and text[i + 1] == '/'):
                    i += 1
                i += 2 if i + 1 < n else 1
                continue
        out.append(ch)
        i += 1
    return ''.join(out)


def count_assertions_non_python(target: Path, relative: str) -> int | None:
    """Recuento estático heurístico para tests JS/TS, Go, Rust, Kotlin y PHP; None en otros formatos."""
    ext = Path(relative).suffix.lower()
    pattern = _ASSERT_RE_BY_EXT.get(ext)
    if pattern is None:
        return None
    try:
        text = target.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as err:
        raise ValueError(f'No se pudo analizar {relative}: {err}') from None
    cleaned = _strip_c_style_comments(text)
    return len(pattern.findall(cleaned))
