# Pasos de corrección y publicación

- [ ] T01 (AC-01). Tras aprobar expresamente la spec y comprobar el lease, conservar el RED reproducido en el plan. Añadir la regla `__pycache__/` a la preparación temporal de `FlowHandoffTests.seed` antes del commit del fixture.
- [ ] T02 (AC-01, AC-02). Confirmar GREEN focalizado con las condiciones del RED en Python 3.12. Sellar el archivo bajo esta tarea y ejecutar `check ci-fixture-handoff --run --compact` con la suite completa.
- [ ] T03 (AC-02). Obtener revisión independiente, registrar dictamen y cierre y comprobar el testigo. Hacer commit correctivo separado con stage explícito del cambio y su evidencia.
- [ ] T04 (AC-03). Con los permisos vigentes, hacer push de `main` por avance rápido y esperar CI Ubuntu y Windows del SHA correctivo. Con ambas en verde y el SHA verificado, retomar el tag anotado y el GitHub Release `v1.10.0` usando ese commit. Si falta evidencia o falla la CI, conservar el bloqueo antes de etiquetar.
