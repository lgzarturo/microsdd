# CÓMO — Plan de release v1.9.0

1. Ejecutar `sdd.py release prepare 1.9.0` y curar las entradas de `CHANGELOG.md` (`[1.9.0] - 2026-12-11`).
2. Alinear referencias de versión `1.9.0` en `assets/proceso-versionado.md` y `docs/AGENT.md`, confirmando el commit de bump (`chore(release): bump version sources and changelog to 1.9.0`) separado del commit de cierre.
3. Actualizar `uv.lock`, `tests/test_model_profiles.py` y `tests/test_sdd.py` a `1.9.0`, ejecutar `check release-v1-9-0 --run` y `doctor --json`, registrar `review APROBADO` y `approve close`, y confirmar `chore(release): v1.9.0`.
4. Ejecutar `sdd.py release tag 1.9.0`, hacer `git push origin main` y `git push origin v1.9.0`, crear el release en GitHub con `gh release create` y registrar la observación en `.microharness/memory.json`.
