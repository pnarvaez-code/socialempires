# Cliente HTML5 sobre Flask

`/html5` y `/play.html` abren el mismo cliente: Canvas 2D y módulos ES nativos, sin Flash, sin Ruffle y sin paso de compilación. Usa las cuentas, la base de datos y el formato de partida que ya tenía el servidor.

> No confundir con la edición v2 (`client/` + `backend/`, FastAPI), que es independiente y no comparte partidas con esta.

## Diagnóstico

Servidor y cliente parcial original:

| Síntoma | Causa | Arreglo |
|---|---|---|
| 404 en `/assets/images_new/CESPED.jpg` y `/assets/buildingthumbs/arbol1.jpg` | No existía ninguna ruta `/assets/`; los archivos sí estaban en disco | Ruta `GET /assets/<ruta>` en `server.py` |
| Se pide iniciar sesión una y otra vez | `app.secret_key` se generaba al azar en cada proceso: al reiniciar, o con varios workers, la sesión dejaba de valer | Clave persistente (`SECRET_KEY` o `saves/.secret_key`) |
| `/html5` muestra otro login | En el servidor, Caddy manda `/html5*` a la edición v2 y `/api/*` a FastAPI, no a Flask | Rutas en `oci/Caddyfile.socialempires` |
| `canvas is not defined`, carga infinita | Cliente parcial que nunca se subió a GitHub | Cliente nuevo completo |
| `/play.html` dependía de Ruffle | Cargaba el SWF original | Ahora sirve el cliente HTML5; el antiguo queda en `/ruffle.html`, sin enlaces |

`CESPED.jpg` es solo una miniatura; el terreno real está en `terreno*.swf`.

Primera versión HTML5 completa, que este rediseño sustituye:

| Problema | Ahora |
|---|---|
| `main.js` de 1036 líneas con todo dentro | Escenas, motor, reglas, red e interfaz separados |
| Las reglas tocaban el DOM y no se podían probar solas | `engine/world.js`, `engine/camera.js` y `game/` se prueban en Node |
| `getImageData` en cada movimiento del ratón: lento en Safari y Firefox | Máscara de clics calculada una vez por atlas y consultada una vez por fotograma |
| La caché contaba atlas, no memoria: hasta 880 MB en un iPhone | Presupuesto en píxeles: tope de 370 MB en móvil (420 MB si tiene 6 GB o más), con las poses guardadas, y de 1 GB en escritorio |
| La tienda no recordaba al juego | Ventana «Construir» con el marco, la carpa y las pestañas originales, fichas por páginas y buscador |
| Sin aliados, tema, tutorial, partículas ni transiciones | Incluidos |
| Probado solo en Chromium | Chrome, Edge, Firefox, WebKit y Safari en cada push |

## Arquitectura

| Carpeta o archivo | Función |
|---|---|
| `static/js/main.js` | Arranque: crea el motor y conecta la barra de herramientas |
| `static/js/core/` | Escenas y transición (`app.js`), ajustes y tema, sonido, formato de cifras |
| `static/js/engine/` | Bucle y dibujo, cámara, ratón y táctil, partículas, recursos con caché, mundo y rutas |
| `static/js/game/` | Producción y precios (`economy.js`), movimiento y combate (`combat.js`) |
| `static/js/scenes/` | Acceso, imperio, visita y batalla. Cada una tiene `enter`, `ready` y `leave` |
| `static/js/ui/` | Barra superior, ficha, tienda, aliados, ajustes, tutorial, diálogos e iconos |
| `static/js/net/api.js` | Cola de órdenes con reintentos seguros |
| `templates/html5.html`, `static/css/html5.css` | Página y estilos, con los colores en variables |
| `html5_api.py` | Rutas: página, sesión, registro, catálogo, partida, órdenes y batallas |
| `html5_game.py`, `html5_names.py` | Reglas que valida el servidor y nombres en español |
| `assets/html5/sprites/` | 1591 atlas WebP generados desde los SWF originales con `tools/build_html5_sprites.py` |
| `assets/html5/ui/2011/` | Piezas de la interfaz original: barras, botones, ventanas, rey Arturo… |
| `assets/html5/fonts/` | Eras Bold y Arial Rounded, las letras del juego original |

El motor no conoce las reglas: cada escena le pasa sus manejadores con `engine.bind({tap, update, overlay…})` y desaparecen al salir. Así no se acumulan al ir y volver.

El tema, las partículas y el tutorial visto se guardan en el navegador. La música, los efectos y el volumen, en la cuenta.

Los aliados usan el servicio que ya existía, `POST /api/social`. El cliente lo consulta cada minuto con la pestaña visible; no necesita WebSocket.

Todas las órdenes van a `POST /api/html5/command` con `{cmd, args, request}` y la cabecera `X-CSRF-Token`. `request` evita que un reintento de red cobre dos veces.

El combate se simula en el navegador. El servidor comprueba qué enemigos había, qué tropas salieron y el tiempo mínimo transcurrido, pero no repite la batalla: alguien que modifique el cliente podría declarar una victoria falsa y cobrar esa recompensa.

## Pruebas

Sin navegador: mapa, rutas, cámara, economía, combate y partículas.

```bash
node --test tests/js/*.test.mjs
```

Reglas, API, cuentas y recursos:

```bash
python -m pytest -q tests/test_html5.py tests/test_html5_legends.py tests/test_html5_shop.py tests/test_html5_wilds.py
```

En un navegador, contra un servidor de pruebas (crea cuentas nuevas, no usar en producción):

```bash
node tests/e2e/html5.js http://127.0.0.1:5050 --browser chrome --shots /tmp/capturas
```

`--browser` admite `chromium`, `chrome`, `msedge`, `firefox` y `webkit`. `--only` elige recorridos: `partida`, `batalla`, `vecinos`, `aliados`, `ajustes`, `menu`, `maquinas`, `legendarios`, `templos`, `fortaleza`, `misiones`, `atras`, `pages`, `memoria`, `movil`, `ejercito` y `fluidez`. Falla con cualquier error de consola, respuesta 4xx/5xx o petición de Ruffle o SWF. El servidor admite 20 registros por IP cada 15 minutos: para repetir muchas veces, usa una base de datos nueva. `tienda`, `maquinas`, `legendarios`, `templos`, `fortaleza`, `misiones` y `ejercito` necesitan la misma `LOCAL_DATABASE_PATH` que el servidor y `pages`, que este tenga `PAGES_ORIGIN=http://localhost:5051`.

`fluidez` mide los FPS moviendo el mapa y exige 55. En la batalla las tropas se refuerzan dentro del navegador, porque se prueba el flujo y no el equilibrio.

Safari de verdad, en un Mac:

```bash
sudo safaridriver --enable && pip install selenium && python tests/e2e/safari.py http://127.0.0.1:5050
```

`.github/workflows/html5.yml` ejecuta todo en cada push. Sus máquinas no tienen tarjeta gráfica, así que allí el mínimo es de 20 FPS y solo detecta bloqueos.

## Menú

El botón «Menú» reúne sonido, juego, cuenta, ayuda y comunidad (`static/js/ui/settings.js`; servicios en `html5_menu.py`).

- **Clima, ciclo, luces, nieve, sangre, tamaño, calidad, tema e idioma** se guardan en cada dispositivo; el sonido, en la cuenta. El cielo (`engine/sky.js`) sale de la hora: un día dura 16 minutos. La nieve se activa sola del 1 de diciembre al 6 de enero, salvo que el jugador elija.
- **En línea:** jugadores con el juego visible en los últimos 150 segundos.
- **Mis compras:** gasto de cash desde que existe esta versión.
- **Comunidad y reportes:** se gestionan en `/admin`. Las redes sin enlace no se muestran.
- **Recuperar contraseña:** `bash oci/correo.sh` en el servidor (usa `tools/configurar_correo.py`) pide los datos SMTP, prueba el envío y los guarda en `saves/correo.json`.
- **Inglés:** `core/english.js`. Las pruebas fallan si queda un texto sin traducir.

## Interfaz de 2011

La pantalla usa las piezas del cliente original, no imitaciones. `tools/build_html5_ui.py` las extrae una sola vez de `SocialEmpires1.0.14sec-fast.swf` con FFDec y las guarda en WebP; el navegador nunca abre un SWF:

```bash
python tools/build_html5_ui.py --ffdec ruta/a/ffdec-cli.jar
```

- El escenario original medía 760×600. En CSS, `--u` es un píxel de aquel escenario: toda la interfaz crece o encoge a la vez y conserva las proporciones.
- `static/js/ui/dock.js` lleva el pergamino inferior (aliados, flecha, BUILD, batallas, regalos), los submenús de madera, el zum y los objetivos del rey.
- De serie el mapa es de día y despejado, como en 2011. El clima y la noche se activan en el menú.
- En móvil son las mismas piezas recolocadas.

### Zoom y nitidez

- Alejando del todo cabe el mapa entero en cualquier pantalla (`minZoom` en `camera.js`).
- De lejos cada atlas se dibuja con una copia a la mitad o a la cuarta parte (`Sprite.view` en `assets.js`); si falta memoria se suelta la grande.
- Calidad **Ultra**: el lienzo se dibuja al doble o más, hasta 4K. La automática la prueba una sola vez por ordenador y la conserva solo si va fluida; en móvil hay que elegirla en Menú → Calidad gráfica.

### Bono diario

`html5_game.py` (`daily`) y `static/js/ui/daily.js`. Los premios salen de la configuración original (`DAILY_BONUS_CONFIG`): 250 de oro, un héroe, 1 de cash, un héroe y 3 de cash. El día cambia a las 00:00 UTC; si se salta uno, la serie empieza de nuevo. Comparte `bonusNextId` y `timestampLastBonus` con el cliente Flash.

## Islas y misiones

Los datos están en `html5_quests.py`; las reglas, en `html5_game.py` (`isle_items`, `start_skirmish`, `finish_skirmish`, `count_for`).

- **Islas** (`ISLES`): las 35 que tienen mapa en `villages/quests`, con el terreno, las parcelas, el desembarco y el oro del cliente de 2011. Con cada victoria se abre una estrella más. Como en el original, dos y tres estrellas duplican y triplican las tropas (hasta `CROWD`; lo que falta se suma a la vida) y en los imperios suben vida y ataque un 10 y un 20 %. Repetir una dificultad ya ganada paga la cuarta parte.
- **Cómo se ganan** (`goal`): `all`, derrotar a todos; `hall`, destruir el ayuntamiento (también al atacar a otro jugador o a un vecino: basta con uno, y si no tiene ninguno es `all`); `relic`, proteger la reliquia 5 minutos (el primer premio de la supervivencia original) o acabar antes con sus 33 oleadas; ahí no se pierde ninguna tropa y los jefes andan despacio, como en 2011. En las islas de trolls los prisioneros humanos pelean de tu lado, y en la de los kamikazes la isla presta los suyos y los cañones de fuego (`lent`).
- **Kamikazes:** al llegar a su objetivo explotan una sola vez (500 de daño en 5×5 casillas, y en un edificio una vez por cada casilla alcanzada) y mueren. Solo atacan cuando se les ordena. A diferencia del original, no dañan a los tuyos ni hacen estallar a otros.
- **Simplificado:** los jefes (gólem, perforarrocas y dragones) están en la isla desde el principio, sin las gemas, braseros ni puertas que los despertaban.
- **Encargos del rey** (`OBJECTIVES`): 181, casi todos con su número de misión original. El rey enseña el primero sin cobrar y «Objetivo n de 181» abre la lista, donde se cobran en cualquier orden. Los que dependían de otros jugadores (pedir ayuda a amigos, regalos) o de sucesos del mapa antiguo no están. Los de número 2000 en adelante son nuevos, para que cada isla tenga el suyo.

### Qué falta respecto a 2011

Tres mapas de supervivencia (Cielo sitiado, Reino helado y Tierra perdida) y las islas del huevo: sus mapas no están entre los archivos conservados. El escudo y las medallas de JcJ y el botón «assist» de los aliados: dependían de servicios de Social Point que este servidor no tiene.

## Lo silvestre

`html5_wilds.py` hace las cuentas de `core.MapInitializer`, del cliente de 2011, cada vez que se abre la partida. Sin ellas una cuenta nueva no tenía ni una roca y las misiones de picar piedra y oro no se podían cumplir.

- **Bosques, rocas y vetas:** se completan hasta 3 grupos de rocas, 3 de vetas, 10 arboledas y 100 árboles sueltos, siempre en parcelas que no son del jugador y están a dos como mucho. Nunca encima de nada, ni en el centro de la parcela (ahí va el cartel de «Se vende»), ni por donde llegan los trolls. Con todo el mapa comprado no crece nada. Las rocas y vetas que queden dentro de tu tierra se pueden quitar.
- **Animales sueltos:** 7 ovejas, 7 vacas y, desde el nivel 11, 6 caballos; como mucho 20 al día de cada uno. Van aparte del mapa (`wild` en el guardado) y no son de nadie hasta que una unidad se les acerca a 4 casillas (`capture`). Entonces van solos a su rancho si hay sitio, o al ayuntamiento. Los que quedan dentro de una parcela recién comprada pasan a ser tuyos.
- **Ranchos** (`RANCHES`): las ovejas, las vacas y los jabalíes trabajan en el suyo.
- **Distinto de 2011:** allí cada recogida gastaba un animal y solo ellos podían trabajar en los ranchos. Aquí no se gastan y los aldeanos siguen sirviendo, para que nadie pierda lo que ya le funciona.

## Movimiento original

Datos tomados del programa original de 2011:

- **Velocidad:** cada unidad tiene la suya en `config/original_speeds.json`, en píxeles por fotograma a 30 fps sobre el eje de la pantalla que más avanza. La configuración del servidor traía 20 para todas.
- **Aldeanos:** 5 píxeles, 6 desde el tercer ayuntamiento, y 2 más con el gimnasio.
- **Grupos:** forman un cuadro que crece desde la casilla pulsada. Lo que vuela va en línea recta.
- **En reposo** miran a otro lado de vez en cuando, y reaccionan a un enemigo a 10 casillas.
- **Cursores:** la espada, el hacha, el pico y la flecha de entrar del original salen al apuntar con tropas elegidas; un enemigo manda sobre las unidades propias que lo tapen.
- **Ayuntamiento:** se elige aunque lo tapen torres, y lo que lo cubre se vuelve transparente. Otro toque en el mismo sitio elige el edificio de detrás. Los aldeanos salen al claro más cercano a la vista (`free_tile_near`).
- **Doble clic (o doble toque):** elige hasta 20 unidades del mismo oficio a 10 casillas o menos. Con Mayús se suman a las ya elegidas.

## Edificios con menú

- **Máquina del tiempo** (1463): seis relojes de arena que se compran con cash y adelantan recursos, entrenamientos y esperas de batalla (`time_buy`, `time_use`).
- **Máquina del clima** (373): seis paisajes; cada uno se desbloquea una vez (`skin`).
- Puertos, zepelines y arena abren Batallas; mercado aliado, mesa redonda y embajadas, Aliados; el almacén de unidades, la pestaña Almacén.

### Edificios legendarios

Reglas en `html5_legends.py`, ventanas en `static/js/ui/legends.js`. Los datos se guardan en las mismas claves de `privateState` que usaba el cliente Flash.

| Edificio | Qué hace |
| --- | --- |
| Cementerio (486) | Guarda las unidades perdidas en las islas (10 tumbas, ampliable de 5 en 5) y las revive con pociones |
| Tumba (239) y altar de los héroes (150) | Reviven héroes con oro y los contratan con cash |
| Altar de sacrificios (225) | Cambia unidades por una vigésima parte de su precio en oro |
| Templo del dragón supremo (1394) | Doce ofrendas, 48 horas entre una y otra; al final sale el Bahamut supremo |
| Templos de Cuyo (9510), de John (9511) y de Pedro (9512) | Igual que el del dragón supremo, con sus propias ofrendas; `tools/build_hero_temples.py` los anima a partir de `tools/art/templo_*.webp`: el personaje de la cima, las llamas, las gemas y los destellos |
| Nidos de dragones (1233) y de monstruos (1255) | Diez cuidados por cría, uno cada 6 horas |
| Academia de jinetes (1345) y doma (1346) | Forman jinetes y los unen a su dragón |
| Mezclador de almas (1529) | Convierte dos unidades en otra: una silueta entre humo anuncia el resultado y con cash se cambia por otra cada vez más fuerte (`mix_souls`, `mix_boost`, `mix`) |
| Academia de magia (416) | Enseña hechizos, que se lanzan en las islas con maná |
| Mina del tesoro (218) | Una pieza de colección al día |
| Criadero (226) y establo (227) | Dos animales iguales crían otro; caballo y soldado forman un caballero |
| Escudo (1358) y potenciador (1359) | Mitad de daño y torres el doble de rápidas a su alrededor |

Las 23 colecciones están en Menú → Juego → Colecciones. Diferencias con el original: cada isla ganada da siempre una pieza de jefe y otra de las colecciones del templo; los regalos de pociones entre amigos no existen; el hechizo «Límite instantáneo» y las águilas (185-187 y 217) no tienen efecto.

## Imágenes en los reportes

Hasta tres por reporte: elegidas, arrastradas, pegadas o capturadas del juego. El navegador las reduce a JPEG y el servidor solo admite JPG, PNG o WebP de hasta 900 kB. Se ven en el panel de administración y se borran al cerrar el reporte.

## GitHub Pages

Pages solo sirve archivos: aloja la página, el programa y los dibujos (unos 555 MB), y las cuentas y partidas siguen en el servidor de Oracle. `tools/build_pages.py` prepara la carpeta y `.github/workflows/pages.yml` la publica en cada push.

1. Desplegar antes esta versión en Oracle, que es la que acepta conexiones desde Pages.
2. En GitHub: **Settings → Pages → Source → GitHub Actions**.
3. Si la primera publicación se rechaza por la rama: **Settings → Environments → github-pages → Deployment branches** y añadir `feature/html5-modern`.
4. **Actions → GitHub Pages → Run workflow**, o esperar al siguiente push.

El servidor solo admite la dirección de `PAGES_ORIGIN` (por defecto `https://pnarvaez-code.github.io`; vacía, lo desactiva). Como los navegadores bloquean las cookies entre webs distintas, allí la sesión firmada viaja en la cabecera `X-Session` y se guarda en el navegador (`pages_access.py`).

## Personajes en alta definición

`assets/html5/hd` contiene una segunda versión, más nítida, de los personajes pequeños (reposo y marcha y, cuando cabe, ataque, caída y trabajo). El cliente la carga después de la normal, solo si el zoom la aprovecha y dentro de un límite de memoria (240 MB en escritorio, 56 MB en pantallas táctiles). La genera `tools/build_html5_hd.py`.

`assets/html5/puppets` guarda los personajes grandes (dragones, dioses, monstruos) y los edificios como **marionetas**: las piezas sueltas del SWF original, hasta al doble de su tamaño, y las posiciones de cada una en cada fotograma. El navegador las compone al dibujar, como hacía Flash, así que un dragón de 900 píxeles se ve nítido con un solo archivo de unos cientos de KB. Las genera `tools/build_html5_puppets.py` y las dibuja `static/js/engine/puppet.js`. Las máscaras de Flash se aplican al convertir (`Movie.clipped`), así que las piezas ya salen recortadas.

Si en pantalla hay más personajes distintos de los que caben en memoria, `assets.js` (`allot`) reduce poco a poco los que más ocupan en vez de dejar a algunos con el atlas pequeño estirado. Las piezas que solo salen al caer van en una lámina pequeña dentro del `.bin`. Cuando un dibujo no cabe entero a buen tamaño, antes que el cuerpo ceden los efectos fugaces (fuego, brillos). La prueba `ejercito` de `tests/e2e/html5.js` pone cuarenta gigantes distintos en un móvil y falla si alguno sale pixelado.

`assets/html5/thumbs` son las miniaturas de la tienda a 240 × 240 (las originales miden 90 × 90): los edificios se componen desde su marioneta y los retratos se amplían con Real-ESRGAN. Las genera `tools/build_html5_thumbs.py`.

`config/patch/epic_dragons.json` añade los 87 dragones épicos, jinetes, colosos y la diosa del fuego cuyo dibujo estaba en el proyecto pero no en el catálogo. Su vida y su ataque siguen la progresión de los vecinos de la misma serie.

- En memoria se guardan enteras, a la mitad o a la cuarta parte según el zoom, con un límite de 90 millones de píxeles (24 en pantallas táctiles).
- Si el equipo va justo, cada pose se monta una vez, se guarda y se repite a 10 por segundo; solo después se baja la resolución.
- Los originales iban a 24 o 30 dibujos por segundo; entre uno y otro, `between` y `drawPuppet` mueven cada pieza poco a poco, así que se ven a los 60 de la pantalla. Solo enlaza dibujos hechos con las mismas piezas.
- Unos sesenta personajes de `hd` se dibujaron en 2011 a 7 por segundo. `tools/build_tweens.py` les añade los dibujos intermedios (`mids` en su JSON) con la red RIFE, y deja el original cuando el intermedio saldría borroso o incompleto.
- Si faltan o el navegador no sabe descomprimirlas, se usa el atlas normal. La caída al morir siempre sale del atlas.

## Tienda

`html5_shop.py` decide qué se vende. Están a la venta todos los personajes con dibujo salvo los trolls que atacan el imperio, y las torres, murallas, cuarteles, casas y adornos de todas las civilizaciones. Las pocas unidades sin precio en el catálogo lo reciben según su vida y su ataque. Los ayuntamientos se siguen consiguiendo mejorando el anterior.

Los paquetes salen de `offer_packs` del catálogo original, sin los repetidos ni la promoción de otros juegos. Hay tres clases: lote fijo, premio único con la probabilidad de cada artículo a la vista, y súper caja misteriosa en tres tamaños (la grande asegura un premio raro). El sorteo se hace en el servidor (`pack_buy`) y los premios van al almacén.

La velocidad de los personajes se elige en el menú: original, rápida (la inicial, el doble) o muy rápida (el triple).

Cuyo no sale de su SWF, que traía el suelo pegado a los pies: `tools/build_cuyo.py` monta su reposo, galope, mordisco y caída con las 20 poses de `tools/art/cuyo_poses.webp`. Su retrato está en `assets/html5/thumbs/`; un archivo ahí sustituye a la miniatura original de cualquier artículo.

Su amigo John Narváez, el guerrero felino, se monta igual con `tools/build_john.py` y las doce poses de `tools/art/john_poses.webp`: respira y saluda, corre, ataca con el «salto del techo» y cae. Su fuerza y su vida son las de su ficha.

Los edificios se colocan en serie: tras el primero el cursor sigue armado hasta pulsar «Terminar» (o Esc, o el botón derecho), y BUILD se abre en la página del último artículo comprado, señalado con una cinta.

Social Wars (1344) y Dragon City (1527) están en Maravillas y al principio de Edificios y Decoraciones (`LANDMARKS` en `static/js/ui/shop.js`). Pedro Narváez (9502), como Cuyo y John, es un personaje propio: se genera con `tools/build_pedro.py`. Los tres son tan altos como los colosos originales (`COLOSSAL` en `html5_api.py`) y su atlas `hd` trae todas las animaciones.

En Personajes hay una sola ficha por dibujo (`copies()` en `html5_shop.py`): las misiones usaban copias del mismo personaje. Quien ya tenga una copia la conserva. Los distintos que se llamaban igual tienen nombre propio en `TWINS` (`html5_names.py`).

Desde el almacén se puede vender (`sell_stored`) y se recupera el precio entero de la tienda. Lo que llegó más barato devuelve solo lo que costó (`note` y `worth` en `html5_game.py`): las piezas de un paquete rebajado, lo que sale del mezclador, del establo de doma o de montar un dragón (la suma de lo que costaron los que entraron) y las tropas entrenadas con el descuento de la herrería o la universidad. Si no, mezclar dos magos de 300 de oro y vender el resultado daría oro y cash sin fin. Lo que se compra con dinero devuelto no da experiencia otra vez (`refund` y `fresh`). `tests/test_html5_economy.py` prueba cada artículo por todos los caminos y miles de órdenes al azar: nadie puede acabar con más de lo que tenía.

Las unidades que el original no vendía ni entrenaba traen en el catálogo un precio de relleno (un perforaarenas de 10 000 de vida por 100 de oro): cuestan, como poco, lo que vale su fuerza (`price` en `html5_shop.py`).

## Nada desaparece sin querer

- Las tropas que caen en el propio imperio se levantan a los doce segundos; solo se pierden en las batallas.
- «Almacén» pide confirmación. Lo guardado, y las tropas del almacén del cliente antiguo, se colocan desde Construir → Almacén.
- Los elementos que el catálogo no reconoce se apartan en `unknownItems` y no se borran.
- `bash oci/cuentas.sh` compara todas las cuentas con todas las copias; con `--recuperar` devuelve lo que falte a su sitio (o al almacén si está ocupado) y repone el ayuntamiento. No usa copias anteriores a un reinicio de la partida. `--limpiar` quita lo que una recuperación antigua trajo de ellas.

## Origen de las peticiones

Cada orden exige sesión, `X-CSRF-Token` y que `Origin` sea el propio sitio o GitHub Pages (`PAGES_ORIGIN`). Para no confiar en la cabecera `Host` recibida, añade al `.env` del servidor los nombres válidos; con cualquier otro se responde 400:

```
TRUSTED_HOSTS=socialempires.duckdns.org
```

## Despliegue en Oracle Cloud

La guía está en [`oci/README.md`](../oci/README.md).

## Ataques, sonidos y mapa de batallas

- **Efectos.** `assets/fx/*.swf` (arte original) se convierte en láminas WebP con `tools/build_html5_fx.py`, que también aplica los resplandores y cambios de color que Flash hacía al vuelo. `config/original_attacks.json` recoge qué proyectil o rayo llevaba cada personaje en el cliente original; `tools/build_attack_effects.py` lo junta todo en `assets/html5/fx/effects.json` y asigna por elemento un efecto original a quien no salía en ese cliente (los dragones más recientes). Los dibuja `static/js/game/attacks.js`.
- **Sonidos.** `tools/build_html5_sounds.py` extrae los sonidos originales de combate y sintetiza los que nunca existieron. Cada personaje tiene en `effects.json` una mezcla propia (base, voz y tono); `tests/test_html5.py` comprueba que no se repite ninguna. Los reproduce `playMix` en `static/js/core/audio.js`, con límite de voces y volumen según la distancia, y con un eco corto en equipos de escritorio. Al llegar el golpe suena el material de quien lo recibe (`materialOf` en `static/js/scenes/common.js`: carne, armadura, piel, madera o piedra), y cada personaje responde con su voz al elegirlo y al darle una orden (`greet`).
- **Mapa.** `tools/build_html5_maps.py` amplía los mapas de islas de 2011; `static/js/ui/isles.js` coloca encima los botones, cintas y estrellas.
- **Señalar y arrastrar.** Una unidad se elige por cualquier píxel de su dibujo (`Engine.pick`) y se mueve arrastrándola; con el dedo solo se arrastra lo ya elegido.

## Suelo de los mapas

- Con la memoria llena solo se encoge el detalle de los personajes (`load` en `assets.js`). El suelo, los edificios y los árboles se cargan siempre enteros: el motor recorta cada pieza contando con su tamaño original.
- Cada loseta se dibuja centrada en su parcela y monta un poco sobre la vecina (`drawLand`). Las de costa traían el punto de anclaje corrido y dejaban rendijas.
- `clean_edge`, en `tools/build_html5_sprites.py`, quita la raya de arena que varias losetas originales llevan en el borde.
- La prueba `ejercito` llena la memoria de dragones, desembarca en una isla y mira a cuatro distancias que no asome el mar entre la tierra.

## Tamaños, resaltado y misiones

- `config/unit_sizes.json` dice cuánto se agranda cada personaje para no quedar diminuto junto a los dragones. Lo genera `tools/build_unit_sizes.py` a partir de la altura real de cada dibujo. Solo cambia el dibujo: la vida, el ataque y el sitio que ocupa son los de siempre. En Opciones → «Tamaño de los personajes» se vuelve al original de 2011.
- El dragón supremo, Cuyo, John y Pedro solo se consiguen en su templo (`HEROES` en `html5_legends.py`): la tienda los enseña con candado, y no entran en paquetes ni salen de la mezcladora de almas. Quien ya los tenía los conserva. En el templo, cada ofrenda que falta se puede pagar con cash al mismo cambio que en la tienda (`cash_offer`) y «Completar con cash» paga de una vez el resto y las esperas (`temple_finish`).
- El edificio elegido conserva sus colores y lleva un borde dorado fino; lo que se va a quitar, o no cabe donde se quiere poner, se tiñe de rojo. Se dibuja por encima de lo que lo tape (`drawMarks` en `engine.js`). Los personajes elegidos conservan sus colores y llevan en el suelo el aro de 2011: amarillo los tuyos, rojo los enemigos y plateado los demás (`drawRing`).
- El botón «Ir» de cada misión usa el mismo contador que el servidor (`go`, en `objective_row`) y lo resuelve `static/js/ui/guide.js`. La orden `objectives` cobra de una vez todas las cumplidas.
- En las islas solo se espera para repetir una estrella ya ganada.

## Aplicación de Android (APK)

`android/` es una aplicación mínima en Java, sin bibliotecas: abre `https://socialempires.duckdns.org/play.html` a pantalla completa. Las partidas siguen en el servidor, así que al desplegar una versión nueva del juego no hace falta publicar otra APK.

- **Obtenerla:** GitHub → Actions → «APK de Android» → última ejecución → `SocialEmpires-apk`. También se abre la carpeta `android/` en Android Studio.
- **Botón «atrás»:** la aplicación llama a `window.socialEmpires.back()` (`static/js/main.js`), que cierra lo último abierto; si devuelve `false`, sale a la segunda pulsación.
- **Firma:** sin configurar nada se firma con una clave de pruebas distinta en cada compilación, y Android obliga a desinstalar la anterior para actualizar. Para una firma fija se crean en el repositorio los secretos `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD` y `ANDROID_KEY_ALIAS`. Nunca se sube el archivo de la clave: el repositorio es público.
- **Otra dirección:** se cambia `GAME` en `android/app/build.gradle` y el enlace de `sin-conexion.html`.
- `android/probar.sh` la instala en un Android virtual y comprueba que abre, el botón «atrás» y el aviso sin conexión.

En navegadores compatibles el juego también se instala desde el menú («Añadir a pantalla de inicio»), con `assets/html5/app/manifest.webmanifest`. Los iconos salen de `tools/build_app_icons.py`.
