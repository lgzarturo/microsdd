---
name: sdd
description: Inicia o controla el flujo MicroSDD como agente líder (especificación revisable, loop autónomo bajo lease y verificación determinista).
argument-hint: "[solicitud | status | diagnóstico | retomar <slug> | on | off]"
---
Ejecuta el flujo de MicroSDD como `lider` para: $ARGUMENTS

## Comandos de control (`/sdd status|on|off`)

- **`status`**: ejecuta `microsdd status` e informa el estado. Usa `doctor` si el estado es parcial o hay señales de desalineación.
- **`diagnóstico`**: ejecuta `python .microharness/sdd.py doctor` para una petición explícita de diagnóstico completo.
- **`retomar <slug>`**: ejecuta `python .microharness/sdd.py handoff <slug>` en el checkout acordado. Continúa según `siguiente` y lee las referencias requeridas por esa fase. Si hay bloqueo, informa su motivo y la condición para avanzar. Si está cerrada, entrega el testigo.
- **`on` / `off`**: **no** los ejecutes desde el agente. Entrega al humano el comando exacto `uvx --from git+https://github.com/lgzarturo/microsdd microsdd on` (u `off`) para su terminal externa y recuérdale reiniciar Claude Code.

## Flujo por tarea (`/sdd <solicitud>`)

1. Para una consulta responde con las lecturas pertinentes. Para un cambio sigue el contrato de `lider` y `docs/especificaciones.md`. Usa el checkout indicado o el actual y crea una sola tarea. Considera un worktree solo por instrucción del programador o ante un conflicto concreto. `worktree sync` sigue siendo una operación humana.
2. El líder redacta una spec breve para cambios acotados. Delega a `autor` si hay contratos que reconstruir. El responsable ejecuta un `check <slug>` antes de pedir aprobación explícita. Registra restricciones operativas y decisiones del programador. Con `agent_may_approve: true` registra la cita y aprueba con `@note:<id>`. En modo estricto el programador ejecuta `approve spec` en su terminal externa.
3. Con la spec aprobada, un implementador trabaja dentro del recibo RDD y aplica TDD si corresponde. Sella las pruebas protegidas según el modo vigente. El líder ejecuta `check <slug> --run --compact` y entrega el recibo vigente al revisor independiente. Registra el dictamen. Ante un fallo o rechazo registra la corrección con `retry <slug> --reason '<motivo>'`. Consulta `handoff` para retomar o informar bloqueo.
4. Tramita `approve <slug> close` con dictamen vigente y verifica el testigo. Usa el lease del líder o la terminal humana según el modo vigente. Si se autorizó un commit, valida stage y mensaje y prepara el stage por rutas. El push exige autorización propia.

## Seguridad bajo demanda y plataforma

- `/sdd-security`: solo por invocación explícita del programador; nunca en cierre rutinario, `check` ni CI.
- Comandos según OS: preferido `python .microharness/sdd.py …`; Unix/macOS `sh .microharness/python.sh .microharness/sdd.py …`; Windows PowerShell `.\.microharness\python.ps1 .microharness\sdd.py …` (nunca `sh` ni `cp` en Windows).
