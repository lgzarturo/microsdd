# Publicar MicroSDD v1.10.0

## Objetivo

Publicar en GitHub la versión estable `v1.10.0` de MicroSDD desde `main`. El commit funcional `768853d` ya contiene las mejoras solicitadas y precede al cambio de versión.

## Requisitos EARS y criterios de aceptación

- **AC-01 · Candidato de versión.** WHEN se apruebe esta spec, el implementador SHALL preparar `1.10.0` con `release prepare`, alinear changelog, versiones, lockfile, documentación y expectativas de prueba autorizadas. Los commits de release se mantienen separados del cambio funcional.
- **AC-02 · Verificación y cierre.** WHEN el candidato esté preparado, el líder SHALL obtener la suite completa verde mediante `check release-v1-10-0 --run` y el dictamen independiente vigente. El cierre queda registrado por el mecanismo del arnés con testigo e incorporado al commit que recibirá el tag.
- **AC-03 · Protección y publicación de main.** WHEN se autorice el push y el candidato local esté listo, el líder SHALL verificar la causa efectiva de la protección de `main` en `lgzarturo/microsdd`, retirar solo la que cubre esa rama y comprobar el estado resultante. El push de `main` se hace por avance rápido. La matriz existente de Ubuntu y Windows debe terminar verde para el SHA de release publicado en `main`.
- **AC-04 · Tag y release.** WHEN se confirme la CI de ese SHA, el líder SHALL etiquetar el commit de release con el tag anotado `v1.10.0`, publicar ese tag individualmente y crear el GitHub Release estable desde el tag existente con las notas de la sección `1.10.0` de `CHANGELOG.md`. Comprobar el SHA referenciado y el enlace del release.
- **AC-05 · Registro posterior.** WHEN el release esté confirmado en GitHub, el líder SHALL registrar una observación del tag y su enlace con el CLI del arnés, separada del contenido del tag publicado.

## Fuera de alcance

- Cambios funcionales, incluido el comportamiento pendiente del handoff de la tarea anterior.
- Cambios a otros flujos de CI, reglas de otras ramas, permisos de repositorio, perfiles, dependencias o actualización de tags existentes.

## Dudas abiertas

Ninguna para presentar el contrato. Si la protección efectiva no se puede retirar solo de `main`, exponer la regla y detener la operación remota antes de modificar políticas compartidas.
