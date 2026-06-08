"""
cliente.py
----------
Cliente TCP que envía tareas al servidor y recibe los resultados.

Dos modos de uso:

1) Modo demo (sin argumentos): envía un LOTE de tareas variadas de una sola vez y
   luego recibe todas las respuestas, emparejándolas por 'task_id'. Como las tareas
   se mandan todas juntas, se ven distintos workers atendiéndolas en paralelo.

       python cliente.py

2) Tarea puntual por línea de comandos:

       python cliente.py --tipo suma --numeros 1 2 3 4 5
       python cliente.py --tipo factorial --n 20
       python cliente.py --tipo es_primo --n 7919
       python cliente.py --tipo eco --mensaje "hola" --demora 1

Opciones de conexión: --host, --puerto
"""

import argparse
import socket
import uuid

from protocolo import enviar_mensaje, recibir_mensaje

# Lote de tareas que se envía en el modo demo.
TAREAS_DEMO = [
    {"tipo": "suma", "datos": {"numeros": [1, 2, 3, 4, 5]}},
    {"tipo": "factorial", "datos": {"n": 20}},
    {"tipo": "es_primo", "datos": {"n": 7919}},
    {"tipo": "eco", "datos": {"mensaje": "Hola, mundo distribuido", "demora": 1}},
    {"tipo": "eco", "datos": {"mensaje": "Segunda tarea con demora", "demora": 1}},
]


def construir_tareas(args) -> list:
    """Devuelve la lista de tareas a enviar según los argumentos de la CLI."""
    if args.tipo is None:
        return [dict(t) for t in TAREAS_DEMO]  # copia del lote demo

    datos = {}
    if args.tipo == "suma":
        datos = {"numeros": args.numeros or []}
    elif args.tipo in ("factorial", "es_primo"):
        if args.n is None:
            raise SystemExit(f"La tarea '{args.tipo}' requiere --n")
        datos = {"n": args.n}
    elif args.tipo == "eco":
        datos = {"mensaje": args.mensaje or "", "demora": args.demora}
    return [{"tipo": args.tipo, "datos": datos}]


def main() -> None:
    parser = argparse.ArgumentParser(description="Cliente: envía tareas al servidor y recibe resultados.")
    parser.add_argument("--host", default="127.0.0.1", help="Host del servidor (def: 127.0.0.1)")
    parser.add_argument("--puerto", type=int, default=8888, help="Puerto del servidor (def: 8888)")
    parser.add_argument("--tipo", choices=["suma", "factorial", "es_primo", "eco"],
                        help="Tipo de tarea. Si se omite, se envía el lote demo.")
    parser.add_argument("--numeros", type=int, nargs="*", help="Números para la tarea 'suma'")
    parser.add_argument("--n", type=int, help="Valor n para 'factorial' o 'es_primo'")
    parser.add_argument("--mensaje", help="Mensaje para la tarea 'eco'")
    parser.add_argument("--demora", type=float, default=0, help="Demora en segundos para 'eco'")
    args = parser.parse_args()

    tareas = construir_tareas(args)
    # Asignar un identificador único a cada tarea para emparejar respuestas.
    for tarea in tareas:
        tarea["task_id"] = str(uuid.uuid4())

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.connect((args.host, args.puerto))
        print(f"[cliente] Conectado a {args.host}:{args.puerto}")

        # 1) Enviar todas las tareas de corrido.
        for tarea in tareas:
            enviar_mensaje(sock, tarea)
            print(f"[cliente] Enviada tarea tipo={tarea['tipo']} id={tarea['task_id'][:8]}")

        # 2) Recibir una respuesta por cada tarea enviada.
        #    Pueden llegar en cualquier orden (las atienden distintos workers),
        #    por eso las emparejamos por task_id.
        enviadas = {t["task_id"]: t for t in tareas}
        print(f"\n[cliente] Esperando {len(tareas)} resultado(s)...\n")
        for _ in range(len(tareas)):
            respuesta = recibir_mensaje(sock)
            if respuesta is None:
                print("[cliente] El servidor cerró la conexión inesperadamente.")
                break
            tarea_original = enviadas.get(respuesta.get("task_id"), {})
            tipo = tarea_original.get("tipo", "?")
            if respuesta.get("estado") == "ok":
                print(
                    f"  [OK]  [{tipo}] resultado={respuesta['resultado']} "
                    f"(worker-{respuesta['worker']}, {respuesta['duracion_ms']} ms)"
                )
            else:
                print(f"  [ERR] [{tipo}] ERROR: {respuesta.get('error')} (worker-{respuesta.get('worker')})")

    print("\n[cliente] Listo.")


if __name__ == "__main__":
    main()
