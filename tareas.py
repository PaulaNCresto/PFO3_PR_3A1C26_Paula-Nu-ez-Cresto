"""
tareas.py
---------
Lógica de negocio: define QUÉ trabajo hace un worker con cada tarea.

El servidor recibe tareas por socket y se las entrega a esta función para que las
procese. Separar la lógica de la red permite agregar nuevos tipos de tarea sin tocar
el código de sockets.

Formato de una tarea (diccionario que viaja como JSON):
    {
        "task_id": "uuid",        # identificador único (lo genera el cliente)
        "tipo": "suma",           # qué operación realizar
        "datos": { ... }          # parámetros de la operación
    }
"""

import math
import time


def procesar_tarea(tarea: dict):
    """Ejecuta la tarea según su 'tipo' y devuelve el resultado."""
    tipo = tarea.get("tipo")
    datos = tarea.get("datos", {})

    if tipo == "suma":
        # Suma una lista de números -> datos: {"numeros": [1, 2, 3]}
        return sum(datos.get("numeros", []))

    if tipo == "factorial":
        # Factorial de n -> datos: {"n": 20}
        return math.factorial(int(datos["n"]))

    if tipo == "es_primo":
        # Verifica si n es primo (trabajo intensivo de CPU) -> datos: {"n": 7919}
        return _es_primo(int(datos["n"]))

    if tipo == "eco":
        # Devuelve el mensaje tras una demora simulada. Útil para evidenciar cómo
        # varios workers atienden en paralelo -> datos: {"mensaje": "...", "demora": 1}
        time.sleep(float(datos.get("demora", 0)))
        return datos.get("mensaje", "")

    raise ValueError(f"Tipo de tarea desconocido: '{tipo}'")


def _es_primo(n: int) -> bool:
    """Comprobación de primalidad por divisiones de prueba."""
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    limite = math.isqrt(n)
    for divisor in range(3, limite + 1, 2):
        if n % divisor == 0:
            return False
    return True
