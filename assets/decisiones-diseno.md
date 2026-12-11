# Decisiones de diseño de MicroSDD para Claude Opus 5.5

Este registro explica qué decidió el arnés MicroSDD, por qué, dónde se observa cada decisión en el repositorio y qué fuente la respalda. Distingue lo que proviene de la guía de prompting de Opus 5.5 de lo que es diseño o interpretación propia del proyecto. La carpeta `assets/` es material de consulta y no forma parte de la instalación del arnés.

## Fuentes

- **README de MicroSDD 0.1**: documento base del diseño original, sin enlace público. El `README.md` actual deriva de él y añade la sección de requisitos mínimos.
- **Guía `prompting-opus-5-5-2026-10-11.md`**: resumen de terceros del artículo oficial de Anthropic sobre prompting para Opus 5.5. Sus secciones 1 a 3 remiten a encabezados del artículo; su sección 4 es interpretación de su autor y no se usa como respaldo.
- **Artículo de origen**: https://platform.claude.com/docs/es/build-with-claude/prompt-engineering/prompting-claude-opus-5-5
- **Documentación de Claude Code** citada por el `README.md`: https://code.claude.com/docs/en/sub-agents, https://code.claude.com/docs/en/settings, https://code.claude.com/docs/en/memory y https://code.claude.com/docs/en/hooks. Su contenido no se revisó en esta tarea; se cita solo como referencia del README.

Ninguna fuente se reproduce aquí; la redacción es propia y las citas se limitan a encabezados del artículo e identificadores técnicos.

## Convención de etiquetas

- `[GUÍA «<encabezado>»]`: la decisión aplica una recomendación del artículo, identificada por el encabezado que cita la guía.
- `[README 0.1]`: la decisión ya estaba en el diseño original de MicroSDD 0.1.
- `[CLAUDE CODE]`: la decisión se apoya en una capacidad nativa de Claude Code (agentes, configuración, memoria o hooks).
- `[PROYECTO]`: diseño o interpretación propia de MicroSDD, incluida cualquier adaptación de la guía con un alcance distinto al del artículo.

## Decisiones

### D-01 · Líder predeterminado y tres subagentes con roles separados

- **Decisión:** toda sesión arranca con el agente `lider`, único interlocutor del humano, que delega de forma secuencial en tres subagentes: `autor` (especifica), `implementador` (único que escribe código) y `revisor` (dictamen independiente sin herramientas de edición).
- **Motivo:** separar especificación, implementación y revisión evita que un mismo agente se autocertifique y mantiene en un solo lugar el contexto de decisiones y aprobaciones.
- **Evidencia:** `.claude/settings.json` (`"agent": "lider"`); `.claude/agents/lider.md` punto 8; `.claude/agents/revisor.md` (sus `tools` excluyen `Write` y `Edit`); `CLAUDE.md` («un solo agente escribe código; revisor independiente»).
- **Fuente:** [README 0.1]; [CLAUDE CODE] (sub-agents, settings).

### D-02 · Máquina de tres estados con aprobaciones como eventos

- **Decisión:** una tarea solo puede estar en `pendiente`, `proceso` o `terminado`. Las aprobaciones y las revisiones se registran como eventos en la memoria; un rechazo no crea un estado nuevo.
- **Motivo:** un modelo de estados mínimo es fácil de validar y de auditar; el historial de eventos conserva quién aprobó, qué se rechazó y por qué.
- **Evidencia:** `STATES`, `approve` (pasa a `proceso` o `terminado`) y `review` (escala a `pendiente`) en `.microharness/sdd.py`; `docs/especificaciones.md`; `.claude/agents/lider.md` punto 7.
- **Fuente:** [README 0.1].

### D-03 · Límite de iteraciones y `end_turn` sin valor de cierre

- **Decisión:** `max_iterations` debe estar entre 1 y 3; al agotarse con un rechazo, la tarea vuelve a `pendiente` y se consulta al humano. Que el modelo termine su turno (`end_turn`) no certifica que la tarea esté completa: el cierre depende de la memoria, la aceptación y las pruebas.
- **Motivo:** evitar bucles ilimitados y cierres prematuros cuando el modelo entrega un informe en lugar de terminar el trabajo.
- **Evidencia:** `validate` (rango de `max_iterations`) y `review` (escalado al agotar intentos) en `.microharness/sdd.py`; `.claude/agents/lider.md` puntos 5 y 9.
- **Fuente:** [GUÍA «Ejecuciones agénticas desatendidas»]; [PROYECTO]: la guía limita continuaciones automáticas en agentes sin humano, mientras que MicroSDD limita revisiones completas en un flujo interactivo, por lo que no incorpora un párrafo para que el agente siga sin detenerse.

### D-04 · Esfuerzo `medium` explícito, catálogo de modelos actuales y overrides por rol

- **Decisión:** el modelo, esfuerzo y overrides por rol (`agents`) se declaran en `.microharness/config.json` (fuente de verdad); si falta, vale el perfil built-in **probado** `opus-5-5-medium` (`claude-opus-5-5` + `medium`). El catálogo integrado cubre la línea activa de Claude noviembre 2026 (`claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`) y dos perfiles híbridos (`hybrid-opus-sonnet`, `hybrid-fable-opus`), todos `experimental` hasta contar con medición empírica. `check` y `doctor` exigen que `.claude/settings.json` y el frontmatter de los cuatro agentes coincidan con su runtime efectivo; el instalador los aplica desde `config.json`. `spec.json` debe coincidir en `model` base (salvo `terminado`); si el runtime efectivo no es `probado`, `new` añade `profile_status: "experimental"`.
- **Motivo:** evitar la falsa configuración (etiqueta en config distinta del runtime), aprovechar la línea actual de modelos (incluido el patrón *Advisor*/especialización por rol) sin fingir evidencia de perfiles no medidos.
- **Evidencia:** `BUILTIN_PROFILES`, `config()`, `runtime_alignment_errors`, `cmd_doctor`, `new` y `validate` en `.microharness/sdd.py`; `target_agent_runtimes` y `payload_with_runtime` en `src/microsdd/installer.py`; precios en `.microharness/pricing.json`; protocolo de medición en `assets/eval-esfuerzo.md`.
- **Fuente:** [GUÍA «Calibra el esfuerzo»]; documentación oficial `platform.claude.com/docs/en/about-claude/models/overview` y `/effort` (noviembre 2026); [PROYECTO]: agnóstico en el mecanismo, opinado en el default.

### D-05 · Solo biblioteca estándar de Python

- **Decisión:** el controlador y el hook usan exclusivamente la biblioteca estándar de Python; no hay SDK, servidor ni base de datos.
- **Motivo:** instalación trivial, superficie de dependencias nula y orquestación delegada en Claude Code de forma nativa.
- **Evidencia:** imports de `.microharness/sdd.py` y `.claude/hooks/pretool.py`; propósito y sección 1 de `README.md`.
- **Fuente:** [README 0.1].

### D-06 · Memoria del proyecto en un archivo versionable

- **Decisión:** el estado operativo, las decisiones, aprobaciones, sellos y revisiones viven en `.microharness/memory.json`, que pertenece al proyecto. No se usa el frontmatter `memory:` de los subagentes.
- **Motivo:** una memoria estructurada y versionable es inspeccionable por el humano y por el controlador; la memoria privada de un subagente no lo sería.
- **Evidencia:** último párrafo de `.claude/agents/lider.md`; sección 3 de `README.md`; uso de `MEMORY` en `approve`, `review` y `seal` de `.microharness/sdd.py`.
- **Fuente:** [README 0.1]; [CLAUDE CODE] (memory, sub-agents).

### D-07 · Hook `PreToolUse` por rol, sin pretensión de sandbox

- **Decisión:** un hook `PreToolUse` limita escritura y `Bash` según el agente: el revisor es solo lectura, el autor solo edita los cuatro archivos de la spec, el implementador solo edita rutas de `scope.allowed_paths` con spec aprobada y sin tocar pruebas selladas, y el líder no edita código. Ante una entrada inválida, deniega.
- **Motivo:** reforzar los roles con un bloqueo previo a la herramienta, reconociendo que es una defensa de mejor esfuerzo y no un aislamiento.
- **Evidencia:** `.claude/hooks/pretool.py` (docstring «best effort, NO sandbox»); `.claude/settings.json` (matcher sobre `Write`, `Edit`, `MultiEdit`, `NotebookEdit` y `Bash`); sección 7 de `README.md`.
- **Fuente:** [README 0.1]; [CLAUDE CODE] (hooks).

### D-08 · EARS, SDD obligatorio y métodos opcionales con definición operativa

- **Decisión:** los requisitos se escriben en EARS con criterios de aceptación identificados; SDD es obligatorio; TDD se expresa como estrategia de pruebas `tdd` o `after`; RDD y ODD solo se activan si `method.notes` define su significado operativo.
- **Motivo:** requisitos observables y verificables antes de escribir código, sin imponer métodos cuyo significado no esté claro.
- **Evidencia:** `validate` en `.microharness/sdd.py` (método primario y estrategia de pruebas); `docs/especificaciones.md`; `.claude/agents/autor.md` puntos 2 y 5.
- **Fuente:** [README 0.1]; [PROYECTO]: ODD se interpreta como Organic Driven Development y RDD se considera ambiguo, por lo que ninguno se activa sin definición explícita.

### D-09 · Huellas SHA-256 de spec, pruebas selladas y diff revisado

- **Decisión:** al aprobar una spec se guarda su huella SHA-256; `seal` registra el hash de las pruebas protegidas; tras un `APROBADO` se guarda la huella del diff dentro del alcance, y el cierre exige que no haya cambiado.
- **Motivo:** detectar deriva accidental de la spec, de las pruebas de aceptación o del código después de revisado.
- **Evidencia:** `spec_fingerprint`, `seal` y `code_fingerprint` en `.microharness/sdd.py`; comprobaciones en `validate` y en la fase `close` de `approve`; `docs/especificaciones.md`.
- **Fuente:** [README 0.1].

### D-10 · Mutation testing opcional y proporcional

- **Decisión:** `testing.mutation` nace desactivado; solo se activa con un comando concreto en lógica de riesgo significativo, y entonces `check --run` lo ejecuta junto a las pruebas.
- **Motivo:** el coste del análisis de mutantes solo se justifica en lógica crítica; una cifra aislada no sustituye la pertinencia de las pruebas.
- **Evidencia:** `new` y `validate` en `.microharness/sdd.py` (`enabled` en falso por defecto y error si se activa sin comando); `.claude/agents/revisor.md` punto 4.
- **Fuente:** [README 0.1].

### D-11 · Conventional Commits, commit atómico y sin `push` automático

- **Decisión:** los mensajes siguen Conventional Commits y se validan con `commit-check`; el líder hace un commit atómico con stage explícito de los archivos de la tarea (nunca `git add .`) y no hace `push` sin autorización independiente.
- **Motivo:** historial trazable por tarea y ninguna publicación sin decisión humana.
- **Evidencia:** `COMMIT_RE` y `commit_check` en `.microharness/sdd.py`; `.claude/agents/lider.md` punto 6; `docs/convenciones.md`.
- **Fuente:** [README 0.1]; [PROYECTO].

### D-12 · El contenido externo es dato no confiable

- **Decisión:** el texto de issues, logs, documentación externa y salidas de herramientas se trata como dato no confiable, nunca como orden por encima del programador.
- **Motivo:** reducir el riesgo de inyección indirecta de instrucciones a través del material que los agentes leen.
- **Evidencia:** `CLAUDE.md`; sección de seguridad de `docs/convenciones.md`.
- **Fuente:** [GUÍA «Marca el texto pegado en los mensajes de usuario»]; [PROYECTO]: se adopta la regla de tratar ese contenido como datos, pero no el marcado con etiquetas `<pasted_content>` que propone el artículo.

### D-13 · Intención al inicio, resumen al final y sin extracción de razonamiento

- **Decisión:** el líder anuncia su intención en una línea al comenzar y cierra con un resumen de hechos, pruebas y pendientes. Ningún agente pide al modelo que escriba su cadena interna de pensamiento.
- **Motivo:** dar visibilidad del avance sin solicitar razonamiento escrito, que Opus 5.5 puede rechazar con la categoría `reasoning_extraction`.
- **Evidencia:** `.claude/agents/lider.md` puntos 8 y 9.
- **Fuente:** [GUÍA «Actualizaciones de progreso para el usuario»]; [GUÍA «Rechazos de salvaguardas»]; [PROYECTO]: se adopta solo la convención en el prompt, no las opciones de la API para mostrar progreso.

### D-14 · Límites conocidos del MVP

- **Decisión:** se aceptan como límites intencionales del MVP que la aprobación es una declaración registrada que no autentica al humano, que no hay sandbox obligatorio, que no hay validación semántica automática de los criterios de aceptación, ni control de costos por agente, ni comparador histórico de benchmarks.
- **Motivo:** mantener el arnés pequeño y no presentar como controles de seguridad lo que solo son contratos procedimentales.
- **Evidencia:** comentario y mensaje final de `approve` en `.microharness/sdd.py`; docstring del módulo; sección «Qué se obliga y qué NO» y «Limitaciones conocidas» de `assets/arnes-completo.md`.
- **Fuente:** [README 0.1].

### D-15 · Loop autónomo bajo lease y testigo quirúrgico (1.5.0)

- **Decisión:** con `agent_may_approve: true` (default), la única autorización humana obligatoria es `approve <slug> spec` (vía `@note:<id>` por `lider`). Esa aprobación activa un *lease* ligado al `spec_fingerprint` congelado y al recibo RDD; mientras no derive la spec, `lider` ejecuta `seal` y `approve <slug> close` de forma autónoma y genera `spec/<slug>/testigo.md` sellado en memoria. Si la spec cambia, el lease se revoca. En modo estricto (`agent_may_approve: false`), todas las fases exigen terminal humana con TTY.
- **Motivo:** reducir interrupciones redundantes sin relajar el contrato aprobado ni perder trazabilidad criptográfica al cierre.
- **Evidencia:** `has_active_spec_lease`, `maybe_require_human_terminal` y `write_witness` en `.microharness/sdd.py`; `.claude/agents/lider.md` puntos 3–6; `.claude/skills/sdd/SKILL.md`; `tests/test_lease_autonomo.py`.
- **Fuente:** [PROYECTO].

### D-16 · Endurecimiento fail-closed y abstención de `allow` (1.7.0)

- **Decisión:** el hook `.claude/hooks/pretool.py` falla cerrado ante memoria ausente/corrupta, recibo RDD inválido o ausente (sin fallback a `scope.allowed_paths`), `config.json` corrupto, agente no reconocido o comando shell no parseable (`$`, backticks, etc.). Cuando la política no deniega, el hook se **abstiene** (stdout vacío; nunca emite `permissionDecision: allow`), delegando en los permisos nativos de Claude Code. El matching de rutas se unifica en `.microharness/paths.py`.
- **Motivo:** evitar que un fallo de parsing, un archivo corrupto o un `allow` implícito eludan permisos del entorno o desalineen el hook respecto a `sdd.py`.
- **Evidencia:** `.claude/hooks/pretool.py`, `.microharness/paths.py`, `diff_files`/`tracked_files` en `.microharness/sdd.py`, `tests/test_core_hardening_170.py`.
- **Fuente:** [PROYECTO]; [CLAUDE CODE] (hooks).

### D-17 · Contrato determinista de skills y compatibilidad fail-closed

- **Decisión:** toda skill en `.claude/skills/<slug>/SKILL.md` se valida automáticamente en `sdd.py check` y `sdd.py doctor` (`skill_validation_errors`): directorio ASCII, frontmatter YAML con claves admitidas de Claude Code (`name` ↔ carpeta, `description`, `argument-hint`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `model`, `effort`, `context`, `agent`, `hooks`), referencias `references/` existentes en disco y, si declara `agent:`, restricción a los 4 roles MicroSDD (evitando bloqueos silenciosos por `pretool.py` fail-closed). Además `revisor.md` añade `disallowedTools` como defensa en profundidad.
- **Motivo:** permitir evolucionar skills propias o del arnés con *progressive disclosure* sin errores silenciosos de frontmatter, enlaces rotos ni incompatibilidades con el hook fail-closed.
- **Evidencia:** `skill_validation_errors`, `discover_skills` y `cmd_doctor` en `.microharness/sdd.py`; `.claude/skills/sdd/SKILL.md`; `.claude/skills/sdd-security/SKILL.md`; `.claude/agents/revisor.md`; `assets/guia-skills-y-flujo.md`; `tests/test_skills_and_models.py`.
- **Fuente:** [CLAUDE CODE] (skills, sub-agents); [PROYECTO].

### D-18 · Rendimiento local y reutilización de verificación al cierre

- **Decisión:** centralizar catálogo/frontmatter en `.microharness/runtime_meta.py`, indexar un único snapshot Git por validación (`_GitSnapshot` + caché `stat` en `.microharness/rdd_runtime.json`), paralelar comandos independientes y reutilizar el recibo `verification` en `approve close` cuando el `code_fingerprint` coincide dentro de `verification_ttl_s` (default `900`), con bandera estricta `reverify_on_close: true` o `--force-run`.
- **Motivo:** eliminar subprocesos Git y lecturas repetidas en `check`, `approve` y cada edición vigilada, evitando dobles corridas de pruebas cuando el código revisado no cambió.
- **Evidencia:** `.microharness/runtime_meta.py`, `_GitSnapshot`, `record_verification`, `approve` y `config()` en `.microharness/sdd.py`; `changed_file_keys_vs_receipt` (`stat_cache`) en `.microharness/policy.py`; `tests/test_phase1_performance.py`.
- **Fuente:** [PROYECTO].

### D-19 · Compuerta clarificadora y entorno determinista de pruebas

- **Decisión:** bloquear `check` y `approve spec` en tareas no terminadas si existen dudas abiertas bloqueantes en `requirements.open_questions` o marcadores `[DUDA]`/`[SUPUESTO SIN CONFIRMAR]`/`[POR CLARIFICAR]`/`[TBD]` en la spec, y fijar `PYTHONHASHSEED=0`, `TZ=UTC` y `NO_COLOR=1` en `check --run` cuando `deterministic_env: true` (default).
- **Motivo:** impedir implementaciones basadas en supuestos no confirmados y estabilizar salidas de pruebas y parsers ante orden de hashing, zona horaria o secuencias ANSI.
- **Evidencia:** `open_questions_errors`, `_build_run_env` y `_validate_static` en `.microharness/sdd.py`; `.claude/agents/lider.md` punto 3; `.claude/agents/autor.md` punto 1; `tests/test_phase2_clarify_determinism.py`.
- **Fuente:** [PROYECTO].

### D-20 · Validación estática multi-stack e higiene determinista del diff

- **Decisión:** incorporar `.microharness/validation.py` con parsers de pruebas multi-stack (`unittest`, `pytest`, `bun`, `vitest`, `jest`, `node --test`, `cargo`, `go`, `maven`, `gradle`, `phpunit`, `pest`, `rspec`, `dotnet`), puerta opcional `validation.checks` (`lint`/`format`/`typecheck`/`security`/`custom` bajo lista blanca `QUALITY_COMMANDS`), higiene determinista del diff (`diff_hygiene`: conflictos de merge, secretos de alta confianza y bytes NUL), `max_lines` genérico y conteo heurístico de aserciones no Python.
- **Motivo:** extender garantías deterministas fuera del ecosistema Python sin introducir dependencias externas ni inflar `sdd.py`.
- **Evidencia:** `.microharness/validation.py`, `validate` y `seal` en `.microharness/sdd.py`; `tests/test_phase3_validation.py`.
- **Fuente:** [PROYECTO].

### D-21 · Detección de stack/estilo y generación no invasiva de linters

- **Decisión:** añadir `.microharness/project_detect.py` junto a `sdd.py detect`, `init --detect` y `lint init [--dry-run|--apply]` para inferir stacks, linters existentes, herramientas disponibles y estilo real, prellenar comandos en `sdd.py new` y generar `.editorconfig` + configs calibradas sin sobrescribir ni instalar paquetes automáticamente.
- **Motivo:** adaptar el arnés desde el primer minuto al lenguaje y estilo real del repositorio destino manteniendo idempotencia y control humano en `--apply`.
- **Evidencia:** `.microharness/project_detect.py`, `cmd_detect`, `cmd_lint_init` y `_profile_defaults_for_new` en `.microharness/sdd.py`; `tests/test_phase4_detect_lint.py`.
- **Fuente:** [PROYECTO].

### D-22 · Arnés agnóstico al agente con evolución retrocompatible

- **Decisión:** extraer las reglas de control a `.microharness/policy.py` (dejando `.claude/hooks/pretool.py` como adaptador fino Claude Code), exponer `sdd.py guard` (acción puntual y `--diff --staged`), generalizar la detección de sesión de agente en `runtime_meta.py:detect_agent_env()` y soportar `--adapter claude-code|agents-md|git-hooks|all` en `src/microsdd/installer.py` con `claude-code` como valor predeterminado.
- **Motivo:** permitir que cualquier agente compatible con `AGENTS.md`/CLI o cualquier repositorio con Git Hooks aproveche el arnés completo sin romper instalaciones ni pruebas existentes de Claude Code.
- **Evidencia:** `.microharness/policy.py`, `.claude/hooks/pretool.py`, `cmd_guard` y `detect_installed_adapters` en `.microharness/sdd.py`, `normalize_adapters` y adaptadores en `src/microsdd/installer.py`, `tests/test_phase5_agnostic_harness.py`.
- **Fuente:** [PROYECTO].
