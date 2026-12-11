# especificaciones

## Contrato del flujo MicroSDD

Cada cambio se gestiona en una sola tarea `spec/<slug>/` con exactamente cuatro archivos de contrato (`requerimientos.md`, `plan.md`, `tareas.md`, `spec.json`), más `testigo.md` generado automáticamente al cerrar.

### Máquina de tres estados

- **`pendiente`**: especificación en elaboración o escalada por iteraciones agotadas / deriva de spec.
- **`proceso`**: especificación aprobada por el humano (`approvals.spec` con `fingerprint` y `receipt` RDD); implementación y revisión activas.
- **`terminado`**: verificación `check --run` verde, dictamen `APROBADO` con huella vigente, `approve close` registrado y `spec/<slug>/testigo.md` sellado. No se reabre una tarea cerrada.

### Dos fases operativas

1. **Fase 1 — Preparación, clarificación y única autorización humana**:
   - `autor` redacta requisitos EARS (`WHEN`/`WHILE`/`IF` … `SHALL`/`THEN`), `AC-*` verificables, contratos deterministas en `plan.md` y pasos quirúrgicos; ante ambigüedades, las registra en `requirements.open_questions` (`blocking: true`) o con marcadores `[DUDA]` / `[SUPUESTO SIN CONFIRMAR]`.
   - `lider` resuelve con el humano toda duda bloqueante (registrando respuestas con `note --decision`) antes de solicitar aprobación.
   - `sdd.py check <slug>` valida estructura, ausencia de dudas bloqueantes/marcadores sin resolver, runtime, skills, whitelist de runners y `docs/`.
   - El humano aprueba la spec en lenguaje natural. Con `agent_may_approve: true` (default), solo `lider` registra la cita (`note --fact … --for-task <slug> --for-phase spec`) y ejecuta `approve <slug> spec --by '<nombre>' --evidence @note:<id>`. Con `agent_may_approve: false`, el humano ejecuta `approve` en su terminal externa.
2. **Fase 2 — Loop autónomo bajo lease** (hasta `max_iterations` ≤ 3):
   - Con `agent_may_approve: true` y lease íntegro (`spec_fingerprint` sin cambios), `lider` coordina sin interrupciones: `implementador` (ODD/RDD) → `seal` autónomo si hay `testing.protected_tests` → `check <slug> --run` (escribe recibo `verification`) → `revisor` independiente → `review <slug> APROBADO|RECHAZADO` → con `APROBADO`, `approve <slug> close` autónomo y generación de `testigo.md`.
   - En modo estricto (`agent_may_approve: false`), `seal` y `approve close` requieren terminal humana con TTY fuera de Claude Code.
   - `allow-test-command` y la reducción de aserciones (`--for-phase seal-reduce`) siempre exigen autorización humana (`@note` o TTY).

### Métodos y puertas de calidad

- **SDD (obligatorio)**: la spec aprobada es la única fuente de verdad.
- **ODD (opcional)**: subtareas quirúrgicas, `note --for-phase odd-retry` (límite `odd_max_retries`, default 3), `note --progress`/`--discovery`, bloqueo de `Write` sobre archivos existentes y de `Edit`/`MultiEdit` ≥ `odd_rewrite_percent` (default 80%).
- **RDD (opcional en lentes; recibo y tope global activos)**: recibo congelado al aprobar spec (`receipt.allowed_paths` + hashes + `digest`), kill switch de archivos (`rdd_max_files`, default 20) y líneas (`rdd_max_lines`, default 500; configurado a 1200 en este repositorio).
- **Pruebas y verificación**: estrategia `tdd` o `after`, entorno determinista por defecto (`deterministic_env: true` en `config.json`: `PYTHONHASHSEED=0`, `TZ=UTC`, `NO_COLOR=1`), lista blanca de runners (multi-stack), pases reales ≥ `testing.min_tests`, bloque opcional `validation.checks` (`lint`/`format`/`typecheck`/`security`/`custom` con `scope_mode: project|changed`, sin exigir `min_tests`), higiene determinista del diff (`diff_hygiene`, default `true`), sello monotónico de aserciones (`seal` AST en Python y heurístico en JS/TS/Go/Rust/Kotlin/PHP), y puertas opcionales `testing.mutation` y `testing.fitness` (AST en Python; `max_lines` en otros lenguajes).
- **Runtime, adaptadores y skills**: `sdd.py check` y `sdd.py doctor` verifican alineación de `.microharness/config.json` (incluido `agents` por rol) con `.claude/settings.json` y `.claude/agents/*.md` cuando el adaptador `claude-code` está presente, así como el contrato de `.claude/skills/*/SKILL.md`. El instalador soporta `--adapter claude-code|agents-md|git-hooks|all` y `sdd.py guard` expone la política canónica (`.microharness/policy.py`) a cualquier agente o hook Git (`pre-commit` / `commit-msg`). `sdd.py detect` y `sdd.py lint init` permiten detectar el stack/estilo real del repositorio y generar linters calibrados sin sobrescribir configuraciones existentes.
