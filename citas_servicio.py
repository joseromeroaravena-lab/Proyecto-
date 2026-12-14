from tiempos import ahora_utc, instante


def cita_pasada(fecha, ahora):
    try:
        return instante(fecha, local=True) < ahora
    except (TypeError, ValueError, OverflowError):
        return False


def cita_sin_resultado(db, cita_id, ahora):
    cita = db.execute("""
        SELECT a.appointment_date FROM appointments AS a
        WHERE a.id = ? AND a.status IN ('scheduled', 'confirmed')
          AND NOT EXISTS (SELECT 1 FROM citas_asistidas AS r WHERE r.cita_id = a.id)
          AND NOT EXISTS (SELECT 1 FROM citas_inasistidas AS r WHERE r.cita_id = a.id)
    """, (cita_id,)).fetchone()
    return cita is not None and cita_pasada(cita[0], ahora)


def registrar_asistencia(db, cita_id, ahora=None):
    ahora = ahora or ahora_utc()
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not cita_sin_resultado(db, cita_id, ahora):
            return False
        db.execute("INSERT INTO citas_asistidas (cita_id, fecha_utc) VALUES (?, ?)", (cita_id, ahora.isoformat()))
    return True


def cambiar_estado(db, cita_id, paciente_id, respuesta, ahora=None):
    """La autorización se verifica dentro de la transacción del llamador."""
    ahora = ahora or ahora_utc()
    cita = db.execute(
        """SELECT status, appointment_date FROM appointments
                         WHERE id=? AND patient_id=?""",
        (cita_id, paciente_id),
    ).fetchone()
    if not cita or instante(cita[1], local=True) <= ahora:
        return "unavailable"
    estado = cita[0]
    destino = {"confirmar": "confirmed", "cancelar": "cancelled"}.get(respuesta)
    if destino is None:
        return "invalid"
    if estado == destino:
        return "already_" + destino
    if estado == "cancelled" or estado not in ("scheduled", "confirmed"):
        return "unavailable"
    db.execute("UPDATE appointments SET status=? WHERE id=?", (destino, cita_id))
    return destino
