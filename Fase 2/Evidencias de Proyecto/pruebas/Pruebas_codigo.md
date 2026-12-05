# Pruebas de DentMatch: código y verificaciones

> Documento hermano: [Pruebas_postman.md](Pruebas_postman.md) (pruebas de la API con Postman).

Este documento describe todas las pruebas del proyecto: qué hace cada una, qué demuestra, quién la realizó y dónde está guardada. A medida que se agreguen funcionalidades al proyecto, se irán sumando nuevas pruebas y este documento se actualizará.

Las rutas de código que se mencionan (`tests/`, `postman/`, `scripts/`) están dentro de la carpeta `src/` del repositorio.

El proyecto tiene cuatro tipos de pruebas:

| Tipo | Qué es | Dónde está | Autor |
|---|---|---|---|
| Pruebas en video | Grabaciones del sistema funcionando | `Videos de Prueba/` y `Fase 1/Evidencias Grupales/` (en la raíz del repositorio) | Joaquín Rohland |
| Pruebas automáticas | Código que verifica solo que el backend se comporte bien | `tests/` | Benjamín Canales y Jorge Curiqueo |
| Pruebas de API con Postman | Colección de 120 peticiones que recorre la API como cada rol; se comprueba con un ejecutor en Python y se puede correr con Newman | `postman/` (ver [Pruebas_postman.md](Pruebas_postman.md)) | Benjamín Canales |
| Verificaciones manuales | Recorridos hechos en el navegador antes de cada entrega | (ver sección 3) | Benjamín Canales |

**Estado actual: 245 pruebas automáticas, todas pasan** (última ejecución completa: 05-12-2026, unos 3 minutos).

---

## 1. Pruebas en video

**Autor:** Joaquín Rohland

| Archivo | Ubicación | Qué muestra |
|---|---|---|
| `LoginRegistro.mp4` | `Videos de Prueba/` | Registro de usuarios e inicio de sesión |
| `2026-09-13 20-26-37.mp4` | `Fase 1/Evidencias Grupales/` | Grabación de la Fase 1 |

Ambos archivos son la misma grabación, guardada en dos carpetas. Los videos muestran el sistema desde el navegador y sirven como evidencia visual de su funcionamiento.

---

## 2. Pruebas automáticas

**Autores:** Benjamín Canales y Jorge Curiqueo

### Qué son y para qué sirven
Son 245 pruebas escritas en Python que ejecutan el backend como si fueran usuarios reales (registrarse, publicar una solicitud, postular, chatear, acordar una atención, reportar, etc.) y comprueban que la respuesta sea la correcta. Sirven para detectar errores al instante cada vez que se cambia el código, sin tener que probar todo a mano. Cada prueba revisa una regla: cuando la regla se comprueba con muchos ejemplos (por ejemplo, distintas formas de escribir un RUT), todos van en una misma prueba y, si falla, se muestran los ejemplos que fallaron.

El 05-12-2026 se depuró la suite: se pasó de 564 a 244 pruebas agrupando los ejemplos, uniendo escenarios parecidos y quitando las repetidas. Se midió antes y después que se ejecutan las mismas 4.950 líneas del código de `app/`.

### Cómo se ejecutan
Con el entorno virtual activado, desde la carpeta `src/`:

```bash
pip install -r requirements-dev.txt
pytest
```

Las pruebas usan una **base de datos temporal en memoria** (SQLite). **Nunca tocan la base de datos real de Supabase**: el archivo `conftest.py` lo garantiza y detiene todo si por error apuntara a la base real. Tampoco llaman a servicios externos: la IA (Gemini), la página oficial de certificados y el reloj se simulan, así que las pruebas son rápidas, gratuitas y repetibles.

### Resumen por fase

| Fase | Tema | Archivos | Pruebas |
|---|---|---|---|
| Fase 1 | Base del sistema: roles, solicitudes, postulaciones y requerimientos | `test_seguridad`, `test_admin`, `test_estudiante`, `test_flujo` | 4 + 2 + 7 + 20 = **33** |
| Fase 2 | Verificación de estudiantes y búsqueda con IA | `test_verificacion`, `test_verificacion_certificado`, `test_busqueda` | 13 + 11 + 23 = **47** |
| Fase 3 (Sprint 3) | Chat, moderación, panel de administración y pendientes | `test_chat`, `test_moderacion`, `test_admin_moderacion`, `test_pendientes_sprint3` | 10 + 14 + 9 + 9 = **42** |
| Fase 3 (cierre) | Atención acordada en el chat, inasistencias y strikes, bloqueo, privacidad de los datos, disponibilidad y matching, auditoría y términos | `test_citas`, `test_chat_bloqueo`, `test_privacidad`, `test_disponibilidad`, `test_auditoria`, `test_terminos` | 32 + 7 + 15 + 7 + 8 + 3 = **72** |
| Fase 3 (ajustes de diciembre) | Respuesta a la nota de la atención, reporte de publicaciones, lenguaje informal y tarjetas de la búsqueda | `test_datos_nota`, `test_publicaciones`, `test_moderacion_informal`, `test_tarjetas_cuando` | 15 + 13 + 6 + 7 = **41** |
| Fase 3 (seguridad) | Límite de intentos de inicio de sesión, modelo de datos exportado y funciones de pantalla | `test_limite_login`, `test_esquema`, `test_pantallas` | 7 + 1 + 2 = **10** |
| | | **Total** | **245** |

`tests/conftest.py` no tiene pruebas propias: prepara la base temporal y los usuarios de prueba (paciente y estudiante ya registrados con sesión iniciada). `tests/casos_prueba.json` guarda las consultas de ejemplo con el procedimiento esperado para evaluar la búsqueda.

---

### Fase 1: base del sistema (33 pruebas)

**`test_seguridad.py` (4): roles y datos privados**
- Sin iniciar sesión, la API rechaza el acceso (401).
- Cada rol solo accede a lo suyo: un paciente no puede usar las funciones del estudiante, y al revés (403).
- El registro público no permite crear administradores.
- Los administradores no son accesibles para otros roles.
- Nunca se muestra el correo ni el RUT de otra persona, solo el nombre abreviado (por ejemplo, "Camila Soto M.").

**`test_admin.py` (2): verificación de estudiantes**
- El administrador lista a los estudiantes en verificación (los pacientes no aparecen), cambia el estado de un estudiante a "Activo", rechaza un estado inválido (422) y no verifica a quien no es estudiante (404).
- El administrador ve, junto a la solicitud de un estudiante, sus datos y el estado de su certificado (fecha, tipo, revisión y motivo) para aceptar o rechazar.

**`test_estudiante.py` (7): requerimientos y ramos**
- Declarar y listar requerimientos, con su tutor y cantidad.
- Campos obligatorios y validaciones: el tutor es obligatorio, el área debe existir, la cantidad mínima es 1.
- Cada estudiante ve solo lo suyo y no puede modificar lo de otro (404).
- Registrar avance y pasar a "Completado" al alcanzar la cantidad requerida.
- Editar y cancelar; un requerimiento completado no se puede cancelar.
- Filtrar por estado.
- Ramos: crear, editar y eliminar, y validar el horario (la hora de término debe ser posterior a la de inicio).

**`test_flujo.py` (20): el recorrido completo del sistema**
- Solicitudes: el paciente publica, el estudiante la ve como caso; la comuna se toma del perfil si no se envía (o queda "sin especificar"); validaciones de descripción y área; cada paciente ve solo las suyas.
- Filtros de casos: por área, urgencia, comuna y texto; las urgentes aparecen primero.
- Postulaciones en ambos sentidos: el estudiante postula y el paciente acepta, o el paciente solicita y el estudiante acepta.
- Reglas: no se puede postular dos veces, no se responde la propia postulación, al aceptar una se rechazan las demás, y al rechazar o cancelar la solicitud vuelve a estar abierta.
- Cancelar una solicitud cancela sus postulaciones pendientes.
- Completar el tratamiento: la solicitud queda "Completada" y el requerimiento suma avance.
- Eliminar datos que ya no se usan: un requerimiento o una solicitud solo se eliminan si están cancelados.
- Resúmenes de cada portal, catálogos públicos y búsqueda de estudiantes con filtros y porcentaje de coincidencia.
- Compatibilidad con la tabla `solicitudes` del equipo: los estados guardados en la base respetan sus restricciones, y una solicitud creada por otra aplicación se puede gestionar normalmente.

---

### Fase 2: verificación de estudiantes y búsqueda con IA (47 pruebas)

**`test_verificacion.py` (13): RUT, registro y subida del certificado**
- RUT: se acepta con o sin puntos y guion, con dígito verificador K o 0, y se guarda en el formato **12.345.678-9**. Se rechazan los inválidos (dígito incorrecto, muy corto, letras, vacío) y los RUT de empresa (desde 50.000.000).
- Documento de extranjero (`EXT-…`) se acepta sin cambios.
- Duplicados: no se puede registrar dos veces el mismo RUT, ni siquiera si quedó guardado en otro formato (con puntos, con guion o solo dígitos).
- Un estudiante sin verificar puede ver casos pero no postular; un paciente no ve ni solicita estudiantes sin verificar, y los pacientes no pasan por la verificación.
- Subir certificado: pasa a "En verificación"; se aceptan PDF, PNG y JPG y se rechazan otros archivos; los pacientes no pueden subirlo.
- Rechazo con motivo y nueva subida; renovar el certificado no quita el acceso.
- Privacidad: solo el administrador puede descargar el certificado y nunca se expone al paciente.

**`test_verificacion_certificado.py` (11): verificación automática del certificado**
- Aprueba solo si todo coincide (RUT, nombre, "alumno regular", carrera Odontología y semestre vigente); rechaza con motivo si falla cualquiera de esos puntos.
- El nombre se compara sin importar tildes ni orden; si el nombre es distinto o los datos son ilegibles, pasa a **revisión manual**.
- Lectura del QR y de la página oficial de verificación; sin QR legible queda para revisión manual.
- Seguridad (SSRF): solo se acepta el dominio oficial de la universidad; se rechazan direcciones locales, dominios que lo imitan, rutas manipuladas y textos que no son URL. La dirección se reconstruye siempre con el dominio fijo.
- Flujo completo: certificado válido activa al estudiante; certificado de otra persona se rechaza.
- Vigencia: el certificado vence al final del semestre, con 7 días de gracia (se prueban varias fechas de emisión y los bordes de la gracia). La aprobación manual del administrador, sin certificado, no vence.

**`test_busqueda.py` (23): búsqueda semántica con IA y matching**
- Catálogo de tratamientos: el real es válido y se rechazan catálogos con errores.
- Coincidencia: mejor frase encontrada, umbral, niveles (alta, media, sin coincidencia) y qué le explica el sistema al paciente en cada caso.
- Urgencia: detecta señales de alarma (hinchazón con fiebre, pus, sangrado que no para, golpe, dolor insoportable) y **no** marca urgencia en consultas comunes.
- Puntaje de coincidencia: tratamiento (55 %), disponibilidad (25 %) y comuna (20 %), orden final y motivos de la coincidencia. El puntaje del tratamiento se lleva a una escala de 0 a 1 para que una coincidencia alta pueda llegar al 100 %.
- **Comuna por cercanía:** misma comuna 1,0; vecina 0,6; a dos comunas 0,3; más lejos 0; si falta el dato, el puntaje es neutro (0,8).
- Disponibilidad: interpretación del texto del paciente y puntaje.
- Resultados: solo estudiantes verificados con cupo en el área, ordenados por puntaje y paginados de a diez; solo los pacientes pueden consultar.
- Fallas y límites: si la API de IA falla responde 503 sin filtrar el texto; límite de consultas por minuto (también con reloj simulado).
- Opiniones: se guardan sin texto ni usuario; se validan; las estadísticas son solo para el administrador.
- Caché del índice de IA: se usa sin llamar a la API; en Vercel sin caché o con caché desactualizado falla con un mensaje claro y no intenta reconstruirse; un disco de solo lectura no rompe la búsqueda.

---

### Fase 3 (Sprint 3): chat, moderación y administración (42 pruebas)

**`test_chat.py` (10): chat entre paciente y estudiante**
- No hay chat hasta que la postulación se acepta.
- Conversación con mensajes no leídos y "visto".
- Solo los dos participantes acceden a la conversación; un estudiante sin verificar no escribe.
- Validaciones del mensaje (vacío o demasiado largo).
- Al cancelar el vínculo o completar el tratamiento, el chat queda en solo lectura y avisa cuándo se borrará.
- El historial se borra a los 30 días del cierre; una conversación abierta nunca se borra.
- El chat hace pocas consultas a la base de datos.

**`test_moderacion.py` (14): moderación del chat con IA (Épica 5)**
- Reglas locales: dejan pasar mensajes normales (incluidos términos clínicos como "extracción" o "sangrado"); detectan insultos, amenazas (con variantes como letras repetidas o separadas por puntos) e insinuaciones.
- Mensajes fuera de tema se avisan pero **no suman** advertencia.
- IA (Gemini simulada): se interpreta su respuesta; si no hay clave, está apagada o falla, el mensaje pasa (no se bloquea por error); se usa solo cuando las reglas no deciden.
- Un mensaje bloqueado no le llega a la otra persona y la otra persona recibe una sola vez el recordatorio de que puede reportar.
- **3 advertencias en 30 días banean la cuenta** y crean un reporte automático; las advertencias vencen a los 30 días.
- El baneo cancela postulaciones y atenciones, avisa a la contraparte y, si es un paciente, cierra sus solicitudes.
- Reporte manual: se habilita tras unos mensajes, el motivo es obligatorio.
- Estado del chat: el chat detenido se muestra aunque no tenga mensajes; un chat cerrado normalmente no dice que fue por moderación; los chats son solo de quienes participan.

**`test_admin_moderacion.py` (9): panel de administración**
- Solo el administrador entra a la moderación.
- Bandeja: los reportes automáticos van primero y el detalle trae la evidencia.
- Resumen de moderación.
- Decisiones: banear desde un reporte; suspensión (time-out) que exige días y se levanta sola, y que deja las advertencias en cero.
- Descartar un baneo automático reactiva la cuenta y avisa a ambas personas; descartar un reporte de persona no toca la cuenta.
- Un reporte ya resuelto no se resuelve dos veces.
- Listado de cuentas y levantamiento de sanciones.
- La página `/admin` se sirve y el administrador inicia sesión.

**`test_pendientes_sprint3.py` (9): archivado y edición de solicitudes**
- La descripción de la solicitud tiene un máximo de 500 caracteres.
- Se puede editar la clasificación de una solicitud abierta.
- Archivar deja el chat en solo lectura para las dos personas, sin cambiar la postulación ni las atenciones.
- Solo quien archivó puede reabrir; validaciones de archivar y reabrir.
- El chat archivado aparece en la lista aunque no tenga mensajes; el historial archivado se borra a los 30 días.
- Se puede reportar una conversación archivada.

---

### Fase 3 (cierre): atención en el chat, privacidad, disponibilidad y auditoría (72 pruebas)

**`test_citas.py` (32): atención acordada en el chat, inasistencias, strikes y avisos**
- Propuesta: solo el estudiante verificado propone (día, hora y lugar) sobre una postulación aceptada; el lugar es obligatorio; no se aceptan fechas pasadas ni a más de unos 4 meses; solo una atención activa a la vez; un tercero no la ve.
- Respuesta: solo el paciente acepta o rechaza; al aceptar queda por escrito en el chat; si rechaza, el estudiante puede proponer otra; una propuesta vencida ya no se acepta.
- Cancelaciones: si cancela el estudiante, el paciente recibe una disculpa y una sugerencia; si cancela el paciente con al menos una hora de anticipación no pasa nada; con menos de una hora se registra una inasistencia (y se le advierte antes de confirmar); no se cancela después de la hora.
- Inasistencias, con la misma regla para las dos partes: el estudiante informa que el paciente no asistió y el paciente informa que el estudiante no asistió (solo pasada la hora); el estudiante que cancela con menos de una hora también queda con inasistencia. Solo quien faltó puede dar su explicación, una sola vez (es opcional y exige un texto razonable), y la otra parte no la lee.
- Decisión del administrador: ve ambas versiones y decide si aplica un **strike**; descartar no cuenta; cada strike suma una advertencia en Cuentas y el tercero en 30 días banea la cuenta (los strikes de cada persona se cuentan por separado); al reactivar la cuenta los strikes anteriores dejan de contar; solo el administrador gestiona inasistencias.
- Cierre: marcar realizada solo después de la hora; completar el tratamiento deja la atención como realizada (si es futura, la cancela); cancelar la postulación cierra la atención y queda "Cancelada" o "Cancelada paciente" según quién cancele.
- La atención no agrega consultas a la base de datos al abrir la conversación.
- Avisos: quedan en el panel de la campanita hasta que la persona los borra; nadie borra los avisos de otra persona; borrar todos vacía el panel.

**`test_chat_bloqueo.py` (7): bloquear en el chat**
- Bloquear deja el chat en solo lectura y solo quien bloqueó puede desbloquear; validaciones de bloquear.
- Se puede reportar aunque el chat esté bloqueado.
- Quien recibe puede leer los mensajes que causaron un baneo; los mensajes fuera de tema no se muestran como inapropiados.
- Un caso con postulación pendiente indica si el estudiante puede responder.

**`test_privacidad.py` (15): protección de datos antes de usar la IA**
- Se ocultan RUT (en cualquier formato, comprobando el dígito verificador), teléfono, correo (también escrito "a la antigua"), usuario de redes, enlaces, nombres y apellidos, dirección, fecha de nacimiento, tarjetas, cuentas bancarias y patentes antes de enviar el texto a Gemini. Los apellidos escritos en minúscula después de una pista ("me atiende…") también se ocultan.
- No se ocultan de más: las palabras comunes, los números normales de una consulta y las frases del catálogo quedan igual, y el nombre no se come el resto de la frase.
- El texto que Gemini recibe en la búsqueda y en la moderación no lleva datos personales, pero la otra persona del chat recibe el mensaje original.
- La lista de nombres que usa el navegador para avisar mientras se escribe está al día con la del servidor.
- Los mensajes de coordinación (día, hora, lugar) no se mandan a la IA; con señales de riesgo, un reclamo o una insinuación sí se revisan.

**`test_disponibilidad.py` (7): disponibilidad y puntaje de coincidencia**
- Los turnos se leen de las horas escritas por el estudiante; los números que no son horas no se leen como horario.
- Explicación de por qué no coincide un horario (por ejemplo, tarde frente a mañanas) y motivo cuando sí coincide.
- La búsqueda y la lista de estudiantes muestran el desajuste al final de los motivos.
- Puntaje: con todo en orden se llega al 100; el orden de importancia es tratamiento, horario y comuna; la comuna resta menos mientras más cerca; un horario parcial resta menos que uno sin nada en común.

**`test_auditoria.py` (8): problemas corregidos en la auditoría del código**
- La búsqueda no muestra estudiantes baneados o en suspensión.
- El correo no distingue mayúsculas (registro, duplicados e inicio de sesión), también para cuentas antiguas.
- El registro valida sus campos en el servidor y no deja usuarios a medias.
- Las búsquedas de texto tratan `%` y `_` como caracteres normales.
- El vencimiento semestral se revisa solo para la persona que inicia sesión.

**`test_terminos.py` (3): términos de uso**
- No se crea la cuenta sin aceptar los términos; al aceptarlos queda constancia con la versión; rechazarlos tampoco crea la cuenta.
- Los otros errores del formulario se informan primero.
- La página de términos es pública y explica el uso de IA y los derechos de la persona.

---

### Fase 3 (ajustes de diciembre): nota de la atención, publicaciones y moderación (41 pruebas)

**`test_datos_nota.py` (15): respuesta a la nota de la atención**
- El paciente responde la nota solo si autoriza el envío; el estudiante la ve tal cual y el paciente sabe cuándo la vio. Sin nota no hay nada que responder y solo responde el paciente de esa conversación.
- Se rechazan datos de tarjetas o cuentas bancarias e insultos, tanto en la nota como en la respuesta.
- **La IA nunca recibe la nota ni la respuesta.**
- Borrado: el paciente puede borrar su respuesta (queda constancia sin el contenido) y se elimina sola si la atención se cancela, rechaza o retira, si se cancela la postulación o la solicitud, si se sanciona una cuenta o a los 30 días con el historial. Si el paciente bloquea el chat, el estudiante deja de verla.
- Al anular la solicitud, retirar la publicación o sancionar una cuenta, las atenciones propuestas o aceptadas quedan canceladas.
- Reporte de mal uso: lo puede hacer cualquiera de los dos sin mensajes previos, una sola vez; el administrador recibe una copia con los datos personales ocultos.

**`test_publicaciones.py` (13): reporte de publicaciones**
- Solo un estudiante verificado reporta, una vez, con un motivo válido, y el paciente no sabe quién lo reportó.
- El administrador decide: no hacer nada, advertencia (retirando o no la publicación), time-out (exige días) o baneo. La tercera advertencia banea la cuenta y al reactivarla vuelve limpia.
- Varios reportes de la misma publicación se cierran con una sola decisión y una sola sanción.
- Se guarda una copia de lo reportado aunque el paciente edite la publicación.
- El administrador ve todo lo publicado por pacientes y estudiantes, con filtros.

**`test_moderacion_informal.py` (6): lenguaje informal**
- La jerga sola se pide reescribir: no suma advertencias, no se guarda como evidencia y la otra persona no se entera.
- Si la jerga tiene tono de ataque, lo decide la IA (simulada).
- Los modismos normales y la coordinación de horarios pasan; una invitación personal sí se revisa.

**`test_tarjetas_cuando.py` (7): tarjetas de la búsqueda**
- Cada tratamiento del catálogo explica en 2 o 3 puntos cortos cuándo suele hacerse y la API los entrega en las tarjetas.
- El índice de la IA sigue siendo válido: cambiar esos puntos no obliga a reconstruirlo, cambiar una frase sí.

---

### Fase 3 (seguridad): inicio de sesión, modelo de datos y pantalla (10 pruebas)

**`test_limite_login.py` (7): límite de intentos**
- A la tercera contraseña errónea seguida se responde 429 y hay que esperar 30 segundos; durante la espera no entra ni la contraseña correcta, e insistir no la alarga.
- Pasada la espera vuelve a haber tres intentos; entrar bien o pasar 15 minutos sin errores reinicia la cuenta.
- Cambiar mayúsculas no salta el límite; cada correo se cuenta por separado y un correo sin cuenta responde igual (no revela cuáles existen).
- Los registros de más de un día se borran solos.
- El tiempo se simula, así que las pruebas no esperan de verdad.

**`test_esquema.py` (1): modelo de datos descargable**
- `Fase 2/Evidencias de Proyecto/modelo_datos/dentmatch_esquema.sql` está al día con los modelos, incluye todas las tablas con seguridad por filas activada y no contiene datos.

**`test_pantallas.py` (2): funciones de pantalla**
- Un nombre con comillas o etiquetas se muestra como texto y no puede ejecutar código en la página (XSS). Usa Node; si no está instalado, las pruebas se omiten.
- Lo que se cierra con la X (casos cancelados y chats cerrados) queda recordado en el navegador y puede volver a mostrarse.

---

### Relación con el Definition of Done
Las pruebas automáticas respaldan, entre otros, estos criterios del DoD: códigos HTTP correctos (201, 400, 401, 403, 404, 409, 422, 429, 503), separación de roles, no exposición de datos sensibles (correo, RUT y certificados), validación de campos obligatorios, estados de postulaciones, solicitudes y atenciones, y manejo de fallas de servicios externos.

---

## 3. Verificaciones manuales

Antes de cada entrega se hace un recorrido en el navegador contra un servidor local con base temporal, para comprobar lo que las pruebas automáticas no cubren (la pantalla y el JavaScript).

**Sprint 3**

| Qué se revisó | Resultado |
|---|---|
| Carga de todas las páginas (inicio, registro, ingreso, portales y `/admin`) y de sus archivos CSS/JS | Sin errores en la consola |
| Registro de estudiante con certificado adjunto (PDF), con el RUT formateándose al escribir | Correcto |
| Los tres roles (paciente, estudiante, administrador) inician sesión y ven su portal | Correcto |
| Panel de administración: Resumen, Reportes, Verificaciones y Cuentas | Correcto |
| Pantalla "Revisar solicitud": datos del estudiante junto al documento, con aprobar y rechazar | Correcto (el PDF se abre en pestaña nueva porque el visor del navegador integrado no lo muestra) |
| Revisión de mayúsculas/minúsculas en las rutas de archivos del frontend (Vercel distingue, Windows no) | Sin referencias con problema |
| Despliegue en Vercel con las variables de entorno configuradas | Confirmado por el equipo |

**Ejecución de los ajustes (05-12-2026)**

| Qué se revisó | Resultado |
|---|---|
| Suite completa de pruebas automáticas | 245 de 245 correctas |
| Colección de Postman (120 peticiones) contra un servidor local | 120 de 120 correctas |
| Pantalla de inicio de sesión tras tres contraseñas erróneas | El botón se bloquea y muestra la cuenta regresiva |

**Recorrido de cierre (30-11-2026)**

| Qué se revisó | Resultado |
|---|---|
| Suite completa de pruebas automáticas | 353 de 353 correctas |
| Páginas públicas (`/`, `/login`, `/registro`, `/terminos`, `/docs`) y de los tres roles | Responden bien |
| Portal del paciente, del estudiante y panel de administración con datos reales (una solicitud y una postulación): contadores, casos, postulaciones, reportes, cuentas e inasistencias | Correcto |
| Colección de Postman (85 peticiones) contra un servidor local | 85 de 85 correctas |

Los certificados usados para estas pruebas se probaron solo en una base temporal local y se eliminaron después.

---

## 4. Herramienta de apoyo

`scripts/crear_admin.py` crea un usuario administrador, porque el registro público no lo permite:

```bash
python -m scripts.crear_admin
```

---

## 5. Cómo agregar una prueba nueva
1. Crear o abrir un archivo `tests/test_<tema>.py`.
2. Escribir una función que empiece con `test_`.
3. Usar los usuarios de prueba listos de `conftest.py` pidiéndolos como parámetro (`paciente`, `estudiante`, `paciente2`, `estudiante2`, `client`).
4. Ejecutar `pytest` y confirmar que pasa.
5. Registrarla en este documento, en la fase que corresponda.
