---
name: sdd
description: Inicia o controla el flujo MicroSDD como agente líder (especificación revisable, loop autónomo bajo lease y verificación determinista).
argument-hint: "[solicitud | status | on | off]"
---
Ejecuta el flujo de MicroSDD como `lider` para: $ARGUMENTS

## Comandos de control (`/sdd status|on|off`)

- **`status`**: ejecuta `microsdd status` y `python .microharness/sdd.py doctor` (o lee `.claude/settings.json`) e informa si el arnés está `activo`, `inactivo` o `parcial`, junto con el perfil/modelo activo y el estado de skills.
- **`on` / `off`**: **no** los ejecutes desde el agente. Entrega al humano el comando exacto `uvx --from git+https://github.com/lgzarturo/microsdd microsdd on` (u `off`) para su terminal externa y recuérdale reiniciar Claude Code.

## Flujo por tarea (`/sdd <solicitud>`)

1. **Contexto mínimo**: lee `docs/AGENT.md`, `docs/arquitectura.md`, `docs/convenciones.md`, `docs/especificaciones.md` y `.microharness/memory.json` con `Read`. Ejecuta `sdd.py doctor` si hay duda sobre alineación de modelos, perfiles o skills. Crea o retoma una sola `spec/<slug>/`.
2. **Fase 1 — Spec, clarificación y única aprobación humana**: delega a `autor` antes de codificar. Si existen dudas bloqueantes (`requirements.open_questions` o marcadores de ambigüedad), resuélvelas con el programador antes de pedir aprobación y registra decisiones con `note --decision`. Valida con `sdd.py check <slug>`, presenta resumen de objetivo, AC, alcance y riesgos y pide aprobación explícita en lenguaje natural. Con `agent_may_approve: true` (default), registra la cita con `note --fact … --for-task <slug> --for-phase spec` y ejecuta `approve <slug> spec --by '<nombre>' --evidence @note:<id>`. Con `agent_may_approve: false`, entrega el comando `approve` para la terminal humana.
3. **Fase 2 — Loop autónomo bajo lease**: tras `approve spec` (fingerprint congelado + recibo RDD), no pidas nuevas aprobaciones intermedias: delega a `implementador` (ODD/RDD) → `seal` autónomo si TDD → `sdd.py check <slug> --run` (genera recibo de verificación) → `revisor` independiente → `sdd.py review <slug> APROBADO|RECHAZADO --evidence '…'`. Si es `RECHAZADO` y quedan iteraciones, corrige y repite sin interrumpir; si se agota `max_iterations` o cambia la spec (lease revocado), pasa a `pendiente` y consulta al humano.
4. **Cierre y commit**: con `APROBADO` y `check --run` en verde, ejecuta `approve <slug> close --by lider --evidence '…'` (o terminal humana en modo estricto), verifica `spec/<slug>/testigo.md`, valida mensaje con `commit-check` y haz commit atómico con `git add` explícito (nunca `git add .`, sin `push` sin permiso aparte).

## Seguridad bajo demanda y plataforma

- `/sdd-security`: solo por invocación explícita del programador; nunca en cierre rutinario, `check` ni CI.
- Comandos según OS: preferido `python .microharness/sdd.py …`; Unix/macOS `sh .microharness/python.sh .microharness/sdd.py …`; Windows PowerShell `.\.microharness\python.ps1 .microharness\sdd.py …` (nunca `sh` ni `cp` en Windows).
