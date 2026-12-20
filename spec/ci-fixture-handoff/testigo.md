# Testigo Quirúrgico: ci-fixture-handoff

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01, AC-02, AC-03
- **Iteraciones del Loop:** 1 / 2 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `a829d820aee995b7ec560f5121f90ece90352ba18adab4634633172fb5d45fc3`
- **Autorización Inicial:** por `Programador` en `2026-12-20T10:03:32+00:00` (@note:n11)
- **Recibo RDD Base (`receipt.digest`):** `bd2f1cd4dc3734fe0b9d7232f4627867324e343d0618622e268826735f461482`
- **Sello de Código Final (`code_fingerprint`):** `979ee0a4382fa992097715acde567d797edcf5ab596ca18839e2e8245e18a2d5`
- **Cierre:** por `lider` en `2026-12-20T10:10:12+00:00` (Dictamen independiente APROBADO vigente; verificación completa 639 OK reutilizada en el mismo entorno; cambio +1 línea con sello registrado.)

## 2. Pruebas Selladas (`sealed_tests`)
- `tests/test_flow_handoff.py`: `e40b033f0d0fe917…`

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `tests/test_flow_handoff.py`: `c232ff0aa431` → `e40b033f0d0f`
