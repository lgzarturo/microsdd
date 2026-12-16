# CÓMO: diseño mínimo
## Situación comprobada
Las referencias antiguas se repiten en dos workflows y una plantilla. El benchmark instala además Node 20.
## Decisión y justificación
Fijar por SHA revisiones estables de checkout, setup-node, setup-python, setup-uv y upload-artifact con comentario de versión. Consultar runs.using en action.yml para cada SHA. Cambiar el Node del benchmark a 24.
## Invariantes y riesgos
Mantener los pasos, permisos, parámetros de gasto y ejecución manual. Sin ocultar advertencias.
## Contratos e invariantes deterministas
AC-01: unittest sin red detecta regresión a versiones antiguas y divergencia de referencias comunes. Comprobar YAML y metadatos por separado. Tras el PR, revisar CI y anotaciones antes de fusionar.
