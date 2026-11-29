# QUÉ: Core Hardening 1.7.0 (fail-closed)

## Objetivo

Cerrar fallos de autorización y evidencia débil del arnés 1.6.1:
fail-closed real en memoria/recibo/config, abstención de permisos
implícitos, matching de alcance unificado, errores Git visibles,
shell no parseable denegado, CI automático en push/PR, pruebas
adversariales y bump a 1.7.0. Sin agentes nuevos ni dependencias.

## Precondiciones

- Rama `cursor/core-hardening-170-2c95` sobre `main` (`07740a8`),
  versión publicada `1.6.1`, sin otras tareas en `proceso`.
- Hechos comprobados en código (auditoría estática confirmada):
  - `pretool.py` cae a `scope.allowed_paths` sin recibo/memoria.
  - `load_harness_config` traga JSON inválido → defaults permisivos.
  - `__main__` emite `permissionDecision: allow` para roles conocidos.
  - `diff_files`/`tracked_files` devuelven `[]` si Git falla.
  - `check_shell` permite comandos no parseables sin patrón protegido.
  - `sdd.path_allowed` vs `fnmatchcase` en el hook divergen.
  - `tests.yml` solo `workflow_dispatch`.
- Programador aprobó el plan «Core Hardening 1.7.0» con
  «Implement the plan as specified».
- Python ≥ 3.10, solo biblioteca estándar en el runtime del arnés.
- `version_mix_errors` exige separar bump de `__version__` de
  cambios de función/tests en commits distintos.

## Requisitos EARS

- REQ-01: IF el implementador intenta Write/Edit/MultiEdit/NotebookEdit
  AND no existe `.microharness/memory.json` OR la memoria es ilegible
  OR falta la tarea activa OR el recibo RDD está ausente OR
  `allowed_paths` del recibo está vacío OR el digest del recibo no
  coincide con el payload, THEN el hook SHALL denegar (sin usar
  `scope.allowed_paths` como alternativa).
- REQ-02: IF `.microharness/config.json` existe AND no es JSON objeto
  válido, THEN el hook SHALL denegar herramientas vigiladas con motivo
  que mencione configuración inválida. IF el archivo no existe, THEN
  SHALL aplicar los defaults actuales.
- REQ-03: WHEN el hook no deniega una llamada de `lider`/`autor`/
  `implementador`, THE script SHALL no emitir `permissionDecision:
  allow` (stdout vacío / abstención).
- REQ-04: WHEN `sdd.py` y el hook evalúan patrones de alcance, THE
  matching SHALL usar la misma implementación en `.microharness/paths.py`.
- REQ-05: IF `git diff`/`git ls-files` usados por `diff_files` o
  `tracked_files` terminan con `returncode != 0`, THEN esas funciones
  SHALL fallar de forma visible y `validate`/`check`/`code_fingerprint`
  /`build_receipt` no tratarán el fallo como «sin cambios».
- REQ-06: IF `split_segments` de un comando Bash/PowerShell de rol
  vigilado es `None`, THEN `check_shell` SHALL denegar.
- REQ-07: WHEN se lea `.github/workflows/tests.yml`, THE workflow
  SHALL dispararse en `push` a `main`, `pull_request` y
  `workflow_dispatch`.
- REQ-08: WHEN se publique 1.7.0 (commits de release separados del
  cambio funcional), THE `__version__`, `HARNESS_VERSION`,
  `pyproject.toml` y pins de tests SHALL ser `1.7.0`, y
  `CHANGELOG.md` tendrá sección `[1.7.0]`.
- REQ-09: THE documentación (README y `lider.md` como mínimo) SHALL
  describir abstención de permisos, fail-closed de recibo y el cierre
  autónomo bajo lease sin contradecir el comportamiento real.

## Criterios de aceptación

- AC-01: Implementador + Write/Edit sin `memory.json` o con memoria
  corrupta → `run()` deniega con motivo de memoria.
- AC-02: Spec en `proceso` sin recibo / recibo sin `allowed_paths` /
  digest inválido → deniega; con recibo válido y ruta en alcance →
  `run()` devuelve `None`.
- AC-03: `config.json` con JSON inválido → deniega herramienta
  vigilada; ausente → defaults.
- AC-04: Subproceso del hook con `lider` + Bash inocuo → código 0 y
  stdout vacío (sin `permissionDecision: allow`).
- AC-05: Misma función de matching en `sdd` y hook; casos de patrón
  `**` y literales coinciden en ambos.
- AC-06: Fallo simulado de Git en `diff_files`/`tracked_files` →
  error visible; `validate`/`check` no emiten éxito falso por lista
  vacía.
- AC-07: Comando con `$` o backticks → `check_shell` deniega para
  lider/autor/implementador.
- AC-08: `tests.yml` declara `push` (branches: main), `pull_request`
  y `workflow_dispatch`.
- AC-09: Tras commits de release: `sdd.py --version` → `MicroSDD 1.7.0`;
  CHANGELOG tiene `[1.7.0]`; suite en verde.
- AC-10: README y `lider.md` documentan abstención, fail-closed de
  recibo y cierre autónomo bajo lease; `paths.py` está en MANIFEST
  (o METRICS según decisión del plan) e `HARNESS_EDITABLE`.

## Fuera de alcance

- Recibos de verificación ricos / TOCTOU / manifiestos de evaluación.
- RED verificable automático, schemas JSON internos, AC→evidencia.
- Trusted harness, contrato `authorization` en fingerprint.
- Transacciones multi-archivo, benchmark comparativo.
- `/sdd-security` obligatorio; más agentes; dependencias nuevas
  (Pydantic, etc.); sandbox propio.
