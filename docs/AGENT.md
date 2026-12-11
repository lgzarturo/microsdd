# AGENT

MicroSDD es un micro arnés SDD (*Spec-Driven Development*) por proyecto para Claude Code, agnóstico al stack y sin dependencias externas de Python (solo biblioteca estándar ≥ 3.10). No es una configuración global de `~/.claude`.

## Estado observado del repositorio

- **Versión del paquete y CLI:** `1.8.0` (`pyproject.toml`, `.microharness/sdd.py`, `.microharness/metrics.py`).
- **Agentes (4):** `lider`, `autor`, `implementador`, `revisor` en `.claude/agents/`.
- **Skills (2):** `/sdd` (orquestación del flujo y control `status|on|off`) y `/sdd-security` (auditoría defensiva en tres capas, solo bajo demanda con `disable-model-invocation: true`) en `.claude/skills/`.
- **Modelo por defecto probado:** `claude-opus-5-5` con esfuerzo `medium` (`profile: opus-5-5-medium`). Catálogo integrado actualizado a la línea Claude noviembre 2026 (`claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`) con soporte de overrides por rol (`agents`) en `.microharness/config.json`.
- **Diagnóstico y utilidades de solo lectura:** `python .microharness/sdd.py doctor [--json]` valida configuración, adaptadores instalados, perfiles, alineación runtime, contrato de skills, `docs/` e integridad de memoria; `sdd.py guard` evalúa reglas canónicas de rol/diff de forma agnóstica al agente (`--role/--action` o `--diff --staged`); `python .microharness/sdd.py symbols [ruta ...]` (experimental) extrae un mapa JSON compacto de superficie pública Python; `sdd.py release propose|prepare|tag` automatiza el flujo de releases.
- **Pruebas:** suite `unittest` en `tests/` ejecutada en CI (`ubuntu-latest` y `windows-latest`, Python 3.12) en `push` a `main`, `pull_request` y `workflow_dispatch`.

## Compuertas y reglas ejecutables del arnés

| Regla | Capa | Función |
| --- | --- | --- |
| Recibo de `check --run` antes de `review APROBADO` | verificacion | `record_verification` / `review` |
| Pases reales (`unittest` sin contar solo `skipped`) | estatico | `tests_ran` / `unittest_counts` |
| Encogimiento del núcleo > 100 líneas netas | estatico | `core_shrink_errors` |
| Tope RDD por líneas añadidas de alcance | estatico | `rdd_diff_line_errors` |
| `__version__` mezclada con cambio de función | estatico | `version_mix_errors` |
| `docs/` sin placeholder | estatico | `docs_placeholder_errors` |
| Bloqueo de dudas abiertas y marcadores de ambigüedad en specs | estatico | `open_questions_errors` / `_validate_static` |
| Entorno determinista configurable en `check --run` (`PYTHONHASHSEED`, `TZ`, `NO_COLOR`) | verificacion | `_build_run_env` / `validate` |
| Puerta de calidad estática multi-stack (`validation.checks`, sin `min_tests`) | verificacion | `_run_validation_checks` / `validation.py` |
| Higiene determinista del diff (conflictos, secretos, NUL bytes) | estatico | `diff_hygiene_errors` |
| Detección de stack, estilo y generación calibrada de linters | lectura / cli | `cmd_detect` / `cmd_lint_init` (`project_detect.py`) |
| Alineación de `config.json` (base y `agents`) con settings y agentes | estatico | `runtime_alignment_errors` |
| Contrato y compatibilidad fail-closed de `.claude/skills/*/SKILL.md` | estatico | `skill_validation_errors` |
| Diagnóstico integral de solo lectura (runtime, skills, docs, memoria) | verificacion | `cmd_doctor` |
| Sello monotónico de aserciones Python en `protected_tests` | estatico | `seal` / `count_assertions` |
| Recibo RDD obligatorio, fail-closed, `rdd_max_files` en nuevos archivos y abstención de `allow` | arquitectura | `.microharness/policy.py` (`evaluate_tool_call`, `evaluate_diff_guard`) / `.claude/hooks/pretool.py` / `sdd.py guard` |
| Matching anclado a raíz con `**` recursivo entre `sdd.py` y hook | arquitectura | `.microharness/paths.py` `path_allowed` |
| Router de corrección y tasa de restauración (solo lectura) | verificacion | `cmd_correct` / `cmd_corrections` |
| Mapa de símbolos Python de solo lectura (experimental) | lectura | `symbols` / `symbols_of` |
| Preparación y etiquetado controlado de releases (`prepare` / `tag`) | release | `release_prepare` / `release_tag` |
