# Arnés MicroSDD: referencia completa

Material de consulta. El [README](../README.md) resume instalación y uso; este archivo detalla lanzador, flujo, archivos, `spec.json` y límites del MVP.

Ver también: [guía de skills, flujo y modelos](guia-skills-y-flujo.md), [proceso de versionado](proceso-versionado.md), [decisiones de diseño](decisiones-diseno.md), [eval de esfuerzo](eval-esfuerzo.md).

**CI:** `.github/workflows/tests.yml` ejecuta la suite en `push` a `main`, `pull_request` y `workflow_dispatch` (Python 3.12). En local: `python -m unittest discover -s tests` y, en el flujo de tarea, `sdd.py check --run`.

### Lanzador `.microharness/python.sh`

`sh .microharness/python.sh <args…>` ejecuta `<args…>` con el primer intérprete que supere el sondeo de versión ≥3.10, en este orden: `MICROSDD_PYTHON` → `uv` → `python3` → `python` → `py -3`. Usa `exec`, así que conserva stdin, stdout, stderr y el código de salida.

- `MICROSDD_PYTHON` (ruta a un ejecutable, sin argumentos) tiene prioridad. Si está definida y no es un Python ≥3.10 válido, el lanzador termina con código 2 sin probar otros candidatos.
- Si ningún candidato es válido, termina con código 2 e indica cómo instalar uv o Python ≥3.10.

En `check --run`, un comando de `testing.commands` (o `mutation.command`) cuyo primer elemento sea exactamente `python` o `python3` se ejecuta con el mismo intérprete que corre el checker (`sys.executable`).

**Lista blanca de runners.** Mientras la tarea no esté `terminado`, `check` (también sin `--run`, y por tanto `approve spec`) exige que cada comando de `testing.commands`, y `mutation.command` si `enabled=true`, empiece por uno de estos prefijos de argv (tokens exactos, sensibles a mayúsculas; el resto de argumentos es libre):

`python -m unittest`, `python3 -m unittest`, `python -m pytest`, `python3 -m pytest`, `pytest`, `npm test`, `pnpm test`, `yarn test`, `bun test`, `go test`, `cargo test`, `mvn test`, `./mvnw test`, `gradle test`, `./gradlew test`, `mutmut run`, más las entradas ampliadas multi-stack (`node --test`, `npx vitest`, `vitest`, `npx jest`, `jest`, `bunx vitest`, `pnpm vitest`, `./vendor/bin/phpunit`, `phpunit`, `./vendor/bin/pest`, `pest`, `bundle exec rspec`, `rspec`, `dotnet test`).

- Si el primer elemento es exactamente `sys.executable` se trata como `python`. Cualquier otra ruta (`/usr/bin/python3`, `/tmp/x/python3`) se compara literalmente y queda fuera salvo que se amplíe.
- Un comando fuera de la lista produce `Comando de pruebas fuera de la lista blanca: <comando>` (o `Comando de mutación ...`) y, con `--run`, no se ejecuta ningún comando.
- Ampliación por proyecto en `.microharness/memory.json`: `"project": {"allowed_test_commands": [["make", "test"], ["uv", "run", "pytest"]]}`. Cada entrada es un prefijo: lista no vacía de strings no vacíos. Cada entrada inválida (o el valor completo si no es lista) se reporta como `project.allowed_test_commands inválido: <entrada>`, bloquea `check` de las tareas no terminadas y las entradas válidas siguen aplicando.
- **Checks estáticos y de calidad (`spec.validation.checks`)**: lista opcional de `{kind, command, scope_mode, extensions}` (`kind` ∈ `{lint, format, typecheck, security, custom}`; `scope_mode` ∈ `{project, changed}`), validada contra `QUALITY_COMMANDS` (`ruff`, `mypy`, `pyright`, `eslint`, `prettier`, `tsc`, `npx biome|eslint|prettier|tsc`, `gofmt`, `go vet`, `golangci-lint`, `cargo fmt|clippy`, `ktlint`, `detekt`, `phpstan`, `php-cs-fixer`, `rubocop`) + `project.allowed_test_commands`. En `--run`, exige código de salida 0 sin exigir `min_tests` ni resumen de runner. `validation.diff_hygiene` (default `true`) inspecciona conflictos de merge, secretos de alta confianza y bytes NUL en código del alcance.
- **Entorno determinista (`deterministic_env`)**: por defecto `true` en `config.json`; `check --run` fija `PYTHONHASHSEED=0`, `TZ=UTC` y `NO_COLOR=1` en el subproceso de pruebas y checks.
- Las tareas `terminado` no se validan contra la lista ni la ampliación.
- No se incluyen `py -3` ni `uv run`: `python`/`python3` ya se resuelven al intérprete elegido por el lanzador (que contempla `py -3` y `uv`), y `uv run` es un ejecutor genérico (`uv run sh -c ...`) que anularía la lista. Variantes Windows (`mvnw.cmd`, `gradlew.bat`) también requieren ampliación.
- Límite: la lista acota el ejecutable, no lo que ejecuta. `npm|pnpm|yarn|bun test`, `./mvnw`, `./gradlew`, `pytest` (plugins, `conftest.py`), `python -m unittest` y cualquier runner ejecutan código o scripts del propio proyecto; quien pueda modificarlos cambia lo que se ejecuta.

`check --run` captura la salida de cada comando, la reproduce al terminar (no en tiempo real) y, mientras la tarea no esté `terminado`, exige que **cada** comando de `testing.commands` muestre un recuento de **pases reales** de al menos `testing.min_tests`. `min_tests` es opcional, vale 1 por defecto y debe ser un entero mayor o igual a 1. Un comando que sale con 0 sin un resumen reconocible (por ejemplo, `python -m unittest --help` o `python -c ...`) falla la puerta. Runners reconocidos:

- unittest: pases = último `Ran N` menos `skipped` y `expected failures` del último `OK (...)`; sin línea `OK`, pases = 0. El mismo criterio lo usa `bench.evaluate_fixture`.
- pytest: `N passed`.
- bun: `N pass` al inicio de línea.
- vitest / jest: `Tests  N passed` (soporta salidas de Vitest y Jest).
- node --test: `# pass N` / `pass N`.
- cargo test: `test result: ok. N passed`.
- Maven: `Tests run: N` (se toma la última línea; en multimódulo refleja solo el último módulo).
- Gradle / phpunit / pest / rspec / dotnet test: parsers dedicados en `.microharness/validation.py` (`TEST_COUNT_RES_EXTRA`).
- Go: cada línea `ok <paquete>` cuenta como 1, así que se cuentan paquetes, no pruebas.

Si un formato aparece varias veces se usa la última coincidencia; si coinciden varios formatos, el mayor. `mutation.command` se ejecuta pero no se cuenta, y las tareas `terminado` no se cuentan.

Una ejecución registrada de `check --run` o de la puerta de cierre actualiza `tasks.<slug>.verification`. El recibo vincula el resultado con la spec, el diff, HEAD, el intérprete, los runners resueltos y el entorno efectivo. La identidad del entorno se guarda como huella y excluye metadatos volátiles de shell y de sesión conocidos. Un fallo posterior invalida el verde anterior. `review APROBADO` exige un recibo vigente con las identidades actuales. `approve spec` pone `verification` en `null`. El cierre mantiene los chequeos estáticos y reutiliza el verde dentro de `verification_ttl_s` (900 s por defecto). Un recibo antiguo incompleto, `reverify_on_close`, `--force-run` o el vencimiento provocan una ejecución nueva. Un TTL de 0 impide reutilizar al cerrar; la revisión conserva la ventana por defecto para leer el último resultado.

`check --run --compact` resume la puerta final y guarda el detalle en un archivo temporal local. Los fallos muestran un contexto acotado y la referencia al archivo. `handoff <slug>` lee el checkout, las restricciones, los AC, las huellas, la verificación, la revisión y el próximo paso. Ante fallo o rechazo, `retry <slug> --reason '<motivo>'` registra el inicio de una corrección en memoria. El presupuesto es `max_iterations - 1`; consultar el handoff otra vez conserva el contador.

`check` (con alcance, tarea no `terminado`) también rechaza: dudas bloqueantes abiertas (`requirements.open_questions` con `blocking: true` sin `answer`) o marcadores `[DUDA]`/`[SUPUESTO SIN CONFIRMAR]`/`[POR CLARIFICAR]`/`[TBD]` en la spec, encogimiento neto de `.microharness/sdd.py`, `.microharness/policy.py` o `.claude/hooks/pretool.py` mayor a 100 líneas (salvo nota `rewrite-core` que nombre el archivo), líneas añadidas de alcance sobre `rdd_max_lines` (una `decision` no lo anula), higiene del diff y mezcla de cambio de `__version__` con rutas fuera de release. Los cuatro `docs/` no pueden ser solo «Pendiente de inspección.»

`correct [mensaje]`, `corrections --since <rev>`, `doctor [--json]`, `detect [--json]` y `guard` (salvo escritura de `rdd_runtime.json` en ediciones permitidas) son de solo lectura: clasifican un error hacia la capa más baja, miden la tasa de restauración, diagnostican coherencia integral (adaptadores, configuración, perfiles, alineación runtime, skills, `docs/`, memoria), detectan stack/estilo o evalúan reglas canónicas sin depender de Claude Code.

### Bloqueo si falta uv

El hook usa `"onFailure": "block"`: si uv no está en `PATH` o el hook falla, Claude Code bloquea toda llamada `Write|Edit|MultiEdit|NotebookEdit|Bash`, también en la sesión principal. Para salir, instala uv o edita `.claude/settings.json` **fuera de Claude Code** (editor o terminal) y reinicia la sesión; con uv disponible, `microsdd off` en tu terminal retira el hook de forma reversible (ver [Activar, desactivar y consultar](#activar-desactivar-y-consultar)).

Comprobación rápida:

```bash
uv --version                                            # el hook requiere uv
sh .microharness/python.sh --version                    # debe mostrar 3.10 o superior
sh .microharness/python.sh .microharness/sdd.py --help  # debe listar los comandos del arnés
```

### Sesiones y subagentes sin rol MicroSDD

El hook deniega por defecto (fail-closed) cuando el evento no trae un `agent_type` exactamente igual a `autor`, `implementador`, `revisor` o `lider`. En ese caso se deniegan `Write`, `Edit`, `MultiEdit`, `NotebookEdit`, `Bash` y `PowerShell` con el motivo:

> Agente no reconocido por MicroSDD: inicia la sesión con `claude --agent lider` o usa uno de los agentes autor, implementador, revisor o lider.

`Read`, `Grep`, `Glob` y las demás herramientas no cambian.

Impacto:

- Una sesión iniciada sin `--agent` y sin `agent: lider` efectivo (por ejemplo, por un override de usuario o si `microsdd status` informa `parcial`) queda sin escritura ni shell.
- Los subagentes ajenos a MicroSDD, como `Explore` o `general-purpose`, pierden esas seis herramientas dentro de un proyecto MicroSDD; `Explore` queda limitado a lectura.

Cómo proceder: lanza la sesión con `claude --agent lider`; delega el trabajo en los cuatro agentes (autor, implementador, revisor, lider); o, si necesitas trabajar sin MicroSDD, ejecuta `microsdd off` en tu terminal **fuera de Claude Code** (o edita allí `.claude/settings.json`) y reinicia la sesión; `microsdd on` lo reactiva.

## Archivos y responsabilidades

```text
CLAUDE.md                    # Entrada corta al contexto común (en el destino: CLAUDE.microsdd.md)
.claude/settings.json        # Líder predeterminado, modelo/esfuerzo base y hook PreToolUse
.claude/agents/
  lider.md                   # Orquesta e interactúa con el humano
  autor.md                   # Define QUÉ / CÓMO / PASOS y spec.json
  implementador.md           # Pruebas y código mínimo
  revisor.md                 # Dictamen independiente, sin herramientas de edición (disallowedTools)
.claude/skills/sdd/SKILL.md  # Activación opcional /sdd (y /sdd status|on|off)
.claude/skills/sdd-security/
  SKILL.md                   # Auditoría opcional /sdd-security (tres capas, on-demand)
  references/
    patrones-peligrosos.md   # Patrones regex capa 1
    herramientas-bloqueo.md  # Guía humana; sin instalación desde el skill
docs/
  AGENT.md                   # Qué aplicación es; estado observado y tabla regla|capa|función
  arquitectura.md            # Módulos e invariantes comprobados
  convenciones.md            # Estilo, herramientas y reglas de ingeniería
  especificaciones.md        # Índice y contrato del flujo
spec/<slug>/                 # Cuatro archivos de contrato por tarea (+ testigo.md al cerrar)
  requerimientos.md          # QUÉ: EARS, AC y precondiciones
  plan.md                    # CÓMO: decisión técnica mínima
  tareas.md                  # PASOS: checklist con AC
  spec.json                  # Máquina de estado y política de ejecución
  testigo.md                 # Evidencia quirúrgica sellada al aprobar cierre (generado)
.microharness/
  memory.json                # Estado operativo, decisiones, aprobaciones, recibos, sellos y hashes
  config.json                # Opcional, humano: perfil, modelo/esfuerzo, overrides, adaptadores y límites
  project-profile.json       # Perfil detectado por init --detect o detect --write-profile
  sdd.py                     # Puertas estructurales, doctor, detect, lint, guard y ejecución de pruebas
  paths.py                   # Normalización y matching de rutas compartido entre sdd.py y policy.py
  runtime_meta.py            # Catálogo de perfiles, metadatos de adaptadores y variables de sesión de agente
  validation.py              # Validación multi-stack (checks, parsers, diff_hygiene, fitness/aserciones)
  project_detect.py          # Detección determinista de stacks, herramientas, estilo y lint init no invasivo
  policy.py                  # Motor canónico agnóstico al agente (reglas de rol, ODD, RDD y shell)
  python.sh / .ps1 / .cmd    # Lanzadores Python >=3.10 multiplataforma
  hooks/pre-commit,commit-msg # Opcionales (--adapter git-hooks): compuertas staged guard y commit-msg
  metrics.py / pricing.json / bench.py  # Opcionales (--with-metrics): telemetría, precios y bench
AGENTS.microsdd.md           # Opcional (--adapter agents-md): contrato agnóstico + registro en AGENTS.md
.claude/hooks/pretool.py     # Adaptador fino Claude Code PreToolUse -> .microharness/policy.py (abstiene allow)
pyproject.toml               # Paquete microsdd (solo para este repositorio; no se instala en el destino)
src/microsdd/
  __init__.py
  installer.py               # `microsdd install|uninstall|on|off|status|worktree` (stdlib; manifiesto único)
  worktree.py                # Sincronización segura hacia git worktrees con memoria local
tests/                       # Suite unittest del arnés, instalador, perfiles, skills y bench
```

Los nombres de archivo del arnés y de `spec/<slug>/` son solo ASCII: `check` rechaza cualquier entrada de `spec/<slug>/` con un nombre no ASCII.

En el repositorio destino solo se instalan los archivos del arnés (más `CLAUDE.microsdd.md` y el bloque en `CLAUDE.md`); `pyproject.toml`, `src/` y `tests/` pertenecen a este repositorio.

Los cuatro documentos generales nacen con **pendientes explícitos**, no con datos inventados. El líder los completa al inspeccionar el proyecto y solo los actualiza ante nuevos hechos. La memoria JSON registra aprobaciones declaradas, sellos de tests y revisiones; las especificaciones son contratos separados y versionados. No se usa memoria privada del subagente (`memory:`).

## Flujo y máquina de estados

```text
FASE 1 (única autorización humana)
Programador -> LÍDER -> AUTOR -> spec/<slug>/ (4 archivos) -> check
                                      |
                       aprobación humana (spec)
                       [fingerprint + recibo RDD]
                                      |
                             pendiente -> proceso

FASE 2 (loop autónomo bajo lease; modo estricto si agent_may_approve: false)
                                IMPLEMENTADOR
                             pruebas + código (ODD/RDD)
                                      |
                             (opcional TDD: seal)
                                      |
                      LÍDER: check --run --compact [recibo]
                                      |
                                  REVISOR
                           diff + AC + recibo
                                 /        \
                          RECHAZADO      APROBADO
                             |              |
                       retry y         approve close
                       verificar       + testigo.md
                             |              |
                 agotar -> decidir      terminado -> testigo (Git si está autorizado)
```

**Estados únicos:** `pendiente`, `proceso`, `terminado`. No se agrega `blocked`, `rejected`, `in_review` ni `approved`. Las aprobaciones/rechazos son **eventos** en memoria. Una tarea nunca se cierra por `end_turn`, solo tras ambas aprobaciones y la puerta de pruebas. Máximo de 3 revisiones por tarea (valor configurable entre 1 y 3). Al agotarlo, vuelve a `pendiente` para decisión humana.

**Importante:** ejecutar `approve` registra una *declaración* de aprobación. El script no autentica al usuario ni puede demostrar que la aprobación fue emitida por un humano. En esta versión la aprobación válida sigue siendo la respuesta expresa del programador. El líder no debe inventarla. Para políticas de seguridad fuertes se necesita control externo de identidad, reglas Git y CI.

**Bloqueo de autoaprobación:** `approve`, `seal`, `allow-test-command` y `lint init --apply` los ejecuta solo el humano, en una terminal propia: no dentro de una sesión de agente ni en una terminal abierta desde ella. `sdd.py` e `installer.py` rechazan con `ERROR:` y código 1 si está definida cualquiera de las variables de entorno de sesión de agente (`CLAUDECODE`, `CODEX_CLI`, `CODEX_SANDBOX`, `GEMINI_CLI`, `CURSOR_AGENT`, `OPENCODE`, `WINDSURF_AGENT`, `MICROSDD_AGENT_SESSION`, aunque estén vacías) o si stdin no es una terminal interactiva (TTY); los demás subcomandos no cambian. Además, la política (`.microharness/policy.py`, aplicada por `.claude/hooks/pretool.py` y `sdd.py guard`) deniega a `lider`, `autor` e `implementador`:

- `approve` y `seal` por cualquier vía (salvo `@note` / lease del líder cuando `agent_may_approve` es true), y todo comando de `Bash`/`PowerShell` que mencione `microharness`, `memory.json` o `sdd.py` (sin distinguir mayúsculas) fuera de estas formas permitidas: un lanzador admitido (`sh .microharness/python.sh`, `python`, `python3`, `py -3` o `uv run --no-project [--quiet] [--python V]`) seguido de `.microharness/sdd.py` y de `init`, `new`, `check`, `review`, `commit-check`, `note`, `release`, `correct`, `corrections`, `doctor`, `detect` (`--write-profile` solo para `lider`), `lint` (solo `--dry-run`; `--apply` denegado), `guard`, `symbols`, `--version` o `--help`; `sh .microharness/python.sh --version`; `sh .microharness/python.sh -m unittest …`; y `git add|diff|status|log|show …` con argumentos simples, sin `--output` ni `--ext-diff`. En ningún caso se admiten `$`, comilla invertida, `\`, saltos de línea ni `;`, `|`, `&`, `>`, `<`, `(`, `)` fuera de comillas. Un `git commit -m` cuyo mensaje mencione esas cadenas también se deniega.
- Toda edición (`Write`, `Edit`, `MultiEdit`, `NotebookEdit`) bajo `.microharness/`, salvo las rutas de `HARNESS_EDITABLE` al implementador cuando la spec activa aprobada y el recibo RDD las incluyen (`sdd.py`, `paths.py`, `runtime_meta.py`, `validation.py`, `project_detect.py`, `policy.py`, `python.sh/.ps1/.cmd`, `bench.py`, `metrics.py`).

Desde 1.1.2 la puerta TTY/`CLAUDECODE` vive dentro de `approve`/`seal` (no solo en `main`), los mutadores rechazan memoria ya corrupta frente a `HEAD`, el líder solo escribe `~/.claude/plans/*.md` en la raíz, y las cadenas Bash que mezclan lectura de settings/protegidos con otro comando se deniegan. Firmas criptográficas: ver [aprobacion-firmada-futuro.md](aprobacion-firmada-futuro.md).


**agent_may_approve (1.2.0):** clave booleana en `.microharness/config.json` (default **true** si falta). Con `true`, **solo el líder** registra la cita humana `note --fact … --evidence '<cita>' --for-task <slug> --for-phase spec|close|seal|seal-reduce|allow-test|rewrite-core` y consume con `approve`/`seal`/`allow-test-command … --evidence @note:<id>` sin TTY (nota sin usar, misma tarea/fase, edad ≤ 30 min / `NOTE_EVIDENCE_MAX_AGE_S = 1800`). La fase `rewrite-core` autoriza un encogimiento del núcleo; el `fact` o la `evidence` deben nombrar la ruta (`.microharness/sdd.py` o `.claude/hooks/pretool.py`) y un `check` exitoso la consume. El hook permite esos subcomandos solo si el comando incluye `--evidence @note:<id>` **y** `agent_type` es `lider`; autor, implementador y roles ausentes/desconocidos quedan denegados (fail closed). Con `false`, modo estricto (TTY + hook deniega). MicroSDD no verifica que un humano escribió la frase.

Desde 1.1.3 hay lanzadores para Windows (`.microharness/python.ps1` para PowerShell y `.microharness/python.cmd` para cmd.exe), los mensajes de `approve`/`seal` sugieren el comando según el sistema operativo y `microsdd worktree sync` prepara worktrees sin compartir `memory.json`: ver [windows-worktrees.md](windows-worktrees.md).

Los agentes leen la memoria con la herramienta Read (o Grep/Glob), no con `cat`. El hook es una heurística de texto (best effort): no detecta ofuscación ni scripts cuyo comando no nombra esas rutas; lo complementan la comprobación `CLAUDECODE`/TTY y la integridad de la memoria frente a `HEAD`. Bajo mintty (Git Bash en Windows), Python nativo puede no ver stdin como TTY: usa Windows Terminal, PowerShell o `winpty`.

## Ciclo operativo por tarea

Comandos ilustrativos; ejecutarlos desde la raíz del repositorio. Sustituye el slug y ajusta specs:

```bash
# El líder prepara contexto y encarga a autor especificar
sh .microharness/python.sh .microharness/sdd.py new corregir-sesion

# Autor edita los cuatro documentos con EARS, AC, alcance y pruebas
sh .microharness/python.sh .microharness/sdd.py check corregir-sesion

# HUMANO, en su terminal (fuera de Claude Code): solo si aprueba explícitamente la spec
sh .microharness/python.sh .microharness/sdd.py approve corregir-sesion spec \
  --by 'Programador' --evidence 'Confirmación explícita: aprobar especificación'

# El implementador escribe y ejecuta pruebas y código.
# Opcional, HUMANO en su terminal: tras revisar las pruebas base, fija su SHA-256.
sh .microharness/python.sh .microharness/sdd.py seal corregir-sesion --by 'Programador' --evidence 'Tests revisados'

# El líder verifica; el revisor coteja el recibo, el diff y los criterios
sh .microharness/python.sh .microharness/sdd.py check corregir-sesion --run --compact
sh .microharness/python.sh .microharness/sdd.py handoff corregir-sesion
sh .microharness/python.sh .microharness/sdd.py review corregir-sesion APROBADO \
  --evidence 'AC-01 satisfecha, tests ejecutados, diff revisado'

# HUMANO, en su terminal (fuera de Claude Code): solo si aprueba explícitamente el cierre
sh .microharness/python.sh .microharness/sdd.py approve corregir-sesion close \
  --by 'Programador' --evidence 'Confirmación explícita: aprobar cierre'

# Líder: registrar hechos comprobados y decisiones sin editar memory.json a mano
sh .microharness/python.sh .microharness/sdd.py note \
  --fact 'Las pruebas usan unittest de la biblioteca estándar' --evidence 'tests/test_sdd.py'
sh .microharness/python.sh .microharness/sdd.py note \
  --decision 'Solo dependencias de la biblioteca estándar' --by 'Programador' --evidence 'Confirmación explícita en la sesión'

# Validación sintáctica del mensaje
sh .microharness/python.sh .microharness/sdd.py commit-check 'fix(auth): corrige expiración de sesión'

# Si la entrega autoriza commit: stage por rutas y commit atómico
# git add src/auth/... tests/... spec/corregir-sesion/... .microharness/memory.json
# git commit -m 'fix(auth): corrige expiración de sesión'
```

El comando `seal` requiere que `testing.protected_tests` contenga rutas de tests ya existentes. No es obligatorio si la tarea no necesita congelar un baseline. Con TDD, redacta los tests, confirma RED, solicita revisión humana y *después* sella los tests antes de implementar. Rebaseline requiere una nueva decisión humana; el sellado reemplaza los hashes, rechaza reducir aserciones de pruebas Python ya selladas sin autorización y **no sustituye** protección del repositorio. Commitear el baseline antes de implementación aporta trazabilidad.

**Recuento de aserciones.** Para cada ruta de `protected_tests` con sufijo `.py` (sin distinguir mayúsculas), `seal` guarda el recuento en `tasks.<slug>.sealed_assertions` (`{ruta: entero}`); para archivos de prueba JS/TS, Go, Rust, Kotlin, Java o PHP (`.js`, `.jsx`, `.ts`, `.tsx`, `.mjs`, `.cjs`, `.go`, `.rs`, `.kt`, `.kts`, `.java`, `.php`), `.microharness/validation.py` aporta un recuento heurístico equivalente; los demás archivos se sellan solo por hash y `sealed_tests` sigue siendo `{ruta: sha256}`. En Python es un recorrido estático con `ast.walk` de todo el archivo, una vez por nodo, que suma cada `assert`, cada llamada `self.assert*(...)` o `self.fail(...)` y cada `pytest.raises(...)`. No cuentan comentarios ni cadenas, `self.mock.assert_called()`, `mock.assert_called()`, `cls.assertTrue(...)`, `self.assertTrue` sin llamar, `pytest.fail`, `pytest.warns`, `raises(...)` importado ni `pt.raises(...)` con alias. Un `.py` que no se puede analizar hace fallar `seal`, y un valor malformado en `sealed_assertions` también.

**Reducción autorizada.** Hay reducción si el recuento baja o si una ruta con recuento mayor que 0 sale de `protected_tests` (cuenta como `actual 0`). Sin autorización `seal` falla con `ERROR:`, también para el líder bajo lease y el humano en TTY con texto libre, y no modifica la memoria. La única vía es `note --fact … --evidence '<cita humana>' --for-task <slug> --for-phase seal-reduce` seguida de `seal … --evidence @note:<id>`; el evento `sellado_tests` registra `assertion_reductions` con `file`, `previous` y `current`. Con `agent_may_approve` activo, una nota `seal-reduce` no sirve sin reducción. Una nota `seal` no sirve con reducción. Con `agent_may_approve: false` la vía exige TTY; ahí, con reducción, la nota `seal-reduce` se consume, y sin reducción `@note:<id>` se acepta como texto libre y la nota no se consume.

**Límites conocidos del recuento.** No detecta debilitamiento semántico (`assert True` cuenta igual). No detecta mover aserciones entre archivos: cada uno se compara por separado. Alias (`tc = self`, `import pytest as pt`) y nuevas funciones auxiliares no se reconocen, y se pueden añadir aserciones inertes para compensar otras eliminadas. La base es por tarea: el primer sello no compara y otra tarea empieza sin base; un sello antiguo sin recuento no es reducción. Quien edite y confirme `memory.json` fija una nueva base. La nota declara una cita, no autentica al humano. No es un control de seguridad.

El comando `note` añade una observación (`--fact`) a `project.observations` o una decisión (`--decision` con `--by`) a `project.decisions` de `memory.json`. Registrar una decisión es una declaración, no autenticación: `--by` es texto libre y no autentica a nadie.

Para rechazar:

```bash
sh .microharness/python.sh .microharness/sdd.py review corregir-sesion RECHAZADO \
  --evidence 'AC-02 falla con entrada límite; repetir corrección mínima'
```

El implementador trabaja de nuevo desde el motivo concreto del revisor. Si cambia `requerimientos.md`, `plan.md`, `tareas.md` o metadata de `spec.json` ya aprobada, el fingerprint invalida la aprobación anterior. Si cambia código después del dictamen `APROBADO`, la huella del diff también exige nueva revisión antes del cierre. Para reaprobar, el humano revisa nuevamente y se ejecuta `approve ... spec`. No deben usarse cambios silenciosos del contrato.

## `spec.json`: contrato mínimo

El comando `new` genera un ejemplo completo y editable con estos campos relevantes:

```json
{
  "id": "corregir-sesion",
  "state": "pendiente",
  "model": "claude-opus-5-5",
  "effort": "medium",
  "max_iterations": 3,
  "method": { "primary": "SDD", "optional": [], "notes": "" },
  "scope": {
    "allowed_paths": ["src/auth/**", "tests/auth/**"],
    "excluded": []
  },
  "requirements": {
    "acceptance_ids": ["AC-01", "AC-02"],
    "preconditions": ["Existe validador de sesiones"],
    "open_questions": [
      {
        "id": "Q-01",
        "question": "TTL de expiración por defecto",
        "blocking": true,
        "answer": "900 segundos",
        "resolved_by": "Programador"
      }
    ]
  },
  "testing": {
    "strategy": "tdd",
    "commands": [["python", "-m", "pytest", "tests/auth", "-q"]],
    "protected_tests": ["tests/auth/test_expiration.py"],
    "min_tests": 1,
    "mutation": {
      "enabled": false,
      "command": [],
      "reason": "No hay lógica crítica compleja que justifique costo adicional"
    },
    "fitness": { "enabled": false, "max_params": 4, "max_complexity": 10, "max_lines": 250 }
  },
  "validation": {
    "diff_hygiene": true,
    "checks": [
      { "kind": "lint", "command": ["ruff", "check"], "scope_mode": "changed" }
    ]
  }
}
```

`commands` y `mutation.command` son **arreglos de argumentos**, no cadenas shell; el verificador los ejecuta con `shell=False`. No puede determinar que un comando sea confiable: el líder debe verificarlo antes de ejecutar. `max_iterations` limita revisiones declaradas, no las llamadas internas al modelo, y `effort` es una preferencia consignada en la especificación; el runtime real lo configuran settings/frontmatter, no el JSON automáticamente.

### Modelo, esfuerzo y overrides por rol: `.microharness/config.json` (fuente de verdad)

Archivo opcional de configuración humana; el instalador no lo crea. Define el runtime efectivo base y por rol; `check`, `doctor` e `install` lo hacen valer en `.claude/settings.json` y los cuatro agentes.

```json
{
  "profile": "hybrid-opus-sonnet",
  "agents": {
    "revisor": { "model": "claude-fable-5-2", "effort": "high" }
  }
}
```

- `model`: cadena no vacía. `effort`: `low`|`medium`|`high`|`xhigh`|`max`.
- `profile` / `profiles`: perfil activo y catálogo; cada perfil exige `status` (`probado`|`experimental`), `model`, `effort` y admite `agents` opcional.
- `agents`: overrides opcionales por rol (`lider`, `autor`, `implementador`, `revisor`), cada uno con `model` y/o `effort`. Precedencia: base del perfil → `model`/`effort` top-level → `profile.agents` → `agents` top-level.
- **Catálogo integrado (línea activa Claude noviembre 2026):**
  - `opus-5-5-medium` (**probado**, default): `claude-opus-5-5` / `medium`.
  - `opus-5-5-high` (`experimental`): `claude-opus-5-5` / `high`.
  - `fable-5-2-high` (`experimental`): `claude-fable-5-2` / `high`.
  - `sonnet-5-5-high` (`experimental`): `claude-sonnet-5-5` / `high`.
  - `sonnet-5-5-medium` (`experimental`): `claude-sonnet-5-5` / `medium`.
  - `haiku-5-5-medium` (`experimental`): `claude-haiku-5-5` / `medium`.
  - `hybrid-opus-sonnet` (`experimental`): base `claude-opus-5-5`/`medium`, `implementador` en `claude-sonnet-5-5`/`high`, `revisor` en `claude-opus-5-5`/`high`.
  - `hybrid-fable-opus` (`experimental`): base `claude-opus-5-5`/`medium`, `autor` y `revisor` en `claude-fable-5-2`/`high`.
- Si falta `.microharness/config.json` o las claves, se usa `opus-5-5-medium`. Cualquier combinación o override distinto a un perfil `probado` recibe `profile_status: "experimental"` en `new`.
- `check` y `doctor` exigen: (1) `spec.model` = modelo base configurado (salvo `terminado`); (2) `.claude/settings.json` (`model`, `effortLevel`) alineado con el runtime base y frontmatter de los cuatro agentes alineado con su runtime efectivo por rol; (3) contrato válido de todas las skills en `.claude/skills/*/SKILL.md`.
- El instalador aplica el runtime base y por rol del `config.json` del destino (o defaults) al crear/fusionar settings y frontmatter de agentes, y `uninstall` reconoce esos archivos alineados sin falsos conflictos.
- Detalle de diseño, precios y estrategia de skills: [guía de skills, flujo y modelos](guia-skills-y-flujo.md).

Las tareas en `pendiente` o `proceso` fallarán `check` hasta actualizar su `spec.model`; ese cambio altera la huella y exige reaprobarla.

### Contrato de skills (`.claude/skills/*/SKILL.md`)

`sdd.py check` y `sdd.py doctor` validan cada subdirectorio de `.claude/skills/` cuando existe:

- Directorio con slug ASCII y `SKILL.md` con frontmatter YAML (`--- ... ---`) y cuerpo no vacío.
- `name` obligatorio e idéntico al nombre de la carpeta; `description` obligatoria no vacía.
- Solo claves admitidas de Claude Code (`name`, `description`, `argument-hint`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `model`, `effort`, `context`, `agent`, `hooks`).
- Si declara `agent:`, debe ser uno de `lider`, `autor`, `implementador` o `revisor` (compatibilidad con `.claude/hooks/pretool.py` fail-closed).
- Toda referencia `references/<archivo>` citada en el cuerpo debe existir dentro del directorio de la skill.

### EARS, SDD, RDD, ODD

- **EARS:** en `requerimientos.md`, declarar comportamiento del tipo `WHEN <evento>, THE <sistema> SHALL <respuesta>` y AC con datos de entrada y salida verificables. No sustituye discusiones de dominio difíciles.
- **SDD** (primario, siempre): el humano es arquitecto; la spec (reglas de negocio, arquitectura, bordes) es la única fuente de verdad; el agente implementa de forma autónoma tras la aprobación. Ningún código sin spec, revisión humana y cambios acotados.
- **TDD** es estrategia de pruebas: `tdd` o `after`. No asumas TDD como dogma cuando la prueba anticipada no aporte.
- **ODD** (Organic-Driven Development, opcional): los agentes resuelven tareas quirúrgicas sin saturar la ventana de contexto. El arnés obliga a fragmentar el problema y validar cada paso con evidencia (pruebas y análisis estático permitidos) antes de continuar. Si fallan, el agente lee el stacktrace y registra un reintento con `note --fact … --evidence '<stack>' --for-task <slug> --for-phase odd-retry` hasta `odd_max_retries` (default **3** en `config.json`); al agotar el límite, `sdd.py` detiene y deja constancia (`reintentos_agotados`). Si pasan, se asimila el cambio y se registra progreso/descubrimientos con `note --progress` / `note --discovery`. El hook bloquea `Write` sobre archivos existentes y Edit/MultiEdit cuyo `old_string` cubra ≥ `odd_rewrite_percent` (default **80%**) del contenido en disco. Siguen los cuatro archivos (`plan.md` más ligero) y las puertas approve/note vigentes.
- **RDD** (Receive-Driven, opcional): recepción/auditoría antes del merge. Al `approve … spec` se genera un **recibo** (`tasks.<slug>.receipt`: `allowed_paths`, hashes de archivos rastreados del alcance y `digest`). El hook del implementador **exige** recibo válido (fail-closed 1.7.0: sin memoria, sin recibo, digest inválido o config corrupta → deniega; sin fallback al `scope` de la spec), rechaza rutas fuera del recibo (matching compartido en `.microharness/paths.py`; casefold en Windows; destino real tras symlinks) y aplica un **kill switch** de archivos vs recibo (`rdd_max_files`, default **20**). El kill switch de **líneas** (`rdd_max_lines`, default **500**) es defensa **global** del implementador: conteo aproximado acumulado por tarea en `.microharness/rdd_runtime.json` (no versionado), aunque RDD no esté en `optional`. Si la política no deniega, el hook se **abstiene** (no emite `allow`). El revisor puede aplicar las cuatro lentes — legibilidad, resiliencia, robustez, riesgo/seguridad — cuando `method.optional` incluye `RDD`.
- Si `method.optional` no está vacío, `method.notes` debe ser no vacío (`sdd.py` lo exige): una línea de cómo aplica RDD/ODD en esa tarea.

### Mutation testing y hashing de pruebas

- **Mutation testing:** activar en un módulo de lógica crítica y con herramienta disponible, nunca como requisito indiscriminado. Revisar mutantes supervivientes relevantes y equivalentes; no convertir la cifra de mutation score en objetivo absoluto. `check --run` ejecuta también `mutation.command` si `enabled=true`.
- **SHA-256:** `seal` guarda hash por archivo en memoria. `check` detecta cambios. El sello se compara mientras la tarea no esté `terminado`; tras el cierre queda como registro histórico. Protege principalmente de deriva accidental de pruebas de aceptación. No aporta inmutabilidad real frente a quien pueda modificar tests, memoria y Git. Para reforzarlo: guardar hash y test en commit previo, CI con verificación, revisión/branch protection.

### Fitness estructural (`testing.fitness`)

Puerta opcional por tarea y apagada por defecto, con el mismo espíritu que la mutación: proporcional, no obligatoria. Sin el campo o con `enabled: false` no se evalúa nada. Con `enabled: true`, un límite ausente toma su valor por defecto (`max_params` 4, `max_complexity` 10, `max_lines` 250). `enabled` es obligatorio si el campo existe; un tipo inválido o una clave desconocida es error mientras la tarea no esté `terminado`, también con la puerta apagada, y en `terminado` el campo se ignora.

- **Parámetros:** posicionales, *positional-only*, keyword-only, `*args` y `**kwargs`. Se descuenta 1 solo si el primer posicional se llama exactamente `self` o `cls`.
- **Complejidad ciclomática:** 1 más la suma, en el cuerpo de la función, de: 1 por `If`, `IfExp`, `For`, `AsyncFor`, `While`, `ExceptHandler` y `match_case`; operandos menos 1 por `BoolOp`; 1 por cada `for` y cada `if` de una comprensión. Una `lambda` y el cuerpo de una clase anidada suman a la función que los contiene; un `def` anidado se mide aparte, con nombre cualificado (`f.g`, `C.m`). Decoradores, anotaciones y valores por defecto del propio `def` no suman.
- **Líneas:** líneas físicas del archivo (`\n`, `\r\n` o `\r`), incluidos blancos y comentarios. El código a nivel de módulo o clase solo se mide mediante este total.

**Archivos evaluados.** Los de `git diff HEAD` más los no rastreados que terminan en `.py` (sin distinguir mayúsculas), coinciden con `scope.allowed_paths`, existen en disco y no son pruebas. Es prueba un archivo cuya ruta esté literalmente en `testing.protected_tests` o coincida con `test_patterns`, que por defecto es `test_*.py`, `*_test.py`, `conftest.py` y `tests/**`; si se indica, sustituye a esos valores, y `[]` deja solo `protected_tests`. `check --no-scope` y `approve spec` no evalúan archivos porque no miran el diff; `check`, `check --run` (sin ejecutar comandos si hay violación) y `approve close` sí.

**Regla frente a `HEAD`.** Un valor sobre el límite es violación solo si la función o el archivo no existe en `HEAD`, o si el valor es mayor que en `HEAD`. Si la versión de `HEAD` no se puede analizar, la base se considera vacía. Formato: `Fitness: <ruta>:<línea> <función> <medida> N > límite M`, con `:1` y `<archivo>` para las líneas; un archivo no analizable da `Fitness: <ruta>: no se pudo analizar: <detalle>`.

**Subir un límite.** Para hacer crecer algo ya fuera de límite se sube el límite en la spec. Se aplica a todos los archivos evaluados de la tarea y, como cualquier cambio de `spec.json`, invalida la huella y exige reaprobar.

**Límites conocidos:**

- La complejidad ciclomática y el máximo de parámetros cubren Python AST; `max_lines` también cubre archivos JS/TS, Go, Rust, Kotlin, Java y PHP. No evalúa calidad semántica y no es un control de seguridad.
- La base es `HEAD`: un commit intermedio la mueve y, a partir de él, la violación confirmada ya no se detecta. Empieza con working tree limpio, igual que el control de alcance.
- Renombrar o mover cuenta como nuevo: una función de complejidad 12 renombrada o un archivo movido fallan, y la salida es subir el límite.
- Con nombres repetidos, la base es el mayor valor, así que una redefinición nueva puede pasar por debajo de él.
- El matching de rutas de alcance y `test_patterns` está anclado a la raíz del repositorio y soporta `**` recursivo; por defecto `test_patterns` excluye `**/test_*.py`, `**/*_test.py`, `**/conftest.py` y `tests/**`, y puede ajustarse por tarea con `testing.fitness.test_patterns`.
- `ast.parse` puede imprimir avisos `SyntaxWarning` en stderr; no se silencian. No ejecuta el código evaluado.

### Detección del proyecto y linters (`detect` / `lint init`)

`sdd.py detect [--json] [--write-profile]` y `sdd.py init --detect` inspeccionan de forma determinista los archivos del repositorio (`project_detect.py`), detectan stacks (`python`, `js-ts`, `go`, `rust`, `kotlin`), linters existentes y herramientas disponibles en `PATH`, e infieren estilo real (EOL, salto final, sangría global y por stack, percentil 95 de `line_length` ajustado a `80`/`88`/`100`/`120`, comillas y punto y coma en JS).

- Con `init --detect`, las specs creadas luego con `sdd.py new` prellenan `testing.commands` y `validation.checks` disponibles a partir de `.microharness/project-profile.json`.
- `sdd.py lint init --dry-run` previsualiza qué archivos crearía (`.editorconfig`, `ruff.toml`, `biome.json`, `.golangci.yml`, `rustfmt.toml`, `detekt.yml`), omitiendo todo stack que ya tenga configuración y sin instalar paquetes por su cuenta. `lint init --apply` (solo humano con TTY) escribe únicamente archivos nuevos sin sobrescribir existentes.

### Adaptadores agnósticos (`policy.py` / `guard` / `agents-md` / `git-hooks`)

- `.microharness/policy.py` encapsula las reglas canónicas de roles, ODD, RDD y shell (`evaluate_tool_call` y `evaluate_diff_guard`). `.claude/hooks/pretool.py` delega en ella en Claude Code.
- `python .microharness/sdd.py guard` expone la política a cualquier agente o flujo CI/Git en dos modos: puntual (`--role <rol> --action <edit|write|shell|read> [--path … | --cmd …]`) y por diff (`--diff` / `--staged`, verificando recibo RDD, `sealed_tests`, `memory_integrity` e higiene del diff).
- `microsdd install --adapter claude-code|agents-md|git-hooks|all` (default retrocompatible: `claude-code`) permite instalar soporte por proyecto mediante `AGENTS.microsdd.md` + `AGENTS.md` (sin requerir `uv` ni `.claude/`) y hooks `.microharness/hooks/pre-commit` + `commit-msg` gestionados de forma no destructiva sobre `core.hooksPath`.

### Mapa de símbolos (`symbols`, experimental)

`python .microharness/sdd.py symbols [ruta ...]` imprime en stdout una línea JSON ASCII compacta (`source`, `files`, `errors`) con la superficie pública Python (clases, bases, anotaciones de atributos públicos, métodos públicos + `__init__`, funciones públicas de nivel módulo, firmas vía `ast.unparse` y primera línea del docstring), sin escribir archivos ni leer `memory.json`. El comando es **experimental** y su formato JSON no forma parte de la API pública: no existe medición de beneficio ni reducción de duplicación demostrada, por lo que su integración obligatoria en el flujo queda como una decisión posterior sobre datos.

- **Selección:** con repositorio Git usa `git ls-files -z` y lee el contenido en disco (`"source": "git"`); sin Git recorre el árbol (`"source": "filesystem"`) podando ocultos, `__pycache__`, `node_modules`, `venv`, `env`, `site-packages`, `build` y `dist`. Excluye pruebas (`tests`, `test`, `test_*.py`, `*_test.py`, `conftest.py`) y ocultos por debajo de la ruta pedida salvo solicitud explícita; omite enlaces simbólicos y registra archivos ilegibles o con error de sintaxis en `errors` sin abortar.
- **Límites conocidos:** no analiza decoradores, `metaclass`, parámetros de tipo PEP 695, variables de módulo, `__all__`, clases anidadas ni definiciones condicionales bajo `if`/`try`; excluye archivos de producción con nombre `test_*.py` salvo petición explícita; la salida exacta de `ast.unparse` depende de la versión del intérprete Python; una subcarpeta sin rastrear dentro de otro repositorio Git devuelve `"source": "git"` con `files` vacío.

## Qué se obliga y qué NO

| Control | Capa | Alcance real |
|---|---|---|
| Agente líder predeterminado | Claude Code `agent` | Efectivo salvo override explícito de sesión/usuario |
| Acceso por rol | Frontmatter + hook | Bloquea herramientas de edición habituales según agente; deniega `Write`/`Edit`/`MultiEdit`/`NotebookEdit`/`Bash`/`PowerShell` a agentes no reconocidos (ver [Sesiones y subagentes sin rol MicroSDD](#sesiones-y-subagentes-sin-rol-microsdd)); `Bash`/`PowerShell` y herramientas externas no son sandbox universal |
| AC, contrato y tres estados | `sdd.py check` | Validación estructural y estados; no demuestra que el requisito esté bien interpretado |
| Huella de especificación | SHA-256 en `memory.json` | Invalida cambios posteriores a aprobación; no evita manipulación deliberada de la memoria |
| Scope de cambios | Git diff en `check` | Evita cerrar con modificaciones fuera de patrones; empieza con working tree limpio |
| Huella de revisión | Hash de archivos cambiados en el diff | Detecta nuevos cambios de código después de `APROBADO`; no protege de Git/memoria manipulados |
| Tests y mutación | `check --run` | Código de salida de comandos configurados y, en tareas no `terminado`, recuento mínimo de pruebas ejecutadas por comando (`testing.min_tests`, sin contar la mutación); un resumen falso o una prueba deficiente no prueba corrección |
| Lista blanca de runners | `sdd.py check` | En tareas no `terminado`, `testing.commands` y `mutation.command` activo deben empezar por un prefijo conocido o ampliado en `project.allowed_test_commands`; acota el ejecutable, no el código del proyecto que el runner ejecuta, y la ampliación vive en `memory.json` editable |
| Fitness estructural | `sdd.py check` con alcance y `approve close` | Opcional por tarea (`testing.fitness`): límites de parámetros, complejidad y líneas frente a `HEAD` en los archivos cambiados. Solo cubre Python, mide estructura y no calidad semántica, y no es un control de seguridad |
| Integridad de la memoria | `validate` (`check`, `approve`) frente a `HEAD:.microharness/memory.json` | Compara todas las tareas confirmadas en el último commit: `events` debe conservar como prefijo los eventos confirmados (solo se añade al final); un cambio en `approvals.spec` exige un evento nuevo `aprobación_spec`, en `approvals.close` `aprobación_close` o `aprobación_spec`, en `sealed_tests` o `sealed_assertions` `sellado_tests`, y en `review`, `review_fingerprint` o `iterations` `revisión` o `aprobación_spec`; una tarea cerrada en `HEAD` no puede cambiar ni reabrirse, y no puede desaparecer de la memoria mientras exista su `spec/<slug>/`. No aplica sin repositorio, sin commits o sin memoria en `HEAD`; una memoria de `HEAD` ilegible es error. No compara tareas aún no confirmadas ni `project`. Detecta, no impide (ver limitaciones) |
| Reviews y aprobación | Líder + JSON | Contrato procedimental; no autentica al humano |
| Conventional Commits | `commit-check` | Comprueba patrón básico; el carácter atómico depende del `git add` y revisión humana |

El hook necesita confianza del workspace y uv para estar activo; si falla al arrancar (p. ej., falta uv), `"onFailure": "block"` bloquea la herramienta (ver [Bloqueo si falta uv](#bloqueo-si-falta-uv)). Si no se ejecuta, permanecen los controles de revisión y checker pero se pierde el bloqueo previo a herramientas. No usar `bypassPermissions` para simular una seguridad inexistente.

## Evaluación del MVP

Prueba primero con 3 tareas reales de distinto perfil: **corrección localizada**, **funcionalidad de una sola regla**, y **refactor pequeño sin cambio de comportamiento**. Registra por tarea: cambios de líneas, archivos afectados, porcentaje de AC cumplidos, defectos encontrados por revisor y humano, ciclos de rechazo, tiempo/costo y eventual regresión. Compara con las mismas tareas realizadas con Claude Code sin arnés. El arnés se justifica solo si mejora calidad y control con sobrecarga aceptable.

Para comparar esfuerzo `medium` frente a `high`, ver el protocolo (no ejecutado) en [`assets/eval-esfuerzo.md`](eval-esfuerzo.md).

No agregues más agentes, estado ni pasos hasta observar fallas repetibles.

## Fuentes

- Guía proporcionada `prompting-opus-5-5-2026-10-11.md` (prompting, esfuerzo, progreso, guardas, exploración).
- https://platform.claude.com/docs/en/about-claude/models/overview
- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/build-with-claude/effort
- https://platform.claude.com/docs/es/build-with-claude/prompt-engineering/prompting-claude-opus-5-5
- https://code.claude.com/docs/en/skills
- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/settings
- https://code.claude.com/docs/en/memory
- https://code.claude.com/docs/en/hooks

**Limitaciones conocidas:** sin autenticación de aprobaciones, sin sandbox obligatorio, sin validación semántica automática de AC, sin control de costos/tokens por agente, sin comparador histórico de benchmarks. Son límites intencionales del MVP, no características implementadas.

**Integridad de `memory.json`:** la comprobación detecta, no impide. Su base es el último commit (`HEAD`): quien confirma `memory.json` fija la nueva base, de modo que una manipulación confirmada (o un `HEAD` reescrito) se acepta, y un agente puede añadir al final el evento que justifica un cambio fabricado. La protección efectiva depende de que el humano revise el diff de `.microharness/memory.json` antes de cada commit. Ante un error `Integridad de memoria`, recupera la memoria versionada con `git restore --source=HEAD -- .microharness/memory.json` o, si el cambio es legítimo (p. ej. una corrección manual), confírmalo tras revisar el diff. Un error en cualquier tarea bloquea `check` y `approve` de todas. Cualquier fallo de `git show` (incluido uno forzado por el entorno, p. ej. `GIT_DIR`) deja la comprobación en «no aplica»; solo una memoria presente en `HEAD` pero ilegible (no UTF-8, no JSON o `tasks` no objeto) es error.
