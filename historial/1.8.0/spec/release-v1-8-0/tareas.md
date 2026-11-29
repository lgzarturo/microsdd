# PASOS: trabajo verificable

- [ ] T01 (AC-01): Ejecutar `python .microharness/sdd.py release prepare 1.8.0` y pulir la sección `## [1.8.0] - 2026-11-29` en `CHANGELOG.md` agrupada en `Añadido`, `Corregido` y `Otros`.
- [ ] T02 (AC-02): Actualizar `assets/proceso-versionado.md` y `docs/AGENT.md` a `1.8.0`, confirmar las fuentes y changelog en el primer commit (`chore(release): bump fuentes y changelog a 1.8.0`) y actualizar `uv.lock`.
- [ ] T03 (AC-03): Actualizar los pins de versión en `tests/test_model_profiles.py` y `tests/test_sdd.py` a `1.8.0` y verificar `python .microharness/sdd.py check release-v1-8-0 --run`, `python .microharness/sdd.py doctor` y `python .microharness/sdd.py --version`.
- [ ] T04 (AC-04): Registrar `review APROBADO`, nota y aprobación `close` de `release-v1-8-0`, confirmar el segundo commit (`chore(release): v1.8.0`) y crear el tag anotado `v1.8.0` con `python .microharness/sdd.py release tag 1.8.0`.
- [ ] T05 (AC-05): Empujar `main` y `v1.8.0` a `origin`, crear y verificar el GitHub Release `v1.8.0`, archivar `historial/1.8.0/` con `--keep-docs` y registrar la observación en `.microharness/memory.json`.
