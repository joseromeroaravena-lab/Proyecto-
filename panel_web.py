"""Panel administrativo local del prototipo CESFAM."""

import hmac
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime, time
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, FastAPI, Form, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agenda_consultas import ESTADOS, consultar_citas, contar_citas, historiales_asistencia, profesionales_agenda
from agenda_registro import registrar_cita, registrar_paciente
from citas_servicio import cita_pasada, registrar_asistencia
from conexion import conectar
from cupos_servicio import (
    agendar_desde_espera, agregar_espera, candidatos_cupo, cupos_disponibles,
    entrada_para_agendar, historial_reasignaciones, lista_espera, reasignar_cupo, registrar_inasistencia,
)
from riesgo_simulado import VERSION as VERSION_MODELO
from riesgo_simulado import CITAS_HISTORIAL, UMBRAL_MEDIO, calcular_y_guardar, nivel
from tiempos import SANTIAGO, ahora_utc


RECURSOS = Path(__file__).resolve().parent / "web_panel"
PLANTILLAS = Jinja2Templates(directory=RECURSOS / "templates")
CITAS_POR_PAGINA = 10
URL_LISTA_ESPERA = "/cupos-liberados#lista-espera"


def fecha_local(fecha_iso):
    return datetime.fromisoformat(fecha_iso).astimezone(SANTIAGO).strftime("%d/%m/%Y %H:%M")


PLANTILLAS.env.filters.update(fecha_local=fecha_local, nivel_riesgo=nivel)


def base():
    db = conectar()
    db.row_factory = sqlite3.Row
    return closing(db)


def pagina(request, plantilla, *, status=200, **datos):
    if "csrf" not in request.session:
        request.session["csrf"] = secrets.token_urlsafe(32)
    return PLANTILLAS.TemplateResponse(
        request=request, name=plantilla, status_code=status,
        context={
            "csrf": request.session["csrf"],
            "aviso": request.session.pop("aviso", None),
            "autenticado": request.session.get("autenticado", False),
            **datos,
        },
    )


def redirigir(destino, request=None, mensaje=None, tipo="exito"):
    if mensaje is not None:
        request.session["aviso"] = [tipo, mensaje]
    return RedirectResponse(destino, status_code=303)


def exigir_acceso(request: Request):
    if not os.getenv("CESFAM_PANEL_PASSWORD") or not request.session.get("autenticado"):
        raise HTTPException(status_code=303, headers={"Location": "/ingresar"})


def verificar_formulario(request: Request, csrf: Annotated[str, Form()]):
    token = request.session.get("csrf")
    if not token or not hmac.compare_digest(token.encode(), csrf.encode()):
        raise HTTPException(status_code=403)


def pacientes_registrados(db):
    return db.execute("SELECT id, name, phone, consent_whatsapp FROM patients ORDER BY name, id").fetchall()


def riesgos_por_paciente(db, historiales, ahora):
    return {
        paciente_id: calcular_y_guardar(db, paciente_id, citas, ahora)
        for paciente_id, citas in historiales.items()
    }


def especialidades_activas(db):
    return db.execute("SELECT id, name FROM specialties WHERE active = 1 ORDER BY name").fetchall()


def profesionales_activos(db):
    return db.execute("SELECT id, name FROM professionals WHERE active = 1 ORDER BY name").fetchall()


def fecha_cita_futura(fecha, hora):
    fecha_cita = datetime.combine(fecha, hora).replace(second=0, microsecond=0)
    if hora.tzinfo or fecha_cita <= ahora_utc().astimezone(SANTIAGO).replace(tzinfo=None):
        return None
    return fecha_cita.strftime("%Y-%m-%d %H:%M")


MINIMO_ID = Annotated[int, Form(gt=0)]
CON_CSRF = [Depends(verificar_formulario)]
panel = APIRouter(dependencies=[Depends(exigir_acceso)])


@panel.get("/", response_class=HTMLResponse)
def agenda(request: Request, fecha: str = "", profesional: str = "", estado: str = "", numero: int = 1):
    filtro_fecha = None
    if fecha:
        try:
            filtro_fecha = date.fromisoformat(fecha)
            if filtro_fecha == date.max or filtro_fecha.isoformat() != fecha:
                raise ValueError
        except ValueError:
            return redirigir("/", request, "Selecciona una fecha válida.", "error")

    ahora = ahora_utc()
    with base() as db:
        db.execute("BEGIN")
        nombres = profesionales_agenda(db)
        profesional = profesional if profesional in nombres else ""
        estado = estado if estado in ESTADOS else ""
        conteos = contar_citas(db)
        citas = consultar_citas(db, filtro_fecha, profesional or None, estado or None, descendente=True)
        cupos = len(cupos_disponibles(db, ahora))

    coincidencias = len(citas)
    paginas = max(1, (coincidencias + CITAS_POR_PAGINA - 1) // CITAS_POR_PAGINA)
    actual = max(1, min(numero, paginas))
    inicio = (actual - 1) * CITAS_POR_PAGINA
    filas = citas[inicio:inicio + CITAS_POR_PAGINA]
    acciones_resultado = {
        fila[0] for fila in filas
        if fila[5] in ("scheduled", "confirmed") and cita_pasada(fila[4], ahora)
    }
    filtros = {clave: valor for clave, valor in (
        ("fecha", fecha), ("profesional", profesional), ("estado", estado),
    ) if valor}

    def enlace(num):
        return "/?" + urlencode({**filtros, "numero": num}) + "#agenda"

    total = sum(conteos.values())
    resumen = (
        ("Citas totales", total, "calendar", "total"),
        ("Confirmadas", conteos.get("confirmed", 0), "check", "confirmed"),
        ("Programadas", conteos.get("scheduled", 0), "clock", "scheduled"),
        ("Canceladas", conteos.get("cancelled", 0), "cross", "cancelled"),
    )
    return pagina(
        request, "agenda.html", seccion="inicio", titulo="Agenda simulada de citas",
        resumen=resumen, cupos=cupos, fecha=fecha, nombres=nombres, profesional=profesional,
        estados=ESTADOS, estado=estado, total=total, coincidencias=coincidencias,
        filas=filas, acciones_resultado=acciones_resultado, actual=actual,
        anterior=enlace(actual - 1) if actual > 1 else None,
        siguiente=enlace(actual + 1) if actual < paginas else None,
        enlaces=[(num, enlace(num)) for num in range(max(1, actual - 2), min(paginas, actual + 2) + 1)],
    )


@panel.post("/citas/asistencia", dependencies=CON_CSRF)
def marcar_asistencia(request: Request, cita_id: MINIMO_ID):
    with base() as db:
        registrada = registrar_asistencia(db, cita_id)
    if not registrada:
        return redirigir("/#agenda", request, "La cita no está disponible para registrar una asistencia.", "error")
    return redirigir("/#agenda", request, "Asistencia registrada.")


@panel.post("/citas/inasistencia", dependencies=CON_CSRF)
def marcar_inasistencia(request: Request, cita_id: MINIMO_ID):
    with base() as db:
        registrada = registrar_inasistencia(db, cita_id)
    if not registrada:
        return redirigir("/#agenda", request, "La cita no está disponible para registrar una inasistencia.", "error")
    return redirigir(URL_LISTA_ESPERA, request, "Inasistencia registrada. El paciente quedó en lista de espera.")


@panel.get("/pacientes", response_class=HTMLResponse)
def pacientes(request: Request):
    with base() as db, db:
        db.execute("BEGIN IMMEDIATE")
        ahora = ahora_utc()
        filas = db.execute("""
            SELECT id, name, phone, consent_whatsapp,
                   strftime('%Y-%m-%dT%H:%M:%SZ', created_at) AS fecha_registro
            FROM patients
            ORDER BY julianday(created_at) DESC, id DESC
        """).fetchall()
        historiales = historiales_asistencia(db, ahora, CITAS_HISTORIAL)
        riesgos = riesgos_por_paciente(db, historiales, ahora)
    avisos = sum(indicador.probabilidad >= UMBRAL_MEDIO for indicador in riesgos.values())
    return pagina(
        request, "pacientes.html", seccion="pacientes", titulo="Pacientes", pacientes=filas,
        riesgos=riesgos, avisos_riesgo=avisos,
    )


@panel.post("/pacientes", dependencies=CON_CSRF)
def alta_paciente(request: Request, nombre: Annotated[str, Form(max_length=120)],
                  telefono: Annotated[str, Form(max_length=40)]):
    nombre = nombre.strip()
    telefono = "".join(telefono.split())
    destino = "/pacientes#nuevo"
    if not nombre or not telefono:
        return redirigir(destino, request, "Completa el nombre y el teléfono de prueba.", "error")
    try:
        with base() as db, db:
            registrar_paciente(db, nombre, telefono)
    except sqlite3.IntegrityError:
        return redirigir(destino, request, "Ya existe un paciente con ese teléfono de prueba.", "error")
    return redirigir(destino, request, f"Paciente registrado: {nombre}")


@panel.post("/pacientes/consentimiento", dependencies=CON_CSRF)
def guardar_consentimiento(request: Request, paciente_id: MINIMO_ID,
                           consentimiento: Annotated[bool, Form()] = False):
    destino = "/pacientes#consentimiento"
    with base() as db, db:
        resultado = db.execute("UPDATE patients SET consent_whatsapp = ? WHERE id = ?",
                               (int(consentimiento), paciente_id))
    if resultado.rowcount != 1:
        return redirigir(destino, request, "El paciente seleccionado ya no está disponible.", "error")
    return redirigir(destino, request, "Consentimiento actualizado.")


@panel.get("/citas/nueva", response_class=HTMLResponse)
def nueva_cita(request: Request):
    with base() as db:
        pacientes = pacientes_registrados(db)
        profesionales = profesionales_activos(db)
        especialidades = especialidades_activas(db)
    return pagina(
        request, "nueva_cita.html", seccion="inicio", titulo="Nueva cita", pacientes=pacientes,
        profesionales=profesionales, especialidades=especialidades, hoy=ahora_utc().astimezone(SANTIAGO).date(),
    )


@panel.post("/citas/nueva", dependencies=CON_CSRF)
def alta_cita(request: Request, paciente_id: MINIMO_ID, profesional_id: MINIMO_ID,
              especialidad_id: MINIMO_ID, fecha: Annotated[date, Form()], hora: Annotated[time, Form()]):
    fecha_cita = fecha_cita_futura(fecha, hora)
    if fecha_cita is None:
        return redirigir("/citas/nueva", request, "Selecciona una fecha y hora futuras.", "error")
    with base() as db, db:
        cita_id = registrar_cita(db, paciente_id, profesional_id, especialidad_id, fecha_cita)
    if cita_id is None:
        return redirigir("/citas/nueva", request,
                         "El horario está ocupado o la selección ya no está disponible.", "error")
    return redirigir("/#agenda", request, f"Cita ID {cita_id} guardada como Programada.")


@panel.get("/cupos-liberados", response_class=HTMLResponse)
def cupos_liberados(request: Request):
    with base() as db:
        db.execute("BEGIN")
        cupos = [(cupo, candidatos_cupo(db, cupo["patient_id"], cupo["especialidad"], cupo["fecha"]))
                 for cupo in cupos_disponibles(db, ahora_utc())]
        espera = lista_espera(db)
        canceladas = consultar_citas(db, estado="cancelled")
        historial = historial_reasignaciones(db)
        pacientes = pacientes_registrados(db)
        especialidades = especialidades_activas(db)
    return pagina(
        request, "cupos.html", seccion="cupos", titulo="Cupos y lista de espera", cupos=cupos, espera=espera,
        canceladas=canceladas[::-1], historial=historial, pacientes=pacientes, especialidades=especialidades,
    )


@panel.post("/cupos-liberados/espera", dependencies=CON_CSRF)
def alta_en_espera(request: Request, paciente_id: MINIMO_ID, especialidad_id: MINIMO_ID,
                   prioridad: Annotated[int, Form(ge=0, le=10)]):
    destino = URL_LISTA_ESPERA
    with base() as db, db:
        agregado = agregar_espera(db, paciente_id, especialidad_id, prioridad)
    if not agregado:
        return redirigir(destino, request, "La entrada ya existe o la selección no está disponible.", "error")
    return redirigir(destino, request, "Paciente agregado a la lista de espera.")


@panel.get("/cupos-liberados/espera/{espera_id}/agendar", response_class=HTMLResponse)
def nueva_cita_desde_espera(request: Request, espera_id: int):
    with base() as db:
        entrada = entrada_para_agendar(db, espera_id)
        profesionales = profesionales_activos(db)
    if entrada is None:
        return redirigir(URL_LISTA_ESPERA, request, "La entrada o su especialidad ya no está disponible.", "error")
    return pagina(
        request, "nueva_cita.html", seccion="cupos", titulo="Asignar nueva hora", entrada=entrada,
        espera_id=espera_id, profesionales=profesionales, hoy=ahora_utc().astimezone(SANTIAGO).date(),
    )


@panel.post("/cupos-liberados/espera/{espera_id}/agendar", dependencies=CON_CSRF)
def confirmar_cita_desde_espera(
    request: Request, espera_id: int, profesional_id: MINIMO_ID, fecha: Annotated[date, Form()],
    hora: Annotated[time, Form()], responsable: Annotated[str, Form(max_length=100)],
):
    destino = f"/cupos-liberados/espera/{espera_id}/agendar"
    responsable = responsable.strip()
    fecha_cita = fecha_cita_futura(fecha, hora)
    if not responsable or fecha_cita is None:
        return redirigir(destino, request, "Selecciona una fecha y hora futuras e indica el responsable.", "error")
    with base() as db:
        nueva = agendar_desde_espera(db, espera_id, profesional_id, fecha_cita, responsable)
    if nueva is None:
        return redirigir(destino, request, "El horario está ocupado o la selección ya no está disponible.", "error")
    return redirigir("/cupos-liberados#historial", request, f"Nueva cita ID {nueva} guardada como Programada.")


@panel.post("/cupos-liberados/reasignar", dependencies=CON_CSRF)
def confirmar_reasignacion(request: Request, cita_id: MINIMO_ID, espera_id: MINIMO_ID,
                           responsable: Annotated[str, Form(max_length=100)]):
    responsable = responsable.strip()
    if not responsable:
        return redirigir("/cupos-liberados", request, "Ingresa el nombre o alias del responsable.", "error")
    with base() as db:
        nueva = reasignar_cupo(db, cita_id, espera_id, responsable)
    if nueva is None:
        return redirigir("/cupos-liberados", request, "El cupo o el paciente ya no están disponibles.", "error")
    return redirigir("/cupos-liberados#historial", request, f"Cupo reasignado. Nueva cita ID {nueva}.")


@panel.get("/riesgo-inasistencia", response_class=HTMLResponse)
def riesgo(request: Request, paciente_id: int | None = None):
    with base() as db, db:
        db.execute("BEGIN IMMEDIATE")
        ahora = ahora_utc()
        filas = pacientes_registrados(db)
        paciente = next((fila for fila in filas if fila[0] == paciente_id), None)
        if paciente_id is not None and paciente is None:
            return redirigir("/riesgo-inasistencia", request, "El paciente ya no está disponible.", "error")
        historiales = historiales_asistencia(db, ahora, CITAS_HISTORIAL, paciente_id)
        riesgos = riesgos_por_paciente(db, historiales, ahora)
    return pagina(
        request, "riesgo.html", seccion="riesgo", titulo="Riesgo de inasistencia", pacientes=filas,
        paciente=paciente, historial=historiales.get(paciente_id, ()), riesgos=riesgos,
        version=VERSION_MODELO, limite_historial=CITAS_HISTORIAL,
    )


@panel.get("/configuracion", response_class=HTMLResponse)
def configuracion(request: Request):
    with base() as db:
        hay_historial = db.execute("""
            SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'
               AND name IN ('whatsapp_inbound', 'whatsapp_outbox')
        """).fetchone()[0] == 2
        respuestas = envios = []
        if hay_historial:
            respuestas = db.execute("""
                SELECT meta_id, patient_id, appointment_id, content, result, received_at
                FROM whatsapp_inbound ORDER BY id DESC LIMIT 200
            """).fetchall()
            envios = db.execute("""
                SELECT id, patient_id, appointment_id, kind, status, attempts, created_at,
                       accepted_at, delivered_at, read_at, error_code
                FROM whatsapp_outbox ORDER BY id DESC LIMIT 200
            """).fetchall()
    return pagina(request, "configuracion.html", seccion="configuracion", titulo="Configuración",
                  hay_historial=hay_historial, respuestas=respuestas, envios=envios)


@panel.post("/salir", dependencies=CON_CSRF)
def salir(request: Request):
    request.session.clear()
    return redirigir("/ingresar")


def crear_app(clave_sesion=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SessionMiddleware, secret_key=clave_sesion or secrets.token_urlsafe(32),
                       session_cookie="cesfam_panel_web", same_site="strict", max_age=8 * 3600)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/static", StaticFiles(directory=RECURSOS / "static"), name="static")
    app.include_router(panel)

    @app.middleware("http")
    async def cabeceras(request, call_next):
        respuesta = await call_next(request)
        if not request.url.path.startswith("/static/"):
            respuesta.headers["Cache-Control"] = "no-store"
        respuesta.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'"
        )
        return respuesta

    @app.get("/ingresar", response_class=HTMLResponse)
    def ingresar(request: Request):
        configurada = bool(os.getenv("CESFAM_PANEL_PASSWORD"))
        if configurada and request.session.get("autenticado"):
            return redirigir("/")
        return pagina(request, "ingreso.html", titulo="Agenda de citas", configurada=configurada,
                      status=200 if configurada else 503)

    @app.post("/ingresar", dependencies=CON_CSRF)
    def autenticar(request: Request, contrasena: Annotated[str, Form(max_length=4096)]):
        clave = os.getenv("CESFAM_PANEL_PASSWORD", "")
        if not clave:
            return ingresar(request)
        if not hmac.compare_digest(contrasena.encode(), clave.encode()):
            return redirigir("/ingresar", request, "Contraseña incorrecta.", "error")
        request.session.clear()
        request.session["autenticado"] = True
        return redirigir("/")

    @app.exception_handler(RequestValidationError)
    async def formulario_invalido(request, _error):
        return pagina(request, "error.html", titulo="Datos inválidos", status=422,
                      mensaje="Revisa los campos del formulario y vuelve a intentarlo.")

    @app.exception_handler(403)
    async def formulario_rechazado(request, _error):
        return pagina(request, "error.html", titulo="Solicitud rechazada", status=403,
                      mensaje="Vuelve a abrir el formulario para continuar.")

    @app.exception_handler(sqlite3.Error)
    async def error_base(request, error):
        mensaje = "No fue posible consultar o guardar los datos. Vuelve a intentarlo."
        if "no such table" in str(error):
            mensaje = "La base necesita la migración del panel. Ejecuta migrar_panel.py antes de continuar."
        return pagina(request, "error.html", titulo="Base de datos no disponible", status=503,
                      mensaje=mensaje)

    return app


app = crear_app()
