"""
protocolo.py
------------
Funciones de bajo nivel para enviar y recibir mensajes JSON sobre un socket TCP.
Lo usan tanto el servidor como el cliente.

Problema que resuelve:
    TCP es un flujo continuo de bytes y NO conserva los "límites" de cada mensaje.
    Si enviamos dos mensajes seguidos, el receptor puede leerlos juntos (o uno partido
    por la mitad). Para evitarlo usamos "framing" con prefijo de longitud: antes de cada
    mensaje mandamos 4 bytes que indican cuántos bytes ocupa el mensaje. Así el receptor
    sabe exactamente cuánto debe leer.

Formato de cada mensaje en la red:
    [ 4 bytes: longitud (entero big-endian) ][ N bytes: JSON codificado en UTF-8 ]
"""

import json
import struct


def enviar_mensaje(sock, mensaje: dict) -> None:
    """Serializa un diccionario a JSON y lo envía con su prefijo de longitud."""
    datos = json.dumps(mensaje).encode("utf-8")
    encabezado = struct.pack(">I", len(datos))  # >I = entero sin signo, 4 bytes, big-endian
    sock.sendall(encabezado + datos)


def recibir_mensaje(sock):
    """
    Lee un mensaje completo del socket y lo devuelve como diccionario.
    Devuelve None si la conexión se cerró.
    """
    encabezado = _recibir_n_bytes(sock, 4)
    if encabezado is None:
        return None
    (longitud,) = struct.unpack(">I", encabezado)
    datos = _recibir_n_bytes(sock, longitud)
    if datos is None:
        return None
    return json.loads(datos.decode("utf-8"))


def _recibir_n_bytes(sock, n: int):
    """
    Lee EXACTAMENTE n bytes del socket (sock.recv puede devolver menos de lo pedido).
    Devuelve None si la conexión se cierra antes de completar la lectura.
    """
    buffer = bytearray()
    while len(buffer) < n:
        parte = sock.recv(n - len(buffer))
        if not parte:  # conexión cerrada por el otro extremo
            return None
        buffer.extend(parte)
    return bytes(buffer)
