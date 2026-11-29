# QUÉ: requisitos

## Objetivo
Documentar los cambios acumulados desde `v1.7.0`, actualizar la versión de MicroSDD a `1.8.0` en sus fuentes, pruebas y documentación operativa, cerrar la tarea de release, crear y publicar el tag anotado `v1.8.0` y publicar el GitHub Release `v1.8.0`.

## Precondiciones
- Rama `main` actualizada sobre `c235509`, con el historial limpio respecto al tag `v1.7.0` (`0789235`).
- Ninguna otra tarea en estado `proceso` en `spec/`.
- Suite `unittest` en verde y `sdd.py doctor` en estado `OK`.

## Requisitos EARS
- REQ-01: WHEN `sdd.py release prepare 1.8.0` se ejecute con la tarea `release-v1-8-0` aprobada en `proceso`, THE arnés SHALL generar la sección `## [1.8.0] - 2026-11-29` en `CHANGELOG.md` cubriendo los 6 commits desde `v1.7.0` (`f062613`, `46a11f3`, `723b56a`, `96ef14f`, `a46e902`, `c235509`) y actualizar `.microharness/sdd.py`, `.microharness/metrics.py` y `pyproject.toml` a `1.8.0`.
- REQ-02: WHEN la documentación operativa y el lockfile se alineen con el release, THE repositorio SHALL reflejar `1.8.0` y el tag `v1.8.0` en `uv.lock`, `assets/proceso-versionado.md` y `docs/AGENT.md`.
- REQ-03: WHEN se actualicen los pins de versión en las pruebas (`tests/test_model_profiles.py` y `tests/test_sdd.py`) tras confirmar las fuentes de versión, THE comando `python .microharness/sdd.py check release-v1-8-0 --run` SHALL pasar sin errores junto con `python .microharness/sdd.py doctor` y `python .microharness/sdd.py --version` (`MicroSDD 1.8.0`).
- REQ-04: WHEN `release-v1-8-0` reciba revisión `APROBADO` y aprobación `close`, THE arnés SHALL generar `spec/release-v1-8-0/testigo.md`, marcar `terminado` y permitir crear el tag anotado `v1.8.0` mediante `python .microharness/sdd.py release tag 1.8.0` sobre el árbol limpio confirmado en `main`.
- REQ-05: WHEN el tag anotado `v1.8.0` exista localmente, THE flujo de publicación autorizado mediante `/goal` SHALL empujar `main` y `v1.8.0` de forma individual a `origin`, publicar el GitHub Release `v1.8.0` con las notas de `CHANGELOG.md`, archivar `historial/1.8.0/` y registrar la observación de publicación en `.microharness/memory.json`.

## Criterios de aceptación
- AC-01: `CHANGELOG.md` documenta `[1.8.0] - 2026-11-29` con entradas claras para los 6 commits desde `v1.7.0` agrupadas en `Añadido`, `Corregido` y `Otros`.
- AC-02: La versión `1.8.0` queda alineada en `.microharness/sdd.py` (`__version__`), `.microharness/metrics.py` (`HARNESS_VERSION`), `pyproject.toml`, `uv.lock`, `assets/proceso-versionado.md` y `docs/AGENT.md`.
- AC-03: Las pruebas de pin de versión en `tests/test_model_profiles.py` y `tests/test_sdd.py` validan `1.8.0`, la suite completa `unittest` (mínimo 555 pruebas ejecutadas) pasa con código 0 y `sdd.py doctor` termina con código 0.
- AC-04: `spec/release-v1-8-0` cierra en estado `terminado` con `testigo.md` y `python .microharness/sdd.py release tag 1.8.0` crea el tag anotado `v1.8.0` sobre `main` con árbol limpio.
- AC-05: `main` y `v1.8.0` se publican en `origin` y el GitHub Release `v1.8.0` queda publicado y verificado con `gh release view v1.8.0`.

## Fuera de alcance
- Cambios funcionales nuevos fuera de documentación de versión, changelog, alineación de lockfile/pins y publicación de `v1.8.0`.
- Publicación de paquetes en PyPI o creación de tags distintos a `v1.8.0`.
