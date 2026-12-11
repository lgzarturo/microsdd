"""Detección determinista de stack, estilo de código y generación no invasiva de linters (stdlib)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

IGNORED_DIRS = frozenset({
    '.git', '__pycache__', 'node_modules', '.venv', 'venv', 'env',
    'target', 'build', 'dist', '.gradle', 'vendor', '.idea',
    '.microharness', '.claude', 'spec', 'historial',
})
SUPPORTED_STACKS = ('python', 'js-ts', 'go', 'rust', 'kotlin')
EXT_TO_STACK = {
    '.py': 'python',
    '.js': 'js-ts',
    '.jsx': 'js-ts',
    '.ts': 'js-ts',
    '.tsx': 'js-ts',
    '.mjs': 'js-ts',
    '.cjs': 'js-ts',
    '.go': 'go',
    '.rs': 'rust',
    '.kt': 'kotlin',
    '.kts': 'kotlin',
}
MAX_SAMPLE_BYTES = 262144
_SINGLE_Q_RE = re.compile(r"(?<![A-Za-z0-9_\\'\"])'[^'\n\\]{1,80}'(?!')")
_DOUBLE_Q_RE = re.compile(r'(?<![A-Za-z0-9_\\\'"])"[^"\n\\]{1,80}"(?!")')


def _is_ignored_rel(rel: str) -> bool:
    parts = Path(rel).parts
    return bool(parts) and parts[0] in IGNORED_DIRS


def list_project_files(root: Path) -> list[str]:
    """Lista rutas relativas POSIX ordenadas del proyecto, priorizando git ls-files."""
    if (root / '.git').exists():
        res = subprocess.run(
            ['git', 'ls-files', '-z'], cwd=root, capture_output=True, check=False)
        if res.returncode == 0 and res.stdout:
            files = [
                os.fsdecode(chunk) for chunk in res.stdout.split(b'\x00')
                if chunk and not _is_ignored_rel(os.fsdecode(chunk))
            ]
            if files:
                return sorted(set(files))
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not d.startswith('.git'))
        rel_dir = Path(dirpath).relative_to(root)
        for fname in sorted(filenames):
            rel = (rel_dir / fname).as_posix() if str(rel_dir) != '.' else fname
            if not _is_ignored_rel(rel):
                found.append(rel)
    return sorted(found)


def _read_text_safe(path: Path) -> str:
    if not path.is_file():
        return ''
    try:
        return path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def detect_stacks(root: Path, files: list[str]) -> tuple[list[str], bool]:
    """Detecta ecosistemas presentes y si hay TypeScript."""
    found: set[str] = set()
    if any((root / m).is_file() for m in ('pyproject.toml', 'setup.py', 'setup.cfg', 'requirements.txt', 'Pipfile', 'uv.lock')):
        found.add('python')
    if any((root / m).is_file() for m in ('package.json', 'tsconfig.json', 'deno.json')):
        found.add('js-ts')
    if (root / 'go.mod').is_file():
        found.add('go')
    if (root / 'Cargo.toml').is_file():
        found.add('rust')
    if (root / 'build.gradle.kts').is_file() or (root / 'settings.gradle.kts').is_file():
        found.add('kotlin')
    elif 'kotlin' in _read_text_safe(root / 'build.gradle').lower():
        found.add('kotlin')

    has_ts = (root / 'tsconfig.json').is_file()
    for rel in files:
        ext = Path(rel).suffix.lower()
        stack = EXT_TO_STACK.get(ext)
        if stack:
            found.add(stack)
        if ext in ('.ts', '.tsx'):
            has_ts = True
    return [s for s in SUPPORTED_STACKS if s in found], has_ts


def detect_existing_linters(root: Path) -> dict[str, list[str]]:
    """Detecta configuraciones existentes de linters/formatters por ecosistema."""
    found: dict[str, list[str]] = {
        'common': [], 'python': [], 'js-ts': [], 'go': [], 'rust': [], 'kotlin': [],
    }
    if (root / '.editorconfig').is_file():
        found['common'].append('.editorconfig')

    # Python
    for name in ('ruff.toml', '.ruff.toml', '.flake8', '.pylintrc', 'mypy.ini', '.mypy.ini', 'pyrightconfig.json'):
        if (root / name).is_file():
            found['python'].append(name)
    pyproject = _read_text_safe(root / 'pyproject.toml')
    for section in ('[tool.ruff', '[tool.mypy', '[tool.pyright', '[tool.black'):
        if section in pyproject:
            found['python'].append(f'pyproject.toml:{section}]')
    if '[flake8]' in _read_text_safe(root / 'setup.cfg'):
        found['python'].append('setup.cfg:[flake8]')

    # JS / TS
    js_candidates = (
        'biome.json', 'biome.jsonc', 'tsconfig.json',
        'eslint.config.js', 'eslint.config.mjs', 'eslint.config.cjs', 'eslint.config.ts',
        '.eslintrc', '.eslintrc.json', '.eslintrc.js', '.eslintrc.cjs', '.eslintrc.yml', '.eslintrc.yaml',
        '.prettierrc', '.prettierrc.json', '.prettierrc.js', '.prettierrc.cjs', '.prettierrc.yml', '.prettierrc.yaml',
        'prettier.config.js', 'prettier.config.mjs', 'prettier.config.cjs',
    )
    for name in js_candidates:
        if (root / name).is_file():
            found['js-ts'].append(name)

    # Go
    for name in ('.golangci.yml', '.golangci.yaml', '.golangci.toml', '.golangci.json'):
        if (root / name).is_file():
            found['go'].append(name)

    # Rust
    for name in ('rustfmt.toml', '.rustfmt.toml', 'clippy.toml', '.clippy.toml'):
        if (root / name).is_file():
            found['rust'].append(name)

    # Kotlin
    for name in ('.ktlint', 'detekt.yml', 'config/detekt/detekt.yml'):
        if (root / name).is_file():
            found['kotlin'].append(name)
    if 'ktlint_' in _read_text_safe(root / '.editorconfig'):
        found['kotlin'].append('.editorconfig:ktlint')
    gradle_kts = _read_text_safe(root / 'build.gradle.kts').lower()
    if 'ktlint' in gradle_kts:
        found['kotlin'].append('build.gradle.kts:ktlint')
    if 'detekt' in gradle_kts:
        found['kotlin'].append('build.gradle.kts:detekt')
    return found


def _local_bin_exists(root: Path, tool: str) -> bool:
    suffixes = ('.exe', '.cmd', '.bat', '') if os.name == 'nt' else ('',)
    search_dirs = [
        root / '.venv' / ('Scripts' if os.name == 'nt' else 'bin'),
        root / 'node_modules' / '.bin',
    ]
    for folder in search_dirs:
        for suf in suffixes:
            if (folder / f'{tool}{suf}').is_file():
                return True
    return shutil.which(tool) is not None


def detect_available_tools(root: Path) -> dict[str, bool]:
    """Comprueba qué ejecutables están disponibles localmente o en PATH."""
    tools = (
        'ruff', 'mypy', 'pyright', 'pytest',
        'biome', 'eslint', 'prettier', 'tsc', 'vitest', 'jest', 'node', 'npm', 'pnpm', 'yarn', 'bun',
        'gofmt', 'go', 'golangci-lint', 'cargo', 'ktlint', 'gradle',
    )
    avail = {name: _local_bin_exists(root, name) for name in tools}
    avail['./gradlew'] = (root / ('gradlew.bat' if os.name == 'nt' else 'gradlew')).is_file()
    return avail


def _snap_line_length(lengths: list[int]) -> int:
    if not lengths:
        return 100
    ordered = sorted(lengths)
    idx = int(0.95 * (len(ordered) - 1))
    p95 = ordered[idx]
    for target in (80, 88, 100):
        if p95 <= target:
            return target
    return 120


def infer_code_style(root: Path, files: list[str], *, max_files: int = 60) -> dict:
    """Infiere estilo determinista (EOL, indentación, longitud de línea, comillas) sobre muestra ordenada."""
    sample = [f for f in files if Path(f).suffix.lower() in EXT_TO_STACK][:max_files]
    crlf_count = 0
    lf_count = 0
    final_nl_yes = 0
    final_nl_no = 0
    line_lengths: list[int] = []
    tab_by_stack: dict[str, int] = {}
    space_by_stack: dict[str, int] = {}
    two_by_stack: dict[str, int] = {}
    four_by_stack: dict[str, int] = {}
    single_q: dict[str, int] = {'python': 0, 'js-ts': 0}
    double_q: dict[str, int] = {'python': 0, 'js-ts': 0}
    js_semi_yes = 0
    js_semi_no = 0
    analyzed = 0

    for rel in sample:
        stack = EXT_TO_STACK[Path(rel).suffix.lower()]
        target = root / rel
        if not target.is_file():
            continue
        try:
            raw = target.read_bytes()
        except OSError:
            continue
        if len(raw) > MAX_SAMPLE_BYTES or b'\x00' in raw:
            continue
        analyzed += 1
        if raw:
            if raw.endswith(b'\n'):
                final_nl_yes += 1
            else:
                final_nl_no += 1
        crlf = raw.count(b'\r\n')
        lf = raw.count(b'\n') - crlf
        crlf_count += crlf
        lf_count += lf

        text = raw.decode('utf-8', errors='replace')
        prev_spaces = 0
        for line in text.splitlines():
            if not line.strip():
                continue
            line_lengths.append(len(line))
            if line[0] == '\t':
                tab_by_stack[stack] = tab_by_stack.get(stack, 0) + 1
                prev_spaces = 0
            elif line[0] == ' ':
                space_by_stack[stack] = space_by_stack.get(stack, 0) + 1
                n_spaces = len(line) - len(line.lstrip(' '))
                delta = n_spaces - prev_spaces
                if n_spaces % 4 != 0 and n_spaces % 2 == 0:
                    two_by_stack[stack] = two_by_stack.get(stack, 0) + 2
                elif delta == 2:
                    two_by_stack[stack] = two_by_stack.get(stack, 0) + 1
                elif delta == 4 or (n_spaces >= 4 and n_spaces % 4 == 0):
                    four_by_stack[stack] = four_by_stack.get(stack, 0) + 1
                prev_spaces = n_spaces
            else:
                prev_spaces = 0
        if stack in ('python', 'js-ts'):
            single_q[stack] += len(_SINGLE_Q_RE.findall(text))
            double_q[stack] += len(_DOUBLE_Q_RE.findall(text))
        if stack == 'js-ts':
            for raw_line in text.splitlines():
                stripped = raw_line.strip()
                if not stripped or stripped.startswith(('//', '/*', '*', 'import ', 'export {')):
                    continue
                if stripped.endswith(';'):
                    js_semi_yes += 1
                elif stripped[-1].isalnum() or stripped[-1] in (')', ']', "'", '"', '`'):
                    js_semi_no += 1

    indent_by_stack: dict[str, dict[str, int | str]] = {}
    for stack in SUPPORTED_STACKS:
        tabs = tab_by_stack.get(stack, 0)
        spaces = space_by_stack.get(stack, 0)
        if tabs > spaces or (stack == 'go' and tabs >= 0 and spaces == 0):
            indent_by_stack[stack] = {'style': 'tab', 'size': 4}
        else:
            default_size = 2 if stack == 'js-ts' and two_by_stack.get(stack, 0) == 0 and four_by_stack.get(stack, 0) == 0 else 4
            size = 2 if two_by_stack.get(stack, 0) > four_by_stack.get(stack, 0) else default_size
            indent_by_stack[stack] = {'style': 'space', 'size': size}

    non_go_tabs = sum(v for k, v in tab_by_stack.items() if k != 'go')
    non_go_spaces = sum(v for k, v in space_by_stack.items() if k != 'go')
    global_indent_style = 'tab' if non_go_tabs > non_go_spaces else 'space'
    non_go_two = sum(v for k, v in two_by_stack.items() if k != 'go')
    non_go_four = sum(v for k, v in four_by_stack.items() if k != 'go')
    global_indent_size = 2 if non_go_two > non_go_four else 4

    return {
        'sample_files': analyzed,
        'eol': 'crlf' if crlf_count > lf_count else 'lf',
        'insert_final_newline': final_nl_yes >= final_nl_no,
        'indent_style': global_indent_style,
        'indent_size': global_indent_size,
        'indent_by_stack': indent_by_stack,
        'line_length': _snap_line_length(line_lengths),
        'quote_style': {
            'python': 'single' if single_q['python'] >= double_q['python'] else 'double',
            'js-ts': 'single' if single_q['js-ts'] >= double_q['js-ts'] else 'double',
        },
        'semicolons': js_semi_yes >= js_semi_no,
    }


def _read_pkg_json(root: Path) -> dict:
    pkg = root / 'package.json'
    if not pkg.is_file():
        return {}
    try:
        data = json.loads(pkg.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def suggest_commands(root: Path, stacks: list[str], has_typescript: bool,
                     existing_configs: dict[str, list[str]], available_tools: dict[str, bool]) -> tuple[list[list[str]], list[dict]]:
    """Propone comandos de prueba y checks estáticos alineados con las listas blancas de sdd.py."""
    testing: list[list[str]] = []
    checks: list[dict] = []
    pyproject = _read_text_safe(root / 'pyproject.toml').lower()
    pkg = _read_pkg_json(root)
    pkg_deps = {
        **(pkg.get('dependencies') if isinstance(pkg.get('dependencies'), dict) else {}),
        **(pkg.get('devDependencies') if isinstance(pkg.get('devDependencies'), dict) else {}),
    }
    pkg_scripts = pkg.get('scripts') if isinstance(pkg.get('scripts'), dict) else {}

    if 'python' in stacks:
        if available_tools.get('pytest') or 'pytest' in pyproject:
            testing.append(['python', '-m', 'pytest'])
        else:
            testing.append(['python', '-m', 'unittest'])
        checks.append({
            'kind': 'lint', 'command': ['ruff', 'check'],
            'scope_mode': 'changed', 'extensions': ['.py'],
            'available': bool(available_tools.get('ruff')),
        })
        if available_tools.get('mypy') or any('mypy' in c for c in existing_configs.get('python', [])):
            checks.append({
                'kind': 'typecheck', 'command': ['mypy', '.'],
                'scope_mode': 'project', 'available': bool(available_tools.get('mypy')),
            })

    if 'js-ts' in stacks:
        if available_tools.get('vitest') or 'vitest' in pkg_deps:
            testing.append(['vitest', 'run'])
        elif available_tools.get('jest') or 'jest' in pkg_deps:
            testing.append(['npx', 'jest'])
        elif isinstance(pkg_scripts.get('test'), str) and pkg_scripts['test'].strip():
            testing.append(['npm', 'test'])
        else:
            testing.append(['node', '--test'])

        js_confs = existing_configs.get('js-ts', [])
        has_eslint = any('eslint' in c for c in js_confs)
        has_prettier = any('prettier' in c for c in js_confs)
        has_biome = any('biome' in c for c in js_confs)
        if has_eslint:
            checks.append({
                'kind': 'lint', 'command': ['eslint'],
                'scope_mode': 'changed', 'extensions': ['.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'],
                'available': bool(available_tools.get('eslint')),
            })
        if has_prettier:
            checks.append({
                'kind': 'format', 'command': ['prettier', '--check'],
                'scope_mode': 'changed', 'extensions': ['.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'],
                'available': bool(available_tools.get('prettier')),
            })
        if has_biome or (not has_eslint and not has_prettier):
            checks.append({
                'kind': 'lint', 'command': ['biome', 'check'],
                'scope_mode': 'changed', 'extensions': ['.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'],
                'available': bool(available_tools.get('biome')),
            })
        if has_typescript:
            checks.append({
                'kind': 'typecheck', 'command': ['tsc', '--noEmit'],
                'scope_mode': 'project', 'available': bool(available_tools.get('tsc')),
            })

    if 'go' in stacks:
        testing.append(['go', 'test', './...'])
        checks.append({
            'kind': 'format', 'command': ['gofmt', '-l'],
            'scope_mode': 'changed', 'extensions': ['.go'],
            'available': bool(available_tools.get('gofmt')),
        })
        checks.append({
            'kind': 'lint', 'command': ['go', 'vet', './...'],
            'scope_mode': 'project', 'available': bool(available_tools.get('go')),
        })
        if available_tools.get('golangci-lint') or existing_configs.get('go'):
            checks.append({
                'kind': 'lint', 'command': ['golangci-lint', 'run'],
                'scope_mode': 'project', 'available': bool(available_tools.get('golangci-lint')),
            })

    if 'rust' in stacks:
        testing.append(['cargo', 'test'])
        checks.append({
            'kind': 'format', 'command': ['cargo', 'fmt', '--check'],
            'scope_mode': 'project', 'available': bool(available_tools.get('cargo')),
        })
        checks.append({
            'kind': 'lint', 'command': ['cargo', 'clippy'],
            'scope_mode': 'project', 'available': bool(available_tools.get('cargo')),
        })

    if 'kotlin' in stacks:
        has_wrapper = bool(available_tools.get('./gradlew'))
        testing.append(['./gradlew', 'test'] if has_wrapper else ['gradle', 'test'])
        kt_confs = existing_configs.get('kotlin', [])
        if any('detekt' in c for c in kt_confs):
            checks.append({
                'kind': 'lint', 'command': ['./gradlew' if has_wrapper else 'gradle', 'detekt'],
                'scope_mode': 'project', 'available': has_wrapper or bool(available_tools.get('gradle')),
            })
        elif any('ktlint' in c for c in kt_confs) or has_wrapper:
            checks.append({
                'kind': 'lint', 'command': ['./gradlew', 'ktlintCheck'] if has_wrapper else ['ktlint'],
                'scope_mode': 'project' if has_wrapper else 'changed',
                **({} if has_wrapper else {'extensions': ['.kt', '.kts']}),
                'available': has_wrapper or bool(available_tools.get('ktlint')),
            })
        else:
            checks.append({
                'kind': 'lint', 'command': ['ktlint'],
                'scope_mode': 'changed', 'extensions': ['.kt', '.kts'],
                'available': bool(available_tools.get('ktlint')),
            })

    return testing, checks


def detect_project(root: Path) -> dict:
    """Ejecuta detección completa (solo lectura) de stacks, herramientas, estilo y comandos."""
    files = list_project_files(root)
    stacks, has_ts = detect_stacks(root, files)
    existing = detect_existing_linters(root)
    available = detect_available_tools(root)
    style = infer_code_style(root, files)
    testing_cmds, val_checks = suggest_commands(root, stacks, has_ts, existing, available)
    return {
        'schema_version': 1,
        'stacks': stacks,
        'has_typescript': has_ts,
        'existing_configs': existing,
        'available_tools': available,
        'style': style,
        'suggested_testing_commands': testing_cmds,
        'suggested_validation_checks': val_checks,
    }


def _render_editorconfig(style: dict, stacks: list[str]) -> str:
    eol = style.get('eol', 'lf')
    nl = 'true' if style.get('insert_final_newline', True) else 'false'
    ind_style = style.get('indent_style', 'space')
    ind_size = style.get('indent_size', 4)
    max_len = style.get('line_length', 100)
    by_stack = style.get('indent_by_stack', {})

    lines = [
        'root = true',
        '',
        '[*]',
        'charset = utf-8',
        f'end_of_line = {eol}',
        f'insert_final_newline = {nl}',
        'trim_trailing_whitespace = true',
        f'indent_style = {ind_style}',
        f'indent_size = {ind_size}',
        f'max_line_length = {max_len}',
    ]
    if 'python' in stacks:
        py_sz = by_stack.get('python', {}).get('size', 4)
        lines += ['', '[*.py]', 'indent_style = space', f'indent_size = {py_sz}']
    if 'js-ts' in stacks:
        js_sz = by_stack.get('js-ts', {}).get('size', 2)
        lines += ['', '[*.{js,jsx,ts,tsx,mjs,cjs,json}]', 'indent_style = space', f'indent_size = {js_sz}']
    if 'go' in stacks:
        lines += ['', '[*.go]', 'indent_style = tab', 'indent_size = 4']
    if 'rust' in stacks:
        rs_sz = by_stack.get('rust', {}).get('size', 4)
        lines += ['', '[*.rs]', 'indent_style = space', f'indent_size = {rs_sz}']
    if 'kotlin' in stacks:
        kt_sz = by_stack.get('kotlin', {}).get('size', 4)
        lines += [
            '', '[*.{kt,kts}]', 'indent_style = space', f'indent_size = {kt_sz}',
            f'max_line_length = {max_len}', 'ktlint_code_style = intellij_idea',
        ]
    return '\n'.join(lines) + '\n'


def _render_ruff_toml(style: dict) -> str:
    py_sz = style.get('indent_by_stack', {}).get('python', {}).get('size', 4)
    line_len = style.get('line_length', 100)
    quote = style.get('quote_style', {}).get('python', 'single')
    return (
        f'line-length = {line_len}\n'
        f'indent-width = {py_sz}\n\n'
        f'[lint]\n'
        f'select = ["E", "F", "I", "UP", "B"]\n\n'
        f'[format]\n'
        f'quote-style = "{quote}"\n'
    )


def _render_biome_json(style: dict) -> str:
    js_ind = style.get('indent_by_stack', {}).get('js-ts', {})
    ind_style = js_ind.get('style', 'space')
    ind_width = js_ind.get('size', 2)
    eol = style.get('eol', 'lf')
    line_len = style.get('line_length', 100)
    quote = style.get('quote_style', {}).get('js-ts', 'single')
    semicolons = 'always' if style.get('semicolons', True) else 'asNeeded'
    payload = {
        'formatter': {
            'enabled': True,
            'indentStyle': ind_style,
            'indentWidth': ind_width,
            'lineWidth': line_len,
            'lineEnding': eol,
        },
        'linter': {
            'enabled': True,
            'rules': {'recommended': True},
        },
        'javascript': {
            'formatter': {
                'quoteStyle': quote,
                'semicolons': semicolons,
            },
        },
    }
    return json.dumps(payload, indent=2) + '\n'


def _render_golangci_yml() -> str:
    return (
        'linters:\n'
        '  enable:\n'
        '    - errcheck\n'
        '    - govet\n'
        '    - ineffassign\n'
        '    - staticcheck\n'
        '    - unused\n'
    )


def _render_rustfmt_toml(style: dict) -> str:
    rs_ind = style.get('indent_by_stack', {}).get('rust', {})
    hard_tabs = 'true' if rs_ind.get('style') == 'tab' else 'false'
    tab_spaces = rs_ind.get('size', 4)
    max_width = style.get('line_length', 100)
    return (
        'edition = "2021"\n'
        f'max_width = {max_width}\n'
        f'tab_spaces = {tab_spaces}\n'
        f'hard_tabs = {hard_tabs}\n'
    )


def plan_lint_init(root: Path, profile: dict, *, stacks_filter: list[str] | None = None) -> dict:
    """Construye plan no invasivo de linters calibrados al estilo detectado."""
    stacks = list(profile.get('stacks') or [])
    if stacks_filter:
        allowed = set(stacks_filter)
        stacks = [s for s in stacks if s in allowed]
    existing = profile.get('existing_configs') or {}
    available = profile.get('available_tools') or {}
    style = profile.get('style') or {}

    entries: list[dict] = []
    hints: list[str] = []

    if (root / '.editorconfig').is_file():
        entries.append({'path': '.editorconfig', 'action': 'keep', 'reason': 'ya existe en disco', 'content': None})
    elif stacks:
        entries.append({
            'path': '.editorconfig', 'action': 'create',
            'reason': 'formato base transversal calibrado al proyecto',
            'content': _render_editorconfig(style, stacks),
        })

    if 'python' in stacks:
        py_confs = existing.get('python', [])
        if any('ruff' in c or 'flake8' in c for c in py_confs):
            entries.append({'path': 'ruff.toml', 'action': 'skip', 'reason': f'ya configurado ({py_confs[0]})', 'content': None})
        else:
            entries.append({
                'path': 'ruff.toml', 'action': 'create',
                'reason': 'linter/formatter Python calibrado',
                'content': _render_ruff_toml(style),
            })
        if not available.get('ruff'):
            hints.append('Python ruff no encontrado: instala con `uv tool install ruff` o `pip install ruff`')

    if 'js-ts' in stacks:
        js_confs = [c for c in existing.get('js-ts', []) if c != 'tsconfig.json']
        if js_confs:
            entries.append({'path': 'biome.json', 'action': 'skip', 'reason': f'ya configurado ({js_confs[0]})', 'content': None})
        else:
            entries.append({
                'path': 'biome.json', 'action': 'create',
                'reason': 'linter/formatter JS/TS calibrado',
                'content': _render_biome_json(style),
            })
            if not available.get('biome'):
                hints.append('Biome no encontrado: instala con `npm i -D @biomejs/biome`')

    if 'go' in stacks:
        go_confs = existing.get('go', [])
        if go_confs:
            entries.append({'path': '.golangci.yml', 'action': 'skip', 'reason': f'ya configurado ({go_confs[0]})', 'content': None})
        else:
            entries.append({
                'path': '.golangci.yml', 'action': 'create',
                'reason': 'linter Go estándar',
                'content': _render_golangci_yml(),
            })
        if not available.get('golangci-lint'):
            hints.append('golangci-lint no encontrado: instala con `go install github.com/golangci/golangci-lint/cmd/golangci-lint@latest`')

    if 'rust' in stacks:
        rs_confs = existing.get('rust', [])
        if any('rustfmt' in c for c in rs_confs):
            entries.append({'path': 'rustfmt.toml', 'action': 'skip', 'reason': f'ya configurado ({rs_confs[0]})', 'content': None})
        else:
            entries.append({
                'path': 'rustfmt.toml', 'action': 'create',
                'reason': 'formatter Rust calibrado',
                'content': _render_rustfmt_toml(style),
            })

    if 'kotlin' in stacks and not available.get('./gradlew') and not available.get('ktlint'):
        hints.append('Kotlin ktlint no encontrado: instala ktlint o usa `./gradlew ktlintCheck`')

    return {
        'entries': entries,
        'install_hints': hints,
        'suggested_validation_checks': profile.get('suggested_validation_checks', []),
    }


def apply_lint_init(root: Path, plan: dict) -> list[str]:
    """Aplica únicamente archivos con action=='create', sin sobrescribir existentes."""
    to_create = [e for e in plan.get('entries', []) if e.get('action') == 'create']
    for entry in to_create:
        target = root / entry['path']
        if target.exists():
            raise ValueError(f'No se sobrescribe archivo existente: {entry["path"]}')
    created: list[str] = []
    for entry in to_create:
        target = root / entry['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(entry['content'], encoding='utf-8')
        created.append(entry['path'])
    return created
