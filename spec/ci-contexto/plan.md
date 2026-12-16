# CÓMO: diseño mínimo
## Situación comprobada
La suite de Windows dedica unos 77 s al módulo test_sdd. La matriz mantiene dos checks obligatorios.
## Decisión y justificación
Ejecutar en Windows la misma suite con hasta tres procesos aislados por grupos de módulos, medir y comparar. Mantener Ubuntu como referencia serial. Dependabot para Actions y dependencias aplicables. Concurrencia solo para CI repetida, límites de tiempo y control del tamaño frente al SHA base de PR.
## Invariantes y riesgos
Respetar TDD, RDD, pruebas selladas, revisión independiente, triggers y límites de gasto. Evitar lecturas repetidas de documentación sin perder criterios.
## Contratos e invariantes deterministas
AC-01: unittest comprueba partición y propagación del fallo y control de tamaño. Conservar los nombres de checks y contrastar los conteos en los logs de ambos sistemas.
