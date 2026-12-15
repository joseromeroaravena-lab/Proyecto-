# Changelog

Historial de versiones del prototipo académico CESFAM Bellavista.

## [1.0.0] — 2026-12-15

Versión final del prototipo con datos ficticios. Reúne el panel FastAPI y los
flujos de agenda, confirmación y cancelación, recordatorios, cupos e indicador
simulado. [Instalación y uso](README.md)

### Agenda y administración (F1)

- Panel web en FastAPI con plantillas Jinja2, HTML y CSS como punto de entrada
  principal. El acceso usa una contraseña administrativa, sesiones y protección
  CSRF en los formularios.
- Registro de pacientes ficticios y su consentimiento de WhatsApp. Creación de
  citas por paciente, profesional y especialidad, con validación de horarios
  pasados y cruces de agenda del profesional o del paciente.
- Filtros combinables por fecha, profesional y estado. **Actualizar agenda**
  conserva la selección y **Limpiar filtros** restaura la vista completa. Se
  muestran el total registrado y las coincidencias, con paginación de 10 citas.
- Citas ordenadas por fecha y hora descendentes. En **Pacientes**, las altas
  más recientes aparecen primero con su fecha de registro.

### WhatsApp y recordatorios (F2 y F3)

- Confirmaciones y cancelaciones por texto o botones, con verificación de la
  firma del webhook, deduplicación e historial de respuestas. Los botones
  identifican de forma firmada el envío, el paciente, la cita y la acción.
- Proceso independiente para los recordatorios de 72 y 24 horas. La cola evita
  duplicados, controla reintentos y verifica que la cita siga activa, que
  exista consentimiento y que el destinatario esté autorizado.
- Historial de envíos y de estados reportados por Meta en **Configuración**.
  Las citas se interpretan en `America/Santiago` y los eventos se guardan en UTC.
- La plantilla de prueba `recordatorio_cita_botones_demo` (`es_CL`) se usó en
  el teléfono autorizado. El historial revisado registra 9 recordatorios con
  botones entregados, 7 confirmaciones y 3 cancelaciones procesadas mediante
  botones. Se conserva la opción de responder por texto y la simulación por
  consola.

### Cupos liberados y lista de espera (F4)

- Consulta de citas canceladas y cupos futuros disponibles. Las cancelaciones
  y las inasistencias generan entradas elegibles en la lista de espera de la
  especialidad. El panel admite ingreso manual con prioridad y conserva una
  entrada pendiente por paciente y especialidad.
- Reasignación manual de un cupo a otro paciente elegible de la misma
  especialidad o asignación de una nueva hora desde la lista. La operación
  registra la cita, el responsable y la fecha. La transacción evita duplicar
  la asignación del mismo cupo.

### Asistencia e indicador simulado (F5)

- Registro de asistencia o inasistencia en citas pasadas elegibles, con un
  resultado por cita. El indicador se calcula al consultar el panel con hasta
  cinco resultados recientes del paciente. Sin resultados, muestra **Sin
  historial**.
- Niveles bajo, medio y alto, con avisos para niveles medio y alto y enlace
  al historial utilizado. El indicador se identifica como simulado.
- Evaluación reproducible de `sintetico-v2` con pacientes ficticios separados
  para entrenamiento, validación y prueba. En la prueba de 300 casos, la
  exactitud fue **87,7 %** y se detectaron **57 de 69 inasistencias (82,6 %)**.
  [Protocolo y métricas](README.md#evaluación-del-indicador-simulado)

### Base de datos, pruebas e integración continua

- SQLite inicializable con esquema y datos ficticios. Las bases existentes se
  conservan y las migraciones del panel y de WhatsApp incluyen respaldo antes
  de los cambios.
- GitHub Actions ejecuta Ruff, pytest y verificación de compilación con
  Python 3.12. La promoción a `master` pasa por `beta` y exige CI aprobado para
  el commit que se va a integrar.
- La verificación local completó **84 pruebas**, Ruff y la compilación de
  módulos. El 14 de diciembre se verificaron la integridad de SQLite, el
  inicio de sesión y las vistas del panel, y la respuesta de la API local de
  WhatsApp.

### Pendientes de operación y aceptación

- En la revisión del 14 de diciembre, Meta devolvió el error `190/463` por
  vencimiento del token. Para repetir la prueba en el teléfono, actualizar
  `WA_ACCESS_TOKEN`, reconectar el webhook por HTTPS, iniciar el proceso de
  recordatorios y usar citas futuras de demostración.
- Verificar un despliegue con webhook HTTPS estable, proceso de recordatorios
  activo y SQLite persistente después de reiniciar.
- F4 requiere un aviso administrativo al liberarse un cupo. Los cupos
  elegibles ya aparecen en la sección **Cupos y lista de espera**.
- F5 requiere guardar la probabilidad, la fecha de cálculo y la versión del
  modelo. Actualmente se calcula al consultar el panel.

## [0.2.0] — 2026-11-22

Estado histórico de la versión para instalación local, con el panel
administrativo en Streamlit. La sección de `1.0.0` recoge las funciones y
validaciones incorporadas desde entonces.

### Instalación local

- Plantilla `.env.example` con las variables vacías. Para abrir el panel, copiar
  la plantilla a `.env` y definir `CESFAM_PANEL_PASSWORD`.
- El panel usa `chatbot.db` cuando `CESFAM_DB_PATH` queda vacía. Los envíos de
  WhatsApp permanecen desactivados en la configuración inicial.

### Filtros de agenda

- Filtros combinables por fecha, profesional y estado, con opción Limpiar filtros.
- Actualizar agenda conserva la selección y muestra los estados vigentes, con
  contadores de citas encontradas y citas registradas.
- La fecha incluye todo el día. Las opciones de profesional incluyen registros
  históricos e inactivos presentes en las citas.
- Pruebas de consulta e interfaz para los filtros, los casos sin coincidencias
  y la actualización de estados en el panel con acceso administrativo.

### Botones por cita

- Nuevo modo opcional de plantilla con Confirmar/Cancelar, tres variables de cuerpo
  y vínculo firmado de cada botón con envío, paciente, cita y acción.
- Soporte de respuestas de plantilla e interactivas; protección ante botones
  alterados, ajenos o de citas pasadas, y acuses con profesional/fecha/hora.
- Compatibilidad con la plantilla anterior y comandos de texto. No se selecciona
  automáticamente una cita si una respuesta numérica es ambigua.
- La plantilla se envió a Meta el 18/11/2026 y quedó en estado `PENDING` en esa
  revisión. La prueba con botones en el teléfono quedaba pendiente en ese corte.

### Integración de WhatsApp para pruebas locales

- Webhook firmado, respuestas idempotentes y worker de recordatorios implementados.
- Migración con respaldo, acceso al panel y consulta de actividad.
- Envíos apagados por defecto; solo se permite el emisor de prueba de Meta.
- Instrucciones para configurar Meta y probar la integración. El despliegue
  seguía pendiente. [Guía de WhatsApp](WHATSAPP.md)

### Incorporado

- **F1 — Agenda y panel:** existe una interfaz administrativa en Streamlit para
  consultar citas y sus estados, registrar pacientes ficticios y crear citas
  asociando paciente, profesional y especialidad. Se rechazan fechas pasadas y
  horarios ocupados para el mismo profesional.
- **F2 — Simulación de respuesta:** `simular_respuesta.py` permite elegir
  confirmar o cancelar e ingresar una cita. La operación actualiza el estado
  si la cita futura pertenece al paciente indicado y está en un estado
  elegible, y registra la respuesta en `appointment_responses`.
- **Pruebas iniciales:** se agregaron pruebas automatizadas para una
  confirmación y para rechazar una respuesta de un paciente distinto, usando
  una base de datos temporal.
- **Base reproducible:** `crear_base.py` genera una SQLite completa a partir de
  `database/schema.sql` y `database/seed_demo.sql`. Incluye catálogos, pacientes
  y citas ficticias relativas a la fecha de instalación; conserva cualquier
  base existente y valida integridad y claves foráneas.
- **Pruebas del inicializador:** se comprueba la creación completa, la
  conservación de una base existente y la limpieza si el esquema falla.
- **Integración continua:** GitHub Actions ejecuta lint, pruebas y verificación
  de compilación con Python 3.12 en pull requests y pushes a `beta`, `main` o
  `master`.
- **Documentación y configuración:** se agregaron README, reglas `.gitignore`
  y manifiestos de dependencias para ejecución y desarrollo.

### Pendientes en el corte de 0.2.0

- **F1:** filtros implementados y cubiertos por pruebas de consulta e interfaz.
  Queda revisar visualmente el resultado y completar la aceptación de la función.
- **F2:** el flujo con botones está verificado con HTTP simulado. Falta
  comprobar el nuevo modo en un teléfono autorizado.
- **F3:** generación local de recordatorios de 72 y 24 horas, prevención de
  duplicados, control de zona horaria y registro de intentos. Queda pendiente
  validar la entrega con la nueva plantilla.
- **Despliegue:** no se ha desplegado la aplicación. La evaluación está en
  WHATSAPP.md; falta comprobar un entorno gratuito con persistencia y worker.

### Fuera del alcance implementado en 0.2.0

- **F4 — Reasignación manual:** alerta administrativa al liberarse una cita,
  selección manual desde la lista de espera, reserva transaccional e historial
  de la reasignación. La existencia de tablas `waitlist` u `offers` no acredita
  esta funcionalidad; no se debe implementar una reasignación automática como
  sustituto.
- **F5 — Riesgo simulado:** entrenamiento con datos sintéticos, cálculo y
  almacenamiento de indicadores con fecha y versión del modelo, visualización
  claramente simulada y documentación de evaluación.
- **Pruebas completas:** faltan pruebas de integración y aceptación del panel,
  además de casos para los flujos y errores pendientes.

## [0.1.0] — 2026-10-27

Primera versión correspondiente a la Sumativa 1, etiquetada retrospectivamente
sobre el commit `21a560f` del 18/10/2026.

### Incorporado

- Conexión inicial entre Python y una base SQLite local.
- Script para registrar una cita ficticia.
- Scripts de consola para consultar pacientes y citas.
- Primera base de demostración utilizada durante el desarrollo inicial de F1.

Esta versión todavía no incluía el panel Streamlit, la simulación de respuestas,
las pruebas automatizadas ni la integración continua.

## Alcance y seguridad

- El proyecto es un prototipo académico y no una integración con sistemas
  reales del CESFAM.
- Usar exclusivamente datos ficticios o sintéticos; no publicar información
  personal, clínica, secretos ni credenciales.
- Una versión anterior de `Chatbot_/chatbot.db` permanece en el historial de
  Git aunque el archivo actual esté ignorado; revisar ese historial antes de
  publicar o desplegar el repositorio.
- F4 requiere una decisión administrativa manual. No se ofrece reagendamiento
  desde el chatbot ni reasignación automática.

## Referencias

- Instalación, ejecución, CI y despliegue previsto. [README](README.md)
- Configuración de Meta, plantillas, webhook y recordatorios. [WHATSAPP.md](WHATSAPP.md)

La guía de continuidad, las historias de usuario y los documentos de
planificación se conservan fuera del repositorio y no se enlazan desde GitHub.

[1.0.0]: https://github.com/joseromeroaravena-lab/Proyecto-/tree/v1.0.0
[0.2.0]: https://github.com/joseromeroaravena-lab/Proyecto-/tree/v0.2.0
[0.1.0]: https://github.com/joseromeroaravena-lab/Proyecto-/releases/tag/v0.1.0
