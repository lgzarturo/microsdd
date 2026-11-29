# CÓMO: diseño mínimo

## Situación comprobada
- Desde el tag `v1.7.0` (`0789235`) existen 6 commits en `main` (`f062613`, `46a11f3`, `723b56a`, `96ef14f`, `a46e902`, `c235509`) que introducen mejoras MINOR compatibles (`doctor`, validación de skills, perfiles Claude nov 2026, `symbols` experimental, `release prepare|tag`, `--keep-docs`) y correcciones (`paths.py` anclado a raíz, `rdd_max_files` y casefold en `pretool.py`).
- `version_mix_errors()` en `.microharness/sdd.py` impide que `__version__` cambie respecto a `HEAD` en el mismo diff sin confirmar que archivos fuera de `RELEASE_PATH_EXACT` (`tests/test_model_profiles.py`, `tests/test_sdd.py`, `uv.lock`).

## Decisión y justificación
- Ejecutar el flujo oficial con `sdd.py release prepare 1.8.0` sobre `spec/release-v1-8-0` aprobada y luego dividir la confirmación en dos commits explícitos:
  1. `chore(release): bump fuentes y changelog a 1.8.0` con `CHANGELOG.md`, `.microharness/sdd.py`, `.microharness/metrics.py`, `pyproject.toml`, `assets/proceso-versionado.md` y `docs/AGENT.md`.
  2. `chore(release): v1.8.0` con `tests/test_model_profiles.py`, `tests/test_sdd.py`, `uv.lock`, `spec/release-v1-8-0` cerrado y `.microharness/memory.json`.
- De esta forma, cuando se ejecute `sdd.py check release-v1-8-0 --run` previo al cierre, `HEAD:.microharness/sdd.py` ya coincide con `1.8.0` en el árbol de trabajo y `version_mix_errors()` no falla.
- Posteriormente ejecutar `sdd.py release tag 1.8.0`, empujar `main` y `v1.8.0` por separado, publicar `gh release create v1.8.0`, archivar `historial/1.8.0/` con `--keep-docs` y registrar la observación final en `memory.json`.

## Invariantes y riesgos
- Invariante: ningún `git add .` ni `git push --tags` o `--force`; solo staging explícito y push individual de `main` y `v1.8.0`.
- Riesgo mitigado: no editar pines de tests históricos (`1.7.0` en `tests/test_release_tools.py` o `tests/test_core_hardening_170.py`); actualizar únicamente las aserciones de versión activa en `tests/test_model_profiles.py` y `tests/test_sdd.py`.
