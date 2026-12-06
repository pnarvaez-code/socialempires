# Reconexión y multijugador en Social Empires

## Configuración de Render

Usa un Web Service Python con `DATABASE_URL` de PostgreSQL y una `SECRET_KEY`
estable. Aplica el commit y comprueba estos valores si el servicio se configuró
manualmente.

```text
Build Command: pip install -r requirements.txt && python tools/prepare_web_assets.py
Start Command: sh render-start.sh
Health Check Path: /healthz
WEB_CONCURRENCY=1
GUNICORN_THREADS=48
```

El arranque ejecuta las migraciones aditivas de `init_storage.py`. El WebSocket
se sirve en `wss://TU_SERVICIO.onrender.com/ws/social`, en el mismo puerto
público que el sitio. Con 48 hilos, el servidor admite hasta 36 WebSockets por
proceso y reserva al menos 12 hilos para HTTP. Cada jugador puede abrir dos
conexiones por proceso. Con una instancia y un proceso, esta configuración
deja seis plazas sociales de margen con 30 jugadores conectados.

El servidor pide un Pong de protocolo cada 25 s. Los mensajes sociales tienen
un tope de 8 KiB, un plazo de 8 s para autenticar el saludo, y un límite de 20
mensajes cada 10 s por conexión. Las conexiones se renuevan a los 30 minutos.
El guardado legacy sigue usando su protocolo HTTP. Los despliegues, reinicios y
pérdidas de red pueden interrumpir la conexión y el navegador puede restablecerla
con espera exponencial. [WebSockets en Render](https://render.com/docs/websocket)

## Protocolo social

La sesión Flask debe pertenecer a un jugador activo. El upgrade valida el
origen, y el primer mensaje autentica el token CSRF de la página.

```json
{"id":"inicio-1","action":"hello","data":{"csrf":"TOKEN_CSRF_DE_LA_PAGINA"}}
```

Tras recibir `{"id":"inicio-1","ok":true,"data":{"type":"welcome"}}`,
el cliente puede enviar estas operaciones.

| `action` | `data` | Efecto |
| --- | --- | --- |
| `ping` | `{}` | Obtiene `{"type":"pong"}` sin consultar PostgreSQL. |
| `social.list` | `{}` | Lee solicitudes, amistades e historial visible. |
| `friend.request` | `{"username":"jugador"}` | Solicita amistad a una cuenta activa. |
| `friend.accept` | `{"request_id":"…"}` | Acepta una solicitud recibida. |
| `attack.start` | `{"username":"rival","request_id":"…"}` | Reserva al rival y prepara un asalto. |
| `attack.cancel` | `{"attack_id":"…"}` | Libera un ataque propio. |

Cada respuesta conserva el `id` del mensaje. `ok: false` incluye `error.code`,
`error.message` y, cuando procede, `error.retry_after` en segundos. Para redes
que bloquean WebSocket, `GET /api/social` lee el estado y `POST /api/social`
acepta la misma estructura, con la cabecera `X-CSRF-Token`. Ambos requieren la
cookie de sesión. Una acción que perdió su respuesta se reconcilia consultando
el estado antes de decidir si reintentar.

## Pruebas de capacidad

Ejecuta la prueba contra una instalación desechable. Compara p95, máximo y
códigos de resultado. Separa las medidas del arranque en frío. En producción,
repite los ensayos desde una red comparable a la de los jugadores y comprueba
CPU, memoria, latencia de base de datos y respuestas `429`/`503` en la misma
ventana de tiempo. El objetivo de 100 ms se mide para operaciones sociales con
la conexión establecida. El primer login y el arranque del servicio se miden
aparte.

La configuración WebGPU está en `templates/ruffle.html`. El contenido de
`/flash.html` se ejecuta en el complemento nativo y la configuración de Ruffle
se aplica al entrar por `/play.html`. Usa `/play.html?renderer=webgpu` para dar
prioridad a WebGPU y verifica `window.socialEmpiresPlayer?.dataset.renderer` en
la consola. Canvas 2D está bloqueado como backend del juego.
