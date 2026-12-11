# Guía de diseño de mejoras en skills, flujo de trabajo y modelos

Este documento explica cómo analizar, definir, validar y evolucionar **skills**, **agentes**, **flujo de trabajo** y **perfiles de modelo** en MicroSDD sin romper sus principios de diseño (KISS, YAGNI, biblioteca estándar de Python, fail-closed y evidencia verificable).

Ver también: [arnés completo](arnes-completo.md), [decisiones de diseño](decisiones-diseno.md), [proceso de versionado](proceso-versionado.md) y [evaluación de esfuerzo](eval-esfuerzo.md).

---

## 1. Diagnóstico de la implementación actual y capas de mejora

En MicroSDD una mejora nunca debe ir directamente a «más texto en un prompt» si pertenece a una capa más fuerte. Al detectar un problema repetible o una nueva necesidad operativa, clasifícala en la **capa más baja que resuelva el riesgo** (el mismo principio que orienta `sdd.py correct`):

| Capa | Dónde vive | Cuándo usarla | Qué garantiza |
|---|---|---|---|
| **1. Bloqueo previo / guard** | `.microharness/policy.py` + `.claude/hooks/pretool.py` / `sdd.py guard` / `.microharness/hooks/` | Fronteras de rol, protección de `.microharness/` y `settings.json`, recibo RDD, anti-reescritura ODD, shell seguro y hooks Git (`pre-commit` / `commit-msg`) | Evalúa o deniega antes de editar, ejecutar shell o confirmar en Git; en Claude Code se abstiene si no deniega. Fail-closed. |
| **2. Compuerta determinista** | `.microharness/sdd.py` + `.microharness/validation.py` + `.microharness/project_detect.py` | Invariantes sin LLM: dudas abiertas (`open_questions`), contrato `spec.json`, `validation.checks` y `diff_hygiene`, pases reales multi-stack con entorno determinista (`PYTHONHASHSEED=0`, `TZ=UTC`, `NO_COLOR=1`), `detect` / `lint init`, recibo `verification` reutilizable, aserciones monotónicas, alineación de runtime y contrato de skills | Código de salida 0/1 reproducible en local, hooks Git y CI. |
| **3. Rol de agente** | `.claude/agents/{lider,autor,implementador,revisor}.md` | Responsabilidad permanente de uno de los 4 roles del flujo (no añadir un 5.º agente sin fallo repetible probado) | Frontmatter (`model`, `effort`, `tools`, `disallowedTools`) + instrucciones breves siempre cargadas en ese rol. |
| **4. Skill modular** | `.claude/skills/<slug>/SKILL.md` (+ `references/`) | Procedimiento reutilizable u opcional con disparador explícito o contextual (p. ej. `/sdd`, `/sdd-security`) sin cargar ruido en cada turno | Carga bajo demanda (*progressive disclosure*); validada por `skill_validation_errors()` y `sdd.py doctor`. |

### Hallazgos clave corregidos en esta iteración

1. **Coherencia del flujo en `/sdd`**: `.claude/skills/sdd/SKILL.md` aún indicaba aprobación humana final antes de commit, contradiciendo el loop autónomo bajo lease (`1.5.0`–`1.7.0`). Ahora alinea explícitamente Fase 1 (única aprobación humana de `spec`) + Fase 2 (loop autónomo con `seal`, `check --run`, `review`, `approve close` y `testigo.md`) y el modo estricto (`agent_may_approve: false`).
2. **Validación determinista de skills**: antes, `sdd.py` validaba `settings.json` y agentes, pero no las skills. Ahora `skill_validation_errors()` (en `sdd.py check` y `sdd.py doctor`) valida frontmatter, correspondencia `name` ↔ carpeta, claves permitidas, `references/` existentes y compatibilidad fail-closed con `pretool.py`.
3. **Compatibilidad fail-closed en skills**: `.claude/hooks/pretool.py` bloquea herramientas de escritura y shell a agentes ajenos (`Explore`, `general-purpose`). Por ello `sdd.py` rechaza cualquier skill que declare `agent:` fuera de `{lider, autor, implementador, revisor}`.
4. **Enrutamiento de modelos por rol y catálogo noviembre 2026**: antes, todos los agentes compartían un único `(model, effort)` y `BUILTIN_PROFILES` solo conocía `opus-5-5-medium`. Ahora `config.json` admite catálogo integrado de la línea actual (`claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`), perfiles híbridos y overrides por rol (`agents`), aplicados por `installer.py` y verificados por `sdd.py`.
5. **Paridad de `bench.py` y `pricing.json`**: `bench.py` incorporó `.microharness/paths.py` y `.claude/skills/sdd-security/` en `HARNESS_FILES` (evitando fallo de importación de `pretool.py` en corridas A/B) y `pricing.json` incorporó `claude-fable-5-2`.

---

## 2. Cómo definir o mejorar una skill en MicroSDD

### Cuándo crear una skill nueva (y cuándo NO)

- **Sí crear/extraer una skill** cuando:
  - El procedimiento es **bajo demanda** y no debe penalizar el presupuesto de tokens de cada sesión (p. ej., `/sdd-security`, auditorías de migración, revisión de accesibilidad o contratos de API del proyecto destino).
  - Tiene salidas estructuradas claras y referencias extensas que conviene mantener en `references/` (*progressive disclosure*).
- **No crear una skill** cuando:
  - Es una regla permanente de un rol existente → edita el archivo de `.claude/agents/<rol>.md` correspondiente (manteniéndolo conciso).
  - Es una invariante comprobable automáticamente → implementa una compuerta en `.microharness/sdd.py` o `.claude/hooks/pretool.py`.
  - Solo añade burocracia o pasos sin fallas repetibles observadas (YAGNI).

### Contrato obligatorio de `.claude/skills/<slug>/SKILL.md`

`sdd.py check` y `sdd.py doctor` exigen automáticamente estas reglas sobre todo subdirectorio de `.claude/skills/`:

1. **Directorio y nombre**: el subdirectorio debe ser un slug ASCII (`^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$`), contener `SKILL.md` y declarar `name: <slug>` idéntico al nombre del directorio.
2. **Frontmatter YAML admitido** (alineado con Claude Code):
   - Obligatorias: `name`, `description` (concisa y específica sobre cuándo activar).
   - Opcionales validadas:
     - `argument-hint`: pista breve de argumentos para autocompletado (p. ej. `"[slug | rutas]"`).
     - `disable-model-invocation`: `true` | `false`. Usa `true` en skills bajo demanda, costosas o que no deben dispararse implícitamente (p. ej. `/sdd-security`).
     - `user-invocable`: `true` | `false`.
     - `allowed-tools`: restricción explícita de herramientas si la skill debe operar con privilegio mínimo.
     - `model` / `effort`: override opcional por skill (`effort` ∈ `{low, medium, high, xhigh, max}`). Si se omiten, hereda el runtime de la sesión/agente.
     - `context`: `fork` | `inline`.
     - `agent`: si se declara, **debe** ser uno de `lider`, `autor`, `implementador` o `revisor` (fail-closed: agentes ajenos son denegados por `pretool.py`).
     - `hooks`: solo si aplica a la skill (sin alterar `.claude/settings.json`).
   - Cualquier clave desconocida falla `check` y `doctor` (previene errores tipográficos silenciosos).
3. **Progressive disclosure verificable**: mantén `SKILL.md` conciso (instrucciones operativas y formato de salida) y coloca tablas, catálogos o checklists largos en `references/<archivo>.md`. Toda ruta `references/...` mencionada en `SKILL.md` es verificada en disco por `sdd.py`.
4. **Cuerpo no vacío y sin efectos ocultos**: ninguna skill del arnés debe instalar paquetes externos, modificar `.claude/settings.json`, editar `.microharness/memory.json` a mano ni saltarse `approve`/`seal`/`check --run`.

### Checklist de integración para una skill distribuida con MicroSDD

Si la skill pertenece al **proyecto destino** (propia del equipo que usa MicroSDD), basta con crear `.claude/skills/<slug>/SKILL.md` y validar con `python .microharness/sdd.py doctor`.

Si la skill se integra en el **payload oficial de MicroSDD** (se instala en todos los proyectos):

1. Crear `.claude/skills/<slug>/SKILL.md` (y `references/` si aplica).
2. Registrar cada ruta en los 4 puntos de sincronización:
   - `MANIFEST` en `src/microsdd/installer.py`.
   - `[tool.hatch.build.targets.wheel.force-include]` y `[tool.hatch.build.targets.sdist]` en `pyproject.toml`.
   - `HARNESS_FILES` (y `PROMPT_PATHS` si afecta presupuesto de prompts) en `.microharness/bench.py`.
   - `### Incluido` y `API-06` en `assets/proceso-versionado.md` (verificado por `tests/test_api_publica.py`).
3. Referenciar la coordinación en `.claude/agents/lider.md` (y en el rol delegado si aplica).
4. Medir impacto en tokens con `python .microharness/metrics.py prompt-diff` y ejecutar `python .microharness/sdd.py doctor` + `python -m unittest discover -s tests`.

---

## 3. Ajuste a los modelos actuales disponibles (noviembre 2026)

Catálogo verificado en la documentación oficial de Anthropic (`platform.claude.com/docs/en/about-claude/models/overview`, `/effort` y `/pricing`, noviembre 2026). Todos los modelos activos comparten **ventana de contexto de 1M tokens**, **salida máxima de 128K tokens**, **pensamiento adaptativo** y soporte completo para niveles de esfuerzo `low`, `medium`, `high`, `xhigh` y `max`.

| Modelo | API ID | Input / Output (MTok) | Cache Read | Esfuerzo default Anthropic | Rol recomendado en MicroSDD |
|---|---|---|---|---|---|
| **Claude Fable 5.2** | `claude-fable-5-2` | $8.00 / $40.00 | $0.20 | `high` | Arquitectura compleja, specs difíciles, auditorías profundas (`autor`, `revisor` o *Advisor*) |
| **Claude Opus 5.5** | `claude-opus-5-5` | $4.00 / $20.00 | $0.20 | `medium` | **Default probado (`opus-5-5-medium`)**: uso diario en coding agéntico de larga duración |
| **Claude Sonnet 5.5** | `claude-sonnet-5-5` | $2.00 / $10.00 | $0.10 | `high` | Implementación rápida y equilibrada a mitad de costo (`implementador` o perfil completo veloz) |
| **Claude Haiku 5.5** | `claude-haiku-5-5` | $0.10 / $0.50 (≤100k)<br>$0.50 / $2.50 (>100k) | $0.01 / $0.05 | `medium` | Tareas ligeras, clasificación, extracción, triaje o prototipos de baja latencia (primer Haiku con control de esfuerzo adaptativo) |

### Perfiles integrados (`BUILTIN_PROFILES`)

Solo `opus-5-5-medium` tiene estado **`probado`**; todos los demás nacen como **`experimental`** hasta contar con evidencia empírica registrada mediante `assets/eval-esfuerzo.md` y `bench`.

| Perfil (`config.json: profile`) | Estado | Base (`settings.json`) | Overrides por rol (`agents`) | Cuándo elegirlo |
|---|---|---|---|---|
| `opus-5-5-medium` *(default)* | `probado` | `claude-opus-5-5` / `medium` | — | Uso general equilibrado; configuración probada por defecto |
| `opus-5-5-high` | `experimental` | `claude-opus-5-5` / `high` | — | Tareas con alta densidad lógica o depuración exigente |
| `fable-5-2-high` | `experimental` | `claude-fable-5-2` / `high` | — | Razonamiento frontera o refactors de alto riesgo |
| `sonnet-5-5-high` | `experimental` | `claude-sonnet-5-5` / `high` | — | Velocidad y costo reducido manteniendo esfuerzo alto |
| `sonnet-5-5-medium` | `experimental` | `claude-sonnet-5-5` / `medium` | — | Cambios acotados y repositorios de alta cadencia |
| `haiku-5-5-medium` | `experimental` | `claude-haiku-5-5` / `medium` | — | Flujos ultra rápidos / presupuesto mínimo |
| `hybrid-opus-sonnet` | `experimental` | `claude-opus-5-5` / `medium` | `implementador`: `claude-sonnet-5-5` / `high`<br>`revisor`: `claude-opus-5-5` / `high` | Opus lidera, especifica y revisa a fondo; Sonnet implementa rápido a mitad de precio |
| `hybrid-fable-opus` | `experimental` | `claude-opus-5-5` / `medium` | `autor`: `claude-fable-5-2` / `high`<br>`revisor`: `claude-fable-5-2` / `high` | Patrón *Advisor*: Fable 5.2 diseña la spec y audita el diff; Opus 5.5 coordina e implementa |

### Configuración personalizada en `.microharness/config.json`

```json
{
  "profile": "hybrid-opus-sonnet",
  "agents": {
    "revisor": { "model": "claude-fable-5-2", "effort": "high" }
  }
}
```

Precedencia efectiva:
1. Base del `profile` elegido (o `opus-5-5-medium` si se omite).
2. `model` / `effort` de nivel superior sobrescriben la base.
3. `profile.agents.<rol>` sobrescribe la base para ese rol.
4. `agents.<rol>` de nivel superior sobrescribe el rol sobre todo lo anterior.

Tras modificar `.microharness/config.json` (acción humana), sincroniza `.claude/settings.json` y `.claude/agents/*.md` con `microsdd install --force` (en tu terminal externa) y verifica con:

```bash
python .microharness/sdd.py doctor
```

---

## 4. Evolución del flujo de trabajo

### Ciclo operativo vigente (dos fases)

1. **Diagnóstico y detección opcional**: `python .microharness/sdd.py doctor` confirma alineación de `config.json`, adaptadores instalados, `settings.json`, los 4 agentes, las skills, `docs/` y `memory.json`; `sdd.py detect` y `sdd.py lint init --dry-run` identifican stack, estilo y linters aplicables antes de abrir tareas.
2. **Fase 1 — Especificación, clarificación y única autorización humana**: `lider` → `autor` (registra cualquier ambigüedad en `requirements.open_questions` o marcadores `[DUDA]`) → `lider` resuelve con el humano (`note --decision`) → `sdd.py check <slug>` → resumen al programador → aprobación explícita en lenguaje natural → `approve <slug> spec` (congela fingerprint de spec y genera recibo RDD).
3. **Fase 2 — Loop autónomo bajo lease** (con `agent_may_approve: true`, default): `lider` delega en `implementador` (ODD/RDD; otros agentes pueden validar antes con `sdd.py guard`) → `seal` autónomo si hay `protected_tests` → `sdd.py check <slug> --run` (con entorno determinista, `validation.checks` e higiene del diff; emite recibo `verification` reutilizable dentro de `verification_ttl_s`) → `revisor` independiente (con `tools` restringidas y `disallowedTools` en frontmatter) → `sdd.py review` → con `APROBADO`, `approve <slug> close` autónomo que sella `spec/<slug>/testigo.md` → `commit-check` y commit atómico.
4. **Escalamiento automático**: si se agota `max_iterations`, cambia la spec (lease revocado), se agotan reintentos ODD o falta decisión de dominio, la tarea vuelve a `pendiente` y se consulta al humano.
5. **Auditoría de seguridad bajo demanda**: `/sdd-security` se invoca solo explícitamente (nunca en cierre rutinario) y bloquea `APROBADO` si detecta hallazgos **A** en el diff activo.

### Criterio para futuras mejoras

- Mantener **4 agentes** y **3 estados** (`pendiente`, `proceso`, `terminado`).
- Cualquier promoción de perfil `experimental` → `probado` requiere corridas reproducibles según `assets/eval-esfuerzo.md` y registro con `sdd.py note --decision`.
- Cualquier nueva regla repetida debe subirse a compuerta en `sdd.py` o `pretool.py` y acompañarse de pruebas adversariales en `tests/`.
