# Plan de publicación de MicroSDD v1.10.0

## Base de versión

`release propose` propone `1.10.0` desde `v1.9.0`. El commit `768853d` es un `feat(sdd)` compatible y determina el incremento MINOR. Se incluyen las correcciones de benchmark y acciones, las mejoras de CI, la guía de Codex y el plan de auditoría integrados desde el tag anterior. La observación de publicación de `v1.9.0` pertenece al historial operativo.

## Preparación y puertas locales

1. En este checkout de `main`, comprobar el lease, recibo RDD y precondiciones de [versionado](../../assets/proceso-versionado.md). Ejecutar `python .microharness/sdd.py release prepare 1.10.0`. Revisar la sección fechada de `CHANGELOG.md`, incorporar las entradas de `Sin publicar` que quedan incluidas y evitar duplicados. Recoger el handoff, `retry`, la verificación compacta y el nuevo reparto de verificaciones.
2. Alinear `assets/proceso-versionado.md` en «Estado actual» y la referencia de versión en `docs/AGENT.md`. Hacer un primer commit local con stage explícito de changelog, las fuentes de versión y estos dos documentos. La puerta que separa cambios de versión clasifica `uv.lock` y `tests/` como fuera de las rutas de bump. Seguir la secuencia de dos commits usada en `v1.9.0` para respetarla. Mantener ambos commits separados de `768853d`.
3. Actualizar la versión de MicroSDD en `uv.lock` y las expectativas versionadas en los dos módulos de prueba. Conservar dependencias, comandos y comportamiento. Ejecutar una vez `python .microharness/sdd.py check release-v1-10-0 --run --compact` en el candidato final. Obtener revisión independiente del diff de release completo desde `768853d`, contrastar recibo y AC, registrar el dictamen y aprobar el cierre con el permiso vigente. Comprobar el testigo. Validar el mensaje `chore(release): v1.10.0` y hacer el commit con stage explícito del resto del alcance y los registros generados. El SHA de este commit recibe el tag.

## Publicación y observación

1. Confirmar identidad de `origin`, ausencia del tag y release remoto, avance rápido posible, permisos y regla efectiva de `main`. Retirar la protección de esa rama inmediatamente antes del push, siempre que el cambio pueda delimitarse a ella. Si la política efectiva es compartida y el ajuste afectaría a otras ramas, detenerse e informar. Comprobar la protección efectiva resultante y hacer `git push origin main`.
2. Comprobar que `origin/main` referencia el SHA de release y esperar la CI de ese SHA en el flujo `tests` para Ubuntu y Windows. Ante fallo o falta de evidencia, conservar el resultado e informar el bloqueo antes de etiquetar o crear el release.
3. Con árbol limpio, cierre vigente y el mismo SHA, ejecutar `python .microharness/sdd.py release tag 1.10.0`. Comprobar que es un tag anotado y que referencia el SHA verificado. Publicar solo ese tag con `git push origin v1.10.0`. Crear el GitHub Release estable sobre el tag remoto existente con las notas de la sección publicada del changelog, usando `gh release create` con verificación del tag. Verificar tag, SHA y URL.
4. Registrar el tag publicado y el enlace confirmado mediante `sdd.py note --fact` con evidencia. Como en `v1.9.0`, la observación queda después del commit etiquetado. Si se versiona, hacerlo en un commit separado de memoria, con push solo si también está autorizado. Mantener el tag y el commit de release en su SHA original.
