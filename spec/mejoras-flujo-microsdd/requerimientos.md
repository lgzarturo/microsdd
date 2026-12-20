# Implementar las mejoras del flujo MicroSDD

## Objetivo

Implementar las cinco etapas de [plan de mejoras](../../assets/plan-mejoras-flujo-microsdd.md) en el arnés y sus adaptadores. La entrega es el candidato local en este checkout con evidencia verificable.

## Precondiciones y entrega

- La aprobación humana explícita de estos cuatro archivos autoriza el alcance RDD de mantenimiento en la sesión de Codex, incluidos los prompts del arnés y las entradas necesarias de la política canónica. Cada escritura sigue sujeta a los permisos efectivos del host. Ante una denegación, registrar las rutas y escalar por el canal autorizado.
- Trabajar en el checkout actual, conservar cambios ajenos y dejar el candidato sin stage, commit ni push. Cerrar mediante el comando del arnés, con dictamen independiente y testigo, bajo el modo de aprobación vigente.

## Requisitos EARS y criterios de aceptación

- **AC-01 · Despacho y autoridad.** WHEN el programador pide una consulta o `/sdd status`, THE flujo SHALL usar solo las lecturas o el comando de estado pertinentes. WHEN solicita diagnóstico completo, SHALL ejecutar `doctor`. WHEN pide un cambio, SHALL conservar las restricciones humanas, usar el checkout indicado o el actual y pedir aprobación de la spec una vez que el único chequeo de preparación haya pasado. Las instrucciones y pruebas de despacho demuestran que la consulta no crea tarea, rama, worktree ni commit y que «checkout actual, sin commit» se conserva.
- **AC-02 · Verificación vigente y cierre.** WHEN el líder verifica y el revisor recibe el candidato verde e idéntico, THE flujo SHALL usar un solo resultado final para revisión y cierre. El recibo exige coincidencia de spec, candidato y configuración efectiva del entorno, estado verde del último intento y vigencia por TTL. Las pruebas cubren deriva, configuración, TTL, recibos incompletos, fallo posterior y `--force-run`. Dos invocaciones independientes en el mismo entorno efectivo que solo difieran en `CODEX_TOOL_CALL_ID` y `CODEX_SESSION_ID` aceptan y reutilizan el mismo recibo. Un cambio relevante del entorno de pruebas o del sandbox invalida la reutilización. El cierre siempre exige las puertas estáticas, dictamen vigente y testigo. Se preservan lease y terminal humana en sus respectivos modos.
- **AC-03 · Correcciones acotadas.** WHEN una prueba falla o se rechaza una revisión, THE arnés SHALL conservar la causa y aplicar un presupuesto de corrección compartido por ambos recorridos y por ODD cuando corresponda. Una tarea nueva usa por defecto una corrección. Las pruebas demuestran que fallos tempranos agotan el mismo presupuesto, repetir una reanudación conserva el bloqueo y el contador, y un cambio deliberado o fallo transitorio requiere una razón registrada y progreso verificable para reejecutar. `iterations` conserva su significado de contador de dictámenes.
- **AC-04 · Reanudación.** WHEN se invoca `sdd.py handoff <slug>` desde una sesión nueva, THE arnés SHALL mostrar en una vista compacta de solo lectura la autoridad, las restricciones, el diff pertinente, la evidencia vigente o el último fallo y la próxima acción. `/sdd retomar <slug>` consume esa vista. Las pruebas cubren spec pendiente o alterada, aprobación, rojo, verde, TTL vencido con dictamen aún aplicable, revisión, cierre, registros antiguos, checkout incompatible aunque comparta HEAD y lecturas repetidas sin mutaciones.
- **AC-05 · Salida y controles.** WHEN se ejecuta el flujo de agente, THE verificación SHALL resumir el comando y el resultado y conservar en fallo un diagnóstico breve con código y acceso al detalle. Las pruebas preservan la cobertura de los hooks y guardias con adaptador solo y mixto. Se omite una verificación manual de stage o mensaje únicamente cuando se comprueba un hook efectivo equivalente para esa acción. El control de rol sigue aplicando.
- **AC-06 · Evidencia local.** WHEN se entrega el candidato, THE verificación SHALL contar subprocesos de prueba, contemplar la consulta, el cambio localizado, un fallo con reintento y la reanudación y dejar identificadas las comprobaciones ejecutadas y las pendientes. Ubuntu y Windows deben pasar la CI existente antes de una eventual publicación.

## Fuera de alcance

- Cambios de perfiles, modelos, límites por tokens, hooks de observabilidad, motores de orquestación, mediciones con llamadas de pago, publicación y cambios al pipeline de CI.
- Cambiar el esquema de specs existentes, editar memoria a mano, desactivar hooks, debilitar controles o modificar aserciones selladas por tareas previas.

## Dudas abiertas

Ninguna. El alcance y el modo de entrega propuestos se someten a aprobación sobre esta versión.
