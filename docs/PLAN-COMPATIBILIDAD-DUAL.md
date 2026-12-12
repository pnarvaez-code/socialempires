# Plan técnico: compatibilidad dual Ruffle + Flash nativo

Repositorio: `pnarvaez-code/socialempires` · base analizada: `31d0a55` (8 dic 2026) · rama propuesta: `feature/dual-flash-ruffle`

> Este documento acompaña al parche `0001-…patch` (rama `feature/dual-flash-ruffle`). Todo lo marcado
> **✔ verificado** se ejecutó durante el análisis; lo marcado **◻ sin probar aquí** requiere un entorno que no
> estaba disponible (Docker con red externa, Safari/macOS, navegadores con Flash real).

---

## 1. Resumen ejecutivo

**Diagnóstico.** El repositorio *ya tuvo* una arquitectura dual (`ruffle.html` con la API de Ruffle y `flash.html`
con `<object>`), pero una serie de commits del 7–8 de diciembre la desarmó:

| Commit | Efecto |
| --- | --- |
| `14fdaf7` | `flash.html` pasa a ser una redirección incondicional a `/ruffle.html`. |
| `ee300db` | `ruffle.html` deja de cargar Ruffle: queda un `<object>` simple que solo funciona con Flash real o con la **extensión** Ruffle. |
| `e0fc3ae` → `3fbf638` | Se restauró Ruffle y se revirtió 11 minutos después (sin motivo documentado). |

Consecuencias en `HEAD`:

1. **Navegadores modernos sin extensión no pueden jugar.** El runtime Ruffle 0.8.0 está en `static/vendor/`, se
   comprime y se versiona, pero ninguna página lo carga.
2. **Flash nativo no puede guardar.** `ruffle.html` envía `user_key=123456789`. El plugin Flash no manda cabecera
   `Origin`, y `accounts.protect_game` exige entonces un `user_key` firmado (`game_request_key`) → **HTTP 403** en
   `command.php` y el resto de la API. Con la extensión Ruffle funciona porque `fetch` sí envía `Origin`.
3. Un `after_request` global (`cache_static_30d_oci`) pisa `max-age=31536000, immutable` de las URLs con revisión
   y el `no-cache` de `/sw.js`. Si se sirve `ruffle.js` sin revisión, un navegador puede quedarse con un JS viejo
   que pide un `.wasm` con hash que ya no existe.
4. `crossdomain.xml` permite `domain="*"` con cabeceras arbitrarias.
5. `python server.py` (ejecución local del README) arranca `app.run()` **antes** de registrar el blueprint social
   y los hooks finales del archivo.
6. La suite de pruebas tiene **19 fallos** en `HEAD` (varios son estas regresiones).

**Solución.** Restaurar las dos rutas de ejecución y agregar lo que faltaba: un selector automático.

```
                 ┌──────────────── flash-detect.js (antes de bajar Ruffle) ───────────────┐
 /play.html ───► │ ?mode= > preferencia guardada > ¿plugin "Shockwave Flash" real?          │
                 └───────────┬──────────────────────────────────────────┬──────────────────┘
                             │ no (o extensión Ruffle)                   │ sí
                             ▼                                          ▼
            Ruffle 0.8.0 (API JS, WASM propio)              /flash.html  <object>/<embed>
            fetch() → Origin + user_key firmado              plugin → user_key firmado (sin Origin)
                             └──────────────► mismo backend Flask ◄─────┘
```

**Resultado verificado.** Con el parche: el juego arranca con Ruffle en Chrome headless (renderizador WebGL,
tutorial en español, `get_player_info.php` y `command.php` → 200) ✔; la detección redirige correctamente en los
cinco casos probados ✔; Nginx sirve el WASM como `application/wasm`, Brotli, `immutable`, con `X-Cache-Status: HIT`
en la segunda petición ✔; fallos de la suite: **19 → 16**, y las 6 pruebas nuevas pasan ✔. Los 16 restantes son
previos y ajenos a este cambio (sección 7).

---

## 2. Análisis de compatibilidad de Social Empires con Ruffle

### 2.1 Qué usa el SWF (inspección del bytecode descomprimido)

| SWF | Tamaño | APIs relevantes encontradas |
| --- | --- | --- |
| `SELoaderSettings.swf` (cargador propio) | 70 KB | `ExternalInterface`, `Loader`, `loadBytes`, `Security` |
| `SocialEmpires1.0.14sec-fast4.swf` | 3,1 MB | `ExternalInterface`, `SharedObject`, `Loader` (29), `loadBytes`, `ApplicationDomain`, `Security`, `crossdomain` |
| `SocialEmpires0926bsec.swf` | 3,8 MB | ídem |

No aparecen `Context3D`/`display3D` (sin Stage3D), ni `XMLSocket`/`Socket`. Todo el tráfico es HTTP al mismo
origen. Es el perfil más favorable para Ruffle.

### 2.2 Riesgos concretos

| Área | Riesgo con Ruffle | Estado / mitigación |
| --- | --- | --- |
| AVM2 general | Ruffle no cubre el 100 % de AS3 | ✔ El juego arranca y juega el tutorial con 0.8.0. Los fallos conocidos ya tienen parche en el servidor (`GAME_ASSET_ALIASES`, fallback `fx/77.swf`, esquema de goals por el Error #1007). |
| SWF ofuscados (`…sec.swf`) + `loadBytes` | Bytecode atípico | ✔ Funciona; ante regresiones de una versión nueva de Ruffle, la prueba E2E lo detecta. |
| Carga de SWF secundarios | Rutas relativas | `staticUrl` absoluto con `window.location.origin`; rutas raíz `/fonts/`, `/swf/`, `/images_new/` ya resueltas por Flask. El “wrapper SWF” que sugiere el enunciado ya existe: `SELoaderSettings.swf`. |
| ExternalInterface | Callbacks del cargador | Ruffle: `player.ruffle().callExternalInterface(nombre)`; Flash: método del `<object>`. Ambos en el parche. |
| `SharedObject` | Ruffle lo guarda en `localStorage` | Preferencias locales del cliente **no** se comparten entre modos (el progreso está en el servidor, no afecta). |
| `crossdomain.xml` / `Security` | Ruffle no aplica políticas de Flash | Irrelevante: todo es mismo origen. Solo Flash nativo lee el archivo. |
| Rendimiento móvil | CPU/GPU limitadas | `quality: 'low'`, `frameRate: 24`, `maxDevicePixelRatio: 1` en móviles (heredado de commits previos). |
| Pérdida de contexto WebGL | Pantalla negra | `webglcontextlost` con `preventDefault()` para permitir la restauración. |
| Extensión Ruffle instalada | Sustituye el Ruffle del sitio si es más nueva | Esperado. Para pruebas, desactivarla. |

### 2.3 Correcciones al enunciado original

| Supuesto del enunciado | Realidad | Qué hace el parche |
| --- | --- | --- |
| `legacy: true` en Ruffle | No existe esa opción. Las más cercanas son `playerVersion` (32) y `playerRuntime`. | No se usa. |
| `preferredRenderer` con orden de preferencia | Acepta **un** valor (`webgpu`, `wgpu-webgl`, `webgl`, `canvas`). | Bucle propio: un intento por renderizador. |
| `allowScriptAccess: "always"` | En la config de Ruffle es booleano. | `allowScriptAccess: true`. |
| `polyfills: true` | Solo sirve para reemplazar `<object>`/`<embed>`; con la API JS no hace falta. | `polyfills: false`, `favorFlash: true`. |
| Detectar con `navigator.mimeTypes[...]` | La extensión Ruffle registra un plugin falso “Shockwave Flash” → falso positivo. | Se exige `filename !== 'ruffle.js'`, el mismo criterio que usa Ruffle internamente. |
| Firefox ESR ≤ 52 | ESR 52 fue el último con *todos* los plugins NPAPI; Flash siguió en Firefox hasta 84 (y ESR 78). | La imagen Docker usa Firefox 84. |
| `types { application/wasm wasm; }` en `server` | Un bloque `types` **reemplaza** el mapa heredado; además Nginx 1.24 ya incluye `wasm` y `swf`. | La config no lo usa y lo documenta. |
| SecureToken | El juego no lo usa. La autenticación es cookie de sesión + `Origin` (Ruffle) o `user_key` firmado (Flash). | Ambas páginas envían el `user_key` firmado. |
| Integrar Ruffle | Ya estaba en el repositorio (0.8.0 con dos parches reproducibles en `tools/patch_ruffle_*.py`). | Se reutiliza; no se toca el runtime. |

---

## 3. Plan de implementación por fases

### Fase 1 — Ruffle en el frontend ✔

- `templates/ruffle.html`: se conserva el diseño actual (pantalla completa + menú ⚙) y se reemplaza el `<object>` por
  la API de Ruffle. El runtime se inyecta **solo** si el modo elegido es Ruffle.
- Flashvars como objeto JSON generado en Jinja (`game_params | tojson`), con `user_key` firmado.
- Renderizadores: `wgpu-webgl → webgl → canvas` (el backend `webgl` no implementa `BitmapData.draw`); `?renderer=` para forzar uno.
  WebGPU queda opt-in porque la wiki de Ruffle no lo recomienda en producción.

### Fase 2 — Servidor ✔

- `server.py`: hook de caché solo como valor por defecto; `crossdomain.xml` limitado al host; `__main__` al final.
- MIME: ya correcto en Flask (`web_delivery.cached_file`); verificado detrás de Nginx.
- `deploy/nginx/socialempires.conf`: proxy + `proxy_cache` (clave con `Accept-Encoding`, `proxy_cache_lock` para el
  WASM), WebSocket `/ws/social`, bloqueo de archivos ocultos.
- CORS: no hace falta (mismo origen). Solo si Ruffle se moviera a un CDN.

### Fase 3 — Detección y modo legado ✔ (Docker ◻)

- `static/flash-detect.js` (ES5, apto para IE11/Firefox 84): `?mode=` > `localStorage` > detección.
- `templates/flash.html`: página legada real con aviso de seguridad, botón a Ruffle y vaciado de cola al salir.
- `deploy/legacy-flash/`: Firefox 84 + Flash 32.0.0.371 NPAPI, Xvfb + noVNC, `mms.cfg` con lista blanca,
  `policies.json` con `FlashPlugin` y `WebsiteFilter`, contenedor sin privilegios. **◻ Sin construir aquí**: la
  sandbox no tenía salida a ftp.mozilla.org/archive.org. El tarball de Flash se aporta a mano y se verifica por SHA-256.

### Fase 4 — Pruebas y documentación ✔

- `tests/test_dual_mode.py` (6 pruebas), `tools/e2e_player_smoke.py`, `.github/workflows/compat.yml`.
- `COMPATIBILITY.md` nuevo; `README.md`, `FLASH.md`, `CHANGELOG.md` actualizados.

---

## 4. Código clave

El parche completo está adjunto. Fragmentos centrales:

### 4.1 Detección (`static/flash-detect.js`, extracto)

```js
function isRufflePlugin(plugin) {
    var filename = String(plugin.filename || '').toLowerCase();
    var description = String(plugin.description || '').toLowerCase();
    return filename === 'ruffle.js' || description.indexOf('ruffle') !== -1;
}
function nativePlugin(nav) {
    var plugin = nav.plugins && nav.plugins.namedItem('Shockwave Flash');
    if (!plugin && nav.mimeTypes) {
        var mime = nav.mimeTypes['application/x-shockwave-flash'];
        plugin = mime && mime.enabledPlugin;
    }
    return plugin && !isRufflePlugin(plugin) ? plugin : null;
}
// + ActiveXObject('ShockwaveFlash.ShockwaveFlash') para IE11
// choose(): ?mode=auto|ruffle|flash  >  localStorage  >  detección
```

### 4.2 Arranque de Ruffle (`templates/ruffle.html`, extracto)

```html
<script src="/static/flash-detect.js?v=1"></script>
<script>
  window.SE_PLAYER_CHOICE = window.SEFlashDetect.choose(window);
  if (window.SE_PLAYER_CHOICE.mode === 'flash') window.location.replace('/flash.html');
</script>
…
<script>
  var params = {{ game_params | tojson }};            // incluye user_key firmado
  params.staticUrl  = baseUrl + {{ GAME_ASSET_ROOT | tojson }};
  params.dynamicUrl = baseUrl + '/dynamic.flash1.dev.socialpoint.es/appsfb/socialempiresdev/srvempires/';
  window.RufflePlayer.config = {
    publicPath: {{ RUFFLE_ROOT | tojson }},           // …/0.8.0/build/<revisión>/
    polyfills: false, favorFlash: true,
    allowScriptAccess: true, allowNetworking: 'all', openUrlMode: 'allow',
    requireGpuRenderer: false, maxDevicePixelRatio: isMobile ? 1 : 2, logLevel: 'error'
  };
  // boot(i): createPlayer() → load({url, parameters: params, preferredRenderer: renderers[i],
  //   scale: 'showAll', forceScale: true, letterbox: 'fullscreen', wmode: 'opaque',
  //   backgroundExecutionMode: 'mainThread', urlRewriteRules: [...]})
  //   .catch(() => boot(i + 1))
</script>
```

### 4.3 Página legada (`templates/flash.html`, extracto)

```html
{% set flashvars = {..., 'user_key': game_request_key(current_account.game_generation), ...}|urlencode %}
<object id="flash-player" width="760" height="600" type="application/x-shockwave-flash" data="{{ movie_url }}">
  <param name="movie" value="{{ movie_url }}">
  <param name="allowScriptAccess" value="sameDomain">
  <param name="flashvars" value="{{ flashvars }}">
  <embed … type="application/x-shockwave-flash" flashvars="{{ flashvars }}" src="{{ movie_url }}">
</object>
```

### 4.4 Backend (`server.py`)

```diff
 @app.after_request
 def cache_static_30d_oci(response):
     p = (request.path or "").lower()
-    if response.status_code == 200 and p.endswith((".swf", ..., ".xml", ..., ".wasm")):
+    if (response.status_code == 200 and "Cache-Control" not in response.headers
+            and p.endswith((".swf", ".png", ".jpg", ".jpeg", ".gif", ".mp3", ".js", ".css", ".wasm"))):
         response.headers["Cache-Control"] = "public, max-age=2592000"
```

```diff
 @app.route("/crossdomain.xml")
 def crossdomain():
-    return send_from_directory(STUB_DIR, "crossdomain.xml")
+    # Solo lo lee Flash nativo; el juego es de mismo origen.
+    domains = CROSSDOMAIN_ALLOW (variable de entorno, lista) o request.host sin puerto
+    → <allow-access-from domain="…"/> con site-control "master-only"
```

`sessions.py` no necesita cambios. `accounts.protect_game` ya trata igual a Ruffle y a Flash; el error estaba en la
plantilla, que no enviaba el `user_key` firmado.

### 4.5 Nginx (`deploy/nginx/socialempires.conf`, extracto)

```nginx
location /static/vendor/ruffle/ {
    proxy_pass http://socialempires_app;
    proxy_cache se_static;
    proxy_cache_valid 200 30d;
    proxy_cache_lock on;
    proxy_cache_key "$scheme$host$request_uri|$http_accept_encoding";
    add_header X-Cache-Status $upstream_cache_status always;
    gzip off;   # Flask ya entrega .br/.gz precomprimidos
}
```

---

## 5. Guía de pruebas

### 5.1 Automatizadas

| Prueba | Qué valida | Dónde |
| --- | --- | --- |
| `test_ruffle_page_detects_flash_before_loading_runtime_and_signs_requests` | Detección antes de `ruffle.js`; config Ruffle; `user_key` firmado | pytest ✔ |
| `test_legacy_page_embeds_native_flash_with_signed_key_and_warning` | `<object>`/`<embed>`, clave firmada, aviso | pytest ✔ |
| `test_native_flash_request_without_origin_needs_the_signed_key` | Sin `Origin`: 403 sin clave, 200 con clave; `Origin` ajeno → 403 | pytest ✔ |
| `test_runtime_mime_types_and_cache_policy` | `application/wasm`, `application/x-shockwave-flash`, `/sw.js` no-cache | pytest ✔ |
| `test_crossdomain_policy_is_limited_to_this_host` | Sin comodín; `CROSSDOMAIN_ALLOW` | pytest ✔ |
| `test_flash_detection_logic_in_node` | Plugin real/falso, mimeTypes, ActiveX, `?mode`, storage bloqueado | Node ✔ |
| `tools/e2e_player_smoke.py` | Registro → Ruffle → `get_player_info.php` 200 → captura | Chrome ✔ · Firefox/WebKit en CI ◻ |

**Estrategia en GitHub Actions** (`compat.yml`): job `contract` (pytest, bloqueante para el modo dual; suite completa
informativa mientras existan los fallos previos), job `ruffle-e2e` en matriz Chromium/Firefox/WebKit (WebKit
informativo; Linux no equivale a Safari), y job manual `legacy-image` que construye la imagen Docker si se
configuran `vars.FLASH_TARBALL_URL` y `vars.FLASH_SHA256`.

El modo legado no se puede probar con un navegador headless: Firefox no carga plugins en modo headless. Lo
automatizable es (a) el contrato HTTP de Flash nativo, que ya cubre pytest, y (b) en una fase posterior, Selenium +
geckodriver 0.28 dentro del contenedor, sobre Xvfb, para iniciar sesión y esperar `get_player_info.php` en el log.

### 5.2 Lista de verificación manual

**Ruffle (Chrome, Edge, Firefox, Safari de escritorio; Chrome Android; Safari iOS)**

- [ ] `/` → registro → la aldea carga sin extensión instalada; consola sin errores rojos.
- [ ] `document.querySelector('ruffle-player').dataset.renderer` muestra `wgpu-webgl` (o el forzado con `?renderer=`).
- [ ] Construir, recolectar y mover una unidad; recargar (⚙ → ↻): el cambio persiste.
- [ ] ⚙ → Cerrar sesión con acciones recientes: al volver a entrar están guardadas.
- [ ] Pantalla completa (⚙ y botón del juego); rotación en móvil.
- [ ] Pestaña en segundo plano 2 minutos: al volver no hay error de sincronización.
- [ ] Vecinos, ranking de continente, ataque PvP y panel social (WebSocket `/ws/social`).
- [ ] Network: `ruffle_web_bg…wasm` llega con `Content-Encoding: br` y, en la segunda visita, desde caché.

**Flash nativo (contenedor `deploy/legacy-flash` o Firefox 84 / Chromium 87 aislado)**

- [ ] `/play.html` redirige solo a `/flash.html`; no se descarga ningún `.wasm`.
- [ ] El aviso de seguridad es visible; **Usar Ruffle** cambia de modo y lo recuerda.
- [ ] Construir y recargar: el cambio persiste (en `HEAD` daba 403).
- [ ] Cerrar sesión vacía la cola (`flushPendingCommands`).
- [ ] En el contenedor: abrir otra URL está bloqueado; un SWF de otro origen no se ejecuta.

**Regresión**

- [ ] `python -m pytest -q tests` no suma fallos respecto de la línea base (16 previos).
- [ ] `tools/test_multiplayer.py` y `tools/load_test_30.mjs` contra staging.
- [ ] Panel `/admin` y cuentas de administrador (siguen sin poder entrar al juego).

### 5.3 Rendimiento: Ruffle vs. Flash nativo

En la sandbox solo había WebGL por software (SwiftShader), así que no se midió: los números no serían
representativos. Método recomendado, en la misma máquina física:

1. Misma cuenta y aldea, ventana 1280×800, zoom por defecto, calidad `medium`.
2. 60 s en reposo + 60 s desplazando el mapa, tres repeticiones por modo.
3. Ruffle: DevTools → Performance (FPS, tiempo de scripting WASM) y el Administrador de tareas del navegador
   (CPU, memoria del proceso de la pestaña y de la GPU).
4. Flash: CPU/RSS del proceso del plugin (`plugin-container` en Firefox, `PPAPI` en Chromium) con `top`/`pidstat -r -u 1`.
5. Registrar también el tiempo hasta `get_player_info.php` (arranque) y el tamaño transferido.

Referencia de transferencia en el primer arranque con Ruffle: `ruffle.js` 134 KB y `ruffle_web_bg.wasm` 4,2 MB con
Brotli (14,6 MB sin comprimir), más los SWF del juego, que son iguales en ambos modos.

---

## 6. Riesgos y mitigaciones

| Riesgo | Prob. | Impacto | Mitigación |
| --- | --- | --- | --- |
| Una versión nueva de Ruffle rompe AS3 del juego | Media | Alto | Versión fijada (0.8.0) con SHA-256 en `manifest.json`; actualizar solo tras pasar la prueba E2E. |
| Los parches `tools/patch_ruffle_*.py` no aplican sobre otra versión | Alta al actualizar | Medio | Los scripts verifican el hash y fallan en lugar de parchear mal. Hay que portarlos o eliminarlos. |
| La extensión Ruffle reemplaza el runtime del sitio | Media | Bajo | Documentado; los parches propios son opcionales. |
| Falso positivo de Flash por la extensión | — | — | Resuelto: `filename === 'ruffle.js'` se descarta. |
| Usuario con Flash real queda en modo legado sin querer | Baja | Medio | Botón **Usar Ruffle**; `?mode=ruffle` se recuerda. |
| Flash nativo explotado por contenido malicioso | Baja (aislado) | Alto | Contenedor sin privilegios; lista blanca en `mms.cfg` y `FlashPlugin`; `WebsiteFilter`; noVNC solo en localhost. |
| WASM de 4 MB en conexiones lentas o móviles | Media | Medio | Brotli, URL inmutable y `proxy_cache`; quien usa Flash nativo no lo descarga. |
| WebGL no disponible o GPU en lista negra | Baja | Medio | Cadena de renderizadores hasta `canvas` y mensaje con solución. |
| CSP futura bloquea WASM | Baja | Alto | Documentar `'wasm-unsafe-eval'`, `worker-src blob:` y `style-src 'unsafe-inline'`. |
| Cookie de sesión sin `Secure` en OCI con HTTPS | Media | Medio | `SESSION_COOKIE_SECURE` hoy solo se activa en Render; leerla también de una variable de entorno. |
| Desfase JS/WASM por caché | — | Alto | Resuelto: el hook ya no pisa `immutable`; las plantillas usan `RUFFLE_ROOT` con revisión. |

---

## 7. Próximos pasos

1. **Confirmar el motivo del revert `3fbf638`.** El parche reintroduce Ruffle por la API. Si el revert respondió
   a un fallo concreto (renderizador, rendimiento, un dispositivo), reproducirlo con `?renderer=` y
   `tools/e2e_player_smoke.py` antes de fusionar.
2. **Recuperar los controladores de la interfaz anterior** (`game-sync.js`, `game-settings.js`, `game-viewport.js`)
   dentro del diseño del menú ⚙. `GameSyncController` añade `X-Game-Generation` y la recuperación de guardado.
   Hoy la protección contra pestañas obsoletas se apoya en el `user_key` firmado. Esto cerraría
   `test_response_is_private_responsive_and_valid_js`, `test_spanish_tutorial_and_settings_loader_are_served` y los
   dos de `test_browser_compat.py`.
3. **Revisar los otros fallos previos** (concurrencia de comandos, cash de pruebas, admin, exploración del mundo):
   no tienen relación con el reproductor, pero dejan la suite completa en rojo.
4. **Automatizar el modo legado** con Selenium + geckodriver 0.28 dentro del contenedor, sobre Xvfb.
5. **Proceso de actualización de Ruffle:** probar la nightly en staging con la matriz E2E. Pasar a la siguiente
   estable solo si pasa y si los parches propios se portaron o dejaron de hacer falta.
6. **HTTPS en OCI** + `SESSION_COOKIE_SECURE` configurable + HSTS en Nginx.
7. Retirar `stub/crossdomain.xml` (ya no se usa) y los instaladores `distr/*.exe` del repositorio, o moverlos a
   *releases*: binarios de Adobe sin parches no deberían viajar con el código.

---

## Anexo: respuestas a las preguntas clave

**¿Qué versión de Ruffle usar?** La estable fijada, **0.8.0** (etiqueta `latest` de npm, publicada el
19/11/2026), que es la que ya trae el repositorio con dos parches reproducibles. Las nightlies (`0.9.0-nightly.*`,
diarias) sirven para probar correcciones en staging, no para producción: cambian cada día y los parches propios
dependen del hash exacto del bundle.

**¿Qué implica `allowNetworking: "all"`?** Es el valor por defecto de Ruffle. Permite al SWF `navigateToURL`,
`getURL` y `ExternalInterface.call`; con `"internal"` o `"none"` esas llamadas se bloquean. Las peticiones HTTP
siguen sujetas a la política de mismo origen y CORS del navegador. Como el SWF es propio y se sirve desde el mismo
origen, el riesgo es bajo, y el impacto en rendimiento es nulo. Solo habría que restringirlo si se cargaran SWF
de terceros.

**¿Hay que modificar el SWF?** No. El SWF del juego se ejecuta sin cambios (✔ verificado). El “modo legacy” no
existe en Ruffle. El único SWF modificado es el cargador `SELoaderSettings.swf`, que ya existía para exponer
callbacks al navegador. Las incompatibilidades conocidas se resolvieron en el servidor (alias de assets, fallback
de `fx/77.swf`, esquema de goals).

**¿Qué implica servir `.wasm` desde Nginx?** El MIME correcto (`application/wasm`) permite
`WebAssembly.instantiateStreaming`, que compila mientras descarga. Sin él, Ruffle cae a una ruta más lenta o falla.
El WASM pesa 14,6 MB sin comprimir y 4,2 MB con Brotli (precomprimido en el build, sin coste de CPU por petición).
Con URL de revisión + `immutable`, el navegador no vuelve a pedirlo hasta el próximo despliegue, y
`proxy_cache_lock` evita que varias primeras visitas simultáneas lo pidan a Gunicorn a la vez.

**¿Cómo detectar Flash nativo de forma fiable?** Buscar el plugin `Shockwave Flash` en `navigator.plugins` (o vía
`navigator.mimeTypes[...].enabledPlugin`) **descartando** el que tenga `filename === 'ruffle.js'`. Es el mismo
criterio que usa Ruffle en su opción `favorFlash`. Para IE11 se intenta crear el ActiveX
`ShockwaveFlash.ShockwaveFlash`. La detección debe correr **antes** de cargar `ruffle.js` y siempre tiene que
admitir una opción manual (`?mode=`), porque ninguna heurística cubre todos los navegadores empaquetados.

**¿Qué pruebas automatizar en GitHub Actions?** Contrato del servidor (pytest), lógica de detección (Node) y E2E de
Ruffle en tres motores (Playwright), más la construcción manual de la imagen legada. Ver sección 5.1.
