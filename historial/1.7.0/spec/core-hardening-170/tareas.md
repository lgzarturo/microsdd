# PASOS: core-hardening-170

- [ ] T01 (AC-01, AC-02, AC-03, AC-04, AC-07): pruebas adversariales del
  hook en `tests/test_core_hardening_170.py` (y ajustes de
  `test_hook_fail_closed.py` / `test_lease_autonomo.py`): sin memoria,
  recibo inválido, config corrupta, stdout vacío, shell `$`/backticks.
  RED antes de cambiar producción.
- [ ] T02 (AC-05): crear `.microharness/paths.py`; cablear `sdd.py` y
  `pretool.py`; añadir a `HARNESS_EDITABLE` y `MANIFEST` en
  `src/microsdd/installer.py`; prueba de matching compartido.
- [ ] T03 (AC-01, AC-02, AC-03): fail-closed memoria/recibo/config en
  `pretool.py` (sin fallback a scope).
- [ ] T04 (AC-04): eliminar `permissionDecision: allow`; actualizar
  tests existentes que lo exigen.
- [ ] T05 (AC-06): propagar errores Git en `diff_files`/`tracked_files`
  y prueba con fallo simulado.
- [ ] T06 (AC-07): `check_shell` deniega no parseable.
- [ ] T07 (AC-08): `tests.yml` con `push`/`pull_request`/
  `workflow_dispatch`.
- [ ] T08 (AC-10): README + `.claude/agents/lider.md` (abstención,
  recibo, cierre autónomo).
- [ ] T09 (AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, AC-08, AC-10):
  `check core-hardening-170 --run` verde sobre el cambio funcional
  (aún sin bump de versión).
- [ ] T10 (AC-09): commit(s) de release 1.7.0 separados: fuentes +
  CHANGELOG; luego pins/tests/`uv.lock`; suite completa verde.
