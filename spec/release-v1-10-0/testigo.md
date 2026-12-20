# Testigo Quirúrgico: release-v1-10-0

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01, AC-02, AC-03, AC-04, AC-05
- **Iteraciones del Loop:** 1 / 2 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `25fdf4a0af7bc6d4705764aca1dcb3362afbcb4cd5ea564be55d755257136020`
- **Autorización Inicial:** por `Programador` en `2026-12-20T09:38:53+00:00` (@note:n10)
- **Recibo RDD Base (`receipt.digest`):** `8069ae7df00f82ded4d33c4fdc526870ebc71ebbdf5132c602e60d641525a938`
- **Sello de Código Final (`code_fingerprint`):** `059089a23304ba6450fb73f3404382ce1349dd17e73adac5906d2fa97771f298`
- **Cierre:** por `lider` en `2026-12-20T09:46:56+00:00` (Candidato local de v1.10.0 verificado con suite completa y dictamen independiente APROBADO. Cierre bajo la especificación @note:n10; CI remota y publicación siguen el plan aprobado.)

## 2. Pruebas Selladas (`sealed_tests`)
- (sin tests protegidos declarados)

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `tests/test_model_profiles.py`: `ca322593376f` → `82853f7882fd`
- `tests/test_sdd.py`: `91cd25a9cddf` → `4dc08dd5be12`
- `uv.lock`: `d5cef2d82c5d` → `1f7fb372331a`
