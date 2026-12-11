# QUÉ — Release v1.9.0 de MicroSDD

## Requisitos

- **AC-01 (Propuesta y changelog)**: WHEN se ejecute `sdd.py release prepare 1.9.0`, THE arnés SHALL actualizar `CHANGELOG.md` con la sección `## [1.9.0] - 2026-12-11` que resume las capacidades de las Fases 1–6 sin commits de merge sin sentido.
- **AC-02 (Fuente única de versión)**: WHEN se publiquen los cambios de versión, `.microharness/sdd.py`, `.microharness/metrics.py`, `pyproject.toml`, `uv.lock`, `assets/proceso-versionado.md` y `docs/AGENT.md` SHALL coincidir en `1.9.0`.
- **AC-03 (Suite y doctor en verde)**: WHEN se ejecute `sdd.py check release-v1-9-0 --run` y `sdd.py doctor --json`, THE arnés SHALL pasar las pruebas unitarias completas (>= 600 tests) y reportar `"ok": true` con `"version": "1.9.0"`.
- **AC-04 (Tag anotado y push)**: WHEN la tarea cierre (`terminado` con `approve close`), `sdd.py release tag 1.9.0` SHALL crear el tag anotado `v1.9.0` y publicar `main` y `v1.9.0` en `origin`.
- **AC-05 (Release GitHub y observación)**: WHEN el tag `v1.9.0` esté publicado en `origin`, `gh release create v1.9.0` SHALL crear el release con las notas de `CHANGELOG.md` y registrar la observación en `.microharness/memory.json`.

## Fuera de alcance

- Cambios funcionales fuera de versión, changelog, docs de versión y pruebas de aserción de versión.
