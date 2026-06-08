# PFO 3 — Rediseño como Sistema Distribuido (Cliente-Servidor)

**Programación de Redes 2026**

Transformación de un sistema en una **arquitectura distribuida cliente-servidor usando
sockets** en Python. Incluye el diagrama del sistema y la implementación de un servidor
que recibe tareas por socket y las distribuye a un **pool de workers**, junto a un
cliente que envía tareas y recibe los resultados.

---

## 1. Diagrama del sistema

Arquitectura objetivo (de producción) con todos los componentes pedidos por la consigna:

```mermaid
flowchart TD
    subgraph Clientes
        M[Cliente Móvil]
        W[Cliente Web]
    end

    LB[["Balanceador de carga<br/>(Nginx / HAProxy)"]]

    subgraph Workers["Servidores worker (cada uno con su pool de hilos)"]
        S1["Servidor worker 1<br/>pool de hilos"]
        S2["Servidor worker 2<br/>pool de hilos"]
        S3["Servidor worker N<br/>pool de hilos"]
    end

    MQ[["Cola de mensajes<br/>(RabbitMQ)"]]

    subgraph Almacenamiento["Almacenamiento distribuido"]
        PG[("PostgreSQL<br/>datos / resultados")]
        S3B[("S3<br/>archivos / blobs")]
    end

    M -->|TCP socket| LB
    W -->|TCP socket| LB
    LB --> S1
    LB --> S2
    LB --> S3
    S1 <-->|publica / consume| MQ
    S2 <-->|publica / consume| MQ
    S3 <-->|publica / consume| MQ
    S1 --> PG
    S2 --> PG
    S3 --> PG
    S1 --> S3B
    S2 --> S3B
    S3 --> S3B
```

### Versión ASCII (por si no se renderiza Mermaid)

```
        ┌───────────────┐        ┌───────────────┐
        │ Cliente Móvil │        │  Cliente Web  │
        └───────┬───────┘        └───────┬───────┘
                │      TCP / socket       │
                └────────────┬────────────┘
                             ▼
                 ┌───────────────────────┐
                 │  Balanceador de carga │   (Nginx / HAProxy)
                 │   (reparte conexiones)│
                 └───────────┬───────────┘
            ┌────────────────┼────────────────┐
            ▼                ▼                ▼
   ┌────────────────┐ ┌────────────────┐ ┌────────────────┐
   │ Worker 1       │ │ Worker 2       │ │ Worker N       │
   │ (pool de hilos)│ │ (pool de hilos)│ │ (pool de hilos)│
   └───────┬────────┘ └───────┬────────┘ └───────┬────────┘
           │                  │                  │
           └──────────────────┼──────────────────┘
                              ▼
                  ┌───────────────────────┐
                  │  Cola de mensajes     │   (RabbitMQ)
                  │  (entre servidores)   │
                  └───────────┬───────────┘
            ┌─────────────────┴─────────────────┐
            ▼                                   ▼
   ┌──────────────────┐                ┌──────────────────┐
   │   PostgreSQL     │                │       S3         │
   │ (datos/result.)  │                │ (archivos/blobs) │
   └──────────────────┘                └──────────────────┘
```

---

## 2. ¿Qué implementa este repositorio?

La consigna pide implementar en Python **un servidor que reciba tareas por socket y las
distribuya a workers**, y **un cliente que envíe tareas y reciba resultados**. Esta demo
lo hace con **solo la librería estándar** (no requiere instalar nada), modelando dentro
de un único proceso servidor los componentes del diagrama:

```
Cliente(s)  --TCP socket-->  Servidor (accept)  -->  cola_tareas (queue.Queue)
                                                            │
                                            ┌───────────────┼───────────────┐
                                            ▼               ▼               ▼
                                        worker-1        worker-2  ...    worker-N   (pool de hilos)
                                            │               │               │
                                            └──── resultado por el mismo socket ────┘
```

### Mapeo diagrama ↔ código

| Componente del diagrama | Cómo está representado en el código |
|---|---|
| **Balanceador de carga** (Nginx/HAProxy) | El bucle `accept()` de [servidor.py](servidor.py) acepta conexiones y reparte sus tareas entre los workers. |
| **Servidores worker con pool de hilos** | El **pool de hilos worker** en [servidor.py](servidor.py) (`--workers N`). |
| **Cola de mensajes** (RabbitMQ) | `cola_tareas`, un `queue.Queue` thread-safe ([servidor.py](servidor.py)). |
| **Almacenamiento distribuido** (PostgreSQL/S3) | Punto de extensión: hoy el resultado se devuelve por el socket; en producción cada worker persistiría tareas/resultados en PostgreSQL y los archivos grandes en S3 (ver sección 6). |
| **Clientes (móvil/web)** | [cliente.py](cliente.py) actúa como cualquiera de esos clientes hablando TCP. |

---

## 3. Estructura del proyecto

| Archivo | Descripción |
|---|---|
| [protocolo.py](protocolo.py) | Envío/recepción de mensajes JSON sobre TCP con *framing* por prefijo de longitud. |
| [tareas.py](tareas.py) | Lógica de negocio: qué hace cada tipo de tarea (`suma`, `factorial`, `es_primo`, `eco`). |
| [servidor.py](servidor.py) | Servidor TCP: acepta clientes, encola tareas y las reparte a un pool de hilos worker. |
| [cliente.py](cliente.py) | Cliente TCP: envía tareas y recibe resultados (lote demo o tarea puntual por CLI). |
| [requirements.txt](requirements.txt) | Sin dependencias externas: solo Python 3.8+. |

---

## 4. Cómo ejecutar

Requiere **Python 3.8 o superior**. No hay que instalar nada.

**Terminal A — servidor:**

```bash
python servidor.py --workers 4
# [servidor] Escuchando en 127.0.0.1:8888 con 4 workers
```

**Terminal B — cliente (lote demo):**

```bash
python cliente.py
```

Salida esperada (los workers pueden variar):

```
[cliente] Conectado a 127.0.0.1:8888
[cliente] Enviada tarea tipo=suma id=1a2b3c4d
...
[cliente] Esperando 5 resultado(s)...

  [OK]  [suma] resultado=15 (worker-1, 0.01 ms)
  [OK]  [factorial] resultado=2432902008176640000 (worker-2, 0.02 ms)
  [OK]  [es_primo] resultado=True (worker-3, 0.35 ms)
  [OK]  [eco] resultado=Hola, mundo distribuido (worker-4, 1000.4 ms)
  [OK]  [eco] resultado=Segunda tarea con demora (worker-1, 1000.3 ms)

[cliente] Listo.
```

### Tareas puntuales por línea de comandos

```bash
python cliente.py --tipo suma --numeros 1 2 3 4 5
python cliente.py --tipo factorial --n 20
python cliente.py --tipo es_primo --n 7919
python cliente.py --tipo eco --mensaje "hola" --demora 1
```

### Probar la concurrencia / distribución

Lanzá varios clientes a la vez (o el lote demo, que incluye tareas `eco` con demora) y
mirá los logs del servidor: distintos `worker-N` procesan tareas **en paralelo**.

---

## 5. Protocolo de comunicación

Cada mensaje viaja como: `[4 bytes de longitud, big-endian][JSON en UTF-8]`. El prefijo
de longitud resuelve que TCP es un flujo de bytes y no preserva los límites de cada
mensaje (ver [protocolo.py](protocolo.py)).

**Tarea (cliente → servidor):**

```json
{ "task_id": "uuid", "tipo": "suma", "datos": { "numeros": [1, 2, 3] } }
```

**Respuesta (servidor → cliente):**

```json
{ "task_id": "uuid", "estado": "ok", "resultado": 6, "worker": 2, "duracion_ms": 0.5 }
```

Ante un tipo de tarea inválido, la respuesta trae `"estado": "error"` y el detalle en
`"error"`, sin tirar abajo al worker ni al servidor.

| Tipo | `datos` | Resultado |
|---|---|---|
| `suma` | `{"numeros": [...]}` | suma de la lista |
| `factorial` | `{"n": 20}` | n! |
| `es_primo` | `{"n": 7919}` | `true`/`false` (trabajo de CPU) |
| `eco` | `{"mensaje": "...", "demora": 1}` | devuelve el mensaje tras la demora |

---

## 6. De la demo a producción

Esta demo modela en un proceso lo que en producción serían componentes separados:

- **Balanceador de carga real:** poner **Nginx/HAProxy** delante de varias instancias de
  `servidor.py` corriendo en distintas máquinas/puertos, balanceando las conexiones TCP.
- **Cola de mensajes real:** reemplazar `queue.Queue` por **RabbitMQ**; los servidores
  *publican* tareas y los workers (en otros procesos/máquinas) las *consumen*, lo que
  permite escalar workers horizontalmente y desacoplar la recepción del procesamiento.
- **Almacenamiento distribuido:** persistir tareas y resultados en **PostgreSQL** y
  guardar archivos/blobs grandes en **S3**, en lugar de mantener todo en memoria.

La separación entre [tareas.py](tareas.py) (negocio) y [servidor.py](servidor.py) (red)
hace que este salto no requiera reescribir la lógica de las tareas.

---

## 7. Repositorio

Entregable subido a GitHub con el diagrama del sistema (este README) y el código del
servidor y del cliente.
