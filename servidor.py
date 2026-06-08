"""
servidor.py
-----------
Servidor TCP que recibe tareas por socket y las DISTRIBUYE a un pool de workers.

Arquitectura (mapeo con el diagrama del sistema):

    Cliente(s) --TCP--> Servidor (accept) ----> cola_tareas (queue.Queue)
                                                       |
                                       ┌───────────────┼───────────────┐
                                       ▼               ▼               ▼
                                   worker-1        worker-2   ...   worker-N
                                       │               │               │
                                       └──── resultado por el mismo socket ────┘

    - El bucle accept() + la repartición a workers cumplen el papel del
      BALANCEADOR DE CARGA (Nginx/HAProxy) en la versión de producción.
    - 'cola_tareas' (queue.Queue, segura entre hilos) es el análogo de la
      COLA DE MENSAJES (RabbitMQ).
    - El POOL DE HILOS worker representa los SERVIDORES WORKERS del diagrama.

Cómo se atiende a un cliente:
    1. Por cada conexión entrante se lanza un hilo "handler" que lee las tareas
       que envía ese cliente y las pone en la cola.
    2. Los hilos worker toman tareas de la cola, las procesan y devuelven el
       resultado por el socket del cliente que la originó.

Uso:
    python servidor.py [--host 127.0.0.1] [--puerto 8888] [--workers 4]
"""

import argparse
import queue
import socket
import threading
import time

from protocolo import enviar_mensaje, recibir_mensaje
from tareas import procesar_tarea

# Cola de tareas compartida entre el hilo que recibe y el pool de workers.
# queue.Queue ya es segura para usar entre múltiples hilos (thread-safe).
# Es el equivalente en memoria a una cola de mensajes tipo RabbitMQ.
cola_tareas = queue.Queue()


class ConexionCliente:
    """
    Envuelve el socket de un cliente y un lock propio.

    El lock evita que dos workers escriban resultados al mismo socket al mismo
    tiempo (lo que mezclaría los bytes y rompería el framing del protocolo).
    """

    def __init__(self, conn: socket.socket, direccion):
        self.conn = conn
        self.direccion = direccion
        self.lock = threading.Lock()

    def responder(self, mensaje: dict) -> None:
        with self.lock:
            enviar_mensaje(self.conn, mensaje)


def worker(worker_id: int) -> None:
    """
    Hilo worker: consume tareas de la cola, las procesa y responde al cliente.
    Corre en bucle hasta recibir la señal de apagado (None en la cola).
    """
    while True:
        item = cola_tareas.get()
        if item is None:  # señal de apagado
            cola_tareas.task_done()
            break

        cliente, tarea = item
        inicio = time.time()
        task_id = tarea.get("task_id")
        try:
            resultado = procesar_tarea(tarea)
            respuesta = {
                "task_id": task_id,
                "estado": "ok",
                "resultado": resultado,
                "worker": worker_id,
                "duracion_ms": round((time.time() - inicio) * 1000, 2),
            }
        except Exception as exc:  # una tarea inválida no debe tirar abajo el worker
            respuesta = {
                "task_id": task_id,
                "estado": "error",
                "error": str(exc),
                "worker": worker_id,
            }

        print(
            f"[worker-{worker_id}] procesó tarea id={task_id} "
            f"tipo={tarea.get('tipo')} -> estado={respuesta['estado']}"
        )
        try:
            cliente.responder(respuesta)
        except OSError:
            # El cliente pudo haberse desconectado mientras procesábamos.
            print(f"[worker-{worker_id}] no se pudo responder a {cliente.direccion} (desconectado)")
        finally:
            cola_tareas.task_done()


def manejar_cliente(cliente: ConexionCliente) -> None:
    """
    Hilo handler: lee todas las tareas que envía un cliente y las encola.
    Hay un handler por cada conexión activa.
    """
    print(f"[servidor] Cliente conectado: {cliente.direccion}")
    try:
        while True:
            tarea = recibir_mensaje(cliente.conn)
            if tarea is None:  # el cliente cerró la conexión
                break
            print(
                f"[servidor] Tarea recibida de {cliente.direccion}: "
                f"tipo={tarea.get('tipo')} id={tarea.get('task_id')}"
            )
            cola_tareas.put((cliente, tarea))
    except OSError:
        pass
    finally:
        cliente.conn.close()
        print(f"[servidor] Cliente desconectado: {cliente.direccion}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Servidor distribuido: recibe tareas por socket y las reparte a un pool de workers."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Dirección de escucha (def: 127.0.0.1)")
    parser.add_argument("--puerto", type=int, default=8888, help="Puerto de escucha (def: 8888)")
    parser.add_argument("--workers", type=int, default=4, help="Cantidad de hilos worker (def: 4)")
    args = parser.parse_args()

    # 1) Levantar el pool de hilos worker.
    hilos = []
    for i in range(args.workers):
        hilo = threading.Thread(target=worker, args=(i + 1,), daemon=True)
        hilo.start()
        hilos.append(hilo)

    # 2) Crear el socket servidor y empezar a aceptar conexiones.
    servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor.bind((args.host, args.puerto))
    servidor.listen()
    print(f"[servidor] Escuchando en {args.host}:{args.puerto} con {args.workers} workers")
    print("[servidor] (Ctrl+C para detener)")

    try:
        while True:
            conn, direccion = servidor.accept()
            cliente = ConexionCliente(conn, direccion)
            # Un hilo handler por conexión para poder atender varios clientes a la vez.
            threading.Thread(target=manejar_cliente, args=(cliente,), daemon=True).start()
    except KeyboardInterrupt:
        print("\n[servidor] Apagando...")
    finally:
        # Señal de apagado para que cada worker termine su bucle.
        for _ in hilos:
            cola_tareas.put(None)
        servidor.close()


if __name__ == "__main__":
    main()
