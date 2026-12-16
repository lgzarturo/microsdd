# CÓMO: diseño mínimo
## Situación comprobada
La condición fija de 14 pendientes rechaza las 30 celdas terminadas. El job expone la clave a pasos innecesarios.
## Decisión y justificación
Separar comprobación local del job de pago. Usar Python estándar para validar identidad y avance. Restringir a main, entorno benchmark y un solo job de pago simultáneo. Documentar.
## Invariantes y riesgos
Preservar disparo manual, informes saneados y límites. No ocultar errores del ejecutor. Sin solicitudes de pago en pruebas.
## Contratos e invariantes deterministas
AC-01: comparar conjuntos de celdas por tarea, variante y repetición. Rechazar pérdida de resultados y estados inválidos. Verificar flujo y secretos sin red.
