"""Actualiza las tablas del panel y recupera cancelaciones pendientes."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from conexion import conectar
from cupos_servicio import ALTA_ESPERA_POR_CITA, VINCULAR_ESPERA_POR_CITA
from tiempos import ahora_utc

VERSION = "panel_web_v4"

SQL = """
CREATE TABLE IF NOT EXISTS cupos_reasignados (
    cita_original_id INTEGER PRIMARY KEY REFERENCES appointments(id),
    cita_nueva_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id),
    espera_id INTEGER NOT NULL UNIQUE REFERENCES waitlist(id),
    responsable TEXT NOT NULL,
    fecha_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS riesgo_simulado (
    paciente_id INTEGER PRIMARY KEY REFERENCES patients(id),
    probabilidad REAL NOT NULL CHECK (probabilidad BETWEEN 0 AND 1),
    version TEXT NOT NULL,
    fecha_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS citas_inasistidas (
    cita_id INTEGER PRIMARY KEY REFERENCES appointments(id) ON DELETE CASCADE,
    fecha_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS citas_asistidas (
    cita_id INTEGER PRIMARY KEY REFERENCES appointments(id) ON DELETE CASCADE,
    fecha_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS citas_agendadas_desde_espera (
    cita_id INTEGER PRIMARY KEY REFERENCES appointments(id),
    espera_id INTEGER NOT NULL UNIQUE REFERENCES waitlist(id),
    responsable TEXT NOT NULL,
    fecha_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);
"""


def migrar(db):
    for sentencia in SQL.split(";"):
        if sentencia.strip():
            db.execute(sentencia)
    if not any(columna[1] == "cita_origen_id" for columna in db.execute("PRAGMA table_info(waitlist)")):
        db.execute("""
            ALTER TABLE waitlist ADD COLUMN cita_origen_id INTEGER
                REFERENCES appointments(id) ON DELETE SET NULL
        """)
    aplicadas = {fila[0] for fila in db.execute("SELECT version FROM schema_migrations")}
    if VERSION in aplicadas:
        return
    if "panel_web_v3" not in aplicadas:
        normalizar_espera(db)
        instalar_disparadores(db)
        recuperar_cancelaciones(db, incluir_faltantes="panel_web_v2" not in aplicadas)
    db.execute(
        "INSERT OR IGNORE INTO schema_migrations VALUES (?, ?)",
        (VERSION, ahora_utc().isoformat()),
    )


def normalizar_espera(db):
    db.execute("""
        UPDATE waitlist SET specialty = trim(specialty)
        WHERE status = 'waiting' AND specialty <> trim(specialty)
          AND EXISTS (SELECT 1 FROM specialties WHERE name = trim(waitlist.specialty))
    """)
    duplicados = db.execute("""
        SELECT patient_id, specialty, MIN(id), MAX(COALESCE(priority, 0)), MAX(cita_origen_id)
        FROM waitlist WHERE status = 'waiting'
        GROUP BY patient_id, specialty
        HAVING COUNT(*) > 1
    """).fetchall()
    for paciente, especialidad, espera_id, prioridad, origen in duplicados:
        db.execute("""
            UPDATE waitlist SET priority = ?, cita_origen_id = COALESCE(cita_origen_id, ?)
            WHERE id = ?
        """, (prioridad, origen, espera_id))
        db.execute("""
            UPDATE waitlist SET status = 'merged'
            WHERE patient_id = ? AND specialty = ? AND status = 'waiting' AND id <> ?
        """, (paciente, especialidad, espera_id))


def instalar_disparadores(db):
    alta = ALTA_ESPERA_POR_CITA.format(cita_id="NEW.id")
    vinculo = VINCULAR_ESPERA_POR_CITA.format(cita_id="NEW.id")
    for nombre, evento, condicion in (
        ("agregar_espera_cancelacion", "UPDATE OF status", "AND OLD.status <> 'cancelled'"),
        ("agregar_espera_cita_cancelada", "INSERT", ""),
    ):
        db.execute(f"DROP TRIGGER IF EXISTS {nombre}")
        db.execute(f"""
            CREATE TRIGGER {nombre} AFTER {evento} ON appointments
            WHEN NEW.status = 'cancelled' {condicion}
            BEGIN
                {vinculo};
                {alta};
            END
        """)


def recuperar_cancelaciones(db, *, incluir_faltantes):
    citas = db.execute("""
        SELECT a.id FROM appointments AS a
        LEFT JOIN specialties AS s ON s.id = a.specialty_id
        WHERE a.status = 'cancelled'
          AND NOT EXISTS (
              SELECT 1 FROM waitlist AS w
              WHERE w.cita_origen_id = a.id AND w.status = 'offered'
          )
          AND NOT EXISTS (
              SELECT 1 FROM appointments AS nueva
              LEFT JOIN specialties AS ns ON ns.id = nueva.specialty_id
              WHERE nueva.patient_id = a.patient_id
                AND COALESCE(ns.name, trim(nueva.specialty)) = COALESCE(s.name, trim(a.specialty))
                AND nueva.status IN ('scheduled', 'confirmed')
                AND datetime(nueva.appointment_date) >= datetime(a.appointment_date)
          )
        ORDER BY datetime(a.appointment_date) DESC, a.id DESC
    """)
    parametros = [{"cita_id": cita_id} for cita_id, in citas]
    db.executemany(VINCULAR_ESPERA_POR_CITA.format(cita_id=":cita_id"), parametros)
    if incluir_faltantes:
        db.executemany(ALTA_ESPERA_POR_CITA.format(cita_id=":cita_id"), parametros)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-dir", type=Path, default=Path("backups"))
    args = parser.parse_args()
    with closing(conectar()) as db:
        existe = db.execute("""
            SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'
        """).fetchone()
        if existe and db.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?", (VERSION,)
        ).fetchone():
            print("La migración del panel ya está aplicada.")
            return
        args.backup_dir.mkdir(parents=True, exist_ok=True)
        respaldo = args.backup_dir / ahora_utc().strftime("panel_%Y%m%dT%H%M%S%f.db")
        with closing(sqlite3.connect(respaldo)) as copia:
            db.backup(copia)
        with db:
            db.execute("BEGIN IMMEDIATE")
            migrar(db)
    print(f"Migración aplicada. Respaldo en {respaldo}")


if __name__ == "__main__":
    main()
