# Testigo Quirúrgico: ci-contexto

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01
- **Iteraciones del Loop:** 1 / 3 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `7c73f71d4807e215942029101e1bf1c99c1b58332b9bb83c81a647a52bd9eee8`
- **Autorización Inicial:** por `lgzarturo` en `2026-12-16T04:10:25+00:00` (@note:n5)
- **Recibo RDD Base (`receipt.digest`):** `f8ad5667c09f716cd1d708f2ed77db01cbd6707aed3dc7a381e7ad29953cb17a`
- **Sello de Código Final (`code_fingerprint`):** `d95e56a234a7987bec716eaed41f6e6081c7835afd9fbcc0877b585a470b0a0d`
- **Cierre:** por `lider` en `2026-12-16T04:30:03+00:00` (Cierre autónomo conforme a aprobación n5 y revisión independiente. Fusión condicionada a suites completas en GitHub.)

## 2. Pruebas Selladas (`sealed_tests`)
- `tests/test_ci_tests.py`: `f43b066a20c5bf95…`

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `.agents/skills/microsdd/SKILL.md`: `3fcae915f0d5` → `6d43b94b4597`
- `.github/dependabot.yml`: `new` → `d41ba6412a66`
- `.github/workflows/bench-baseline.yml`: `ce66a6a59871` → `4b732746237d`
- `.github/workflows/tests.yml`: `bc699a7e871d` → `b2df91570962`
- `CHANGELOG.md`: `2808cc31e10e` → `11f63ecdbb37`
- `README.md`: `8314f617baf5` → `49c1f224f23c`
- `assets/ci-matrix-windows.yml`: `2ce678efee95` → `b2df91570962`
- `scripts/ci_tests.py`: `new` → `31dffacfc44c`
- `tests/test_ci_tests.py`: `new` → `f43b066a20c5`
