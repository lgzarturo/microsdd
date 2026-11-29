# Aprobación firmada (futuro)

## Estado

**No implementado** (vigente en 1.7.0). MicroSDD registra declaraciones de aprobación en `.microharness/memory.json`; no autentica identidad ni firma criptográficamente.

## Mecanismo actual (1.7.0) contra aprobaciones falsas vía script

1. **Puerta humana y lease explícito:** en modo estricto (`agent_may_approve: false`), `require_human_terminal` bloquea `approve`, `seal` y `allow-test-command` si `CLAUDECODE` está definido o `stdin` no es TTY (también al importar el módulo). Con `agent_may_approve: true` (default), `approve spec` y `allow-test-command` exigen `@note:<id>` no consumido (≤ 30 min) y el hook solo permite ese atajo a `lider`; tras `approve spec`, el lease por `spec_fingerprint` habilita `seal` y `approve close` autónomos y se revoca ante cualquier cambio de la spec.
2. **Integridad antes de mutar:** `approve`, `seal`, `note` y `review` llaman a `memory_integrity` al inicio; si ya hay errores frente a `HEAD`, no escriben. Un script que corrompió la memoria no puede sellar/aprobar encima sin que `check` o `doctor` lo detecten.
3. **Hook fail-closed (best effort):** deniega Write/Edit bajo `.microharness/`, recibo RDD ausente o con digest inválido, `config.json` corrupto, menciones sensibles o comandos no parseables en Bash/PowerShell y ejecutables bajo `docs/`/`spec/`, y se abstiene de emitir `permissionDecision: allow`.

## Trabajo futuro (fuera del repo)

Aprobación firmada (p. ej. clave hardware, firma detached, o verificación en CI/hooks de Git) **fuera del árbol del proyecto**, de modo que un agente con Write no pueda fabricar ni la clave ni el veredicto. Hasta entonces, la evidencia válida sigue siendo la decisión expresa del humano (y su revisión del diff de `.microharness/memory.json` y `spec/<slug>/testigo.md` antes del commit).
