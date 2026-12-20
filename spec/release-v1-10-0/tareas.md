# Pasos de publicación

- [ ] T01 (AC-01). Tras la aprobación, confirmar precondiciones y ejecutar `release prepare 1.10.0`. Revisar las notas y alinear los dos documentos de versión. Hacer el commit local de fuentes de versión, changelog y documentos con stage por rutas.
- [ ] T02 (AC-01, AC-02). Alinear `uv.lock` y las expectativas en `tests/test_model_profiles.py` y `tests/test_sdd.py`. Ejecutar `check release-v1-10-0 --run --compact` y obtener revisión independiente sobre el candidato.
- [ ] T03 (AC-02). Registrar dictamen y cierre autorizados. Verificar testigo y crear el commit separado `chore(release): v1.10.0`, incluido el registro de la tarea. Guardar el SHA resultante.
- [ ] T04 (AC-03). Verificar remoto y protección efectiva. Retirar solo la protección de `main`, confirmar el resultado y empujar `main` sin fuerza. Esperar y comprobar la CI de Ubuntu y Windows para el SHA de T03.
- [ ] T05 (AC-04). Con la CI verde, crear y comprobar el tag anotado mediante `release tag 1.10.0`, empujarlo de forma individual y crear el GitHub Release con las notas de `1.10.0`. Verificar el SHA y el enlace.
- [ ] T06 (AC-05). Registrar con el CLI la observación posterior de tag y enlace. Conservar esa observación fuera del commit etiquetado y reportar la evidencia de las operaciones ejecutadas.
