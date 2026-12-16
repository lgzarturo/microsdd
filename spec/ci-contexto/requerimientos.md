# QUÉ: requisitos
## Objetivo
Reducir el tiempo de Windows sin perder pruebas y controlar contexto y consumo de CI.
## Precondiciones
Python estándar y GitHub Actions con matriz Windows y Ubuntu.
## Requisitos EARS
- REQ-01: WHEN se ejecutan pruebas en Windows, THE CI SHALL repartir la suite completa en procesos aislados y propagar errores.
- REQ-02: WHEN se abre un PR, THE CI SHALL limitar el contexto y cancelar ejecuciones obsoletas del mismo PR.
## Criterios de aceptación
- AC-01: conservar cobertura por descubrimiento completo, comprobar fallos y reparto sin duplicados, comparar tiempos con CI previa. Configurar Dependabot y límites de tiempo. Mantener 2048 bytes y controlar crecimiento del 10 % frente a la base del PR. Reutilizar evidencia vigente sin omitir puertas.
## Fuera de alcance
Cambiar el motor, modificar pruebas selladas anteriores, reducir la matriz o gastar saldo.
## Dudas abiertas y supuestos
Ninguna.
