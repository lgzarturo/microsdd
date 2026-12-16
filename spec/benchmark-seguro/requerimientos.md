# QUÉ: requisitos
## Objetivo
Ejecutar el benchmark manual solo con pendientes y con privilegios mínimos.
## Precondiciones
Informe previo válido. El administrador configura el secreto para las ejecuciones de pago.
## Requisitos EARS
- REQ-01: WHEN no queden pendientes, THE workflow SHALL terminar sin gasto ni credenciales.
- REQ-02: IF hay pendientes, THEN se exige main, entorno de benchmark, exclusión mutua y secretos limitados a los pasos necesarios.
## Criterios de aceptación
- AC-01: probar cero pendientes, entrada inválida, avance parcial, ausencia de progreso y errores. Mantener límites y fallar ante errores reales o exceso de gasto.
## Fuera de alcance
Gastar saldo, leer credenciales, alterar el motor o el informe histórico.
## Dudas abiertas y supuestos
Ninguna.
