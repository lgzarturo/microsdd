# arquitectura

## Módulos e inventario comprobado

| Ruta | Responsabilidad |
| --- | --- |
| `.microharness/sdd.py` | Controlador CLI sin dependencias: `init`, `new`, `check`, `approve`, `review`, `seal`, `note`, `allow-test-command`, `commit-check`, `release` (`propose`/`prepare`/`tag`), `correct`, `corrections`, `doctor`, `symbols` (experimental). Valida specs, alcance, fitness opcional, memoria vs `HEAD`, perfiles/overrides de modelo y contrato de skills. |
| `.microharness/paths.py` | Normalización y matching anclado a la raíz segmento a segmento (`normalized_rel`, `path_allowed`) con soporte `**` recursivo compartido entre `sdd.py` y `.claude/hooks/pretool.py`. |
| `.microharness/runtime_meta.py` | Metadatos compartidos de runtime (`BUILTIN_PROFILES`, `AGENT_NAMES`, `EFFORTS`, frontmatter YAML mínimo) consumidos por `sdd.py` y `installer.py`. |
| `.microharness/validation.py` | Validación multi-stack (`validation.checks`, parsers ampliados de runners, higiene del diff, `max_lines` genérico y conteo de aserciones no Python). |
| `.microharness/project_detect.py` | Detección de stacks/herramientas/estilo real y generación no invasiva de `.editorconfig` + linters calibrados (`sdd.py detect`, `lint init`). |
| `.microharness/python.sh` / `.ps1` / `.cmd` | Lanzadores multiplataforma que eligen el primer Python ≥ 3.10 (`MICROSDD_PYTHON` → `uv` → `python3`/`python` → `py -3`). |
| `.microharness/memory.json` | Estado operativo versionable del proyecto: observaciones, decisiones, progreso, descubrimientos, aprobaciones, recibos RDD, sellos de pruebas, verificación, testigo y eventos. |
| `.microharness/config.json` | Configuración humana opcional (fuente de verdad): `profile`, `model`, `effort`, `profiles`, `agents` (overrides por rol), `agent_may_approve`, límites ODD/RDD, `reverify_on_close`/`verification_ttl_s` y opciones de `metrics`. |
| `.microharness/metrics.py` / `bench.py` / `pricing.json` / `or_proxy.py` | Telemetría opcional (`harness-telemetry/v1`), suite de benchmark m2/A/B, catálogo de precios de modelos y proxy fail-closed OpenRouter. |
| `.claude/hooks/pretool.py` | Guardia `PreToolUse` (best effort, NO sandbox). Fail-closed ante agente no reconocido, memoria faltante/corrupta, recibo RDD inválido, `config.json` corrupto o comando shell no parseable. Si la política permite, se abstiene (stdout vacío, sin `permissionDecision: allow`). |
| `.claude/settings.json` | Agente predeterminado (`lider`), modelo/esfuerzo base y registro del hook `PreToolUse` con `onFailure: block`. |
| `.claude/agents/{lider,autor,implementador,revisor}.md` | Contratos de los 4 roles con frontmatter `model`, `effort`, `tools` (y `disallowedTools` en `revisor`). |
| `.claude/skills/{sdd,sdd-security}/` | Skills modulares con frontmatter validado y referencias de *progressive disclosure*. |
| `src/microsdd/installer.py` | Empaquetado e instalación por proyecto (`install`, `uninstall`, `on`, `off`, `status`, `worktree sync`). Única fuente de `MANIFEST` y `METRICS_MANIFEST`; aplica `config.json` (incluido `agents`) a settings y agentes. |
| `src/microsdd/worktree.py` | Sincronización segura hacia git worktrees con memoria aislada local (`--with-memory` explícito). |
| `scripts/limpiar_arnes.py` | Archivo de historial de releases en `historial/<versión>/` y reinicio limpio con `sdd.py init` (`--keep-docs` conserva los `docs/` vivos). |

## Invariantes verificados

1. **Cero dependencias externas** en runtime e instalador (solo stdlib Python ≥ 3.10; `uv` para el hook en forma exec).
2. **Separación de roles**: solo `implementador` modifica código de aplicación; `revisor` carece de herramientas de edición (`disallowedTools` + `pretool.py`); `autor` solo edita los 4 archivos de `spec/<slug>/`; `lider` coordina y no escribe código.
3. **Fail-closed con abstención**: el hook solo emite `deny` ante violaciones o estado corrupto; nunca emite `allow` para no sobrepasar permisos nativos de Claude Code.
4. **Trazabilidad criptográfica local (SHA-256)**: `spec_fingerprint` (lease), `receipt.digest` (perímetro RDD), `sealed_tests` + `sealed_assertions`, `verification.fingerprint`, `review_fingerprint` y `spec/<slug>/testigo.md`.
5. **Integridad relativa a `HEAD`**: los eventos confirmados en `memory.json` son solo-anexo y cualquier cambio de campo vigilado exige un evento nuevo justificante.
