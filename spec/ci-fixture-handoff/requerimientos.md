# Aislar el bytecode del fixture de handoff en CI

## Objetivo
Restablecer la matriz de pruebas de `v1.10.0` con un cambio acotado al fixture de handoff, de forma que el tag señale un candidato verificado en Ubuntu y Windows.

## Precondiciones
- El archivo `tests/test_flow_handoff.py` fue sellado por la tarea cerrada `mejoras-flujo-microsdd`. La aprobación humana de esta spec debe autorizar expresamente la modificación de la preparación del fixture y el nuevo sello en `ci-fixture-handoff`. Los registros históricos se conservan intactos.
- El candidato `7d2b9df` está en `origin/main`. El tag y el GitHub Release siguen pendientes tras el fallo de CI.

## Requisitos EARS
- WHEN el runner Python del fixture de handoff genera `__pycache__` en el repositorio temporal, THE fixture SHALL tener una regla local antes de ejecutar las pruebas para que ese artefacto de Python quede fuera del diff.

## Criterios de aceptación
- **AC-01.** Con Python 3.12, bytecode habilitado y sin exclusiones globales de Git, pasan los cuatro casos de `test_flow_handoff.py`. La diferencia productiva del candidato es la preparación de `.gitignore` del repositorio temporal.
- **AC-02.** El archivo conserva sus aserciones y comandos, la tarea registra su nuevo sello y la suite completa pasa por `check ci-fixture-handoff --run`. El dictamen independiente, cierre y testigo corresponden al cambio correctivo.
- **AC-03.** El commit correctivo viaja separado por avance rápido a `main` y la matriz de Ubuntu y Windows pasa para su SHA exacto. Ese SHA queda como candidato para el tag anotado y el release `v1.10.0` con la autorización de publicación vigente.

## Fuera de alcance
- Producción, versión declarada, flujos de CI, comandos o aserciones de pruebas y otros fixtures.
- Reabrir o reescribir `mejoras-flujo-microsdd` o `release-v1-10-0`, modificar nuevamente la protección de rama, o publicar sobre un SHA sin CI verde.

## Dudas abiertas y supuestos
- Ninguna. La edición requiere la autorización explícita indicada en las precondiciones.
