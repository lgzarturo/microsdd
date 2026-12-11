# PASOS — Release v1.9.0

- [ ] T01 (AC-01, AC-02): Preparar bump `1.9.0`, curar `CHANGELOG.md`, `assets/proceso-versionado.md` y `docs/AGENT.md` y confirmar commit de bump.
- [ ] T02 (AC-02, AC-03): Actualizar `uv.lock`, `tests/test_model_profiles.py` y `tests/test_sdd.py`; verificar `check release-v1-9-0 --run` y `doctor --json`.
- [ ] T03 (AC-04): Registrar `review APROBADO`, `approve close`, confirmar `chore(release): v1.9.0`, crear tag `v1.9.0` y publicar `main` y `v1.9.0`.
- [ ] T04 (AC-05): Crear release en GitHub con `gh release create v1.9.0` y registrar observación en `.microharness/memory.json`.
