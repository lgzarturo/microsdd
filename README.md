# MicroSDD for Claude Opus 5.5

> [!WARNING]
> MicroSDD es un **micro arnés por proyecto**: se instala en la raíz de cada repositorio Git, es agnóstico al stack y trabaja sobre el código base de ese repositorio. **No es un arnés global** ni una configuración de `~/.claude`; el instalador rechaza el directorio home y cualquier ruta bajo `~/.claude`.

> **Propósito:** código mínimo, correcto, verificable y trazable. Agnóstico al stack y al agente (`claude-code` como adaptador predeterminado, más `agents-md` y `git-hooks`). Sin SDK, servidor, base de datos ni dependencia de Python aparte de la biblioteca estándar.

Para colaborar en este repositorio con Codex, consulta [AGENTS.md](AGENTS.md). La [skill local](.agents/skills/microsdd/SKILL.md) guía el uso del arnés. El instalador no distribuye esta guía a otros proyectos.

## 1. Requisitos

| Requisito | Versión | Para qué |
|---|---|---|
| **Python** | 3.10+ | Ejecuta `.microharness/sdd.py`, `.microharness/policy.py` y adaptadores (solo biblioteca estándar). |
| **uv** | reciente, ejecutable real en `PATH` (`uv.exe` en Windows) | Solo requerido por el adaptador `claude-code` (`PreToolUse`: `uv run --no-project …/pretool.py`). |
| Git | reciente | Alcance por diff y hooks `pre-commit`/`commit-msg`; el instalador exige la raíz del repo. |
| Claude Code *(opcional)* | ≥ 2.1.295 | Para `--adapter claude-code` (`onFailure: block`, agente predeterminado y `PreToolUse`). Otros agentes usan `agents-md` + `git-hooks` + `sdd.py guard`. |

En **Windows 11** usa PowerShell 7 o `cmd` con los lanzadores del arnés; **no hace falta Git Bash** para el CLI del arnés. En Unix/macOS sigue disponible `sh .microharness/python.sh`.

Instalación recomendada de uv: https://docs.astral.sh/uv/

Comprobación rápida (misma semántica en todas las plataformas):

```bash
uv --version
python .microharness/sdd.py --version
python .microharness/sdd.py doctor
python .microharness/sdd.py --help
```

```powershell
uv --version
python .microharness\sdd.py --version
python .microharness\sdd.py doctor
.\.microharness\python.ps1 .microharness\sdd.py --help
```

Worktrees Git: `microsdd worktree sync <ruta>` (humano, TTY); ver [assets/windows-worktrees.md](assets/windows-worktrees.md). Detalle del lanzador: [assets/arnes-completo.md](assets/arnes-completo.md). CI: `.github/workflows/tests.yml` (unittest en Ubuntu y Windows).

## 2. Instalación por proyecto

Desde la raíz de un repositorio Git (idealmente rama nueva y working tree limpio):

```bash
uvx --from git+https://github.com/lgzarturo/microsdd microsdd install --dry-run
uvx --from git+https://github.com/lgzarturo/microsdd microsdd install
```

Conviene fijar un tag revisado: `uvx --from git+https://github.com/lgzarturo/microsdd@<tag> microsdd install`.

| Flag | Efecto |
|---|---|
| `--target RUTA` | Raíz del destino (debe ser `git rev-parse --show-toplevel`). |
| `--dry-run` | Plan sin escribir. |
| `--force` | Actualiza solo archivos propios del arnés en conflicto (y reemplaza `core.hooksPath` si aplica). |
| `--adapter NOMBRE` | Adaptador(es): `claude-code` (default), `agents-md`, `git-hooks` o `all` (repetible o por coma). |
| `--with-metrics` | Instala `metrics.py`, `pricing.json` y hooks asíncronos opcionales. |

Ejemplos agnósticos al agente (sin requerir `uv` ni `.claude/`):

```bash
uvx --from git+https://github.com/lgzarturo/microsdd microsdd install --adapter agents-md --adapter git-hooks
uvx --from git+https://github.com/lgzarturo/microsdd microsdd install --adapter all
python .microharness/sdd.py init --detect
python .microharness/sdd.py detect
python .microharness/sdd.py lint init --dry-run
python .microharness/sdd.py lint init --apply
```

**Fusión de `.claude/settings.json`:** si no existe, se crea desde el payload. Si existe, se hace respaldo `.bak.<UTC>` y se fusionan `agent`, `model`, `effortLevel` y la entrada `PreToolUse` de MicroSDD, conservando el resto; el manifiesto `.microharness/install.json` guarda lo añadido y los valores previos. Ya no se escribe `.claude/settings.microsdd.json` (si queda uno heredado, `uninstall` lo elimina). El instalador también crea o fusiona `.claude/settings.local.json` con `claudeMdExcludes` y `plansDirectory` solo si faltan (archivo local; no falla si no se versiona).

Tras instalar, versiona con `git add` explícito (nunca `git add .`) e inicia sesión:

```bash
claude --agent lider --model claude-opus-5-5 --effort medium
```

(Modelo, esfuerzo y overrides por rol: `.microharness/config.json` es la fuente de verdad; `microsdd install` los aplica y `sdd.py doctor` / `check` validan settings, frontmatter de agentes y skills. Default probado: `claude-opus-5-5` + `medium`; catálogo integrado para la línea activa Claude 5.5 / Fable 5.2.)

### Activar, desactivar y consultar

| Comando | Efecto |
|---|---|
| `microsdd status` | Solo lectura: `activo` / `parcial` / `inactivo` para `claude-code`, `agents-md` y `git-hooks` (también vía `/sdd status`). |
| `microsdd off` | Retira lo del manifiesto y restaura previos (`settings.json` / `core.hooksPath`). Solo humano, TTY, sin sesión de agente (`CLAUDECODE`, `CODEX_CLI`, `GEMINI_CLI`, etc.). |
| `microsdd on` | Reaplica fusión y hooks gestionados. Mismas restricciones que `off`. |
| `microsdd uninstall` | Quita MicroSDD según el manifiesto (`CLAUDE.md`, `AGENTS.md`, hooks y `core.hooksPath`); conserva `docs/`, `spec/` y `memory.json`. |
| `microsdd worktree sync <ruta>` | Copia arnés y `docs/` a un worktree; memoria local (opcional `--with-memory`). Solo humano, TTY. |

Sin manifiesto, `on`/`off`/`uninstall` fallan con código 1. Tras `on`/`off`, reinicia Claude Code.

## 3. Uso mínimo

1. Abre el proyecto con `claude --agent lider` (o sigue `AGENTS.microsdd.md` + `sdd.py guard` en otros agentes).
2. Encarga el trabajo al líder (`/sdd …` o una petición concreta).
3. Flujo: líder → autor → **compuerta clarificadora** (toda duda bloqueante en `requirements.open_questions` o marcador `[DUDA]`/`[TBD]` se resuelve con el humano antes de `approve spec`) → implementador → revisor → cierre. Tú apruebas la spec en lenguaje natural. Con `agent_may_approve` (default **true**) **solo el líder** registra tu cita en `note` y ejecuta `approve … spec` / `allow-test-command` con `--evidence @note:<id>`; tras ese lease, `seal` y `approve … close` son autónomos del líder (sin nueva interrupción). La política deniega esos subcomandos a autor, implementador y roles ausentes. No puede demostrar que la frase la escribiste tú. Modo estricto: `{"agent_may_approve": false}` en `.microharness/config.json`.

### Modelo, adaptadores, verificación y límites (`config.json`)

| Clave | Default | Efecto |
|---|---|---|
| `model` / `effort` / `profile` / `profiles` | `claude-opus-5-5` / `medium` / `opus-5-5-medium` / catálogo Claude 5.5 + Fable 5.2 | Fuente de verdad del runtime. `doctor` y `check` validan settings + frontmatter + skills cuando `claude-code` está presente; `install` los aplica. Perfiles integrados: `opus-5-5-medium` (**probado**), `opus-5-5-high`, `fable-5-2-high`, `sonnet-5-5-high`, `sonnet-5-5-medium`, `haiku-5-5-medium`, `hybrid-opus-sonnet`, `hybrid-fable-opus` (**experimentales**). |
| `agents` | `{}` (hereda base) | Overrides opcionales por rol (`lider`, `autor`, `implementador`, `revisor`) con `model` y/o `effort` (p. ej. `autor`/`revisor` en `claude-fable-5-2` o `implementador` en `claude-sonnet-5-5`). |
| `adapters` | `["claude-code"]` | Lista opcional no vacía de adaptadores esperados (`claude-code`, `agents-md`, `git-hooks`). |
| `reverify_on_close` | `false` | Si es `false` y el `code_fingerprint` y TTL están vigentes, `approve close` reutiliza el recibo `verification`; `true` exige re-ejecutar siempre (o `--force-run`). |
| `verification_ttl_s` | `900` | Vigencia máxima (segundos, `0`–`86400`) del recibo de `check --run` para reutilización en `approve close`. |
| `deterministic_env` | `true` | Fija `PYTHONHASHSEED=0`, `TZ=UTC` y `NO_COLOR=1` al ejecutar pruebas y checks en `check --run`. |
| `odd_max_retries` | `3` | Tras fallos de pruebas/análisis, `note --fact … --evidence '<stack>' --for-task <slug> --for-phase odd-retry` cuenta reintentos; al llegar al límite detiene y registra. |
| `odd_rewrite_percent` | `80` | Si `old_string`(s) de Edit/MultiEdit cubren ≥ N% del archivo en disco, la política lo deniega igual que un Write de reescritura. |
| `rdd_max_files` | `20` | Kill switch: deniega más ediciones si se superarían N archivos distintos del recibo. |
| `rdd_max_lines` | `500` | Kill switch de líneas: **defensa global del implementador** (aplica aunque `method.optional` no incluya RDD). Acumula un conteo **aproximado** por tarea en `.microharness/rdd_runtime.json` (no versionado; `init`/`limpiar_arnes` lo borran). |

- **Validación multi-stack e higiene:** `check --run` soporta parsers de `unittest`, `pytest`, `bun`, `vitest`, `jest`, `node --test`, `cargo`, `go`, `maven`, `gradle`, `phpunit`, `pest`, `rspec` y `dotnet`, además del bloque `validation.checks` (`lint`/`format`/`typecheck`/`security`/`custom` con `scope_mode: project|changed`, sin `min_tests`) e higiene determinista del diff (`diff_hygiene`, conflictos/secretos/NUL bytes).
- **Detección de proyecto y linters:** `sdd.py detect` y `sdd.py init --detect` infieren stack, herramientas y estilo real (`.microharness/project-profile.json`); `sdd.py lint init --dry-run|--apply` propone `.editorconfig` y configuraciones calibradas sin sobrescribir linters ni archivos existentes.
- **Política canónica y `sdd.py guard`:** `.microharness/policy.py` centraliza las reglas de rol/ODD/RDD/shell; `.claude/hooks/pretool.py` delega en ella en Claude Code, y `sdd.py guard --role <rol> --action …` / `guard --diff --staged` las expone a cualquier agente y hooks Git (`pre-commit` / `commit-msg`).
- **Skills integradas y contrato:** `/sdd` (flujo completo y `/sdd status|on|off`) y `/sdd-security` (auditoría defensiva en 3 capas solo bajo demanda, `disable-model-invocation: true`). `sdd.py doctor` y `sdd.py check` validan automáticamente toda skill en `.claude/skills/*/SKILL.md` (frontmatter permitido, `name` ↔ carpeta, `references/` existentes y compatibilidad fail-closed con `policy.py` / `pretool.py`). Guía completa: [assets/guia-skills-y-flujo.md](assets/guia-skills-y-flujo.md).
- Progreso / descubrimientos: `note --progress '…' --evidence '…'` y `note --discovery '…' --evidence '…'` → `project.progress` / `project.discoveries`.
- Al aprobar la spec se genera un **recibo RDD** (`tasks.<slug>.receipt`) con digest y hashes del alcance; el hook **exige** ese recibo (fail-closed: sin memoria, sin recibo, digest inválido o `config.json` corrupto → deniega; no hay fallback al `scope` de la spec). Rechaza rutas fuera del recibo (matching compartido con `sdd.py` vía `.microharness/paths.py`; en Windows case-insensitive; se sigue el destino real de symlinks).
- Si el hook no deniega, **se abstiene** (no emite `permissionDecision: allow`); Claude Code aplica sus permisos nativos. Comandos shell no parseables (`$`, backticks, etc.) se deniegan.
- El implementador no puede usar `Write` sobre archivos existentes ni Edit/MultiEdit que reescriban casi todo el archivo.

Flujo completo, archivos, máquina de estados y `spec.json`: [assets/arnes-completo.md](assets/arnes-completo.md).

## 4. Más documentación

| Documento | Contenido |
|---|---|
| [assets/arnes-completo.md](assets/arnes-completo.md) | Lanzador, archivos, flujo, ciclo operativo, `spec.json`, obligaciones y fuentes |
| [assets/guia-skills-y-flujo.md](assets/guia-skills-y-flujo.md) | Análisis e implementación de mejoras en skills, flujo de trabajo y modelos actuales (Claude 5.5 / Fable 5.2) |
| [assets/windows-worktrees.md](assets/windows-worktrees.md) | Windows, PowerShell y `worktree sync` |
| [assets/proceso-versionado.md](assets/proceso-versionado.md) | SemVer, API pública, instalación, releases |
| [assets/decisiones-diseno.md](assets/decisiones-diseno.md) | Decisiones de diseño y fuentes |
| [assets/eval-esfuerzo.md](assets/eval-esfuerzo.md) | Protocolo de evaluación de esfuerzo y modelos (no ejecutado) |
| [assets/aprobacion-firmada-futuro.md](assets/aprobacion-firmada-futuro.md) | Aprobación firmada (trabajo futuro; no implementada) |

## 5. Licencia

MicroSDD se distribuye bajo la licencia MIT. Copyright (c) 2026 Arturo López. Consulte [LICENSE](LICENSE).

Los archivos que `microsdd install` copia en otro repositorio siguen bajo MIT; conserve el aviso de copyright y de permiso (el instalador no los añade por usted).

## Benchmark manual de GitHub Actions

Ejecuta `bench-baseline` desde `main`. El primer job valida el informe histórico
sin credenciales. Si no quedan pendientes, termina sin instalar Claude Code ni
consultar OpenRouter. El informe histórico no demuestra la eficacia del arnés.

Si quedan pendientes, el entorno `benchmark` debe permitir solo la rama `main`.
Configura `OPENROUTER_API_KEY` preferentemente en ese entorno. GitHub también
puede resolver un secreto existente del repositorio. Solo los pasos de gasto
y ejecución reciben la clave. Se serializan las ejecuciones y se mantienen
los topes de 100 solicitudes y 0,10 USD, con corte preventivo al 80 %.

El resultado debe conservar las celdas previas y reducir las pendientes.
Un corte por límite con avance puede ser parcial. Un aborto, un fallo del
proceso o del control de gasto deja la ejecución en rojo. Los artefactos
saneados quedan disponibles para revisión.

## Pruebas y contexto en CI

En Windows, `python -X utf8 scripts/ci_tests.py` descubre la suite completa,
agrupa por módulo para preservar fixtures y usa hasta tres procesos. Compara
el inventario y el total ejecutado, muestra tiempos por módulo y propaga fallos.
Ubuntu mantiene la referencia serial con `python -m unittest discover -s tests -v`.
Cada job tiene 15 minutos. Un nuevo commit cancela la ejecución previa del mismo
PR. El benchmark manual conserva sus límites de gasto y su cola independiente.
Dependabot revisa GitHub Actions y uv cada semana.

El límite de `AGENTS.md` es de 2048 bytes. En PR se compara también el tamaño
UTF-8 normalizado a LF con la base. Si crece más del 10 %, añade al registro
de cambios una línea nueva con `- Context-budget: ` y explica la razón para
la revisión. El límite absoluto sigue vigente. La skill local indica cómo
reutilizar evidencia entre flujos sin omitir aprobaciones.
