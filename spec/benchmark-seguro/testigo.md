# Testigo Quirúrgico: benchmark-seguro

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01
- **Iteraciones del Loop:** 1 / 3 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `be02927aeb5e6a5d0f1bad3227c004e75fe11ef034d6996a50d344f49bc030ea`
- **Autorización Inicial:** por `lgzarturo` en `2026-12-16T03:45:46+00:00` (@note:n4)
- **Recibo RDD Base (`receipt.digest`):** `7238c207be84e471f58b500141f252896a12b90d2d167aad72bceda647e1b4ae`
- **Sello de Código Final (`code_fingerprint`):** `8674db1aee9b31470554586a4f93f2e30cb8b5b6a296b01e5fca9deeb17956ad`
- **Cierre:** por `lider` en `2026-12-16T03:48:02+00:00` (Cierre autónomo conforme a aprobación n4 y revisión independiente favorable.)

## 2. Pruebas Selladas (`sealed_tests`)
- `tests/test_benchmark_pending.py`: `1fcb7b2c5877098c…`

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `.github/workflows/bench-baseline.yml`: `6f06ce492600` → `ce66a6a59871`
- `CHANGELOG.md`: `a2a89f30b7e3` → `2808cc31e10e`
- `README.md`: `c8b1097988de` → `8314f617baf5`
- `scripts/benchmark_pending.py`: `new` → `8194ec81314c`
- `tests/test_benchmark_pending.py`: `new` → `1fcb7b2c5877`
