# CESFAM Bellavista · Resumen del proyecto

**Estado al 14 de diciembre de 2026.** Se revisó el commit local `6bdabe9` de `5-Feature_riesgo_de_inasistencia`. Su contenido coincide con el de `origin/master` en `6069c49`.

## Objetivo y estado

El proyecto es un prototipo académico para gestionar citas de un CESFAM con datos ficticios. Permite registrar pacientes y citas, confirmar o cancelar horas, emitir recordatorios de prueba por WhatsApp, gestionar cupos y lista de espera, y calcular un indicador simulado de inasistencia.

**El panel y la API quedaron funcionando en el equipo local.** La base SQLite está íntegra y tiene las migraciones aplicadas. Los envíos por WhatsApp en este entorno requieren renovar el token de Meta, conectar el webhook a una URL HTTPS vigente y arrancar el proceso de recordatorios. El despliegue persistente sigue pendiente.

| Funcionalidad | Implementación al corte |
| --- | --- |
| **F1 · Agenda y panel** | Registro de pacientes y citas, filtros, contadores, paginación y consulta de estados. |
| **F2 · Confirmar y cancelar** | Simulación por consola y flujo por WhatsApp con texto o botones. El historial registra confirmaciones y cancelaciones hechas mediante botones. |
| **F3 · Recordatorios** | Generación a las 72 y 24 horas, cola e historial de entregas. Hay entregas previas con el emisor de prueba de Meta. |
| **F4 · Cupos y lista de espera** | Cancelaciones, lista por especialidad, reasignación manual e historial. Falta el aviso administrativo al liberar un cupo. |
| **F5 · Riesgo de inasistencia** | Asistencia e inasistencia, indicador por paciente y evaluación sintética reproducible. Falta guardar el valor calculado, la fecha y la versión del modelo. |

## Evolución del trabajo

| Fecha | Hito | Referencia |
| --- | --- | --- |
| 12–18 oct. | Inicio del repositorio y primera versión funcional con SQLite y scripts de consola para registrar y consultar citas. Se etiquetó retrospectivamente como `v0.1.0` para la Sumativa 1. | `5a06d78`, `21a560f`, etiqueta `v0.1.0` |
| 4–5 nov. | Vinculación de la base, revisión de duplicados, primera versión administrativa en Streamlit, registro de pacientes y citas, control de horarios ocupados y simulación de respuestas. | `348e0a5`, `09ed653`, `70259f6`, `7ddc1f9` |
| 10–12 nov. | Organización del repositorio, documentación, primeras pruebas automatizadas, integración continua y creación reproducible de la base con datos ficticios. | `be4ff36`, `857d2d8`, `a331071` |
| 17–22 nov. | Integración inicial con WhatsApp, webhook y recordatorios, botones por cita, filtros de agenda, configuración local y publicación de `v0.2.0` para instalación local. | `3686190`, `71dd9f4`, `5b6855a`, `eb40000`, etiqueta `v0.2.0` |
| 25 nov.–2 dic. | Refuerzo del flujo de ramas, rediseño del panel con FastAPI, HTML y CSS, primera implementación de cupos y riesgo, y compatibilidad con variantes de nombres de ramas `feature`. | `9c6bd29`, `65fb3d6`, `13e158b`, PR #16 y #17 |
| 3–5 dic. | Cancelaciones vinculadas a la lista de espera, registro de asistencias e inasistencias, cálculo automático del riesgo y actualización del orden de citas y pacientes. | `1d55ae1`, `20744e3`, `6bdabe9`, PR #19 |
| 14 dic. | Integración de F5 y ordenamiento en `beta` y `master`. Arranque local del panel y la API. Verificación de la base, las pruebas y el estado del acceso a Meta. | PR #20 (`f3513d2`), PR #21 (`6069c49`) |

Las etiquetas publicadas son `v0.1.0` y `v0.2.0`. La integración del 14 de diciembre quedó en `master`.

## Funcionalidades implementadas

### F1 · Agenda y administración

- El panel web usa FastAPI, plantillas Jinja2, HTML y CSS. Tiene acceso por contraseña, sesión y protección CSRF para formularios. Incluye pantallas para agenda, pacientes, nueva cita, cupos, riesgo y configuración. [Panel web](panel_web.py) · [Plantillas](web_panel/templates)
- El personal puede registrar pacientes ficticios, gestionar su consentimiento para WhatsApp y crear citas asociadas a un profesional y una especialidad. El registro rechaza horarios pasados y cruces de horario del profesional o del paciente. [Registro de agenda](agenda_registro.py) · [Panel web](panel_web.py)
- La agenda combina filtros por fecha, profesional y estado. **Limpiar filtros** vuelve a la vista completa y **Actualizar agenda** conserva la selección. La interfaz distingue el total registrado de las coincidencias y pagina de 10 en 10. [Consultas de agenda](agenda_consultas.py) · [Vista de agenda](web_panel/templates/agenda.html)
- Las citas del panel se ordenan por fecha y hora descendentes. La pantalla **Pacientes** muestra primero los últimos registros y presenta su fecha de alta. [Panel web](panel_web.py) · [Vista de pacientes](web_panel/templates/pacientes.html)

### F2 · Confirmaciones y cancelaciones

- La simulación por consola recibe una respuesta y registra el resultado en SQLite. Se comprueba que la cita sea futura, pertenezca al paciente y admita el cambio de estado. [Simulación](simular_respuesta.py) · [Servicio de citas](citas_servicio.py)
- El webhook de WhatsApp verifica la firma, evita procesar dos veces el mismo mensaje y conserva el historial de respuestas. Admite `CONFIRMAR`, `CANCELAR` y las opciones numéricas `1` y `2`. Cuando hay varias citas activas, la opción numérica necesita contexto. [Webhook](whatsapp_api.py) · [Servicio de WhatsApp](whatsapp_servicio.py)
- Los botones **Confirmar** y **Cancelar** vinculan mediante una firma cada acción con el envío, el paciente y la cita. Esto permite responder desde el propio recordatorio incluso si el paciente tiene más de una cita activa. La plantilla usada para las pruebas es `recordatorio_cita_botones_demo` (`es_CL`). [Botones](whatsapp_botones.py) · [Plantilla](database/plantilla_recordatorio_botones.json)

### F3 · Recordatorios y seguimiento

- Un proceso independiente genera y envía recordatorios de **72 y 24 horas** para citas activas. La cola evita duplicados, controla reintentos y vuelve a verificar el estado de la cita, el consentimiento y el destinatario autorizado antes del envío. [Proceso de recordatorios](recordatorios.py)
- Las citas se interpretan en la zona horaria `America/Santiago` y los eventos se registran en UTC. El panel permite consultar entradas, envíos y estados reportados por Meta, como enviado, entregado, leído o fallido. [Tiempos](tiempos.py) · [Configuración del panel](web_panel/templates/configuracion.html) · [Guía de WhatsApp](WHATSAPP.md)
- Los envíos y los botones vienen desactivados en `.env.example`. En el entorno local revisado estaban configurados y habilitados para el emisor de prueba de Meta y sus destinatarios autorizados. [Configuración de WhatsApp](whatsapp_config.py) · [Plantilla de entorno](.env.example)

### F4 · Cupos liberados y lista de espera

- La vista de cancelaciones incluye citas pasadas. La sección **Cupos liberados** muestra los horarios futuros de citas canceladas que siguen disponibles para asignación. [Servicio de cupos](cupos_servicio.py) · [Vista de cupos](web_panel/templates/cupos.html)
- Las cancelaciones y las inasistencias registradas pueden incorporar al paciente a la lista de espera de su especialidad. También existe ingreso manual con prioridad. Se conserva una entrada pendiente por paciente y especialidad. [Servicio de cupos](cupos_servicio.py) · [Migración del panel](migrar_panel.py)
- El personal puede reutilizar un cupo con un paciente en espera de la misma especialidad o elegir otra fecha, hora y profesional mediante **Asignar nueva hora**. La cita se crea al confirmar, con el responsable registrado en el historial. La transacción impide que dos operadores asignen simultáneamente el mismo cupo. [Servicio de cupos](cupos_servicio.py) · [Pruebas del panel](tests/test_panel_web.py)

### F5 · Asistencia e indicador simulado

- En citas pasadas elegibles se puede registrar **Asistencia** o **Inasistencia**. Cada cita admite un solo resultado. El indicador se calcula con hasta las cinco citas pasadas más recientes del paciente con resultado registrado. Si todavía no hay resultados, el panel muestra **Sin historial**. [Servicio de citas](citas_servicio.py) · [Consultas de agenda](agenda_consultas.py) · [Panel web](panel_web.py)
- El modelo `sintetico-v2` estima el riesgo según la cantidad de citas y de faltas del historial. Los niveles son **Bajo** por debajo de 33 %, **Medio** desde 33 % hasta menos de 66 % y **Alto** desde 66 %. Los niveles medio y alto generan avisos en **Pacientes** con acceso al detalle de las citas usadas. El indicador se calcula al consultar el panel. [Modelo](riesgo_simulado.py) · [Vista de riesgo](web_panel/templates/riesgo.html)
- Se usaron conjuntos independientes de 2.000 pacientes ficticios para entrenamiento, 500 para validación y 300 para la prueba final, con semillas 42, 43 y 44. El generador asigna a cada paciente uno de dos perfiles simulados, con probabilidades de inasistencia de 4 % u 80 %. La prueba final incluyó 69 inasistencias y 231 asistencias. Todas las métricas corresponden a esta simulación académica. [Protocolo y resultados](README.md#evaluación-del-indicador-simulado)

| Conjunto | Exactitud | Inasistencias detectadas (recall) |
| --- | ---: | ---: |
| Validación (500 casos) | 90,2 % | 87,0 % |
| Prueba final (300 casos) | 87,7 % (263 de 300) | 82,6 % (57 de 69) |
| Objetivo de la prueba final | Al menos 80 % | Al menos 70 % |

La prueba final superó ambos objetivos. Hubo 57 verdaderos positivos, 206 verdaderos negativos, 25 falsos positivos y 12 falsos negativos. Para la clase inasistencia, la precisión fue de 69,5 % y el F1 de 75,5 %. El 14 de diciembre se reprodujeron estos resultados con `python -m riesgo_simulado`.

## Base de datos, instalación y verificación

- `crear_base.py` inicializa SQLite con el esquema y los datos de demostración. Conserva la base si ya existe. Para bases existentes, `migrar_panel.py` y `migrar_whatsapp.py` respaldan el archivo en `backups/` antes de aplicar los cambios. [Inicializador](crear_base.py) · [Esquema](database/schema.sql) · [Datos de demostración](database/seed_demo.sql)
- La instalación usa Python 3.12 y `.env.example` como plantilla de configuración. El panel FastAPI, la API de WhatsApp y el proceso de recordatorios comparten la misma SQLite. La configuración y las credenciales se guardan en el `.env` local, excluido de Git. [Instalación del panel](README.md#instalación-y-ejecución-local) · [Configuración de WhatsApp](WHATSAPP.md)
- GitHub Actions ejecuta Ruff, pytest y la verificación de compilación. El flujo definido es `feature → beta → master`. Para promover cambios a `master`, CI comprueba que el commit de origen de `beta` haya pasado sus verificaciones. [Configuración de CI](.github/workflows/ci.yml)
- Las pruebas cubren la creación y migración de bases, el acceso al panel, los filtros, la gestión de citas, los conflictos de reasignación, la asistencia, el indicador de riesgo, el webhook y la cola de WhatsApp. Usan bases temporales y solicitudes HTTP simuladas para Meta. [Pruebas automatizadas](tests)
- La ejecución completa de `python -m pytest -q` terminó con **84 pruebas aprobadas** y un aviso de deprecación de Starlette sobre `httpx` en `TestClient`. Ruff y la compilación de los módulos Python de la raíz también finalizaron correctamente.

### Verificación operativa del 14 de diciembre

| Componente | Resultado |
| --- | --- |
| Panel local | Inicio de sesión correcto. Respondieron las vistas de agenda, pacientes, nueva cita, cupos, riesgo y configuración. |
| API local de WhatsApp | `/health` devolvió `ok` y `/webhooks/whatsapp` devolvió el desafío de verificación esperado en local. |
| SQLite | `PRAGMA quick_check` devolvió `ok`. Están aplicadas las migraciones `panel_web_v4` y `whatsapp_v1`. Había 9 pacientes y 28 citas, todas con fecha pasada. |
| Historial de WhatsApp | La base registra 29 envíos entregados. Entre ellos hay 9 recordatorios con botones entregados, 2 de 72 h y 7 de 24 h. También hay 7 confirmaciones y 3 cancelaciones recibidas mediante botones. El manual local documenta la aprobación de la plantilla. |
| Acceso actual a Meta | Una consulta de lectura con el token configurado devolvió HTTP `401`, código `190` y subcódigo `463`, correspondiente a un token vencido. La prueba del 14 de diciembre se limitó al arranque local y a esa consulta. El túnel y el proceso de recordatorios quedan por arrancar. |

## Cómo retomar la demostración

Para abrir el panel que quedó iniciado en este equipo, entra a [la agenda local](http://127.0.0.1:8501/) con la contraseña configurada en `CESFAM_PANEL_PASSWORD`. Si los procesos se detuvieron, abre una terminal PowerShell para cada comando desde la raíz del repositorio.

```powershell
.\.venv\Scripts\python.exe -m uvicorn panel_web:app --host 127.0.0.1 --port 8501
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn whatsapp_api:app --host 127.0.0.1 --port 8000 --no-access-log
```

1. Genera un token nuevo en la configuración de la API de WhatsApp en Meta y actualiza `WA_ACCESS_TOKEN` en `.env`. [Guía de Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started)
2. Con la API local encendida, abre el túnel con `cloudflared tunnel --url http://127.0.0.1:8000`. En Meta registra la URL HTTPS nueva seguida de `/webhooks/whatsapp`, verifica con el `WA_VERIFY_TOKEN` configurado y comprueba que el evento `messages` esté suscrito. [Configuración del webhook](WHATSAPP.md#4-levantar-api-y-conectar-el-webhook)
3. Arranca el proceso de recordatorios con `.\.venv\Scripts\python.exe recordatorios.py` y mantenlo activo durante la demo.
4. Crea citas futuras para un paciente ficticio con consentimiento y con el teléfono de prueba autorizado. Para observar un recordatorio nuevo, crea la cita antes de que venza el plazo de 72 o 24 horas que se quiere probar. Para comprobar la asociación de los botones, usa dos citas activas y verifica que cada acción cambie únicamente la cita correspondiente. Guarda evidencia del mensaje, el cambio de estado en la agenda y el acuse en **Configuración → Envíos de WhatsApp**. [Prueba de recordatorios y botones](WHATSAPP.md#6-recordatorios-y-estados)

## Pendientes para la entrega

La guía de continuidad fija la **Sumativa 3 para el 15 de diciembre de 2026** y pide F1–F5 desplegadas con pruebas unitarias, de integración y de aceptación. [Guía de continuidad](../../Base%20de%20datos/GUIA_CONTINUIDAD_CESFAM.md#2-fechas-y-entregables)

| Pendiente | Resultado esperado |
| --- | --- |
| Recuperar la operación de WhatsApp y repetir la prueba de aceptación. | Token vigente y trazabilidad en la versión integrada desde el recordatorio hasta la respuesta del teléfono, el cambio en la agenda y el acuse. |
| Verificar el despliegue persistente. | Panel, webhook HTTPS estable y proceso de recordatorios en un entorno hospedado con SQLite persistente. Comprobar que la base y los procesos se recuperan después de reiniciar. El túnel temporal se usa para la demo local. [Guía de despliegue](WHATSAPP.md#7-despliegue-y-número-propio-pendientes-externos) |
| Cerrar la alerta administrativa de F4 (HU-06). | Mostrar un aviso en el panel vinculado a la cancelación que liberó el cupo. Actualmente el cupo se puede consultar y reasignar desde **Cupos y lista de espera**. [HU-06](../../Base%20de%20datos/HISTORIAS_USUARIO.md#hu-06--reasignar-manualmente-un-cupo-f4) |
| Cerrar la persistencia del indicador de F5 (HU-07). | Guardar la probabilidad, su fecha de cálculo y la versión del modelo. Actualmente el panel calcula el indicador al consultar **Pacientes** o **Riesgo de inasistencia**. [HU-07](../../Base%20de%20datos/HISTORIAS_USUARIO.md#hu-07--consultar-riesgo-simulado-de-inasistencia-f5) |

Los ensayos de WhatsApp se mantienen en el emisor de prueba de Meta. Un número propio queda como una evaluación posterior. La integración con la agenda real del CESFAM y el uso de datos reales quedan fuera del alcance académico.

## Documentación de referencia

- Instalación, evaluación del indicador y flujo Git. [README](README.md) · [Changelog](CHANGELOG.md)
- Configuración del webhook, plantillas y flujo de recordatorios. [Guía de WhatsApp](WHATSAPP.md)
- Historias de usuario, entregas y registro de pruebas previas, en la carpeta local `Base de datos`. [Historias de usuario](../../Base%20de%20datos/HISTORIAS_USUARIO.md) · [Guía de continuidad](../../Base%20de%20datos/GUIA_CONTINUIDAD_CESFAM.md) · [Reinicio y pruebas](../../Base%20de%20datos/REINICIO_Y_PRUEBAS_CESFAM.md)
