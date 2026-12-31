# Registro de Actualizaciones (Changelog)

Historial de mejoras funcionales, correcciones de compatibilidad y optimizaciones de servidor aplicadas al proyecto.

---

## Interfaz de 2011 en el cliente HTML5

- **Aspecto original:** barras, botones, ventanas, pergamino inferior, rey Arturo, letras y pantalla de carga extraídos del cliente de 2011 (`tools/build_html5_ui.py`).
- **Bono diario** con los premios originales, cobrado una sola vez por día en el servidor.
- **Recoger todo** (tecla T) y **quitar** desde el submenú de la flecha, como en el original.
- **Combate:** la cámara acompaña también cuando se ataca tocando a un enemigo.
- **Seguridad:** `TRUSTED_HOSTS` rechaza cabeceras `Host` ajenas.

---

## Compatibilidad dual: Ruffle + Flash nativo

- **Ruffle integrado de nuevo en `templates/ruffle.html`:** el juego arranca con la API JS de Ruffle 0.8.0 servida desde `RUFFLE_ROOT` (URL con revisión inmutable), sin depender de la extensión. Se mantiene el menú de engranaje; el cierre de sesión vacía la cola con `callExternalInterface('flushPendingCommands')`.
- **Detección de Flash nativo (`static/flash-detect.js`):** elige Ruffle o Flash antes de descargar el WASM, ignora el plugin falso de la extensión Ruffle (`filename === "ruffle.js"`) y admite `?mode=ruffle|flash|auto`.
- **Página legada real en `templates/flash.html`:** vuelve el `<object>`/`<embed>` con aviso de seguridad; ya no redirige siempre a Ruffle.
- **Corrección de guardado en Flash nativo:** ambas páginas envían el `user_key` firmado (`game_request_key`). Antes `ruffle.html` enviaba `123456789`, y el backend rechazaba (403) las peticiones del plugin, que no llevan `Origin`.
- **Caché:** el `after_request` de 30 días ya no pisa `max-age=31536000, immutable` de las URLs con revisión ni el `no-cache` de `/sw.js`.
- **`crossdomain.xml`:** se limita al propio host (o a `CROSSDOMAIN_ALLOW`) en lugar de `domain="*"`.
- **`python server.py`:** el bloque `__main__` pasa al final del archivo; en ejecución local ya se registran el blueprint social y los hooks de respuesta.
- **Despliegue:** `deploy/nginx/socialempires.conf` (proxy + `proxy_cache` respetando `Vary`) y `deploy/legacy-flash/` (Firefox 84 + Flash 32.0.0.371 aislados, vía noVNC).
- **Pruebas:** `tests/test_dual_mode.py`, `tools/e2e_player_smoke.py` y el workflow `compat.yml` (Chromium, Firefox, WebKit).

---

## Interfaz integrada y gestión de sesión

- **Pantalla de login integrada al juego (`3b46618`):** rediseño de `templates/account.html` a pantalla completa con estética de Social Empires para iniciar sesión o registrar cuenta dentro de la ventana del juego (compatible con modo `--app` sin pestañas), manteniendo protección CSRF y acceso con usuario o correo.
- **Menú de engranaje (`⚙`) dentro de la aldea (`3b46618`):** botón flotante sobre el reproductor en `templates/ruffle.html` (`wmode="opaque"`) con pantalla completa, recarga de aldea y botón **Cerrar sesión** conectado a `POST /logout` con token CSRF y vaciado previo de comandos pendientes (`flushPendingCommands`).
- **Cierre de sesión en ajustes (`3b46618`):** botón seguro de **Cerrar sesión** añadido en `templates/game_settings.html`.

---

## Estabilidad del servidor y carga de recursos Flash

- **Protección de rankings y diagnóstico HTTP (`0722984`):** manejo seguro en `get_continent_ranking_response` y registro automático de respuestas HTTP `>= 400`.
- **Resolución de fuentes y assets locales (`3ca050d`, `15f5315`, `de4b429`):**
  - Mapeo en `GAME_ASSET_ALIASES` de `fonts/en ErasBold.swf` hacia `fonts/en_ErasBold.swf`.
  - Servicio directo de rutas `/fonts/`, `/swf/` e `/images_new/` desde `game_asset`.
  - `dynamicUrl` apuntando al servidor local en `templates/ruffle.html`.
- **Correcciones del cargador SWF y `flashvars` (`4fc8042`, `ee300db`, `cd93e04`, `8c566c6`, `322f9c9`):**
  - Serialización JSON de `save_info` y `friendsInfo` en `flashvars`.
  - Alineación de `GAMEVERSION` de sesión y uso consistente de `GAME_ASSET_ROOT` para evitar errores `404`.
  - Simplificación del embed Flash en `templates/ruffle.html` para funcionar con navegadores Flash y extensión Ruffle.

---

## Compatibilidad multiplataforma y móviles

- **Soporte en navegadores actuales de PC, Android e iOS (`14fdaf7`, `85d3d59`, `66ad017`):** unificación de reproducción y mejoras de control táctil móvil.
- **Estabilidad y fluidez en Android (`688e4b3`, `5b4aca1`):** prevención de cuelgues al cargar el juego y mejora de velocidad de animaciones en Android sin alterar PC.

---

## Infraestructura y despliegue en producción (OCI / Ubuntu)

- **Backend aislado con Gunicorn:** escucha privada en `127.0.0.1:5050` con worker `gthread` (`--workers 1 --threads 64 --keep-alive 5 --timeout 120`) gestionado por `socialempires.service`.
- **Proxy inverso y caché en Nginx:** puerto `80` con caché de estáticos (`Cache-Control: public, max-age=604800`, `X-Cache-Status: HIT`) y bloqueo de archivos ocultos (`/.env` -> `404`).
