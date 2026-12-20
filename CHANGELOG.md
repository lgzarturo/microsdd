# Registro de cambios

Formato y reglas: `assets/proceso-versionado.md` (R-04). Entradas derivadas de los asuntos de commit; se omiten los commits de merge, que no aportan cambios propios (su contenido figura en los commits integrados).

## Sin publicar

## [1.10.0] - 2026-12-20

### Añadido
- `sdd handoff <slug>` y `/sdd retomar <slug>` muestran el siguiente paso de una tarea, sus restricciones, el checkout aprobado y la evidencia disponible.
- `sdd retry <slug>` registra las pasadas de corrección después de fallos de verificación o rechazos de revisión, con un presupuesto compartido.
- Guía breve y skill local para colaborar en MicroSDD con Codex. La skill permite reutilizar evidencia compartida con CodeConductor.

### Corregido
- El líder ejecuta la verificación final con `check --run --compact`. La revisión independiente coteja el recibo con el diff y los criterios de aceptación. Se reutiliza el último resultado verde mientras coincidan la spec, el candidato y el entorno efectivo y el recibo siga vigente.
- El benchmark manual omite el trabajo de pago cuando no quedan pendientes, limita el uso de la clave y comprueba el avance y los errores del proceso.

### Otros
- El flujo usa el checkout indicado o el actual. El cierre y las operaciones Git siguen las autorizaciones registradas para la tarea.
- Se actualizaron las acciones de CI para Node.js 24. La suite de Windows se reparte por módulos. CI controla tiempos y crecimiento del contexto y cancela ejecuciones obsoletas del mismo PR. Dependabot revisa acciones y uv.
- Se documentó la auditoría del flujo y su plan de mejoras en `assets/plan-mejoras-flujo-microsdd.md`.

## [1.9.0] - 2026-12-11

### Añadido
- `harness`: módulo `.microharness/runtime_meta.py`, snapshot único Git por validación (`_GitSnapshot`), caché `stat` de hashes en `rdd_runtime.json`, ejecución paralela en `check --run` y reutilización del recibo `verification` en `approve close` dentro de `verification_ttl_s` (opción estricta `reverify_on_close: true` o `--force-run`)
- `sdd`: compuerta clarificadora obligatoria (`requirements.open_questions` con `blocking: true` sin respuesta y marcadores `[DUDA]`/`[SUPUESTO SIN CONFIRMAR]`/`[POR CLARIFICAR]`/`[TBD]` bloquean `check` y `approve spec`) y entorno determinista en `check --run` (`deterministic_env: true`: `PYTHONHASHSEED=0`, `TZ=UTC`, `NO_COLOR=1`)
- `validation`: módulo `.microharness/validation.py` con parsers multi-stack (`vitest`, `jest`, `node --test`, `phpunit`, `pest`, `rspec`, `dotnet`, además de `unittest`/`pytest`/`bun`/`cargo`/`go`/`maven`/`gradle`), puerta `validation.checks` bajo lista blanca `QUALITY_COMMANDS`, higiene determinista del diff (`diff_hygiene`), `max_lines` genérico y conteo heurístico de aserciones no Python
- `detect`: módulo `.microharness/project_detect.py` junto a `sdd.py init --detect`, `sdd.py detect [--json] [--write-profile]` y `sdd.py lint init [--dry-run|--apply] [--stack ...]` para detección de stacks/estilo y generación no invasiva de `.editorconfig` + linters calibrados
- `adapters`: motor canónico agnóstico al agente `.microharness/policy.py`, subcomando `sdd.py guard` (puntual y `--diff --staged`), detección multi-proveedor de sesión (`detect_agent_env()`), adaptador fino `.claude/hooks/pretool.py` e instalador `--adapter claude-code|agents-md|git-hooks|all` (default retrocompatible `claude-code`)

### Otros
- `docs`: actualización integral de `README.md`, `docs/*.md` y `assets/*.md` (`D-18`–`D-22`, API pública, guía y referencia completa)
- `release`: archivado de `historial/1.8.0/` y suites de pruebas `test_phase1_performance`, `test_phase2_clarify_determinism`, `test_phase3_validation`, `test_phase4_detect_lint` y `test_phase5_agnostic_harness`

## [1.8.0] - 2026-11-29

### Añadido
- `sdd`: subcomando de solo lectura `sdd.py doctor [--json]` y validador determinista de contrato de skills (`skill_validation_errors` / `discover_skills`)
- `models`: catálogo de perfiles integrados para Claude noviembre 2026 (`claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, híbridos `hybrid-opus-sonnet` y `hybrid-fable-opus`), overrides por rol (`agents` en `config.json`) y tarifas de `claude-fable-5-2` en `.microharness/pricing.json`
- `symbols`: subcomando experimental de solo lectura `sdd.py symbols [ruta ...]` para generar un mapa JSON compacto de superficie pública Python (`spec/symbol-map`)
- `release`: acciones `sdd.py release prepare <version>` y `sdd.py release tag <version>` para automatizar changelog, bump de fuentes y creación de tags anotados (R-01 a R-07)
- `scripts`: bandera `--keep-docs` en `scripts/limpiar_arnes.py` para conservar `docs/` vivo al archivar un hito en `historial/<version>/`

### Corregido
- `paths`: coincidencia de `scope.allowed_paths` anclada a raíz por segmentos con soporte recursivo de `**` en `.microharness/paths.py` (y fallback inline en `sdd.py`); `FITNESS_TEST_PATTERNS` actualizado a patrones anclados con `**/`
- `hook`: escritura atómica de `.microharness/rdd_runtime.json`, conteo de archivos nuevos sin rastrear en `rdd_max_files` y protección case-insensitive (`casefold`) de rutas reservadas en Windows (`.claude/`, `docs/`, `spec/`, `CLAUDE.md`)
- `bench`: paridad de `HARNESS_FILES` con el manifiesto del arnés

### Otros
- `docs`: guía `assets/guia-skills-y-flujo.md` y actualización de `README.md`, `docs/*.md`, `assets/*.md`, `.claude/skills/*/SKILL.md` y `.claude/agents/*.md`
- `release`: archivado de `core-hardening-170` en `historial/1.7.0/` y suites de pruebas `test_skills_and_models`, `test_hardening_180`, `test_symbols` y `test_release_tools`

## [1.7.0] - 2026-11-28

### Añadido
- `paths`: módulo `.microharness/paths.py` con normalización y matching de alcance compartido entre `sdd.py` y el hook; incluido en `MANIFEST`, payload y `worktree sync`
- `ci`: `tests.yml` dispara también en `push` a `main` y `pull_request` (además de `workflow_dispatch`)
- `config`: `.microharness/config.json` del repo con presupuestos RDD elevados para el propio arnés

### Corregido
- `sdd`: `tests_ran` / `unittest_counts` toleran CRLF en resúmenes unittest (Windows CI)
- `sdd`: fuerza UTF-8 en stdout/stderr al arrancar (evita fallo de `--help` capturado en Windows)
- `hook`: fail-closed real sin memoria, sin recibo RDD, digest inválido o `config.json` corrupto; elimina el fallback a `scope.allowed_paths`
- `hook`: deja de emitir `permissionDecision: allow`; se abstiene cuando la política no deniega
- `hook`: comandos shell no parseables (`$`, backticks, etc.) se deniegan siempre
- `sdd`: `diff_files` / `tracked_files` propagan fallos de Git en lugar de listas vacías silenciosas
- `docs`: README, `lider.md` y arnés alineados con abstención de permisos, recibo obligatorio y cierre autónomo bajo lease

### Otros
- `tests`: suite adversarial `test_core_hardening_170` y ajustes de `test_hook_fail_closed` / `test_lease_autonomo` / `test_bloquear_autoaprobacion`

## [1.6.1] - 2026-11-21

### Añadido
- `sdd-security`: skill bajo demanda `/sdd-security` para auditoría de seguridad en tres capas (patrones peligrosos, revisión del diff sin edición y cobertura de pruebas/flujo de datos), con referencias `patrones-peligrosos.md` y `herramientas-bloqueo.md`
- `lider` / `revisor`: integración de `/sdd-security` bajo demanda en `.claude/agents/lider.md` y delegación de capa 2 en `.claude/agents/revisor.md`
- `instalador`: rutas de `.claude/skills/sdd-security/` añadidas a `MANIFEST` y al empaquetado `wheel`/`sdist` en `pyproject.toml`

### Corregido
- `sdd-security`: restaura `MANIFEST` completo en `src/microsdd/installer.py` e incluye la skill en `assets/arnes-completo.md` y `assets/proceso-versionado.md` tras resolver conflictos de integración

### Otros
- `docs`: referencias de patrones peligrosos (capa 1) y herramientas de bloqueo externas para `/sdd-security`
- `release`: registra observación de publicación del release `1.6.0` en `.microharness/memory.json`

## [1.6.0] - 2026-11-16

### Añadido
- `bench`: proxy contador OpenRouter fail-closed (tope 100)
- `bench`: candado gasto $5/repo, rpm 20, sonda free→pago
- `bench`: baseline DeepSeek v4-flash; sonda 1 celda; candado $0.49
- `bench`: maxTurns=6, allowPartialRun e intercalado por rep
- `bench`: fill 14 pending DeepSeek con candado $0.10
- `bench`: T-034 A/B CON/SIN arnés, dry-run y tope fail-closed
- `seal`: rechaza resellados que reducen aserciones
- `fitness`: agrega puerta opcional de limites estructurales
- `sdd`: compuertas de corrección (recibo, pases, núcleo, RDD, versión)

### Corregido
- `bench`: abort mid-celda escribe pendientes; pin Claude 2.1.197
- `bench`: proxy lee body chunked (smoke Claude Code)
- `bench`: smoke fija modelos :free; proxy reenvía x-api-key
- `bench`: preflight OpenRouter vía proxy antes del smoke
- `bench`: preflight anthropic+openai; proxy allow_fallbacks
- `bench`: un solo proxy en smoke; prior=8; skip :free 429
- `proxy`: solo cuenta POST mensajes; rpm espera, no 429
- `bench`: test acepta baselineStatus cheap-partial
- `bench`: baselineStatus complete y costUsdModelEstimate
- `bench`: T-034 observaciones — DEEPSEEK scrub, settings.model, margen
- `bench`: corrige senal de exito y avisa baseline invalido

### Otros
- `ci`: workflows solo con activación manual

## [1.5.3] - 2026-10-21

### Corregido
- `hook`: reconoce rutas absolutas de Windows (`X:\...`) en comandos shell; `windows-latest` vuelve a verde en CI

### Documentación / SemVer
- Nota: el tag `v1.5.2` se publicó sobre el commit de archivado sin bump (código en `1.5.1`); este release publica el contenido como `1.5.3` sin mover el tag.

## [1.5.1] - 2026-10-21

### Corregido
- `metrics`: `HARNESS_VERSION` rezagado en `1.4.0`; ahora coherente con la versión del paquete (`1.5.1`)

## [1.5.0] - 2026-10-21

### Añadido
- `sdd`: loop autónomo del líder con lease por fingerprint de spec (`seal` y `approve close` sin `@note` bajo lease íntegro) y testigo quirúrgico `spec/<slug>/testigo.md` sellado al cerrar
- `bench`: provider Claude Code/OpenRouter y workflow cheap
- `bench`: m2 — suite de 5 tareas, runner fake y prompt-diff
- `metrics`: módulo opcional harness-telemetry/v1 y hooks async

### Corregido
- `bench`: presupuesto de solicitudes por turnos y corte por cuota
- `hook`: permite al implementador editar bench.py y metrics.py
- `bench`: test CLI acepta baselineStatus cheap-partial
- `bench`: veredicto sin datos, diagnóstico Claude y smoke Actions
- `bench`: candado OpenRouter con limit ≤$5 y delta de usage
- `bench`: reporte ASCII-compatible con cp1252
- `bench`: evita Unicode en el reporte por consola Windows
- `metrics`: hashea bytes reales del esquema (sin normalizar CRLF)
- `metrics`: compatibilidad Windows en hash del esquema y estado

## [1.4.0] - 2026-10-17

### Añadido
- `sdd` / modelo: `config.json` es la fuente de verdad de `model`/`effort`; perfiles con `status` `probado`|`experimental` (default built-in `opus-5-5-medium` = `claude-opus-5-5` + `medium`, **probado**; el resto experimental salvo evidencia en el repo)
- `sdd` / `check`: valida alineación de `.claude/settings.json` (`model`, `effortLevel`) y del frontmatter de los cuatro agentes con la config; reporta diferencias
- `instalador`: aplica modelo/esfuerzo efectivos del `config.json` del destino (o defaults) a settings y frontmatter al instalar/fusionar
- `sdd` / `new`: copia `profile_status: "experimental"` en `spec.json` cuando el runtime no es un perfil probado
- `tests`: `tests/test_model_profiles.py`

### Corregido
- Incluye el cambio de [PR #12](https://github.com/lgzarturo/microsdd/pull/12) (sin bump propio): con `agent_may_approve` true, solo el rol `lider` puede `approve`/`seal`/`allow-test-command` con `--evidence @note:<id>`

### Documentación / SemVer
- Estado real antes de este PR: último tag `v1.2.1`; código y CHANGELOG en `1.3.0` (ODD/RDD, sin tag); existe `historial/1.3.1/` sin entrada `[1.3.1]` ni bump de paquete.
- **Orden de merge:** 1) mergear [#12](https://github.com/lgzarturo/microsdd/pull/12) (solo-líder, **sin** tocar versión ni `historial/`); 2) mergear este PR → `main` queda en **`1.4.0`**.
- Conservar `historial/1.3.1/` (archivo prematuro). No crear `historial/1.3.2/`.
- Tags pendientes tras ambos merges (no ejecutar aquí): `v1.3.0` (ODD/RDD), `v1.3.1` (opcional, sobre el fix ODD / archivo), `v1.4.0` (este release).

## [1.3.1] - 2026-10-17

### Corregido
- `hook` / ODD: reescritura vía Edit/MultiEdit, líneas acumuladas del kill switch y recibo RDD (casefold / symlinks)
- Nota: `historial/1.3.1/` archivó el arnés tras ese fix, pero el paquete no se subió a `1.3.1` en su momento; esta entrada cierra el hueco en el CHANGELOG. Tag `v1.3.1` opcional a posteriori.

## [1.3.0] - 2026-10-17

### Añadido
- `sdd` / ODD: `odd_max_retries` en `config.json` (default 3); `note --for-phase odd-retry` registra reintentos con stacktrace y detiene al llegar al límite
- `sdd` / ODD: `note --progress` / `--discovery` escriben en `project.progress` y `project.discoveries` (schema vacío en `init`)
- `hook` / ODD: bloquea `Write` del implementador sobre archivos existentes; Edit/MultiEdit si `old_string` cubre ≥ `odd_rewrite_percent` (default 80%) del disco
- `sdd` / RDD: al `approve … spec` genera `receipt` (digest + hashes de archivos del alcance); el hook rechaza rutas fuera del recibo (casefold en Windows; destino real de symlinks)
- `hook` / RDD: kill switch `rdd_max_files` (default 20) y `rdd_max_lines` (default 500, **ado aproximado por tarea en `rdd_runtime.json` no versionado; defensa global del implementador)
- `tests`: `tests/test_odd_rdd.py`

## [1.2.1] - 2026-10-15

### Añadido
- `docs`: definiciones operativas de SDD (primario), ODD (Organic-Driven Development: fragmentar–validar–reintentar–note) y RDD (Receive-Driven, cuatro lentes) en agentes y `assets/arnes-completo.md`

### Otros
- `docs`: pulido conciso y model-agnóstico de `.claude/agents/{autor,implementador,lider,revisor}.md` (sin cambiar el flujo `agent_may_approve` / `@note`)

## [1.2.0] - 2026-10-14

### Incompatible
- `sdd`: `seal` exige `--evidence`; con `agent_may_approve` el hook puede permitir approve/seal/allow-test-command con `@note`

### Añadido
- `sdd`: `agent_may_approve` en `config.json` (default true); notas con id y `--for-task`/`--for-phase`; consumo `@note:<id>` (máx. 30 min)
- `sdd`: subcomando `allow-test-command`
- `hook`: permite approve/seal/allow-test-command solo con `--evidence @note:<id>` si el modo está activo
- `tests`: `tests/test_agent_may_approve.py`

## [1.1.3] - 2026-10-13

### Incompatible
- Ninguno (compatible con 1.1.2).

### Añadido
- `instalador`: `microsdd worktree sync <ruta>` con puerta humana (TTY, sin `CLAUDECODE`); copia arnés y `docs/`; memoria local al worktree; `--with-memory` copia explícita
- `.microharness/python.ps1` y `.microharness/python.cmd` (Windows); preferencia documentada `python .microharness/sdd.py`
- `hook`: lanzadores Windows (`python.exe`, `py -3`, `& python`, `python.ps1`, `python.cmd`, `pwsh`/`powershell -File`); mensajes OS-aware
- `tests`: `tests/test_windows_1113.py`
- `assets/windows-worktrees.md`; plantilla CI matrix en `assets/ci-matrix-windows.yml` (aplicar a `.github/workflows/tests.yml` con permiso `workflow`)

### Corregido
- `sdd`: mensaje de lock (`reintenta`); ejemplos OS-aware en `approve`/`seal`

## [1.1.2] - 2026-10-13

### Incompatible
- `sdd`: `approve`/`seal` exigen TTY y ausencia de `CLAUDECODE` también al importar (no solo en `main`)
- `hook`: planes solo en raíz de `~/.claude/plans/*.md` y solo el líder; cadenas con settings/protegidos denegadas aunque el primer segmento sea lectura

### Corregido
- `hook`: `jq -i`/`--in-place` no cuenta como lectura de settings
- `hook`: `cat settings && rm …` y similares → denegación por encadenado (H5)
- `hook`: `head`/`tail`/`grep`/`rg` permiten leer settings(.local).json
- `hook`: líder/autor no escriben ejecutables ni shebang bajo `docs/` ni `spec/`; Bash deniega `python[3] docs|spec/*.py`

### Añadido
- `sdd`: mutadores de memoria (`approve`/`seal`/`note`/`review`) rechazan si `memory_integrity` ya falla
- `assets`: documenta aprobación firmada como trabajo futuro (sin implementar firmas)
- `tests`: `tests/test_security_1112.py` (H1–H5)

## [1.1.1] - 2026-10-13

### Corregido
- `hook`: parte Bash/PowerShell por `&&`/`||`/`;` y valida cada segmento (cierra bypass `check && approve`)
- `hook`: detecta `approve`/`seal` con cualquier lanzador o ruta; mensajes accionables
- `hook`: permite `cat`/`jq` de settings(.local).json; Write de `~/.claude/plans/*.md`; `git commit -m` aunque el mensaje mencione sdd.py

### Añadido
- `instalador`: crea o fusiona `.claude/settings.local.json` (`claudeMdExcludes`, `plansDirectory`) sin pisar claves existentes
- `ci`: workflow GitHub Actions `tests.yml` con unittest en Python 3.12
- `tests`: regresión de bypass en `tests/test_hook_bypass_111.py`

## [1.1.0] - 2026-10-13

### Incompatible
- `instalador`: fusiona `.claude/settings.json` en lugar de escribir `settings.microsdd.json` (3dc8f0a)

### Añadido
- `instalador`: manifiesto `.microharness/install.json` (3dc8f0a)
- `instalador`: `microsdd on|off|status|uninstall` con puerta humana (3dc8f0a)
- `hook`: deniega que el agente desactive el arnés o edite settings desde Bash/PowerShell (3dc8f0a)

### Otros
- `docs`: documenta fusión, toggle y desinstalación; README reducido con detalle en `assets/arnes-completo.md`
- `assets`: actualiza «Estado actual» del proceso de versionado hacia 1.1.0

## [1.0.0] - 2026-10-13

### Incompatible
- `spec`: renombra diseño.md a plan.md en las 15 tareas (289b996)
- `docs`: renombra convensiones.md y specificaciones.md (64e4733)
- `hook`: impide que los agentes aprueben, sellen o editen la memoria

### Añadido
- definir espacio de memoria (bd91f95)
- documento base para el contexto (bb78aba)
- definición del agente líder (c203f0d)
- definición del agente autor (36d0181)
- definición del agente implementador (f1cd53b)
- hook simple para el orquestador (9629e37)
- definición del flujo sdd para el arnés (471508d)
- `instalador`: instalación por proyecto con uvx (b19fe30)
- `release`: archiva el historial del arnés y restaura el estado inicial (ff1e241)
- `arnes`: detecta y usa Python >=3.10 en cualquier SO, con uv (4c1ef0e)
- `hook`: aplica la guardia del revisor también a PowerShell (8bd4842)
- `sdd`: añade --version y release propose (9778355)
- migrar de diseño.md por plan.md (cddb31a)
- `sdd`: añade subcomando note para observaciones y decisiones (446ca07)
- `sdd`: exige un mínimo de pruebas ejecutadas en check --run (77755eb)
- `sdd`: restringe testing.commands a una lista blanca de runners (3798da3)
- `sdd`: lee modelo y esfuerzo por defecto de .microharness/config.json (9f7c57d)
- `sdd`: detecta alteraciones del historial de memory.json respecto a HEAD (c924414)

### Corregido
- `sdd`: decodifica rutas no ASCII del diff de git (5aba938)
- `sdd`: devuelve rutas no ASCII literales en diff_files (07a4d8d)
- `sdd`: hashes de sellos y specs estables ante CRLF; *.sh con LF (b74c472)
- `sdd`: sellos de pruebas solo se comparan hasta el cierre (7700d3d)
- `hook`: endurece las expresiones permitidas al revisor (e784119)
- `instalador`: exige uv en lugar de python3 y usa sys.executable para init (61bd1ee)
- `hook`: deniega --textconv, -O y --open-files-in-pager al revisor (ad11369)
- `sdd`: escribe memory.json de forma atómica y con lock exclusivo (ffe55d6)
- `hook`: deniega edición y shell a agentes sin rol MicroSDD (5caba80)

### Otros
- información del micro arness sdd (1e73336)
- convenciones, carpeta de trabajo (d3fae00)
- reglas del mini Claude conciso. (54dbf1c)
- buenas prácticas cheatsheet (29611d8)
- información base del arnés (c34c96a)
- se define el requerimiento python3 para el arnés (ee71e32)
- definición del agente revisor (8034cb2)
- `assets`: registra decisiones de diseño del arnés (4f2b274)
- `assets`: define proceso de versionado semver del arnés (aeea32c)
- `licencia`: publica el proyecto bajo licencia MIT (7972c91)
- `assets`: actualiza API pública e instalación del proceso de versionado (5bd110e)
