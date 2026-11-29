# CÓMO: Core Hardening 1.7.0

## Situación

El arnés 1.6.1 documenta fail-closed y RDD, pero el hook aún permite
editar con alcance de spec si falta recibo/memoria, autoriza con
`allow` explícito, traga config corrupta, y Git/shell fallan abiertos.
La auditoría pide endurecer garantías antes de nuevas fases.

## Decisión mínima

1. **Hook fail-closed**: exigir memoria + recibo RDD con digest
   verificable; eliminar rama `else` de `scope.allowed_paths`.
2. **Config**: si el archivo existe y falla parseo/tipo → motivo de
   deny; ausente → defaults.
3. **Abstención**: quitar emisión de `permissionDecision: allow` en
   `__main__`; actualizar tests (incl. `test_hook_fail_closed`,
   `test_lease_autonomo`).
4. **`.microharness/paths.py`**: `normalized_rel` + `path_allowed`
   (semántica actual de `sdd.path_allowed` con `PurePosixPath` y
   prefijo `/**`). Hook y `sdd.py` importan/cargan ese módulo.
   Añadir a `HARNESS_EDITABLE` y `MANIFEST` del instalador.
5. **Git**: `diff_files`/`tracked_files` lanzan `RuntimeError` (o
   equivalente) si `returncode != 0`; consumidores propagan a
   `validate` como error de puerta.
6. **Shell**: `segments is None` → deny siempre (`msg_unparseable`).
7. **CI**: triggers `push`/`pull_request`/`workflow_dispatch` en
   `tests.yml`.
8. **Docs**: README + `lider.md` alineados.
9. **Release 1.7.0** en commits separados (evitar `version_mix_errors`):
   (a) fuentes versión + CHANGELOG; (b) pins tests + `uv.lock` si
   aplica.

## Alternativas descartadas

- Mantener fallback a scope «por comodidad»: debilita el lease.
- Seguir emitiendo `allow` para evitar prompts: contradice defensa
  en profundidad; la spec histórica `hook-fail-closed` pedía
  abstención.
- Pydantic / JSON Schema runtime: YAGNI; stdlib basta.
- Dos PRs separados hardening/release: un PR con commits ordenados
  cumple la compuerta y el plan.

## Riesgos

- Loop autónomo puede pedir confirmación nativa de Claude Code al
  abstenerse: aceptado; documentar.
- Tareas a medias sin recibo quedarán bloqueadas hasta re-aprobar:
  correcto.
- Instalaciones previas sin `paths.py` tras upgrade: el instalador
  debe copiarlo (MANIFEST).

## Efectos secundarios

- Cambio observable de API-05 (comportamiento del hook) → MINOR
  1.7.0 (`feat`).
- Tests que esperaban `allow` deben actualizarse.
