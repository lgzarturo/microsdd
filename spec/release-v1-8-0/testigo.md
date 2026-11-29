# Testigo Quirúrgico: release-v1-8-0

- **Estado:** `terminado`
- **Criterios de Aceptación cubiertos:** AC-01, AC-02, AC-03, AC-04, AC-05
- **Iteraciones del Loop:** 1 / 3 (Reintentos ODD: 0)

## 1. Sellos Criptográficos (SHA-256)
- **Spec Fingerprint (Contrato Humano):** `fbd7c122c1417240cb09aaa24a9778741b1eb43156657e775870c40cdacbb738`
- **Autorización Inicial:** por `Programador` en `2026-11-29T05:57:19+00:00` (@note:n3)
- **Recibo RDD Base (`receipt.digest`):** `989faa4d8c685fbd842a318dbbbbb575a2d9dc55da15d5f0e137a7cba4b3e024`
- **Sello de Código Final (`code_fingerprint`):** `2114ec2acd179447b8410287cdc26627753eddf10455318f81e34e828de5c850`
- **Cierre:** por `Programador` en `2026-11-29T05:59:16+00:00` (@note:n4)

## 2. Pruebas Selladas (`sealed_tests`)
- (sin tests protegidos declarados)

## 3. Perímetro Quirúrgico Aplicado (`allowed_paths`)
- `tests/test_model_profiles.py`: `109effbb4dea` → `109effbb4dea`
- `tests/test_sdd.py`: `1351e02244eb` → `1351e02244eb`
- `uv.lock`: `59dc0d18076f` → `59dc0d18076f`
