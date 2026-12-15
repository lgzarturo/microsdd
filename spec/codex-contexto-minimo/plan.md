# CÓMO: diseño mínimo
## Situación comprobada
El arnés integra Claude Code. No existe guía local para Codex.
## Decisión y justificación
Añadir una entrada breve y una skill de proyecto que consulte el contrato vigente del arnés bajo demanda. Documentar el alcance en README y CHANGELOG.
## Invariantes y riesgos
Un único implementador. Sin simular autorización ni controles de Claude en Codex.
## Contratos e invariantes deterministas
AC-01: unittest lee UTF-8 desde la raíz, verifica presupuesto en bytes, resolución de referencias, nombre de skill y puertas obligatorias. Una referencia rota debe fallar.
