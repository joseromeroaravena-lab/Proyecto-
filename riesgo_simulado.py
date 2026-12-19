"""Modelo de riesgo reproducible basado en resultados de citas previas."""

import json
from collections import Counter
from datetime import timezone
from functools import lru_cache
from itertools import count
from random import Random
from typing import NamedTuple

VERSION = "sintetico-v2"
CITAS_HISTORIAL = 5
UMBRAL_MEDIO = 0.33
UMBRAL_ALTO = 0.66

CONJUNTOS = {"entrenamiento": (42, 2000), "validacion": (43, 500), "prueba": (44, 300)}
CUPOS_PRUEBA = {True: 69, False: 231}


class CasoSintetico(NamedTuple):
    paciente_id: str
    total_previas: int
    inasistencias_previas: int
    inasistencia: bool


class IndicadorRiesgo(NamedTuple):
    probabilidad: float
    fecha_utc: str


def casos_sinteticos(conjunto):
    semilla, cantidad = CONJUNTOS[conjunto]
    generador = Random(semilla)
    distribucion = Counter()
    casos = []
    for identificador in count(1):
        total = generador.randint(1, CITAS_HISTORIAL)
        probabilidad = 0.80 if generador.random() < 0.25 else 0.04
        previas = sum(generador.random() < probabilidad for _ in range(total))
        etiqueta = generador.random() < probabilidad
        if conjunto == "prueba" and distribucion[etiqueta] >= CUPOS_PRUEBA[etiqueta]:
            continue
        casos.append(CasoSintetico(f"{conjunto}-{identificador}", total, previas, etiqueta))
        distribucion[etiqueta] += 1
        if len(casos) == cantidad:
            return casos


@lru_cache(maxsize=1)
def entrenar():
    totales = Counter()
    inasistencias = Counter()
    for caso in casos_sinteticos("entrenamiento"):
        historial = (caso.total_previas, caso.inasistencias_previas)
        totales[historial] += 1
        inasistencias[historial] += caso.inasistencia
    probabilidades = {
        historial: (inasistencias[historial] + 1) / (total + 2)
        for historial, total in totales.items()
    }
    global_suavizada = (sum(inasistencias.values()) + 1) / (sum(totales.values()) + 2)
    return probabilidades, global_suavizada


def calcular(total_previas, inasistencias_previas):
    if total_previas == 0:
        return None
    probabilidades, global_suavizada = entrenar()
    return probabilidades.get((total_previas, inasistencias_previas), global_suavizada)


def calcular_y_guardar(db, paciente_id, historial, ahora, *, resultado_nuevo=False):
    probabilidad = calcular(len(historial), sum(inasistencia for _, _, _, inasistencia in historial))
    if probabilidad is None:
        return None

    if not resultado_nuevo:
        anterior = db.execute("""
            SELECT fecha_utc FROM riesgo_simulado
            WHERE paciente_id = ? AND version = ? AND probabilidad = ?
        """, (paciente_id, VERSION, probabilidad)).fetchone()
        if anterior is not None:
            return IndicadorRiesgo(probabilidad, anterior[0])

    fecha_utc = ahora.astimezone(timezone.utc).isoformat()
    db.execute("""
        INSERT INTO riesgo_simulado (paciente_id, probabilidad, version, fecha_utc)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(paciente_id) DO UPDATE SET
            probabilidad = excluded.probabilidad,
            version = excluded.version,
            fecha_utc = excluded.fecha_utc
    """, (paciente_id, probabilidad, VERSION, fecha_utc))
    return IndicadorRiesgo(probabilidad, fecha_utc)


def nivel(probabilidad):
    if probabilidad < UMBRAL_MEDIO:
        return "Bajo"
    if probabilidad < UMBRAL_ALTO:
        return "Medio"
    return "Alto"


def metricas_clase(aciertos, falsas_detecciones, omisiones):
    predicciones = aciertos + falsas_detecciones
    reales = aciertos + omisiones
    return {
        "precision": aciertos / predicciones if predicciones else 0.0,
        "recall": aciertos / reales if reales else 0.0,
        "f1": 2 * aciertos / (predicciones + reales) if predicciones + reales else 0.0,
    }


def evaluar(conjunto="prueba"):
    casos = casos_sinteticos(conjunto)
    matriz = Counter(
        (caso.inasistencia, calcular(caso.total_previas, caso.inasistencias_previas) >= UMBRAL_MEDIO)
        for caso in casos
    )
    vp, vn = matriz[True, True], matriz[False, False]
    fp, fn = matriz[False, True], matriz[True, False]
    return {
        "total": len(casos),
        "umbral": UMBRAL_MEDIO,
        "exactitud": (vp + vn) / len(casos),
        "inasistencia": metricas_clase(vp, fp, fn),
        "asistencia": metricas_clase(vn, fn, fp),
        "matriz": {
            "verdaderos_positivos": vp, "verdaderos_negativos": vn,
            "falsos_positivos": fp, "falsos_negativos": fn,
        },
    }


if __name__ == "__main__":
    print(json.dumps({
        "version": VERSION,
        "validacion": evaluar("validacion"),
        "prueba": evaluar(),
    }, ensure_ascii=False, indent=2))
