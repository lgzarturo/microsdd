# Proceso de versionado de MicroSDD

## Propósito y alcance

Este documento regula cómo se versiona el arnés MicroSDD: qué constituye su API pública, cómo se calcula cada incremento de versión, qué reglas rigen mientras la versión mayor sea 0, qué criterios deben cumplirse para declarar 1.0.0, cómo se nombran los tags y prereleases, cómo se ejecuta un release dentro del flujo MicroSDD y qué archivos forman una instalación.

Se basa en Semantic Versioning 2.0.0 (https://semver.org/lang/es/) y en Conventional Commits 1.0.0 (https://www.conventionalcommits.org/es/v1.0.0/), en la medida en que `commit-check` los valida.

`assets/` es material de consulta del repositorio del arnés y no forma parte de la instalación. Todo lo marcado como futuro o como propuesta en este documento no existe aún en el repositorio.

## Estado actual

- Versión en el árbol de trabajo y release: `1.9.0` (`.microharness/sdd.py`, `.microharness/metrics.py` y `pyproject.toml`), con `CHANGELOG.md` actualizado para `[1.9.0] - 2026-12-11` y tag anotado `v1.9.0` sobre `main`.
- Capacidades integradas en `1.9.0`: motor de rendimiento (`runtime_meta.py`, `_GitSnapshot`, `stat_cache`, reutilización de verificación al cierre con `verification_ttl_s`/`reverify_on_close`), compuerta clarificadora (`open_questions` + marcadores) y `deterministic_env`, validación multi-stack (`validation.py`, `validation.checks`, `diff_hygiene`), detección de stack/estilo y generación no invasiva de linters (`project_detect.py`, `sdd.py detect`, `sdd.py lint init`), y arnés agnóstico al agente (`.microharness/policy.py`, `sdd.py guard`, `--adapter claude-code|agents-md|git-hooks|all`).


## API pública

- **API-01** · CLI de `.microharness/sdd.py`: subcomandos `init` (`--detect`), `new`, `check` (`--run`, `--no-scope`, `--compact`), `handoff` (slug), `retry` (`--reason`, `--transient`), `approve` (`spec`/`close`, `--by`, `--evidence`, `--force-run`), `review` (`APROBADO`/`RECHAZADO`, `--evidence`), `seal` (`--by`, `--evidence`), `note` (`--fact`, `--decision`, `--progress`, `--discovery`, `--by`, `--evidence`, `--for-task`, `--for-phase` con fases `spec`/`close`/`seal`/`seal-reduce`/`allow-test`/`odd-retry`/`rewrite-core`), `allow-test-command` (`--evidence`), `commit-check`, `correct` (mensaje opcional), `corrections` (`--since`), `doctor` (`--json`), `detect` (`--json`, `--write-profile`), `lint` (`init`, `--dry-run`, `--apply`, `--stack`), `guard` (`--role`, `--action`, `--path`, `--cmd`, `--diff`, `--staged`, `--json`), `symbols` (`[ruta ...]`, experimental), y `release` (acciones `propose`, `prepare` y `tag`), más la opción global `--version`; código de salida 0 en éxito y 1 en error de ejecución, incluidos el tiempo de espera del lock y los fallos de integridad (los errores de uso de argumentos devuelven 2, comportamiento estándar de `argparse`). `approve`, `seal`, `allow-test-command` y `lint init --apply` exigen TTY fuera de sesiones de agente (`CLAUDECODE`, `CODEX_CLI`, `CODEX_SANDBOX`, `GEMINI_CLI`, `CURSOR_AGENT`, `OPENCODE`, `WINDSURF_AGENT`, `MICROSDD_AGENT_SESSION`) (los tres primeros salvo `agent_may_approve` true con `--evidence @note:<id>` de edad ≤ 30 min o loop autónomo bajo lease en `seal`/`approve close` por `lider`; en ese modo el hook solo permite el atajo al rol `lider`, denegando autor/implementador/roles ausentes). `handoff`, `correct`, `corrections`, `doctor`, `detect` (sin `--write-profile`), `lint init --dry-run`, `guard` y `symbols` son de solo lectura (salvo la actualización de `rdd_runtime.json` ante edición permitida en `guard` directo). El lanzador `.microharness/python.sh` ejecuta sus argumentos con el primer Python ≥ 3.10 válido (respeta `MICROSDD_PYTHON`) y devuelve 2 si no encuentra un intérprete válido.
- **API-02** · Esquema de `spec.json` (`schema_version` 1): campos y valores que acepta `validate` (`id`, `state`, `model`, `effort`, `max_iterations`, `method`, `scope`, `requirements`, `testing`, más `validation` y `operation.restrictions` opcionales), incluido `requirements.open_questions` (lista opcional de `{id, question, blocking, answer, resolved_by}`; salvo en `terminado`, las dudas con `blocking: true` sin `answer` o marcadores `[DUDA]`/`[SUPUESTO SIN CONFIRMAR]`/`[POR CLARIFICAR]`/`[TBD]` en la spec bloquean `check` y `approve spec`), `testing.min_tests` (entero ≥ 1, opcional, 1 por defecto) y `validation` (`checks`: lista de `{kind, command, scope_mode, extensions}`, sin exigir `min_tests`, ejecutada con lista blanca de calidad ampliable mediante `project.allowed_test_commands`; `diff_hygiene`: bool, default `true`); salvo en `terminado`, `testing.commands` (y `mutation.command` si `mutation.enabled` es verdadero) deben empezar por un runner de la lista blanca de `sdd.py`, ampliable con `project.allowed_test_commands` (incluye parsers multi-stack para `unittest`, `pytest`, `bun`, `vitest`, `jest`, `node --test`, `cargo`, `go`, `maven`, `gradle`, `phpunit`, `pest`, `rspec` y `dotnet`); `testing.fitness` es opcional y, si existe, exige `enabled` booleano y admite `max_params`, `max_complexity` y `max_lines` (enteros ≥ 1; 4, 10 y 250 por defecto; cobertura AST en Python y `max_lines` en JS/TS/Go/Rust/Kotlin/Java/PHP) y `test_patterns` (lista de rutas relativas); `seal` registra `sealed_assertions` en Python y conteo heurístico en JS/TS/Go/Rust/Kotlin/PHP; salvo en `terminado`, un tipo inválido o una clave desconocida es error.
- **API-03** · Esquema de `.microharness/memory.json` (`schema_version` 1): `project` (incluido el opcional `project.allowed_test_commands` y las listas `progress` / `discoveries`) y `tasks`, con aprobaciones, sellos, revisión, `verification` (último resultado de verificación: huellas de spec, código y ejecución, base, fecha y resultado, con evento `verificación`), `witness` (sello de `spec/<slug>/testigo.md`), iteraciones, correcciones registradas como eventos, `odd_retries`, `receipt` (recibo RDD al aprobar spec) y eventos de cada tarea. `check` compara la memoria con `HEAD:.microharness/memory.json`: los eventos confirmados son inmutables y los campos vigilados solo cambian con un evento nuevo que lo justifique. El archivo de lock `.microharness/memory.lock` no se versiona y su contenido no es API.
- **API-04** · Estructura de tarea `spec/<slug>/`: cuatro archivos (`requerimientos.md`, `plan.md`, `tareas.md`, `spec.json`), más `testigo.md` generado al cerrar, formato de slug y los tres estados (`pendiente`, `proceso`, `terminado`).
- **API-05** · Política canónica en `.microharness/policy.py` y contratos de agentes en `.claude/agents/`: nombres, responsabilidades, frontmatter (`model`, `effort`, `tools` y `disallowedTools` cuando se declaran) y restricciones por rol que evalúa `.microharness/policy.py` y aplica el adaptador fino `.claude/hooks/pretool.py` (`PreToolUse`, así como `sdd.py guard`), que además deniega `Write`, `Edit`, `MultiEdit`, `NotebookEdit`, `Bash` y `PowerShell` a cualquier agente distinto de `autor`, `implementador`, `revisor` o `lider` (fail-closed) y se abstiene de emitir `permissionDecision: allow` cuando la política no deniega. A `autor` e `implementador` les deniega siempre `approve`, `seal` y `allow-test-command`; a `lider` también, salvo `agent_may_approve` true con `--evidence @note:<id>` o pasos autónomos `seal`/`approve close` bajo lease. A los tres les deniega los comandos de `Bash`/`PowerShell` que mencionan `microharness`, `memory.json` o `sdd.py` fuera de las formas permitidas (lanzador admitido de `.microharness/sdd.py` seguido de `init`, `new`, `check`, `review`, `commit-check`, `note`, `release`, `correct`, `corrections`, `doctor`, `detect` (`--write-profile` solo para `lider`), `lint` (solo `--dry-run`; `--apply` denegado), `guard`, `symbols`, `handoff`, `retry` (solo `lider`), `--version` o `--help`; `sh .microharness/python.sh --version`, `sh .microharness/python.sh -m unittest …` y `git add|diff|status|log|show …`, sin metacaracteres de shell) y toda edición bajo `.microharness/`, salvo las rutas de `HARNESS_EDITABLE` al implementador cuando la spec activa aprobada y el recibo RDD las incluyen. En `Bash`/`PowerShell` les deniega además ejecutar `microsdd` o `installer.py` con `on`, `off` o `uninstall` y todo comando que mencione `settings.json` o `settings.local.json`, salvo `git add|diff|status|log|show|commit …` y `python -m json.tool <ruta>` (o `python3`), sin metacaracteres de shell: esos cambios los ejecuta el humano en su terminal.
- **API-06** · `.claude/settings.json` (agente predeterminado, modelo, esfuerzo y registro del hook, que el instalador crea o fusiona), las skills `/sdd` (incluidos `/sdd on|off|status` y `/sdd retomar <slug>`) y `/sdd-security` (auditoría de seguridad en tres capas, solo bajo demanda; referencias en `.claude/skills/sdd-security/`), el contrato estructural de `.claude/skills/*/SKILL.md` validado por `skill_validation_errors()` (`name` ↔ carpeta, `description`, claves admitidas de frontmatter, `references/` existentes y `agent` compatible con `pretool.py` fail-closed), y el esquema de `.microharness/install.json` (`schema_version` 1) del que dependen `uninstall`, `on` y `off`.
- **API-07** · Formato de mensaje aceptado por `commit-check`.
- **API-08** · Conjunto de rutas instaladas (sección «Instalación»).
- **API-09** · `.microharness/config.json`: archivo humano opcional con las claves `model`, `effort`, `profile` (id de perfil, default `opus-5-5-medium`), `profiles` (objeto de perfiles con `status` ∈ {`probado`,`experimental`}, `model`, `effort` y `agents` opcional), `agents` (overrides opcionales por rol `lider`/`autor`/`implementador`/`revisor` con `model` y/o `effort`), `adapters` (lista opcional no vacía dentro de `claude-code`, `agents-md`, `git-hooks`), `agent_may_approve` (bool, default true), `odd_max_retries` (entero 1–10, default **3**), `odd_rewrite_percent` (entero 50–100, default **80**), `rdd_max_files` (entero 1–200, default **20**), `rdd_max_lines` (entero 1–10000, default **500**), `reverify_on_close` (bool, default `false`), `verification_ttl_s` (entero 0–86400, default **900**), `deterministic_env` (bool, default `true`; fija `PYTHONHASHSEED=0`, `TZ=UTC` y `NO_COLOR=1` en `check --run`) y `metrics` (`local_dir`, `privacy`). Es la fuente de verdad de modelo/esfuerzo base y por rol: `check` y `doctor` exigen alineación con `.claude/settings.json` y el frontmatter de los cuatro agentes cuando el arnés Claude Code está presente; el instalador aplica esos valores al escribir/fusionar. Perfiles integrados: `opus-5-5-medium` (**probado**; `claude-opus-5-5` + `medium`) y los perfiles **experimentales** `opus-5-5-high`, `fable-5-2-high`, `sonnet-5-5-high`, `sonnet-5-5-medium`, `haiku-5-5-medium`, `hybrid-opus-sonnet` y `hybrid-fable-opus`. `rdd_max_lines` es una defensa global del implementador (conteo aproximado acumulado por tarea en `.microharness/rdd_runtime.json`, no versionado). Otras claves son error. No lo crea el instalador.

No forman parte de la API pública: los textos de los mensajes de salida y de error (sí sus códigos de salida), el formato JSON de la salida de `symbols` (experimental), las funciones internas de `sdd.py`, `tests/`, `README.md`, `assets/`, `CHANGELOG.md` y las specs y la memoria del propio arnés.

Justificación: de estos elementos dependen un repositorio instalado, sus specs y memoria existentes y los hábitos del programador; cambiarlos de forma incompatible rompe instalaciones o tareas en curso.

## Reglas de incremento

| Señal en el commit | Efecto en la API pública | Incremento (desde 1.0.0) |
|---|---|---|
| `!` en el asunto o pie `BREAKING CHANGE` | incompatible | MAJOR |
| `feat` | funcionalidad compatible | MINOR |
| `fix`, `perf` | corrección compatible | PATCH |
| `docs`, `test`, `refactor`, `chore` | sin cambio de API | ninguno propio |

- El tipo es una señal; manda el efecto real sobre API-01 a API-09. Un `docs` o `refactor` que cambie un contrato de agente de forma incompatible debe llevar `!`.
- El release toma el mayor incremento entre los commits desde el último tag. MAJOR pone MINOR y PATCH a 0; MINOR pone PATCH a 0. Si solo hay commits sin incremento propio, no se publica versión.
- Lo incompatible se marca con `!` en el asunto (por ejemplo, `feat!: ...`), porque `commit-check` solo valida un mensaje de una línea: un mensaje con cuerpo o con pie `BREAKING CHANGE:` es rechazado. El pie puede añadirse en el cuerpo del commit, pero `commit-check` se aplica solo a la primera línea.

## Fase 0.y.z

Mientras la versión mayor sea 0, la API pública puede cambiar. En esta fase, un cambio incompatible incrementa MINOR, y `feat`, `fix` y `perf` incrementan PATCH.

«MicroSDD 0.1» equivale a la línea `0.1.0`, aún no publicada. Por decisión del programador, el primer tag es `v1.0.0`.

## Criterios para declarar 1.0.0

- **C-01** API pública documentada y vigente (este documento coincide con el repositorio). Verificación: revisión independiente de la tarea de release 1.0.0.
- **C-02** Herramienta de release implementada. Verificación: su tarea en `memory.json` está `terminado` y `check --run` pasa.
- **C-03** Al menos un release 0.y.z completo con este proceso. Verificación: `git tag -l "v0.*"` no vacío y release visible en GitHub.
- **C-04** Evaluación del MVP de la sección 8 de `README.md` con tres tareas reales. Verificación: resultados registrados en `memory.json` como observaciones del proyecto.
- **C-05** Defectos de instalación conocidos (hook con `python3` en Windows; `core.quotePath` en la comprobación de alcance) corregidos o declarados como limitación en `README.md`. Verificación: tarea terminada o texto en `README.md`.
- **C-06** `CHANGELOG.md` con entrada para 1.0.0. Verificación: lectura del archivo en el commit del release.
- **C-07** Suite completa en verde. Verificación: `python -m unittest discover -s tests` con código 0 en el commit candidato.
- **C-08** Decisión humana explícita de declarar 1.0.0. Verificación: aprobación `spec` registrada en la tarea `release-v1-0-0`.

## Tags y prereleases

- Cada versión se marca con un tag anotado `vX.Y.Z` sobre el commit de release en `main`: `git tag -a vX.Y.Z -m "MicroSDD X.Y.Z"`.
- Las prereleases solo usan la forma `vX.Y.Z-rc.N` (N ≥ 1), sin metadatos de compilación.
- Expresión de referencia: `^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-rc\.[1-9][0-9]*)?$`.
- Un tag publicado no se mueve ni se borra; un error se corrige con una nueva versión PATCH.
- Un tag local aún no publicado puede borrarse solo con autorización humana.
- El tag se publica de forma individual con `git push origin vX.Y.Z`; nunca con `git push --tags` ni con `--force`.

## Release dentro del flujo MicroSDD

1. Precondiciones: `main` actualizado, árbol de trabajo limpio, ninguna tarea en `proceso` y suite en verde.
2. El líder crea la tarea con `python .microharness/sdd.py new release-vX-Y-Z` (el slug no admite puntos).
3. El autor especifica: commits desde el último tag (o desde el inicio si no hay ninguno), su clasificación según «Reglas de incremento», la versión propuesta, las entradas de `CHANGELOG.md` y el alcance (`CHANGELOG.md` y la fuente de versión).
4. El humano aprueba la spec y la versión; el líder registra `approve release-vX-Y-Z spec`.
5. El implementador aplica los cambios del alcance.
6. El revisor dictamina y se ejecuta `check release-vX-Y-Z --run`; el líder registra `review`.
7. El humano aprueba el cierre, el commit y la creación del tag; el líder registra `approve release-vX-Y-Z close`.
8. El líder valida el mensaje con `commit-check 'chore(release): vX.Y.Z'` y hace el commit atómico con stage explícito (nunca `git add .`).
9. El líder crea el tag anotado con `git tag -a vX.Y.Z` sobre ese commit y lo muestra con `git show vX.Y.Z`.
10. Solo con autorización explícita e independiente del humano: `git push origin main` y `git push origin vX.Y.Z`.
11. Solo con autorización explícita: release de GitHub desde el tag existente, con las notas de la sección correspondiente de `CHANGELOG.md` y marcado como prerelease si es `-rc.N`; lo crea el humano en la interfaz web o el líder con la CLI `gh`, si está disponible y autorizada.
12. El líder registra en `memory.json` una observación con el tag y el enlace del release.

La herramienta `sdd.py release` implementa las tres acciones (`propose`, `prepare` y `tag`), usadas en los pasos 3, 5 y 9 dentro del flujo MicroSDD sin saltarse aprobaciones.

## Instalación

El instalador (`src/microsdd/installer.py`) soporta adaptadores modulares mediante `--adapter claude-code|agents-md|git-hooks|all` (default retrocompatible: `claude-code`). Con `claude-code`, copia solo las rutas aplicables de su `MANIFEST`: el `CLAUDE.md` del arnés se instala como `CLAUDE.microsdd.md` y al `CLAUDE.md` destino se le anexa un bloque de registro que lo importa (o se crea con ese bloque). Si `.claude/settings.json` ya existe, se fusionan en él `agent`, `model`, `effortLevel` y la entrada `PreToolUse` del hook, conservando toda otra clave y hook (los valores distintos se reemplazan y se guardan para restaurarlos), tras copiar el original a `.claude/settings.json.bak.<marca UTC>`; si no es JSON válido, su raíz no es un objeto, `hooks` no es un objeto o `hooks.PreToolUse` no es una lista, termina con código 1 sin escribir. Con `agents-md` genera `AGENTS.microsdd.md` y crea o anexa un bloque de registro en `AGENTS.md` (sin requerir `uv` ni `.claude/`). Con `git-hooks` instala los scripts portables `.microharness/hooks/pre-commit` y `.microharness/hooks/commit-msg` y configura `git config --local core.hooksPath` si no hay otro hooksPath personalizado (en cuyo caso avisa salvo `--force`). Lo creado, añadido o reemplazado (incluido el listado `adapters`) se registra en `.microharness/install.json`, del que dependen `microsdd uninstall` (quita lo instalado y conserva `docs/`, `spec/`, `.microharness/memory.json` y lo ajeno), `microsdd off` y `microsdd on` (retiran o reaplican la fusión y hooks gestionados); los tres devuelven 1 sin escribir si falta el manifiesto, si alguna variable de sesión de agente (`CLAUDECODE`, `CODEX_CLI`, etc.) está definida o si stdin no es una TTY. `microsdd status` informa `activo`, `inactivo` o `parcial` sin escribir. Después ejecuta `sdd.py init`, que genera `docs/`, `spec/` y `.microharness/memory.json` sin sobrescribir lo existente. Los documentos usan los nombres `docs/convenciones.md` y `docs/especificaciones.md`; si existen los nombres antiguos `docs/convensiones.md` o `docs/specificaciones.md`, `init` avisa y no mueve archivos.

### Incluido

Copiados desde `MANIFEST`:

- `.claude/agents/autor.md`
- `.claude/agents/implementador.md`
- `.claude/agents/lider.md`
- `.claude/agents/revisor.md`
- `.claude/hooks/pretool.py`
- `.claude/skills/sdd/SKILL.md`
- `.claude/skills/sdd-security/SKILL.md`
- `.claude/skills/sdd-security/references/patrones-peligrosos.md`
- `.claude/skills/sdd-security/references/herramientas-bloqueo.md`
- `.claude/settings.json` (creado o fusionado)
- `.microharness/sdd.py`
- `.microharness/paths.py`
- `.microharness/runtime_meta.py`
- `.microharness/validation.py`
- `.microharness/project_detect.py`
- `.microharness/policy.py`
- `.microharness/python.sh`
- `.microharness/python.ps1`
- `.microharness/python.cmd`
- `CLAUDE.microsdd.md` (copia de `CLAUDE.md` del arnés)
- `CLAUDE.md` (bloque de registro anexado o archivo nuevo)

Generado por el instalador:

- `.microharness/install.json` (manifiesto de lo creado, añadido o reemplazado)

Generados por `sdd.py init`:

- `docs/AGENT.md`
- `docs/arquitectura.md`
- `docs/convenciones.md`
- `docs/especificaciones.md`
- `.microharness/memory.json`
- `spec/`

### Excluido

Todo lo versionado que no figura en «Incluido», en particular: `assets/`, `scripts/`, `historial/` (si existe), `src/`, `tests/`, `pyproject.toml`, `README.md`, `LICENSE`, `.gitignore`, `.gitattributes`, `CHANGELOG.md` y las specs y la memoria del propio arnés. Tampoco se crea `.microharness/config.json` (API-09), el instalador puede crear o fusionar `.claude/settings.local.json` (claves por defecto; no pisa las existentes); el archivo suele ser local y no versionarse.

Nota: sin `--force`, si una ruta del `MANIFEST` ya existe con contenido distinto (salvo `.claude/settings.json`, que se fusiona), el instalador informa el conflicto y no escribe nada; revisa antes `CLAUDE.md` y `.claude/settings.json` del repositorio destino.

## Herramienta de release

Existen `sdd.py --version`, que imprime `MicroSDD <__version__>`, y el subcomando `release` con sus tres acciones (`propose`, `prepare`, `tag`). La herramienta cumple estos requisitos:

- **R-01** Usar solo la biblioteca estándar de Python y exponerse como subcomando `release` de `.microharness/sdd.py`, con las acciones `propose`, `prepare` y `tag`.
- **R-02** Rechazar la ejecución, con código 1, si no se cumplen las precondiciones de su fase:
  - `release propose`: rama `main`, ninguna tarea en `proceso` y árbol limpio salvo `spec/**` y `.microharness/memory.json` (se ejecuta mientras el autor especifica la tarea de release).
  - `release prepare X.Y.Z[-rc.N]`: rama `main`, árbol limpio salvo `spec/<slug>/**` y `.microharness/memory.json`, la tarea `<slug>` de release en `proceso` y ninguna otra tarea en `proceso`, y tag inexistente.
  - `release tag X.Y.Z[-rc.N]`: rama `main`, árbol totalmente limpio, la tarea `<slug>` en `terminado` con aprobación `close`, `__version__` igual a `X.Y.Z[-rc.N]`, ninguna tarea en `proceso` y tag inexistente.
  - El slug es `release-v` seguido de la versión con `.` sustituido por `-` (por ejemplo, `release-v0-2-0-rc-1`).
- **R-03** Proponer el incremento según «Reglas de incremento» y «Fase 0.y.z», leyendo los asuntos de commit desde el último tag; la versión final la confirma el humano.
- **R-04** Actualizar `CHANGELOG.md` (una sección `## [X.Y.Z] - AAAA-MM-DD` por versión, con entradas agrupadas en «Incompatible», «Añadido», «Corregido» y «Otros») y la fuente única de versión, que deberá coincidir con el tag.
- **R-05** Crear el tag anotado solo tras la aprobación `close` registrada y validar el formato de la sección «Tags y prereleases».
- **R-06** No ejecutar `push` ni crear releases en GitHub; como máximo, imprimir los comandos para que el humano los autorice.
- **R-07** Devolver código de salida 0 en éxito y 1 en error, coherente con API-01, con pruebas unitarias en `tests/`.

Fuente única de versión en el árbol: la constante `__version__` de `.microharness/sdd.py`, expuesta con `--version`, para que una instalación conozca su versión sin acceso a los tags.
