from agenda_registro import registrar_cita
from tiempos import SANTIAGO, ahora_utc, instante


CONSULTA_CUPOS = """
    WITH canceladas AS (
        SELECT a.id, a.patient_id, pr.id AS profesional_id, s.id AS especialidad_id,
               pr.name AS profesional, s.name AS especialidad,
               a.appointment_date AS fecha,
               ROW_NUMBER() OVER (
                   PARTITION BY pr.id, datetime(a.appointment_date) ORDER BY a.id DESC
               ) AS fila
        FROM appointments AS a
        JOIN professionals AS pr ON pr.active = 1 AND (
            pr.id = a.professional_id OR (a.professional_id IS NULL AND pr.name = a.professional)
        )
        JOIN specialties AS s ON s.active = 1 AND (
            s.id = a.specialty_id OR (a.specialty_id IS NULL AND s.name = trim(a.specialty))
        )
        WHERE a.status = 'cancelled' AND datetime(a.appointment_date) > ?
          AND NOT EXISTS (
              SELECT 1 FROM cupos_reasignados AS r WHERE r.cita_original_id = a.id
          )
          AND NOT EXISTS (
              SELECT 1 FROM appointments AS ocupada
              WHERE datetime(ocupada.appointment_date) = datetime(a.appointment_date)
                AND ocupada.status IN ('scheduled', 'confirmed')
                AND (ocupada.professional_id = pr.id OR
                     (ocupada.professional_id IS NULL AND ocupada.professional = pr.name))
          )
    )
    SELECT id, patient_id, profesional_id, especialidad_id, profesional, especialidad, fecha
    FROM canceladas WHERE fila = 1
"""

ALTA_ESPERA_POR_CITA = """
    INSERT INTO waitlist (patient_id, specialty, priority, status, cita_origen_id)
    SELECT a.patient_id, COALESCE(s.name, trim(a.specialty)), 0, 'waiting', a.id
    FROM appointments AS a
    LEFT JOIN specialties AS s ON s.id = a.specialty_id
    WHERE a.id = {cita_id}
      AND NOT EXISTS (
          SELECT 1 FROM waitlist AS w
          WHERE w.patient_id = a.patient_id AND w.specialty = COALESCE(s.name, trim(a.specialty))
            AND w.status = 'waiting'
      )
"""

VINCULAR_ESPERA_POR_CITA = """
    UPDATE waitlist SET cita_origen_id = {cita_id}
    WHERE cita_origen_id IS NULL AND status = 'waiting'
      AND EXISTS (
          SELECT 1 FROM appointments AS a
          LEFT JOIN specialties AS s ON s.id = a.specialty_id
          WHERE a.id = {cita_id} AND a.patient_id = waitlist.patient_id
            AND waitlist.specialty = COALESCE(s.name, trim(a.specialty))
      )
"""


def cupos_disponibles(db, ahora):
    return db.execute(
        CONSULTA_CUPOS + " ORDER BY fecha, id", (hora_local(ahora),)
    ).fetchall()


def hora_local(fecha):
    return fecha.astimezone(SANTIAGO).strftime("%Y-%m-%d %H:%M:%S")


def agregar_espera(db, paciente_id, especialidad_id, prioridad):
    resultado = db.execute("""
        INSERT INTO waitlist (patient_id, specialty, priority, status)
        SELECT p.id, s.name, ?, 'waiting'
        FROM patients AS p CROSS JOIN specialties AS s
        WHERE p.id = ? AND s.id = ? AND s.active = 1
          AND NOT EXISTS (
              SELECT 1 FROM waitlist AS w
              WHERE w.patient_id = p.id AND w.specialty = s.name AND w.status = 'waiting'
          )
    """, (prioridad, paciente_id, especialidad_id))
    return resultado.rowcount == 1


def lista_espera(db):
    return db.execute("""
        SELECT w.id, w.patient_id, p.name AS paciente, w.specialty AS especialidad,
               COALESCE(w.priority, 0) AS prioridad, w.cita_origen_id,
               s.id AS especialidad_activa,
               CASE
                   WHEN i.cita_id IS NOT NULL THEN 'Inasistencia'
                   WHEN w.cita_origen_id IS NOT NULL THEN 'Cancelación'
                   ELSE 'Ingreso manual'
               END AS motivo
        FROM waitlist AS w JOIN patients AS p ON p.id = w.patient_id
        LEFT JOIN citas_inasistidas AS i ON i.cita_id = w.cita_origen_id
        LEFT JOIN specialties AS s ON s.name = w.specialty AND s.active = 1
        WHERE w.status = 'waiting'
        ORDER BY prioridad DESC, w.created_at, w.id
    """).fetchall()


def candidatos_cupo(db, paciente_original, especialidad, fecha):
    return db.execute("""
        SELECT w.id, w.patient_id, p.name AS paciente, COALESCE(w.priority, 0) AS prioridad
        FROM waitlist AS w JOIN patients AS p ON p.id = w.patient_id
        WHERE w.specialty = ? AND w.status = 'waiting' AND w.patient_id <> ?
          AND NOT EXISTS (
              SELECT 1 FROM appointments AS a
              WHERE a.patient_id = w.patient_id AND datetime(a.appointment_date) = datetime(?)
                AND a.status IN ('scheduled', 'confirmed')
          )
        ORDER BY prioridad DESC, w.created_at, w.id
    """, (especialidad, paciente_original, fecha)).fetchall()


def cita_pasada(fecha, ahora):
    try:
        return instante(fecha, local=True) < ahora
    except (ValueError, OverflowError):
        return False


def registrar_inasistencia(db, cita_id, ahora=None):
    ahora = ahora or ahora_utc()
    with db:
        db.execute("BEGIN IMMEDIATE")
        cita = db.execute("""
            SELECT appointment_date FROM appointments
            WHERE id = ? AND status IN ('scheduled', 'confirmed')
        """, (cita_id,)).fetchone()
        if cita is None or not cita_pasada(cita[0], ahora):
            return False
        registrada = db.execute("""
            INSERT INTO citas_inasistidas (cita_id, fecha_utc) VALUES (?, ?)
            ON CONFLICT (cita_id) DO NOTHING
        """, (cita_id, ahora.isoformat()))
        if registrada.rowcount != 1:
            return False
        db.execute(VINCULAR_ESPERA_POR_CITA.format(cita_id=":cita_id"), {"cita_id": cita_id})
        db.execute(ALTA_ESPERA_POR_CITA.format(cita_id=":cita_id"), {"cita_id": cita_id})
    return True


def entrada_para_agendar(db, espera_id):
    return db.execute("""
        SELECT w.patient_id, p.name AS paciente, s.id AS especialidad_id, s.name AS especialidad
        FROM waitlist AS w
        JOIN patients AS p ON p.id = w.patient_id
        JOIN specialties AS s ON s.name = w.specialty AND s.active = 1
        WHERE w.id = ? AND w.status = 'waiting'
    """, (espera_id,)).fetchone()


def agendar_desde_espera(db, espera_id, profesional_id, fecha, responsable, ahora=None):
    ahora = ahora or ahora_utc()
    try:
        fecha_utc = instante(fecha, local=True)
    except (ValueError, OverflowError):
        return None
    if fecha_utc <= ahora:
        return None
    with db:
        db.execute("BEGIN IMMEDIATE")
        entrada = entrada_para_agendar(db, espera_id)
        if entrada is None:
            return None
        paciente_id, _, especialidad_id, _ = entrada
        cita_id = registrar_cita(db, paciente_id, profesional_id, especialidad_id, fecha)
        if cita_id is None:
            return None
        db.execute("UPDATE waitlist SET status = 'offered' WHERE id = ?", (espera_id,))
        db.execute("""
            INSERT INTO citas_agendadas_desde_espera (cita_id, espera_id, responsable, fecha_utc)
            VALUES (?, ?, ?, ?)
        """, (cita_id, espera_id, responsable, ahora.isoformat()))
        return cita_id


def reasignar_cupo(db, cita_original_id, espera_id, responsable, ahora=None):
    with db:
        db.execute("BEGIN IMMEDIATE")
        ahora = ahora or ahora_utc()
        cupo = db.execute(
            CONSULTA_CUPOS + " AND id = ?", (hora_local(ahora), cita_original_id)
        ).fetchone()
        if cupo is None:
            return None
        _, paciente_original, profesional_id, especialidad_id, _, especialidad, fecha = cupo
        pacientes = {ident: paciente for ident, paciente, *_ in candidatos_cupo(
            db, paciente_original, especialidad, fecha,
        )}
        if espera_id not in pacientes:
            return None
        cita_nueva_id = registrar_cita(db, pacientes[espera_id], profesional_id, especialidad_id, fecha)
        if cita_nueva_id is None:
            return None
        # El esquema existente usa 'offered' para retirar de espera; el historial confirma la asignación.
        db.execute("UPDATE waitlist SET status = 'offered' WHERE id = ?", (espera_id,))
        db.execute("""
            INSERT INTO cupos_reasignados
                (cita_original_id, cita_nueva_id, espera_id, responsable, fecha_utc)
            VALUES (?, ?, ?, ?, ?)
        """, (cita_original_id, cita_nueva_id, espera_id, responsable, ahora.isoformat()))
        return cita_nueva_id


def historial_reasignaciones(db):
    return db.execute("""
        WITH asignaciones AS (
            SELECT cita_original_id, cita_nueva_id, responsable, fecha_utc,
                   'Cupo liberado' AS tipo
            FROM cupos_reasignados
            UNION ALL
            SELECT w.cita_origen_id, r.cita_id, r.responsable, r.fecha_utc, 'Nueva hora'
            FROM citas_agendadas_desde_espera AS r JOIN waitlist AS w ON w.id = r.espera_id
        )
        SELECT r.cita_original_id, r.cita_nueva_id, r.responsable, r.fecha_utc, r.tipo,
               p.name AS paciente, a.appointment_date AS fecha_cita
        FROM asignaciones AS r
        JOIN appointments AS a ON a.id = r.cita_nueva_id
        JOIN patients AS p ON p.id = a.patient_id
        ORDER BY r.fecha_utc DESC, r.cita_nueva_id DESC
    """).fetchall()
