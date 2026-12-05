"""Consultas de agenda; las fechas almacenadas representan hora local de Santiago."""

from collections import defaultdict
from datetime import timedelta

from tiempos import SANTIAGO

ESTADOS = {
    "scheduled": "Programada",
    "confirmed": "Confirmada",
    "cancelled": "Cancelada",
    "attended": "Asistió",
    "no_show": "Inasistencia",
}

RESULTADOS = """
    LEFT JOIN citas_inasistidas AS i ON i.cita_id = a.id
    LEFT JOIN citas_asistidas AS asistencia ON asistencia.cita_id = a.id
"""

ESTADO_AGENDA = """
    CASE
        WHEN a.status = 'cancelled' THEN a.status
        WHEN i.cita_id IS NOT NULL THEN 'no_show'
        WHEN asistencia.cita_id IS NOT NULL THEN 'attended'
        ELSE a.status
    END
"""


def contar_citas(db):
    return dict(db.execute(f"""
        SELECT {ESTADO_AGENDA} AS estado, COUNT(*)
        FROM appointments AS a {RESULTADOS}
        GROUP BY estado
    """).fetchall())


def profesionales_agenda(db):
    """Incluye profesionales inactivos y nombres históricos presentes en citas."""
    return [
        fila[0]
        for fila in db.execute("""
            SELECT DISTINCT COALESCE(pr.name, a.professional) AS nombre
            FROM appointments AS a
            LEFT JOIN professionals AS pr ON pr.id = a.professional_id
            WHERE nombre IS NOT NULL AND nombre <> ''
            ORDER BY nombre
        """)
    ]


def consultar_citas(db, fecha=None, profesional=None, estado=None, *, descendente=False):
    consulta = f"""
        SELECT a.id, p.name, COALESCE(pr.name, a.professional),
               COALESCE(s.name, a.specialty), a.appointment_date, {ESTADO_AGENDA}
        FROM appointments AS a
        JOIN patients AS p ON p.id = a.patient_id
        LEFT JOIN professionals AS pr ON pr.id = a.professional_id
        LEFT JOIN specialties AS s ON s.id = a.specialty_id
        {RESULTADOS}
    """
    condiciones, parametros = [], []
    if fecha is not None:
        condiciones.extend(["a.appointment_date >= ?", "a.appointment_date < ?"])
        parametros.extend([fecha.isoformat(), (fecha + timedelta(days=1)).isoformat()])
    if profesional is not None:
        condiciones.append("COALESCE(pr.name, a.professional) = ?")
        parametros.append(profesional)
    if estado is not None:
        condiciones.append(f"{ESTADO_AGENDA} = ?")
        parametros.append(estado)
    if condiciones:
        consulta += " WHERE " + " AND ".join(condiciones)
    orden = "julianday(a.appointment_date) DESC, a.id DESC" if descendente else "a.appointment_date, a.id"
    consulta += f" ORDER BY {orden}"
    return db.execute(consulta, parametros).fetchall()


def historiales_asistencia(db, ahora, limite, paciente_id=None):
    ahora_local = ahora.astimezone(SANTIAGO).strftime("%Y-%m-%d %H:%M:%S")
    filtro = "AND a.patient_id = ?" if paciente_id is not None else ""
    parametros = [ahora_local, ahora.isoformat()]
    if paciente_id is not None:
        parametros.append(paciente_id)
    parametros.append(limite)
    filas = db.execute(f"""
        WITH resultados AS (
            SELECT a.patient_id, a.id, a.appointment_date AS fecha,
                   i.cita_id IS NOT NULL AS inasistencia,
                   ROW_NUMBER() OVER (
                       PARTITION BY a.patient_id ORDER BY datetime(a.appointment_date) DESC, a.id DESC
                   ) AS orden
            FROM appointments AS a {RESULTADOS}
            WHERE a.status IN ('scheduled', 'confirmed') AND datetime(a.appointment_date) < ?
              AND datetime(COALESCE(i.fecha_utc, asistencia.fecha_utc)) <= datetime(?)
              {filtro}
        )
        SELECT patient_id, id, fecha, inasistencia
        FROM resultados WHERE orden <= ?
        ORDER BY patient_id, orden
    """, parametros)
    historiales = defaultdict(list)
    for fila in filas:
        historiales[fila[0]].append(fila)
    return historiales
