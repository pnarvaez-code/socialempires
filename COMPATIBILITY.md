# Compatibilidad: Ruffle y Flash Player nativo

Social Empires se juega con el SWF original (ActionScript 3). El servidor ofrece
dos reproductores y elige uno automáticamente en cada visita:

| Modo | Página | Para quién | Cómo carga el SWF |
| --- | --- | --- | --- |
| **Ruffle** (predeterminado) | `/play.html` | Chrome, Edge, Firefox, Safari, Android, iOS actuales | API JS de Ruffle 0.8.0 (WebAssembly) servida por este mismo servidor |
| **Flash nativo** (legado) | `/flash.html` | Navegadores aislados con Flash Player 32 (Firefox ≤ 84, Chromium ≤ 87, Basilisk, IE11) | `<object>`/`<embed>` de siempre |

## Cómo se elige el modo

`static/flash-detect.js` se ejecuta antes de descargar Ruffle:

1. `?mode=ruffle`, `?mode=flash` o `?mode=auto` en la URL (se recuerda en `localStorage`; `auto` borra la preferencia).
2. Preferencia guardada.
3. Detección: hay Flash nativo si existe el plugin `Shockwave Flash` **y** su `filename` no es `ruffle.js`
   (la extensión Ruffle y su polyfill registran un plugin falso con ese nombre), o si IE11 puede crear
   `ShockwaveFlash.ShockwaveFlash`.

`/play.html` redirige a `/flash.html` solo si se eligió Flash nativo, y `/flash.html` vuelve a
`/play.html` si no hay plugin real (salvo que el usuario haya forzado `?mode=flash`, en cuyo caso ve un aviso).
Quien usa Flash nativo no descarga los ~4 MB (Brotli) del WASM de Ruffle.

Desde el juego: menú ⚙ → **Usar Flash Player nativo** (aparece solo si se detectó el plugin). Desde la página
legada: botones **Usar Ruffle** y **Modo automático**.

## Servidor: lo mismo para ambos modos

- Las dos páginas pasan el mismo `user_key` firmado (`game_request_key`): HMAC de usuario, token CSRF de la
  sesión y generación de la partida.
- Ruffle hace las peticiones con `fetch` del navegador, que envía `Origin`; el backend lo compara con el host.
- Flash nativo no envía `Origin`; el backend acepta la petición solo si trae el `user_key` firmado.
- La cookie de sesión (`HttpOnly`, `SameSite=Lax`) viaja en ambos casos porque todo es del mismo origen.
- No hay detección por User-Agent ni por `Accept` en el backend.

## Ruffle: configuración usada

Definida en `templates/ruffle.html`:

| Opción | Valor | Motivo |
| --- | --- | --- |
| `polyfills` | `false` | La página crea el reproductor con la API; no hay `<object>` que reemplazar. |
| `favorFlash` | `true` | Si alguien abre una página con `<object>`, Ruffle no tapa el Flash real. |
| `allowScriptAccess` | `true` | `SELoaderSettings.swf` usa ExternalInterface (`flushPendingCommands`, ajustes). |
| `allowNetworking` | `'all'` | El SWF carga SWF secundarios y llama a la API del juego (mismo origen). |
| `preferredRenderer` | `wgpu-webgl` → `webgl` → `canvas` | El backend `webgl` no implementa `BitmapData.draw` (el juego lo usa para animaciones y proyectiles). WebGPU solo con `?renderer=webgpu`. |
| `backgroundExecutionMode` | `'mainThread'` | Mantiene el envío de comandos con la pestaña oculta. |
| `urlRewriteRules` | fotos de `graph.facebook.com` → `/img/profile/1025.png` | Evita peticiones a Facebook. |
| `publicPath` | `/static/vendor/ruffle/0.8.0/build/<revisión>/` | URL inmutable: JS y WASM siempre de la misma versión. |

Forzar un renderizador para diagnosticar: `/play.html?renderer=canvas` (o `webgl`, `wgpu-webgl`, `webgpu`).
Ver cuál arrancó: `document.querySelector('ruffle-player').dataset.renderer`.

### Ruffle nightly (opcional)

Además de la estable 0.8.0, el servidor incluye **Ruffle 0.9.0-nightly.2026.12.12** sin modificar
(`static/vendor/ruffle/nightly/`, hashes en su `manifest.json`), solo para probar si rinde mejor:

- Activar: `/play.html?ruffle=nightly`. El navegador lo recuerda; el menú ⚙ muestra la versión en uso.
- Volver a la estable: `/play.html?ruffle=stable`.
- Con la extensión Ruffle instalada, el canal nightly usa igualmente el runtime del servidor.

Si la nightly resulta mejor y estable, se puede pasar a predeterminada. Al actualizarla, reemplazá los
archivos y el `manifest.json`, y ejecutá `tools/prepare_web_assets.py`.

### Problemas frecuentes con Ruffle

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| `Incorrect response MIME type. Expected 'application/wasm'` | Un proxy o CDN cambia el `Content-Type` | Flask ya envía `application/wasm`; revisar el proxy. |
| `CompileError` / WASM corrupto | Archivo `.wasm` modificado o subido en modo texto | Volver a copiar `static/vendor/ruffle/0.8.0/` y ejecutar `tools/prepare_web_assets.py`. |
| Pantalla negra o “no se pudo iniciar ningún renderizador” | WebGL desactivado o GPU en lista negra | Activar aceleración gráfica o probar `?renderer=canvas`. |
| Con CSP estricta no arranca | Falta `'wasm-unsafe-eval'` en `script-src` | Ver la sección CSP más abajo. |
| La extensión Ruffle carga otra versión | La extensión reemplaza el Ruffle del sitio si es más nueva | Esperado; desactivar la extensión para probar la versión del repositorio. |

Si se agrega una Content-Security-Policy: `script-src 'self' 'wasm-unsafe-eval'`, `style-src 'self' 'unsafe-inline'`
(Ruffle inyecta estilos en su shadow DOM), `worker-src blob:` (worker de `backgroundExecutionMode`).

## Flash nativo: requisitos y seguridad

Flash Player no recibe parches desde enero de 2021. **Usalo solo en un entorno aislado** que no se use
para navegar ni guarde contraseñas.

- Flash Player **32.0.0.371** (último sin el bloqueo de fin de vida, ver `FLASH.md`). Las versiones posteriores
  bloquean el contenido desde el 12 de enero de 2021.
- Navegadores: Firefox 84.0 (último con NPAPI/Flash), Chromium/Chrome ≤ 87 (PPAPI), Basilisk, FlashBrowser,
  IE11. Desactivar las actualizaciones automáticas.
- `/flash.html` muestra un aviso permanente de seguridad.

### Modo legado en Docker (recomendado)

`deploy/legacy-flash/` construye Firefox 84 + Flash 32.0.0.371 NPAPI dentro de Xvfb, accesible desde
cualquier navegador moderno del anfitrión por noVNC:

1. Conseguí `flash_player_npapi_linux.x86_64.tar.gz` de la versión 32.0.0.371 (Flash Player Archive de
   archive.org, `fp_32.0.0.371_archive.zip`) y copialo a `deploy/legacy-flash/` (está en `.gitignore`).
2. `sha256sum deploy/legacy-flash/flash_player_npapi_linux.x86_64.tar.gz` y agregá `FLASH_SHA256=<hash>` a `.env`.
3. Desde la raíz: `docker compose -f docker-compose.yml -f deploy/legacy-flash/docker-compose.legacy.yml up --build`
4. Abrí `http://127.0.0.1:6080/vnc.html` y conectá.

Medidas de aislamiento incluidas:

- `mms.cfg` con `EnableAllowList=1` y `AllowListURLPattern=<origen del juego>/`: Flash solo ejecuta SWF del juego;
  `AutoUpdateDisable=1`, `EOLUninstallDisable=1`.
- `policies.json` de Firefox: Flash permitido solo en el origen del juego (`FlashPlugin`), navegación bloqueada
  fuera de ese host (`WebsiteFilter`), sin actualizaciones ni telemetría.
- Contenedor sin privilegios: usuario sin root, sistema de archivos de solo lectura, `cap_drop: ALL`,
  `no-new-privileges`, límites de memoria y procesos, noVNC publicado solo en `127.0.0.1`.
- El contenedor todavía tiene salida a la red por la red de Compose; para bloquearla por completo, añadí una
  regla de firewall en el anfitrión o una red `internal` con un proxy de noVNC.

Para jugar de forma remota, no publiques el puerto 6080: usá un túnel SSH (`ssh -L 6080:127.0.0.1:6080 servidor`).

## Nginx

`deploy/nginx/socialempires.conf` es la configuración de referencia. Puntos clave:

- Flask ya envía `Content-Type` (`application/wasm`, `application/x-shockwave-flash`), `Content-Encoding`
  (Brotli/gzip precomprimidos) y `Cache-Control`. Nginx solo hace de proxy y cachea con `proxy_cache`.
- El `mime.types` de Nginx 1.24 ya trae `wasm` y `swf`. No pongas `types { ... }` dentro de `server`: reemplaza
  el mapa completo. Si tu Nginx es muy antiguo, agregá las líneas al propio `mime.types`.
- URLs con `/build/<revisión>/` → `max-age=31536000, immutable`. Al actualizar Ruffle o los assets, la
  revisión cambia (`tools/prepare_web_assets.py`) y los navegadores piden la nueva URL.
- CORS no hace falta: SWF, WASM y API comparten origen. Si algún día se sirve Ruffle desde un CDN, ese CDN
  debe enviar `Access-Control-Allow-Origin` con el origen del juego.

## Pruebas

```bash
pip install -r requirements-dev.txt playwright
python -m pytest -q tests/test_dual_mode.py           # contrato servidor + detección
python server.py &                                     # SQLite local
python tools/e2e_player_smoke.py --browser chromium --screenshot ruffle.png
```

El workflow `.github/workflows/compat.yml` ejecuta lo mismo en Chromium, Firefox y WebKit en cada PR.
La lista de verificación manual de ambos modos está en `docs/PLAN-COMPATIBILIDAD-DUAL.md`.
