# CESFAM Bellavista · Agenda y chatbot de citas

Prototipo académico para gestionar citas con datos ficticios. La versión final
`v1.0.0`, con fecha 15 de diciembre de 2026, reúne el panel de agenda en FastAPI,
el flujo de prueba de WhatsApp, la reasignación manual de cupos y el indicador
simulado de inasistencia. [Cambios de la versión](CHANGELOG.md#100--2026-12-15)

## Funcionalidades

| Función | Qué permite hacer |
| --- | --- |
| **F1 · Agenda** | Registrar pacientes ficticios, gestionar su consentimiento y crear citas por profesional y especialidad. Filtrar por fecha, profesional y estado. |
| **F2 · Confirmar y cancelar** | Responder en WhatsApp por texto o con los botones **Confirmar** y **Cancelar**. Cada botón identifica una cita y el webhook registra el resultado. También hay una simulación por consola. |
| **F3 · Recordatorios** | Programar recordatorios de 72 y 24 horas para citas activas, controlar duplicados y reintentos, y consultar respuestas, envíos y estados de entrega en el panel. |
| **F4 · Cupos y lista de espera** | Consultar cancelaciones y cupos futuros disponibles. Reasignar un horario a un paciente de la lista de espera de la misma especialidad o asignarle una nueva hora, con registro del responsable. |
| **F5 · Riesgo de inasistencia** | Registrar **Asistencia** o **Inasistencia** en citas pasadas. Consultar un indicador calculado con hasta cinco resultados recientes, con avisos de riesgo medio y alto y acceso a las citas que sustentan el cálculo. |

La agenda muestra las citas más recientes primero, pagina los resultados y
distingue el total registrado de las coincidencias. **Actualizar agenda**
conserva los filtros y **Limpiar filtros** vuelve a la vista completa. En
**Pacientes**, los últimos registros aparecen primero con su fecha de alta.

Las cancelaciones y las inasistencias pueden incorporar pacientes a la lista
de espera. La lista conserva una entrada pendiente por paciente y especialidad.
**Citas canceladas** incluye registros históricos y **Cupos liberados** muestra
los horarios futuros que se pueden reasignar.

## Estado de la versión

En la verificación del 14 de diciembre se iniciaron el panel y la API en local,
se comprobó el acceso al panel y SQLite pasó el control de integridad.
El historial de WhatsApp registra entregas de recordatorios de 72 y 24 horas
con botones y respuestas procesadas desde el teléfono de prueba. La plantilla
utilizada fue `recordatorio_cita_botones_demo` en `es_CL`.

Para repetir la demostración en el entorno verificado, hay que renovar el token
de Meta, que devolvió el error `190/463`, reconectar el webhook e iniciar el
proceso de recordatorios. Quedan pendientes el despliegue persistente, el aviso
administrativo al liberarse un cupo (F4) y guardar el valor del indicador con
su fecha de cálculo y versión (F5). Actualmente el riesgo se calcula al abrir
las vistas de **Pacientes** o **Riesgo de inasistencia**.

## Requisitos

- Python 3.12
- pip

## Instalación y ejecución local

Ejecuta estos comandos en PowerShell desde la raíz del repositorio.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe crear_base.py
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Abre `.env` y establece una contraseña en `CESFAM_PANEL_PASSWORD`. Deja
`CESFAM_DB_PATH` vacía para usar el archivo `chatbot.db` de la raíz. Si usas
otra ubicación, indica la misma ruta absoluta en `CESFAM_DB_PATH` y en
`crear_base.py --ruta` al crear la base.

```powershell
.\.venv\Scripts\python.exe migrar_panel.py
.\.venv\Scripts\python.exe -m uvicorn panel_web:app --host 127.0.0.1 --port 8501
```

Abre [el panel local](http://127.0.0.1:8501/) e ingresa con la contraseña
configurada. En bases antiguas, `migrar_panel.py` crea un respaldo en
`backups/` antes de actualizar el esquema del panel. Si la base antigua
requiere la migración de WhatsApp, ejecuta `migrar_whatsapp.py` antes de
levantar los procesos. El inicializador aplica ambas migraciones en bases nuevas.

`crear_base.py` genera el esquema y datos de demostración con fechas relativas
al día de instalación. Si la base ya existe, la conserva. Los scripts de
consulta se ejecutan desde la raíz.

```powershell
.\.venv\Scripts\python.exe conexion.py
.\.venv\Scripts\python.exe ver_pacientes.py
.\.venv\Scripts\python.exe ver_citas.py
```

Usa datos ficticios y guarda las credenciales de prueba en `.env`. Git ignora
`.env`, `chatbot.db` y los respaldos locales.

## Demostración con WhatsApp

La API, el panel y el proceso de recordatorios comparten SQLite. Los envíos
vienen desactivados en `.env.example` y, al habilitarlos, quedan limitados
al emisor de prueba de Meta y a destinatarios autorizados.

1. Configura un `WA_ACCESS_TOKEN` vigente en `.env` y confirma la plantilla
   aprobada, el idioma y el destinatario autorizado.
2. Inicia la API en otra terminal y conecta su webhook a una URL HTTPS de
   prueba. En Meta, registra esa URL con el sufijo `/webhooks/whatsapp` y
   suscribe el evento `messages`. [Configuración del webhook](WHATSAPP.md#4-levantar-api-y-conectar-el-webhook)
3. Inicia el proceso de recordatorios en una tercera terminal. Crea citas
   futuras para un paciente ficticio con consentimiento y el teléfono
   autorizado. Comprueba el cambio de estado en la agenda y revisa la respuesta
   y el acuse en **Configuración**. [Guía de recordatorios](WHATSAPP.md#6-recordatorios-y-estados)

```powershell
.\.venv\Scripts\python.exe -m uvicorn whatsapp_api:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
.\.venv\Scripts\python.exe recordatorios.py
```

Los recordatorios usan la zona horaria `America/Santiago` y los eventos se
guardan en UTC. La cola revisa el estado de la cita, el consentimiento y el
destinatario antes de cada envío.

## Evaluación del indicador simulado

### Protocolo de `sintetico-v2`

Cada caso representa a un paciente ficticio con entre una y cinco citas previas
con resultado (tamaño uniforme) y una cita posterior que aporta la etiqueta.
El generador asigna al 75 % de los pacientes un perfil con probabilidad de
inasistencia de 4 % y al 25 % un perfil con probabilidad de 80 %. Esos perfiles
son supuestos experimentales. Los resultados de las citas se sortean de forma
independiente para cada paciente dado su perfil, con una probabilidad promedio
de inasistencia de 23 %. El modelo recibe solo el tamaño del historial y su
número de faltas. La población evaluada tiene al menos un resultado previo.

| Conjunto | Pacientes distintos | Semilla | Uso |
| --- | ---: | ---: | --- |
| Entrenamiento | 2.000 | 42 | Estimar la probabilidad por combinación de historial |
| Validación | 500 | 43 | Comprobar el rendimiento antes de la evaluación final |
| Prueba final | 300 | 44 | Comprobar los criterios de aceptación |

Los identificadores se asignan en espacios separados por conjunto. La prueba
final toma, por orden de generación, los primeros 69 casos de No Show y los
primeros 231 de asistencia. El 23 % de No Show es una condición experimental
inspirada en [Dantas et al. (2018)](https://pubmed.ncbi.nlm.nih.gov/29482948/).

Para cada combinación de tamaño del historial y número de faltas, la estimación
es `(No Show observados + 1) / (casos observados + 2)` en el entrenamiento.
Si falta una combinación en el entrenamiento, se usa la probabilidad global
suavizada de ese conjunto. En el panel, **Bajo** corresponde a menos de 33 %,
**Medio** a 33 % hasta menos de 66 % y **Alto** a 66 % o más. Para evaluar se
clasifica como No Show desde 33 %, el mismo umbral de aviso del panel.

La prueba final exige exactitud global de al menos 80 % y recall de No Show de
al menos 70 %. Se reportan también la precisión, el recall y el F1 por clase,
junto con la matriz de confusión. Los resultados caracterizan esta simulación.

### Resultados

En validación, la exactitud fue 90,2 % y el recall de No Show fue 87,0 %.
En la prueba final, se clasificaron correctamente **263 de 300 citas
(87,7 %)** y se detectaron **57 de 69 inasistencias (82,6 %)**. La matriz
tuvo 57 verdaderos positivos, 206 verdaderos negativos, 25 falsos positivos
y 12 falsos negativos.

| Clase | Precisión | Recall | F1 |
| --- | ---: | ---: | ---: |
| No Show | 69,5 % | 82,6 % | 75,5 % |
| Asistencia | 94,5 % | 89,2 % | 91,8 % |

```powershell
.\.venv\Scripts\python.exe -m riesgo_simulado
```

## CI

GitHub Actions usa Python 3.12 para comprobar los pull requests y los pushes a
las ramas de trabajo, `beta` y `master`.

1. **Lint.** Ruff revisa los scripts de Python.
2. **Test.** pytest usa bases SQLite temporales y simula las llamadas a Meta.
3. **Build verification.** Instala las dependencias de ejecución y compila los
   módulos de la raíz para comprobar su sintaxis.

La verificación local de la versión completó 84 pruebas automatizadas. Para
reproducirla en PowerShell, ejecuta estos comandos.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check --select E4,E7,E9,F .
.\.venv\Scripts\python.exe -m pytest -q
Get-ChildItem -File -Filter *.py | ForEach-Object {
    .\.venv\Scripts\python.exe -m py_compile $_.FullName
}
```

## Flujo de ramas

1. **Ramas de trabajo.** Crea una rama desde `origin/beta`. Puedes escribir
   `feature` en mayúsculas o minúsculas, con `/`, `-` o `_` antes del nombre y
   un prefijo numérico opcional. Por ejemplo, `feature/front-end`,
   `Feature-front-end` o `4-feature_lista_espera`.
   Haz los commits y pushes en esa rama y abre un pull request a `beta`.
2. **`beta`, desarrollo y pruebas.** GitHub exige `Branch flow to beta`,
   `Lint`, `Test` y `Build verification` para integrar el pull request.
   Después de la fusión, el CI vuelve a probar el commit integrado en `beta`.
   Usa esa versión para las pruebas funcionales.
3. **`master`, versiones.** Una vez validado el cambio, abre un pull request
   desde la rama `beta` del propio repositorio. `Branch flow to master` comprueba
   que el CI posterior a la fusión en `beta` aprobó el commit exacto del pull
   request. GitHub también comprueba el resultado de la fusión y vuelve a
   ejecutar CI una vez actualizado `master`.

Las reglas activas de GitHub exigen pull request y comprobaciones para `beta`
y `master` y bloquean los pushes directos a las dos ramas.
Las etiquetas de versión identifican el commit integrado en `master`.

## Despliegue pendiente

Para acreditar un despliegue persistente, falta comprobar que el panel, el
webhook HTTPS estable y el proceso de recordatorios arrancan en el entorno
elegido y recuperan la misma base SQLite después de reiniciar. El túnel HTTPS
temporal se usa para pruebas en el equipo local. [Alternativas de despliegue](WHATSAPP.md#7-despliegue-y-número-propio-pendientes-externos)

## Documentación del proyecto

- Historial de versiones, comprobaciones y pendientes. [CHANGELOG.md](CHANGELOG.md)
- Configuración de Meta, webhook, plantillas y recordatorios. [WHATSAPP.md](WHATSAPP.md)

La guía de continuidad, las historias de usuario y los documentos de
planificación se mantienen en la carpeta local de documentación del proyecto.
