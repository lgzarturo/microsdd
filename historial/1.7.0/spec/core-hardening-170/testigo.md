# Testigo Quirúrgico: core-hardening-170

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, AC-08, AC-09, AC-10
- **Iteraciones del Loop:** 1 / 3 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `07c080cfc6ceab7d681309d2369e2d687fd8f909482d074b270f9b710c17457d`
- **Autorización Inicial:** por `programador` en `2026-11-28T06:36:58+00:00` (@note:n3)
- **Recibo RDD Base (`receipt.digest`):** `714c965b0294be993fb519f24a527add2942cff3647c3ca4367e798facf6764d`
- **Sello de Código Final (`code_fingerprint`):** `77698f498dde678346727233079a298adbb573d709f8e6dc1c7c0cfc6943ea06`
- **Cierre:** por `lider` en `2026-11-28T06:39:40+00:00` (Hardening funcional verificado: check --run verde (525 OK), review APROBADO, AC-01..08 y AC-10 cumplidos; AC-09 (bump 1.7.0) en commits de release siguientes en la misma rama.)

## 2. Pruebas Selladas (`sealed_tests`)
- `tests/test_core_hardening_170.py`: `4122ba0dfa9e60ef…`

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `.claude/agents/lider.md`: `1798dba4a427` → `1798dba4a427`
- `.claude/hooks/pretool.py`: `ac74015698c9` → `ac74015698c9`
- `.github/workflows/tests.yml`: `638671c4d705` → `638671c4d705`
- `.microharness/config.json`: `new` → `e456947e4ca5`
- `.microharness/paths.py`: `new` → `280ad4c2e879`
- `.microharness/sdd.py`: `317e03a673fa` → `317e03a673fa`
- `README.md`: `363a5ff70297` → `363a5ff70297`
- `assets/arnes-completo.md`: `1dd7b9541d87` → `1dd7b9541d87`
- `assets/proceso-versionado.md`: `6fc327c142f1` → `6fc327c142f1`
- `pyproject.toml`: `8dcbdb799de5` → `8dcbdb799de5`
- `spec/core-hardening-170/plan.md`: `new` → `722340ca359c`
- `spec/core-hardening-170/requerimientos.md`: `new` → `63da87debe51`
- `spec/core-hardening-170/spec.json`: `new` → `68c4b3f8a16d`
- `spec/core-hardening-170/tareas.md`: `new` → `31679472bd4e`
- `src/microsdd/installer.py`: `253e5be3756d` → `253e5be3756d`
- `src/microsdd/worktree.py`: `bd0b7f2454db` → `bd0b7f2454db`
- `tests/test_bloquear_autoaprobacion.py`: `a66df3c30705` → `a66df3c30705`
- `tests/test_core_hardening_170.py`: `new` → `4122ba0dfa9e`
- `tests/test_hook_fail_closed.py`: `89703e7200de` → `89703e7200de`
- `tests/test_lease_autonomo.py`: `5b5e7d6d8783` → `5b5e7d6d8783`
