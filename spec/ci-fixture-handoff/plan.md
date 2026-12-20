# Diseño de la corrección

## Situación comprobada
La [ejecución de CI de 7d2b9df](https://github.com/lgzarturo/microsdd/actions/runs/50609730687) falló en los mismos dos casos de `test_flow_handoff.py` en Ubuntu y Windows. Con Python 3.12 y Git configurado para usar un archivo de exclusiones vacío se reprodujeron dos fallos de cuatro casos por deriva del repositorio temporal tras ejecutar el runner. Como control, `PYTHONDONTWRITEBYTECODE=1` hizo pasar los cuatro casos. El Git local con exclusiones globales había ignorado el bytecode.

## Decisión y justificación
En `FlowHandoffTests.seed`, escribir la regla `__pycache__/` en el `.gitignore` del repositorio temporal antes de `self._commit()`. Git ignorará el artefacto tanto en la verificación como en la reanudación, con independencia de las exclusiones globales del entorno.

## Invariantes y riesgos
Conservar las aserciones, los comandos y la detección de deriva del arnés. Sellar esta preparación tras el GREEN focalizado y verificar el hash y el recuento de aserciones en esta tarea. Preservar los registros históricos de los sellos y de la release. Esta spec determina operativamente el SHA correctivo que debe recibir el tag tras CI.

## Verificación

Usar Python 3.12 con bytecode habilitado y `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=core.excludesFile` y `GIT_CONFIG_VALUE_0` apuntando a un archivo vacío como `/dev/null` en Unix. Ejecutar `python3.12 -m unittest discover -s tests -p test_flow_handoff.py` con esas condiciones y exigir los cuatro casos verdes. La puerta final ejecuta la suite completa y la revisión independiente comprueba diff, recibo y sello antes del cierre.
