def registrar_paciente(db, nombre, telefono):
    db.execute(
        "INSERT INTO patients (name, phone, consent_whatsapp) VALUES (?, ?, 0)",
        (nombre, telefono),
    )


def registrar_cita(db, paciente_id, profesional_id, especialidad_id, fecha_hora):
    resultado = db.execute("""
        INSERT INTO appointments (
            patient_id, professional_id, specialty_id, professional, specialty,
            appointment_date, status
        )
        SELECT p.id, pr.id, s.id, pr.name, s.name, ?, 'scheduled'
        FROM patients AS p
        CROSS JOIN professionals AS pr
        CROSS JOIN specialties AS s
        WHERE p.id = ?
          AND pr.id = ? AND pr.active = 1
          AND s.id = ? AND s.active = 1
          AND NOT EXISTS (
              SELECT 1 FROM appointments AS a
              WHERE (a.patient_id = p.id OR a.professional_id = pr.id OR
                     (a.professional_id IS NULL AND a.professional = pr.name))
                AND datetime(a.appointment_date) = datetime(?)
                AND a.status IN ('scheduled', 'confirmed')
          )
    """, (fecha_hora, paciente_id, profesional_id, especialidad_id, fecha_hora))
    return resultado.lastrowid if resultado.rowcount == 1 else None
