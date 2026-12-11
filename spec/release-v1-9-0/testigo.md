# Testigo Quirúrgico: release-v1-9-0

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01, AC-02, AC-03, AC-04, AC-05
- **Iteraciones del Loop:** 1 / 3 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `baeb65300997e3bf05633ca666d9ccf3bb64c31989357e3bb63a8240d914d3fc`
- **Autorización Inicial:** por `Programador` en `2026-12-11T07:27:19+00:00` (@note:n1)
- **Recibo RDD Base (`receipt.digest`):** `5aefd70cddf53f706e1242c1319d148c77a3c0ec694fa57b3c4ca203ea7d0b5e`
- **Sello de Código Final (`code_fingerprint`):** `13f7c77e59819e4f54e607151daffc33d0088fb93e8238470e083052b6001403`
- **Cierre:** por `lider` en `2026-12-11T07:30:19+00:00` (Release v1.9.0 verificado y listo para etiquetar)

## 2. Pruebas Selladas (`sealed_tests`)
- (sin tests protegidos declarados)

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `tests/test_model_profiles.py`: `109effbb4dea` → `ca322593376f`
- `tests/test_sdd.py`: `1351e02244eb` → `81b9496723da`
- `uv.lock`: `59dc0d18076f` → `d5cef2d82c5d`
