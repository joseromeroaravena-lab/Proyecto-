"""Modelo reproducible de demostración, entrenado con casos generados en memoria."""

from functools import lru_cache
from math import prod
from random import Random

VERSION = "sintetico-v1"


def casos_sinteticos():
    generador = Random(42)
    for _ in range(1000):
        previas, anticipacion, sin_recordatorio = (bool(generador.getrandbits(1)) for _ in range(3))
        probabilidad = 0.08 + 0.35 * previas + 0.18 * anticipacion + 0.25 * sin_recordatorio
        yield (previas, anticipacion, sin_recordatorio), generador.random() < probabilidad


@lru_cache(maxsize=1)
def entrenar():
    muestra = list(casos_sinteticos())[:800]
    modelo = []
    for clase in (False, True):
        grupo = [variables for variables, etiqueta in muestra if etiqueta == clase]
        probabilidades = tuple((sum(columna) + 1) / (len(grupo) + 2) for columna in zip(*grupo))
        modelo.append((len(grupo) / len(muestra), probabilidades))
    return tuple(modelo)


def calcular(variables):
    negativa, positiva = (
        prior * prod(p if presente else 1 - p for p, presente in zip(probabilidades, variables))
        for prior, probabilidades in entrenar()
    )
    return positiva / (negativa + positiva)


def nivel(probabilidad):
    if probabilidad < 0.33:
        return "Bajo"
    if probabilidad < 0.66:
        return "Medio"
    return "Alto"


def evaluar():
    evaluacion = list(casos_sinteticos())[800:]
    vp = vn = fp = fn = 0
    for variables, etiqueta in evaluacion:
        prediccion = calcular(variables) >= 0.5
        vp += prediccion and etiqueta
        vn += not prediccion and not etiqueta
        fp += prediccion and not etiqueta
        fn += not prediccion and etiqueta
    return {
        "exactitud": (vp + vn) / len(evaluacion),
        "exactitud_balanceada": (vp / (vp + fn) + vn / (vn + fp)) / 2,
        "verdaderos_positivos": vp,
        "verdaderos_negativos": vn,
        "falsos_positivos": fp,
        "falsos_negativos": fn,
    }
