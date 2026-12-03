"""Añade el historial de reasignaciones y los indicadores simulados de riesgo."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from conexion import conectar
from tiempos import ahora_utc

VERSION = "panel_web_v1"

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
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);
"""


def migrar(db):
    for sentencia in SQL.split(";"):
        if sentencia.strip():
            db.execute(sentencia)
    db.execute(
        "INSERT OR IGNORE INTO schema_migrations VALUES (?, ?)",
        (VERSION, ahora_utc().isoformat()),
    )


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
