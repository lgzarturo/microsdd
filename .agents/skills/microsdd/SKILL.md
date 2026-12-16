---
name: microsdd
description: Trabaja en el repositorio de MicroSDD con su arnés local, desde la exploración hasta la verificación y el cierre de una especificación.
---

# MicroSDD para colaboradores

Desde la raíz, ejecuta `python .microharness/sdd.py doctor`. Consulta
[contexto](../../../docs/AGENT.md), [arquitectura](../../../docs/arquitectura.md),
[convenciones](../../../docs/convenciones.md), [contrato](../../../docs/especificaciones.md)
y [.microharness/memory.json](../../../.microharness/memory.json).
El líder de MicroSDD coordina el trabajo. Si también se usa CodeConductor,
reutiliza la ficha y la evidencia verificadas para el mismo candidato, alcance
y configuración. Evita duplicar fases. Conserva las puertas de ambos contratos
y repite la verificación afectada cuando cambie el candidato.
Reutiliza las secciones vigentes ya leídas. Para una consulta de solo lectura,
responde sin crear tareas ni modificar el estado.

Para cambios, usa `python .microharness/sdd.py` seguido de los subcomandos
siguientes. Verifica opciones con `--help` y límites en
[config.json](../../../.microharness/config.json).

1. El líder identifica la tarea. El autor usa `new <slug>` solo para una nueva.
   Lee los cuatro archivos de `spec/<slug>/` y resuelve dudas de alcance.
   Ejecuta `check <slug>`. Solicita aprobación humana sobre esa versión.
2. Registra la evidencia real con el mecanismo permitido por el contrato
   para `approve <slug> spec`. Si se requiere terminal humana, espera.
   No suplantes al usuario. Comprueba la huella antes de cada fase.
3. El implementador sigue la estrategia aprobada. Con TDD, verifica primero
   el fallo esperado. Aplica `seal` cuando corresponda. Respeta las restricciones
   de ODD y RDD. Ejecuta `check <slug> --run` en el candidato actual.
4. Solicita un revisor independiente. Registra su dictamen con `review`.
   Ante rechazo, corrige dentro del límite de iteraciones y repite las
   comprobaciones. Solo con aprobación vigente tramita `approve <slug> close`
   según el permiso de cierre y comprueba `testigo.md`. Si falta evidencia,
   deja el estado pendiente e informa del bloqueo.
