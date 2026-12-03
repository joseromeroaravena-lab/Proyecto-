import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

import conexion
import cupos_servicio
import panel_web
from crear_base import crear_base
from cupos_servicio import agregar_espera, reasignar_cupo
from migrar_panel import VERSION as MIGRACION
from migrar_panel import migrar
from panel_web import crear_app
from riesgo_simulado import calcular, evaluar, nivel
from simular_respuesta import registrar_respuesta
from tiempos import SANTIAGO


CLAVE = "panel-demo-tests"
FECHA_BASE = datetime(2040, 6, 5, 12, tzinfo=SANTIAGO)


@pytest.fixture
def db_panel(tmp_path, monkeypatch):
    ruta = tmp_path / "panel.db"
    crear_base(ruta, FECHA_BASE)
    monkeypatch.setattr(conexion, "ruta_db", ruta)
    monkeypatch.setenv("CESFAM_PANEL_PASSWORD", CLAVE)
    monkeypatch.setattr(panel_web, "ahora_utc", lambda: FECHA_BASE.astimezone(timezone.utc))
    monkeypatch.setattr(cupos_servicio, "ahora_utc", lambda: FECHA_BASE.astimezone(timezone.utc))
    return ruta


@pytest.fixture
def navegador(db_panel):
    with TestClient(crear_app(), base_url="http://127.0.0.1") as cliente:
        yield cliente


def token(respuesta):
    assert respuesta.status_code == 200
    return re.search(r'name="csrf" value="([^"]+)"', respuesta.text)[1]


def entrar(cliente):
    sesion = token(cliente.get("/ingresar"))
    resultado = cliente.post("/ingresar", data={"csrf": sesion, "contrasena": CLAVE})
    assert resultado.status_code == 200 and "Agenda simulada de citas" in resultado.text
    return token(cliente.get("/configuracion"))


def test_panel_protege_acceso_sesion_y_formularios(navegador, monkeypatch):
    acceso = navegador.get("/pacientes", follow_redirects=False)
    assert acceso.status_code == 303 and acceso.headers["location"] == "/ingresar"
    assert "Paciente Demo" not in acceso.text
    resultado = navegador.get("/ingresar")
    assert "Cupos liberados" not in resultado.text
    csrf = token(resultado)
    cookie = resultado.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert resultado.headers["cache-control"] == "no-store"
    intento = navegador.post("/pacientes", data={"nombre": "Paciente", "telefono": "123"})
    assert intento.url.path == "/ingresar"
    resultado = navegador.post("/ingresar", data={"csrf": csrf, "contrasena": "incorrecta"})
    assert "Contraseña incorrecta." in resultado.text
    csrf = entrar(navegador)
    assert "Reportes" not in navegador.get("/").text
    resultado = navegador.post("/pacientes", data={"csrf": "alterado", "nombre": "Inválido", "telefono": "123"})
    assert resultado.status_code == 403
    assert "Cerrar sesión" in navegador.get("/configuracion").text
    assert navegador.post("/salir", data={"csrf": csrf}).url.path == "/ingresar"
    assert navegador.get("/pacientes").url.path == "/ingresar"
    monkeypatch.delenv("CESFAM_PANEL_PASSWORD")
    assert navegador.get("/ingresar").status_code == 503


def test_agenda_filtra_y_pagina_con_totales(navegador):
    with closing(conexion.conectar()) as db, db:
        db.executemany("""
            INSERT INTO appointments (
                id, patient_id, professional, specialty, appointment_date, status
            ) VALUES (?, 1, 'Profesional legado', 'Especialidad', ?, 'scheduled')
        """, [(ident, f"2040-06-06 {ident - 100:02}:00") for ident in range(100, 112)])
        db.execute("""
            INSERT INTO appointments (
                id, patient_id, professional, specialty, appointment_date, status
            ) VALUES (112, 1, 'Profesional legado', 'Especialidad', '2040-06-06 23:59:59', 'scheduled')
        """)
    entrar(navegador)
    parametros = {"fecha": "2040-06-06", "estado": "scheduled", "profesional": "Profesional legado"}
    inicio = navegador.get("/", params=parametros)
    segunda = navegador.get("/", params={**parametros, "numero": 2})
    assert re.findall(r'data-cita="(\d+)"', inicio.text) == [str(ident) for ident in range(100, 110)]
    assert re.findall(r'data-cita="(\d+)"', segunda.text) == ["110", "111", "112"]
    assert "de <strong>13</strong> citas · 16 registradas" in segunda.text
    assert "profesional=Profesional+legado" in inicio.text
    assert 'href="/#agenda"' in inicio.text
    sin_coincidencias = navegador.get("/", params={"fecha": "2040-06-30"})
    assert "No hay citas que coincidan" in sin_coincidencias.text
    with closing(conexion.conectar()) as db, db:
        db.execute("DELETE FROM appointments")
    assert "Todavía no hay citas registradas" in navegador.get("/").text


def test_pacientes_citas_y_consentimiento(navegador):
    csrf = entrar(navegador)
    datos = {"csrf": csrf, "nombre": "Prueba <demo>", "telefono": "+569 12345678"}
    alta = navegador.post("/pacientes", data=datos)
    assert "Paciente registrado: Prueba &lt;demo&gt;" in alta.text
    assert "Ya existe un paciente" in navegador.post("/pacientes", data=datos).text
    with closing(conexion.conectar()) as db:
        paciente_id = db.execute("SELECT id FROM patients WHERE phone = '+56912345678'").fetchone()[0]
    datos = {"csrf": csrf, "paciente_id": paciente_id, "consentimiento": "on"}
    assert "Consentimiento actualizado" in navegador.post("/pacientes/consentimiento", data=datos).text
    datos = {"csrf": csrf, "paciente_id": paciente_id, "profesional_id": 1,
             "especialidad_id": 1, "fecha": "2040-06-15", "hora": "11:00"}
    assert "guardada como Programada" in navegador.post("/citas/nueva", data=datos).text
    assert "El horario está ocupado" in navegador.post("/citas/nueva", data=datos).text
    assert "fecha y hora futuras" in navegador.post("/citas/nueva", data={**datos, "fecha": date(2000, 1, 1)}).text
    with closing(conexion.conectar()) as db:
        assert db.execute("SELECT consent_whatsapp FROM patients WHERE id = ?", (paciente_id,)).fetchone() == (1,)


def test_cancelacion_aparece_y_se_reasigna_con_historial(navegador):
    csrf = entrar(navegador)
    assert "cupo liberado</a>" not in navegador.get("/").text
    registrar_respuesta(1, 1, "cancelar")
    assert "1 cupo liberado</a>" in navegador.get("/").text
    for paciente_id, especialidad_id, prioridad in ((1, 1, 10), (2, 2, 9), (3, 1, 6)):
        respuesta = navegador.post("/cupos-liberados/espera", data={
            "csrf": csrf, "paciente_id": paciente_id,
            "especialidad_id": especialidad_id, "prioridad": prioridad,
        })
        assert "Paciente agregado a la lista" in respuesta.text
    pagina = navegador.get("/cupos-liberados")
    candidatos = pagina.text.split('id="espera-1"', 1)[1].split("</select>", 1)[0]
    assert "Paciente Demo Tres" in candidatos
    assert "Paciente Demo Uno" not in candidatos and "Paciente Demo Dos" not in candidatos
    datos = {"csrf": csrf, "cita_id": 1, "espera_id": 3, "responsable": "Operador A"}
    resultado = navegador.post("/cupos-liberados/reasignar", data=datos)
    assert "Cupo reasignado. Nueva cita ID" in resultado.text
    assert "Operador A" in resultado.text and "No hay cupos liberados disponibles" in resultado.text
    assert "El cupo o el paciente ya no están disponibles" in navegador.post(
        "/cupos-liberados/reasignar", data=datos,
    ).text
    with closing(conexion.conectar()) as db:
        original, nueva = db.execute("SELECT cita_original_id, cita_nueva_id FROM cupos_reasignados").fetchone()
        assert db.execute("SELECT status FROM appointments WHERE id = ?", (original,)).fetchone() == ("cancelled",)
        assert db.execute("SELECT patient_id,status FROM appointments WHERE id = ?", (nueva,)).fetchone() == (3, "scheduled")


def test_solo_una_reasignacion_simultanea(db_panel):
    with closing(conexion.conectar()) as db, db:
        db.execute("UPDATE appointments SET status = 'cancelled' WHERE id = 1")
        assert agregar_espera(db, 2, 1, 4)
        assert agregar_espera(db, 3, 1, 2)
    barrera = Barrier(2)

    def intentar(espera_id):
        with closing(conexion.conectar()) as db:
            barrera.wait(timeout=5)
            return reasignar_cupo(db, 1, espera_id, "Operador", datetime(2040, 6, 6, tzinfo=timezone.utc))

    with ThreadPoolExecutor(max_workers=2) as grupo:
        resultados = list(grupo.map(intentar, (1, 2)))
    assert sum(resultado is not None for resultado in resultados) == 1
    with closing(conexion.conectar()) as db:
        assert db.execute("SELECT COUNT(*) FROM cupos_reasignados").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM waitlist WHERE status = 'waiting'").fetchone() == (1,)


def test_riesgo_simulado_actualiza_resultados_y_conserva_version(navegador):
    csrf = entrar(navegador)
    assert navegador.get("/riesgo-inasistencia").text.count("Sin cálculo") == 3
    datos = {"csrf": csrf, "paciente_id": 1, "previas": "true", "anticipacion": "true", "recordatorio": "false"}
    resultado = navegador.post("/riesgo-inasistencia", data=datos)
    assert "Indicador simulado guardado" in resultado.text
    assert "sintetico-v1" in resultado.text and "Alto · " in resultado.text
    assert resultado.text.count("Sin cálculo") == 2
    resultado = navegador.post("/riesgo-inasistencia", data={**datos, "previas": "false", "anticipacion": "false",
                                                           "recordatorio": "true"})
    assert "Bajo · " in resultado.text
    with closing(conexion.conectar()) as db:
        probabilidad, version, fecha = db.execute("SELECT probabilidad, version, fecha_utc FROM riesgo_simulado").fetchone()
    assert probabilidad == calcular((False, False, False))
    assert version == "sintetico-v1" and datetime.fromisoformat(fecha).tzinfo is not None
    assert nivel(calcular((True, False, False))) == "Medio"
    assert evaluar()["exactitud"] == 0.675


def test_configuracion_muestra_actividad_whatsapp(navegador):
    entrar(navegador)
    with closing(conexion.conectar()) as db, db:
        db.execute("""
            INSERT INTO whatsapp_inbound (meta_id, content, result, received_at)
            VALUES ('wamid.demo', 'Confirmar', 'confirmed', '2040-06-05T15:00:00+00:00')
        """)
        db.execute("""
            INSERT INTO whatsapp_outbox (patient_id, kind, message, status, created_at, next_attempt_at)
            VALUES (1, '24h', 'Recordatorio', 'delivered', '2040-06-05', '2040-06-05')
        """)
    pagina = navegador.get("/configuracion").text
    assert "wamid.demo" in pagina and "Confirmar" in pagina
    assert "24h" in pagina and "delivered" in pagina


def test_migracion_aditiva_en_base_existente(db_panel):
    with closing(sqlite3.connect(db_panel)) as db, db:
        db.execute("DROP TABLE cupos_reasignados")
        db.execute("DROP TABLE riesgo_simulado")
        db.execute("DELETE FROM schema_migrations WHERE version = ?", (MIGRACION,))
        migrar(db)
        migrar(db)
        assert db.execute("SELECT COUNT(*) FROM appointments").fetchone() == (3,)
        assert db.execute("SELECT COUNT(*) FROM schema_migrations WHERE version = ?", (MIGRACION,)).fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM riesgo_simulado").fetchone() == (0,)
