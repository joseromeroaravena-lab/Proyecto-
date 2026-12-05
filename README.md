# CESFAM Bellavista — agenda y chatbot simulado

Prototipo académico para explorar la gestión de citas del CESFAM Bellavista
con datos ficticios. El alcance propuesto incluye agenda y panel (F1),
confirmación/cancelación (F2), recordatorios (F3), alerta con reasignación
manual (F4) e indicador de riesgo simulado (F5).

## Estado actual

La integración local con WhatsApp (FastAPI, respuestas, cola y recordatorios)
está preparada para pruebas. Consulta [WHATSAPP.md](WHATSAPP.md) para configurar
`.env`, proteger el panel y comenzar desde cero con Meta. No se ha verificado
todavía con una cuenta de Meta ni desplegado en nube. Los envíos están apagados
por defecto y limitados al número de prueba de Meta.

El nuevo modo de recordatorios con botones Confirmar/Cancelar está implementado
y probado localmente. Su plantilla separada está en revisión en Meta; la activación
y la prueba en teléfono se describen en WHATSAPP.md. El modo anterior sigue disponible.

- El panel administrativo `panel_web.py` sirve la interfaz HTML y CSS mediante
  FastAPI. Incluye el registro de pacientes y citas, consentimiento y actividad
  de WhatsApp.
- La agenda incluye filtros combinables por fecha, profesional y estado. La fecha
  vacía permite ver todos los días; los selectores ofrecen Todos.
  Limpiar filtros restaura la agenda completa y Actualizar agenda conserva la
  selección. Se muestran coincidencias y total registrado por separado, y mensajes
  distintos para búsquedas sin resultados y para una agenda vacía.
- **Cupos y lista de espera.** Al cancelar una cita, su paciente queda en
  espera para esa especialidad. Para una cita pasada, usa **Registrar
  inasistencia** en la agenda si el paciente no acudió. Desde la lista, el
  personal puede usar **Asignar nueva hora** para elegir profesional, fecha y
  hora, o seleccionar al paciente al reasignar un cupo liberado de la misma
  especialidad. La cita se crea al confirmar y queda en el historial con
  el nombre o alias del responsable.
- **Citas canceladas** muestra todos los registros de cancelación, incluidas
  las fechas pasadas. La lista de espera conserva una entrada pendiente por
  paciente y especialidad. Los cupos liberados son los horarios futuros que
  todavía se pueden asignar.
- **Riesgo de inasistencia** guarda el último resultado de cada paciente
  ficticio, su fecha y la versión del modelo.
- Hay scripts Python para consultar SQLite, crear citas y simular una
  confirmación o cancelación.
- El panel usa `chatbot.db` junto a los scripts. En una instalación nueva,
  `crear_base.py` genera el esquema y datos ficticios de demostración.
- No se debe usar información real de pacientes. Guardar credenciales de prueba
  únicamente en `.env`, excluido de Git.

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

Abre `.env` y establece una contraseña en `CESFAM_PANEL_PASSWORD`. Para usar
`chatbot.db`, deja `CESFAM_DB_PATH` vacía. Inicia el panel e ingresa con la
contraseña que elegiste.

```powershell
.\.venv\Scripts\python.exe migrar_panel.py
.\.venv\Scripts\python.exe -m uvicorn panel_web:app --host 127.0.0.1 --port 8501
```

Abre [el panel local](http://127.0.0.1:8501/). En bases existentes,
`migrar_panel.py` crea un respaldo en `backups/` antes de actualizar las tablas
del panel y recuperar las cancelaciones que no tienen una cita posterior de
la misma especialidad. El inicializador incluye la migración en las bases nuevas.

`crear_base.py` crea `chatbot.db` únicamente si no existe. El archivo continúa
excluido mediante `.gitignore` y no se publica en el repositorio. Si ya existe,
el inicializador lo conserva sin modificarlo.
No ejecutes `crear_cita.py` repetidamente: cada ejecución puede crear otra
cita. Los scripts de consulta también pueden ejecutarse desde la raíz:

```powershell
.\.venv\Scripts\python.exe conexion.py
.\.venv\Scripts\python.exe ver_pacientes.py
.\.venv\Scripts\python.exe ver_citas.py
```

## Evaluación del indicador simulado

El modelo `sintetico-v1` se entrena en memoria con Naive Bayes binario y
suavizado de Laplace. Genera 1.000 casos con semilla 42. Cada caso tiene tres
variables binarias ficticias: inasistencias previas, anticipación de al menos
14 días y ausencia de recordatorio. La etiqueta se genera con una probabilidad
base de 0,08, más 0,35, 0,18 y 0,25 si cada variable está presente. Los primeros
800 casos se usan para entrenar y los 200 restantes para evaluar.

Con un umbral de decisión de 0,5, la exactitud de evaluación es 67,5 % y la
exactitud balanceada es 66,7 %. La matriz contiene 52 verdaderos positivos,
83 verdaderos negativos, 24 falsos positivos y 41 falsos negativos. En el
panel, el resultado es bajo por debajo de 33 %, medio de 33 % a menos de 66 %
y alto desde 66 %. Estas métricas describen exclusivamente la simulación.

```powershell
.\.venv\Scripts\python.exe -c "from riesgo_simulado import evaluar; print(evaluar())"
```

## CI

GitHub Actions usa Python 3.12 para comprobar los pull requests y los pushes a
las ramas de trabajo, `beta` y `master`.

1. **Lint:** Ruff revisa los scripts Python ubicados en la raíz.
2. **Tests:** `python -m pytest -q`; utilizan una SQLite temporal y no modifican
   la base local.
3. **Build verification:** después de lint y tests, instala las dependencias de
   ejecución y compila los módulos para detectar errores de sintaxis.

Para reproducir el pipeline localmente:

```powershell
python -m pip install -r requirements-dev.txt
ruff check --select E4,E7,E9,F .
python -m pytest -q
Get-ChildItem -File -Filter *.py | ForEach-Object { python -m py_compile $_.FullName }
```

El proyecto no tiene un paso de empaquetado. La verificación de compilación es
el paso de build apropiado para estos scripts.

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
3. **`master`, producción.** Una vez validado el cambio, abre un pull request
   desde la rama `beta` del propio repositorio. `Branch flow to master` comprueba
   que el CI posterior a la fusión en `beta` aprobó el commit exacto del pull
   request. GitHub también comprueba el resultado de la fusión y vuelve a
   ejecutar CI una vez actualizado `master`.

Las reglas activas de GitHub exigen pull request y comprobaciones para `beta`
y `master` y bloquean los pushes directos a las dos ramas.

## Despliegue pendiente

La integración requiere el panel y el webhook FastAPI en procesos separados,
un worker independiente y acceso a la misma SQLite persistente.
La evaluación de servicios gratuitos y el respaldo local con túnel HTTPS están
en [WHATSAPP.md](WHATSAPP.md). No se ha desplegado infraestructura.

Mantener datos reales, secretos y la base de trabajo fuera de GitHub.
La etiqueta `v0.2.0` corresponde a la versión integrada para uso local.

## Documentación del proyecto

- `CHANGELOG.md`: funcionalidades incorporadas, estado parcial y trabajo pendiente.

La guía de continuidad, las historias de usuario y los documentos de
planificación se mantienen fuera del repositorio. El estado publicado aquí se
describe mediante el código, el README y el changelog. F4 requiere reasignación
manual y F5 debe usar datos sintéticos y presentarse como una simulación.
