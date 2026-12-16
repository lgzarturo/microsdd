# QUÉ: requisitos
## Objetivo
Eliminar los avisos de Node.js 20 en GitHub Actions.
## Precondiciones
Los cinco proveedores de acciones publican versiones con runtime node24.
## Requisitos EARS
- REQ-01: WHEN se ejecutan los workflows, THE repositorio SHALL usar acciones compatibles con Node.js 24.
## Criterios de aceptación
- AC-01: ambos workflows y la plantilla usan revisiones verificadas con node24. El benchmark selecciona Node 24. CI pasa en Windows y Linux sin el aviso de Node 20.
## Fuera de alcance
Ejecutar el benchmark de pago, alterar permisos, disparadores, matriz, Python o lógica del producto.
## Dudas abiertas y supuestos
Ninguna.
