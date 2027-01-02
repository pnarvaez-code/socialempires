#!/usr/bin/env node
// Prueba de extremo a extremo en navegadores reales, con ratón y toques reales.
//   node tests/e2e/html5.js [URL] [--shots carpeta] [--browser chromium|chrome|msedge|firefox|webkit]
//                           [--only partida,clasico,batalla,vecinos,tienda,aliados,ajustes,menu,maquinas,legendarios,templos,fortaleza,misiones,atras,pages,memoria,movil,ejercito,ataques,fluidez] [--fps 55] [--serial]
// «tienda», «maquinas», «legendarios», «templos», «fortaleza», «misiones» y «ejercito» necesitan LOCAL_DATABASE_PATH (la base del servidor) y «pages», que el servidor tenga PAGES_ORIGIN=http://localhost:5051.
// Crea cuentas nuevas: úsalo contra un servidor de pruebas, no contra producción.
const playwright = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs');
const http = require('http');
const path = require('path');
const args = process.argv.slice(2);
const option = (name, fallback) => (args.includes(`--${name}`) ? args[args.indexOf(`--${name}`) + 1] : fallback);
const base = args[0] && !args[0].startsWith('--') ? args[0] : 'http://127.0.0.1:5050';
const shots = option('shots');
const only = option('only')?.split(',');
const browserName = option('browser', 'chromium');
const minimumFps = Number(option('fps', 55));
const PASSWORD = 'clave-segura-123';
const problems = [];
const results = [];

function check(condition, text) {
  results.push([Boolean(condition), text]);
  console.log(`${condition ? '  ok  ' : ' FALLO'} ${text}`);
  if (!condition) throw new Error(text);
}

class Tester {
  constructor(context, page, label) { Object.assign(this, { context, page, label, notes: [], calls: new Set(), since: Date.now() }); }

  // Lo último que se habló con el servidor y cómo estaba la página: sale en el registro cuando un recorrido falla.
  note(text) { this.notes.push(`${((Date.now() - this.since) / 1000).toFixed(1)} s ${text}`); if (this.notes.length > 14) this.notes.shift(); }
  async explain() {
    const state = await Promise.race([new Promise(resolve => { setTimeout(() => resolve('la página no responde'), 5000); }), this.state(() => {
      const { app, engine, eco } = window.socialEmpires;
      const text = id => document.getElementById(id)?.innerText.replace(/\s+/g, ' ').slice(0, 160);
      return JSON.stringify({ view: document.body.dataset.view, mode: document.body.dataset.mode, panel: text('panel'), toasts: text('toasts'), dialog: text('dialog'), chosen: [...engine.selection].map(entity => entity.row),
        busy: app.home?.settling, now: eco.now(), frame: engine.stats.frame, queues: engine.world?.entities.filter(entity => entity.row[7]?.queue?.length).map(entity => entity.row), resources: eco.state?.resources,
        workers: engine.world?.entities.filter(entity => entity.id === 500).map(({ x, y, hp, dead, order, path }) => ({ x: Math.round(x), y: Math.round(y), hp, dead, order: order?.kind, target: order?.target && [order.target.id, order.target.x, order.target.y], steps: path?.length })) });
    }).catch(error => error.message)]);
    return [...this.notes, state].map(line => `       ${this.label}: ${line}`).join('\n');
  }

  static async open(browser, label, options = {}) {
    const context = await browser.newContext({ viewport: { width: 1366, height: 768 }, locale: 'es', ...options });
    const page = await context.newPage();
    page.setDefaultTimeout(25000);
    page.on('console', message => { if (['error', 'warning'].includes(message.type())) problems.push(`${label} consola: ${message.text()}`); });
    page.on('pageerror', error => problems.push(`${label} excepción: ${error.name}: ${error.message}\n${error.stack}`));
    page.on('response', response => { if (response.status() >= 400) problems.push(`${label} HTTP ${response.status()} ${response.url()}`); });
    page.on('request', request => { if (/ruffle|\.swf/i.test(request.url())) problems.push(`${label} pide Flash: ${request.url()}`); });
    const tester = new Tester(context, page, label);
    page.tester = tester;
    page.on('request', request => { if (request.url().includes('/api/')) tester.calls.add(request); });
    for (const name of ['requestfinished', 'requestfailed']) page.on(name, request => tester.calls.delete(request));
    page.on('request', request => { if (request.method() === 'POST') tester.note(`→ ${new URL(request.url()).pathname} ${(request.postData() || '').slice(0, 120).replace(/"password[^,}]*/g, '')}`); });
    page.on('response', async response => { if (response.request().method() === 'POST') tester.note(`← ${response.status()} ${new URL(response.url()).pathname} ${(await response.text().catch(() => '')).slice(0, 160).replace(/"csrf[^,}]*/g, '')}`); });
    return tester;
  }

  async shot(name) { if (shots) await this.page.screenshot({ path: `${shots}/${name}.png` }); }
  state(run, value) { return this.page.evaluate(run, value); }
  until(run, value, timeout = 25000) { return this.page.waitForFunction(run, value, { timeout, polling: 100 }); }

  async register(path = '/play.html', { tutorial = false, origin = base } = {}) {
    const { page } = this;
    this.user = `e2e${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}`;
    await page.goto(origin + path);
    await page.locator('#tab-register').click();
    await page.fill('#username', this.user);
    await page.fill('#email', `${this.user}@example.com`);
    await page.fill('#password', PASSWORD);
    await page.locator('#auth-submit').click();
    await this.until(() => document.body.dataset.view !== 'auth' || document.getElementById('auth-error').textContent);
    const refused = await page.locator('#auth-error').textContent();
    if (refused) throw new Error(`registro rechazado: ${refused}`);
    await this.playing();
    if (!tutorial) await page.locator('#coach-skip').click();
  }

  playing() { return this.until(() => document.body.dataset.view === 'game'); }

  // Irse con un dibujo a medio abrir lo corta, y WebKit lo apunta como error: se deja de pintar y se espera a los que vienen de camino.
  async leave(go = () => this.page.goto('about:blank')) {
    await this.state(() => window.socialEmpires.engine.hide());
    await this.until(() => !window.socialEmpires.memory().busy);
    // También las peticiones, como el aviso de «sigo en línea».
    for (let turn = 0; this.calls.size && turn < 100; turn += 1) await this.page.waitForTimeout(50);
    this.calls.clear();
    await go();
  }
  reload() { return this.leave(() => this.page.reload()); }

  // Punto de la pantalla de una casilla o entidad; centra la cámara si hace falta.
  async point(target) {
    return this.state(async wanted => {
      const { engine } = window.socialEmpires;
      const tile = wanted.id === undefined ? wanted : engine.world.entities.find(entity => entity.id === wanted.id && !entity.dead && (!wanted.enemy || entity.side === 1));
      if (!tile) throw new Error(`no hay ${JSON.stringify(wanted)}`);
      const lift = tile.unit ? 32 : tile.width ? 27 * tile.height : 14;
      engine.camera.halt();
      const at = () => engine.toScreen(54 * (tile.x - tile.y), 27 * (tile.x + tile.y) - lift);
      const free = spot => spot.x > 0 && spot.y > 0 && spot.x < engine.width && spot.y < engine.height && document.elementFromPoint(spot.x, spot.y) === engine.canvas;
      if (!free(at())) { engine.center(tile.x, tile.y); await new Promise(resolve => setTimeout(resolve, 60)); }
      if (!free(at())) { engine.camera.y += 150 / engine.camera.zoom; await new Promise(resolve => setTimeout(resolve, 60)); }
      return at();
    }, target);
  }

  async click(target, options) {
    const { x, y } = await this.point(target);
    if (this.touch) await this.page.touchscreen.tap(x, y); else await this.page.mouse.click(x, y, options);
    await this.page.waitForTimeout(60);
  }

  async deselect() { await this.page.keyboard.press('Escape'); }

  // Escribe el nombre en el buscador de la tienda: la ficha queda en la primera página.
  async find(id) {
    const name = await this.state(item => window.socialEmpires.app.catalog.get(item).name, id);
    await this.page.fill('#shop-search', name);
    return this.page.locator(`#shop-cards [data-item="${id}"]`);
  }

  async buy(id, tab, tile) {
    const { page } = this;
    await page.locator('[data-tool="shop"]').click();
    await page.locator('.tab', { hasText: tab }).click();
    const before = await this.count(id);
    await (await this.find(id)).click();
    await this.click(tile);
    await this.until(([item, amount]) => window.socialEmpires.engine.world.entities.filter(entity => entity.id === item).length > amount, [id, before]);
    await page.keyboard.press('Escape');
    await this.until(() => !window.socialEmpires.engine.ghost);
  }

  count(id) { return this.state(item => window.socialEmpires.engine.world.entities.filter(entity => entity.id === item && !entity.dead).length, id); }
  resources() { return this.state(() => ({ ...window.socialEmpires.eco.state.resources })); }

  async claim(id) {
    await this.until(wanted => window.socialEmpires.app.home.objective?.id === wanted && document.getElementById('claim'), id);
    await this.page.locator('#claim').click();
    await this.until(wanted => window.socialEmpires.app.home.objective?.id !== wanted, id);
  }

  // Las piezas fijas de la pantalla caben enteras, no se pisan y usan las fuentes del juego.
  async layout(name) {
    const wrong = await this.state(async () => {
      await document.fonts.ready;
      const boxes = ['level', 'resources', 'corner', 'options', 'zoom', 'goals-button', 'objective', 'dock', 'minimap'].map(id => [id, document.getElementById(id).getBoundingClientRect()]).filter(([, box]) => box.width);
      const found = boxes.filter(([, box]) => box.left < 0 || box.top < 0 || box.right > innerWidth + 1 || box.bottom > innerHeight + 1).map(([id]) => `${id} se sale`);
      boxes.forEach(([a, one], index) => boxes.slice(index + 1).forEach(([b, two]) => {
        if (one.left < two.right && two.left < one.right && one.top < two.bottom && two.top < one.bottom) found.push(`${a} pisa ${b}`);
      }));
      for (const font of ['Arial Rounded', 'Eras Bold']) if (![...document.fonts].some(face => face.family.replace(/["']/g, '') === font && face.status === 'loaded')) found.push(`falta la fuente ${font}`);
      return found;
    });
    check(!wrong.length, `interfaz ordenada en ${name} ${wrong.join(', ')}`);
  }

  fps(seconds = 2) {
    return this.state(time => new Promise(resolve => {
      const gaps = [];
      let last = performance.now();
      const end = last + time * 1000;
      const step = now => {
        gaps.push(now - last);
        last = now;
        if (now < end) requestAnimationFrame(step);
        else { gaps.sort((a, b) => a - b); resolve({ fps: Math.round(1000 / (gaps.reduce((sum, gap) => sum + gap, 0) / gaps.length)), p95: Math.round(gaps[Math.floor(gaps.length * 0.95)]) }); }
      };
      requestAnimationFrame(step);
    }), seconds);
  }
}

const flows = {
  async partida(browser) {
    const t = await Tester.open(browser, 'partida');
    const { page } = t;
    await page.goto(`${base}/play.html`);
    await page.locator('#auth-submit').click();
    check(await page.locator('#auth-error').textContent(), 'el login vacío muestra un aviso');
    await t.shot('01-acceso');
    await t.register();
    check(await t.state(() => { const {engine}=window.socialEmpires; const tree=engine.world.entities.find(entity => entity.item.img === 'arbol1'); return new Set([0, .1, .2, .3, 1].map(at => engine.placement(tree, at).frame.join())).size; }) === 1, 'los árboles no parpadean');
    check(await t.count(26) === 1, 'registro desde /play.html y entrada directa al imperio');
    await t.shot('02-imperio');
    // De cerca, los personajes pasan a su atlas en alta definición.
    await t.state(() => { const { engine } = window.socialEmpires; const unit = engine.world.entities.find(entity => entity.id === 512); engine.camera.zoom = 1.6; engine.center(unit.x, unit.y); });
    await t.until(() => { const { engine } = window.socialEmpires; return engine.visible.some(entity => entity.id === 512 && engine.placement(entity)?.image.detail); });
    check(true, 'de cerca los personajes se ven en alta definición');
    await t.shot('02-detalle');
    await t.state(() => { window.socialEmpires.engine.camera.zoom = 0.8; window.socialEmpires.app.home.home(); });
    await page.waitForTimeout(900);
    for (const [width, height] of [[820, 1100], [1024, 700], [1920, 1080], [1366, 768]]) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(150);
      await t.layout(`${width}×${height}`);
    }

    // Aunque la ficha se redibuje entre pulsar y soltar, el clic cuenta.
    await t.click({ id: 26 });
    const box = await page.locator('[data-action="train"]').boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await t.state(() => window.socialEmpires.app.home.act('settle'));
    await page.mouse.up();
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.id === 500));
    check((await t.resources()).food === 650, 'entrenar un aldeano cuesta 50 de comida');
    await t.shot('03-entrenamiento');
    await t.claim(2);
    check((await t.resources()).coins === 300, 'el objetivo se cobra una vez y suma 50 de oro');

    const wood = (await t.resources()).wood;
    await t.buy(10, 'Edificios', { x: 48, y: 57 });
    check((await t.resources()).wood === wood - 60, 'construir una granja descuenta 60 de madera');
    await t.claim(7);
    await t.click({ id: 500 });
    await t.click({ id: 10 });
    await t.until(() => window.socialEmpires.app.home.world.entities.find(entity => entity.id === 10)?.row[6].length === 1);
    check(await t.count(500) === 0, 'el aldeano camina hasta la granja y entra a trabajar');
    const planted = Date.now();

    await t.deselect();
    await t.click({ id: 26 });
    await page.locator('[data-action="train"]').click();
    await page.locator('[data-action="train"]').click();
    await t.until(() => window.socialEmpires.engine.world.entities.filter(entity => entity.id === 500).length === 2);
    const trees = await t.state(() => window.socialEmpires.engine.world.entities.filter(entity => [19, 20, 21].includes(entity.id)).length);
    await t.deselect();
    await t.click({ id: 500 });
    await page.locator('[data-action="Talar"]').click();
    await t.until(amount => window.socialEmpires.engine.world.entities.filter(entity => [19, 20, 21].includes(entity.id)).length < amount, trees);
    check(true, 'talar un árbol lo retira del mapa');
    await t.shot('04-tala');

    // Lo que rodea la tierra: un aldeano atrapa una oveja suelta, que se va sola a su rancho, y pica una roca.
    await t.deselect();
    await t.buy(11, 'Edificios', { x: 46, y: 46 });
    const [sheep, loose] = await t.state(() => {
      const { app, engine } = window.socialEmpires;
      const walk = beast => Math.min(...engine.world.entities.filter(entity => entity.id === 500).map(entity => entity.distanceTo(beast)));
      const flock = app.home.beasts.filter(beast => beast.id === 505).sort((one, other) => walk(one) - walk(other));
      return [{ x: flock[0].x, y: flock[0].y, unit: true }, app.home.beasts.length];
    });
    await t.click(sheep);
    await t.until(amount => window.socialEmpires.app.home.beasts.length < amount, loose, 90000);
    await t.until(() => window.socialEmpires.app.home.free(unit => unit.id === 500, { x: 50, y: 50 })); // El aldeano se queda libre al llegar.
    const { stone } = await t.resources();
    const rock = await t.state(async () => {
      const { app, engine, eco } = window.socialEmpires;
      const worker = app.home.free(unit => unit.id === 500, engine.world.entities.find(entity => entity.id === 505));
      const rocks = engine.world.entities.filter(entity => eco.state.config.stones.includes(entity.id)).sort((one, other) => worker.distanceTo(one) - worker.distanceTo(other));
      // La más cercana que no quede detrás de un árbol.
      for (const { x, y } of rocks) {
        engine.center(x, y);
        await new Promise(resolve => setTimeout(resolve, 100)); // Solo se elige lo que ya se ha dibujado.
        const at = engine.toScreen(54 * (x - y), 27 * (x + y) - 14);
        const hit = engine.pick(at.x, at.y);
        if (hit?.x === x && hit.y === y) return { x, y };
      }
      throw new Error('ninguna roca a la vista');
    });
    await t.click(rock);
    await page.locator('[data-action="Picar piedra"]').click();
    await t.until(amount => window.socialEmpires.eco.state.resources.stone > amount, stone, 40000);
    check(true, 'las rocas que rodean la tierra dan piedra');
    await t.until(() => window.socialEmpires.engine.world.entities.find(entity => entity.id === 11).row[6].includes(505), null, 40000);
    check(true, 'una oveja suelta se atrapa al acercarse y se va sola a su rancho');
    await t.shot('04-rancho');

    await t.deselect();
    await t.click({ id: 1 });
    await page.locator('[data-action="move"]').click();
    const house = await t.state(() => window.socialEmpires.engine.world.entities.find(entity => entity.id === 1).row.slice(0, 3));
    await t.click({ x: 58, y: 58 });
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.id === 1 && entity.row[1] === 58 && entity.row[2] === 58));
    check(house[1] !== 58, 'mover una casa la deja en la casilla elegida');

    await page.locator('#empire-name').click();
    await page.locator('#dialog-body input').fill('Villa Ñandú');
    await page.keyboard.press('Enter');
    await t.until(() => document.getElementById('empire-name').textContent === 'Villa Ñandú');

    const food = (await t.resources()).food;
    await page.waitForTimeout(Math.max(0, 33500 - (Date.now() - planted)));
    await t.deselect();
    await t.click({ id: 10 });
    await t.until(amount => window.socialEmpires.eco.state.resources.food === amount + 15, food);
    check(true, 'la granja produce y se recoge comida');

    const before = await t.resources();
    // El aldeano sigue solo con la roca siguiente: se le manda parar para que nada cambie mientras se recarga.
    await t.state(() => { const { home } = window.socialEmpires.app; home.world.entities.filter(entity => entity.order?.kind === 'harvest').forEach(worker => home.simulation.stop(worker)); });
    await page.waitForTimeout(4500); // Guardado de posiciones en segundo plano.
    const layout = () => t.state(() => window.socialEmpires.app.home.world.entities.filter(entity => !entity.unit).map(entity => entity.row.slice(0, 4).join()).sort().join('|'));
    const map = await layout();
    await t.reload();
    await t.playing();
    const again = await layout();
    const [was, is] = [map.split('|'), again.split('|')];
    check(again === map, `tras recargar, el mapa es idéntico${again === map ? '' : `: antes ${was.filter(row => !is.includes(row))}, ahora ${is.filter(row => !was.includes(row))}`}`);
    const after = await t.resources();
    check(['coins', 'stone', 'food', 'cash'].every(key => before[key] <= after[key]) && await page.locator('#empire-name').textContent() === 'Villa Ñandú', 'recursos y nombre persisten');

    let freed;
    const held = new Promise(resolve => { freed = resolve; });
    let taken;
    const seen = new Promise(resolve => { taken = resolve; });
    await page.route('**/api/html5/purchases', async route => { const response = await route.fetch(); taken(); await held; await route.fulfill({ response }); }, { times: 1 });
    await t.state(() => { fetch('/api/html5/purchases').catch(() => {}); });
    await seen;
    // Lo que está en camino al salir se guarda antes de cerrar la sesión, y lo que llega después ya no se envía.
    let slow = 0;
    await page.route('**/api/html5/command', async route => { slow += 1; if (slow === 1) await page.waitForTimeout(900); await route.continue(); });
    await page.locator('#open-settings').click();
    await page.locator('#logout').click();
    await t.state(() => { const { home } = window.socialEmpires.app; home.act('settle'); const again = setInterval(() => (document.body.dataset.view === 'auth' ? clearInterval(again) : home.act('settle')), 50); });
    await page.locator('#confirm').click();
    await page.locator('#auth-form').waitFor();
    check(slow > 0 && !problems.some(text => text.startsWith('partida')), 'salir con una acción a medias no la pierde ni da error');
    freed(); // Una respuesta que llega tarde no debe reabrir la sesión.
    await page.waitForTimeout(200);
    await page.unroute('**/api/html5/command');
    await t.leave(() => page.goto(`${base}/html5`));
    await page.fill('#username', t.user);
    await page.fill('#password', PASSWORD);
    await page.keyboard.press('Enter');
    await t.playing();
    check(await layout() === map, 'cerrar sesión y entrar por /html5 recupera la misma partida');
    await t.context.close();
  },

  // Interfaz de 2011: submenús de madera, recogida rápida, cruz de quitar, tarjetas de aliados y zoom.
  async clasico(browser) {
    const t = await Tester.open(browser, 'clásico');
    const { page } = t;
    await t.register();
    const drawn = await t.state(async () => {
      const urls = [...new Set([...document.styleSheets].flatMap(sheet => [...sheet.cssRules].flatMap(rule => rule.cssText.match(/\/assets\/html5\/ui\/[^"')]+/g) || [])).concat([...document.images].map(image => image.src)))];
      const bad = [];
      for (const url of urls) await new Promise(done => { const image = new Image(); image.onload = done; image.onerror = () => { bad.push(url); done(); }; image.src = url; });
      return [urls.length, bad];
    });
    check(drawn[0] > 30 && !drawn[1].length, `las ${drawn[0]} piezas de la interfaz original existen ${drawn[1].join(' ')}`);
    check(await t.state(() => { const { sky } = window.socialEmpires.engine; return !sky.weather && !sky.cycle && !sky.snow && !sky.fixedNight; }), 'de serie el mapa es de día y despejado, como en 2011');

    // La ficha ocupa el sitio de los aliados, como en 2011: ni cartas cortadas debajo ni botones fuera.
    for (const [width, height] of [[1920, 940], [1366, 768], [1024, 700]]) {
      await page.setViewportSize({ width, height });
      for (const id of [26, 29, 19]) {
        await t.state(id => { const { engine } = window.socialEmpires; engine.select([engine.world.entities.find(entity => entity.id === id)]); }, id);
        await page.waitForTimeout(350);
        const wrong = await t.state(() => {
          const box = node => node.getBoundingClientRect();
          const panel = box(document.getElementById('panel'));
          const shown = [...document.querySelectorAll('#neighbors .neighbor, #neighbors [data-tool="allies"], #tools > button, #tools .hang > button, #minimap')].filter(node => node.offsetParent);
          const inside = [...document.querySelectorAll('#panel .act, #panel .portrait, #panel .name, #panel .info > *, #panel .fact')].filter(node => box(node).width);
          const acts = box(document.querySelector('#panel .acts'));
          const covered = [...document.querySelectorAll('#panel .fact')].filter(node => box(node).right > acts.left && box(node).bottom > acts.top);
          const end = box(document.getElementById('tools')).left;
          return [...covered, ...shown.filter(node => { const { left, right, top, bottom } = box(node); return left < panel.right && right > panel.left && top < panel.bottom && bottom > panel.top; }),
            ...[...document.querySelectorAll('#cards .neighbor')].filter(node => box(node).right > end),
            ...inside.filter(node => { const { left, right, top, bottom } = box(node); return left < panel.left || right > panel.right || top < panel.top || bottom > panel.bottom + 1; })].map(node => node.dataset.tool || node.className || node.id);
        });
        check(!wrong.length, `la ficha del ${id} no tapa a medias ni se sale a ${width} px ${wrong.join(' ')}`);
      }
    }
    // Nada de lo que dicen las fichas de la tienda se queda en puntos suspensivos.
    for (const [width, height] of [[1920, 940], [1366, 768], [1024, 700]]) {
      await page.setViewportSize({ width, height });
      const cut = await t.state(async () => {
        const { app } = window.socialEmpires;
        const found = [];
        for (const category of ['village', 'decorations', 'defense', 'attack', 'characters', 'wonders']) {
          app.shop.open({ category, sub: 0, text: '', page: 0 });
          for (let more = true; more;) {
            for (const node of document.querySelectorAll('#shop-cards :is(strong, small)')) if (node.scrollHeight > node.clientHeight + 2 || node.scrollWidth > node.clientWidth + 1) found.push(node.textContent);
            const next = document.getElementById('shop-next');
            more = !next.disabled;
            if (more) next.click();
          }
        }
        return [...new Set(found)];
      });
      check(!cut.length, `ningún texto de la tienda se corta a ${width} px ${cut.slice(0, 8).join(' | ')} ${cut.length || ''}`);
    }
    await page.locator('#sheet-close').click();
    await t.deselect();
    await page.locator('#pointer').click();
    check(await page.locator('#hanger-tool').isVisible(), 'la flecha despliega el submenú de madera');
    await page.locator('#gifts').click();
    check(await page.locator('#hanger-gift').isVisible() && await page.locator('#hanger-tool').isHidden(), 'solo hay un submenú abierto a la vez');
    await page.locator('[data-tool="storage"]').click();
    await page.locator('.tab[aria-selected="true"]', { hasText: 'Almacén' }).waitFor();
    await page.locator('#sheet-close').click();
    await page.locator('#gifts').click();
    await page.locator('[data-tool="collections"]').click();
    await page.locator('.collection').first().waitFor();
    await page.locator('#dialog-close').click();
    check(true, 'el regalo abre el almacén y las colecciones');

    const zoom = () => t.state(() => window.socialEmpires.engine.camera.zoom);
    const before = await zoom();
    await page.locator('#zoom-in').click();
    await page.waitForTimeout(500);
    const near = await zoom();
    await page.locator('#zoom-range').fill('10');
    check(near > before && await zoom() < before, 'el deslizador acerca y aleja el mapa');
    await page.locator('#zoom-range').fill('0');
    check(await t.state(() => {
      const { engine } = window.socialEmpires;
      const far = 54 * engine.world.size;
      const [west, east, north, south] = [[-far, far / 2], [far, far / 2], [0, 0], [0, far]].map(([x, y]) => engine.toScreen(x, y));
      return west.x >= 0 && east.x <= engine.width && north.y >= 0 && south.y <= engine.height;
    }), 'alejando del todo se ve el mapa entero');
    await t.until(() => { const { engine } = window.socialEmpires; return engine.quality < 0.5 / engine.camera.zoom; });
    await t.shot('41-mapa-entero');
    await page.locator('#zoom-range').fill('60');
    await page.locator('[data-tool="home"]').click();
    await page.waitForTimeout(900);

    const bubble = page.locator('#objective');
    await page.locator('#goals-button').click();
    check(await bubble.isHidden(), 'el botón del rey guarda sus objetivos');
    await page.locator('#goals-button').click();
    check(await bubble.isVisible(), 'y los vuelve a enseñar');
    const coins = await t.state(() => window.socialEmpires.eco.state.resources.coins);
    await page.locator('#daily').click();
    check(await page.locator('.days li').count() === 5, 'el bono diario enseña sus cinco días');
    await page.locator('#claim-daily').dblclick();
    await page.locator('#daily').waitFor({ state: 'hidden' });
    check(await t.state(() => window.socialEmpires.eco.state.resources.coins) === coins + 250, 'el bono entrega 250 de oro una sola vez aunque se pulse dos');

    const houses = await t.count(1);
    const trees = await t.state(() => { const { app, eco } = window.socialEmpires; return app.home.world.entities.filter(entity => eco.state.config.trees.includes(entity.id)).length; });
    // El edificio elegido conserva sus colores y lo que se va a quitar se ve rojo: se mide en los píxeles del mapa, no en el código.
    // `part`: qué trozo del dibujo se mira, en fracciones de su ancho y su alto.
    const tint = (wanted = 26, part = [0, 0, 1, 1]) => t.state(async ([id, [left, top, wide, tall]]) => {
      const { engine } = window.socialEmpires;
      await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
      const entity = engine.world.entities.find(other => other.id === id && other.side === 0);
      const place = engine.placement(entity);
      const { base, canvas } = engine;
      const box = [(entity.sx + place.x + place.w * left) * base.a + base.e, (entity.sy + place.y + place.h * top) * base.d + base.f, place.w * wide * base.a, place.h * tall * base.d].map(Math.round);
      const copy = Object.assign(document.createElement('canvas'), { width: box[2], height: box[3] }).getContext('2d', { willReadFrequently: true });
      copy.drawImage(canvas, ...box, 0, 0, box[2], box[3]);
      const { data } = copy.getImageData(0, 0, box[2], box[3]);
      const sum = [0, 0];
      for (let index = 0; index < data.length; index += 4) { sum[0] += data[index]; sum[1] += data[index + 1]; }
      return sum.map(value => value / (data.length / 4));
    }, [wanted, part]);
    await t.state(() => { const { engine } = window.socialEmpires; const hall = engine.world.entities.find(other => other.id === 26); engine.select([]); engine.center(hall.x, hall.y); });
    await page.mouse.move(5, 400);
    await page.waitForTimeout(600);
    const heart = [0.3, 0.45, 0.4, 0.3];
    const plain = await tint(26, heart);
    await t.state(() => { const { engine } = window.socialEmpires; engine.select([engine.world.entities.find(other => other.id === 26)]); });
    await page.waitForTimeout(400);
    const chosen = await tint(26, heart);
    await t.state(() => { const { app, engine } = window.socialEmpires; app.home.removing(true); engine.select([engine.world.entities.find(other => other.id === 26)]); });
    await page.waitForTimeout(400);
    const red = await tint(26, heart);
    await t.state(() => { const { app, engine } = window.socialEmpires; app.home.removing(false); engine.select([]); });
    check(Math.abs(chosen[0] - plain[0]) < 6 && Math.abs(chosen[1] - plain[1]) < 6 && red[0] - red[1] > plain[0] - plain[1] + 15, `el edificio elegido conserva sus colores y lo que se va a quitar sale en rojo (${[plain, chosen, red].map(pair => pair.map(Math.round).join('/')).join(' · ')})`);
    // Un personaje elegido conserva sus colores: solo lleva el aro amarillo de 2011 en el suelo.
    const troop = await t.state(() => {
      const { engine } = window.socialEmpires;
      const unit = engine.world.entities.find(other => other.unit && other.side === 0);
      engine.hover = null;
      engine.center(unit.x, unit.y);
      return unit.id;
    });
    const torso = [0.25, 0.3, 0.5, 0.3];
    await page.waitForTimeout(400);
    const calm = await tint(troop, torso);
    await t.state(id => { const { engine } = window.socialEmpires; engine.select([engine.world.entities.find(other => other.id === id && other.side === 0)]); }, troop);
    await page.waitForTimeout(400);
    const picked = await tint(troop, torso);
    const ring = await t.state(async id => {
      const { engine } = window.socialEmpires;
      const entity = engine.world.entities.find(other => other.id === id && other.side === 0);
      const { base, canvas } = engine;
      const box = [(entity.sx - 60) * base.a + base.e, (entity.sy - 30) * base.d + base.f, 120 * base.a, 60 * base.d].map(Math.round);
      const copy = Object.assign(document.createElement('canvas'), { width: box[2], height: box[3] }).getContext('2d', { willReadFrequently: true });
      copy.drawImage(canvas, ...box, 0, 0, box[2], box[3]);
      const { data } = copy.getImageData(0, 0, box[2], box[3]);
      let yellow = 0;
      for (let index = 0; index < data.length; index += 4) yellow += data[index] > 190 && data[index + 1] > 130 && data[index + 2] < 40;
      engine.select([]);
      return yellow;
    }, troop);
    check(calm.every((value, index) => Math.abs(value - picked[index]) < 12) && ring > 40, `un personaje elegido no cambia de color y lleva el aro amarillo (${calm.map(Math.round).join('/')} → ${picked.map(Math.round).join('/')}, ${ring} puntos de aro)`);
    await page.locator('#pointer').click();
    await page.locator('[data-tool="remove"]').click();
    const tree = await t.state(() => { const { app, eco } = window.socialEmpires; return app.home.world.entities.find(entity => eco.state.config.trees.includes(entity.id)).uid; });
    await t.state(uid => { const { app } = window.socialEmpires; app.home.erase(app.home.world.entities.find(entity => entity.uid === uid)); }, tree);
    await page.locator('#confirm').click();
    await t.until(amount => { const { app, eco } = window.socialEmpires; return app.home.world.entities.filter(entity => eco.state.config.trees.includes(entity.id)).length === amount - 1; }, trees);
    await t.state(() => { const { app, eco } = window.socialEmpires; app.home.erase(app.home.world.entities.find(entity => eco.state.config.townHalls.includes(entity.id))); });
    check(await page.locator('#dialog').isHidden() && await t.count(26) === 1 && await t.count(1) === houses, 'la cruz roja quita con confirmación y nunca el ayuntamiento');
    await page.keyboard.press('Escape');
    check(await t.state(() => !window.socialEmpires.app.home.erasing), 'Esc suelta la cruz');

    await page.keyboard.press('t');
    await page.locator('.toast', { hasText: 'Todavía no hay nada listo' }).waitFor();
    check(true, 'recoger todo avisa cuando no hay nada listo');

    await page.locator('#cards .neighbor[data-pid]').first().click();
    await t.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
    check(await page.locator('#neighbors').isHidden(), 'una tarjeta de aliado lleva a visitarlo');
    await page.locator('#leave').click();
    await t.playing();
    await t.context.close();
  },

  async batalla(browser) {
    const t = await Tester.open(browser, 'batalla');
    const { page } = t;
    await t.register('/html5');
    await page.locator('[data-tool="battles"]').click();
    await page.locator('[data-isle="100000006"]').waitFor();
    check(await page.locator('.isle-page').count() === 9 && await page.locator('[data-isle]').count() === 35, 'las batallas son los 9 mapas de 2011 con sus 35 islas');
    await t.shot('05-batallas');
    await page.locator('[data-isle="100000006"]').click();
    const isle = (await page.locator('#dialog-title').innerText()).trim();
    check(await page.locator('.mission .thumb').count() >= 4, `al pulsar ${isle} se ven sus enemigos`);
    await t.shot('05-isla');
    await page.locator('[data-mission="100000006"]').click();
    check((await page.locator('#dialog-body .place-card').innerText()).includes(isle), 'al elegir las tropas se ve a qué isla van');
    await page.locator('#start-battle').click();
    await t.until(() => document.body.dataset.mode === 'battle' && document.body.dataset.view === 'game');
    const start = await t.state(() => ({ left: window.socialEmpires.app.scene.battle.left, squad: window.socialEmpires.app.scene.battle.alive.length }));
    check(start.squad === 4 && start.left > 3, `escaramuza con ${start.squad} tropas contra ${start.left} enemigos`);
    check((await page.locator('#landfall').innerText()).includes(isle) && (await page.locator('#battle-place').innerText()).includes(isle), 'al llegar un cartel y la barra dicen dónde se está');
    await t.shot('06-desembarco');
    // Se refuerza la escuadra solo en el navegador: la prueba mide el flujo, no el equilibrio.
    await t.state(() => window.socialEmpires.app.scene.battle.squad.forEach(unit => { unit.hp = unit.maxHp = 5000; unit.item = { ...unit.item, attack: 90 }; }));
    await page.locator('#attack-all').click();
    const push = setInterval(() => page.locator('#attack-all').click({ timeout: 1000 }).catch(() => {}), 2500);
    try {
      await t.until(amount => window.socialEmpires.app.scene.battle.left < amount, start.left);
      await t.shot('07-combate');
      await page.locator('#battle-home').waitFor({ timeout: 50000 });
    } finally { clearInterval(push); }
    check((await page.locator('#dialog-title').textContent()) === '¡Victoria!', 'al derrotar a todos se gana la escaramuza');
    await t.shot('08-victoria');
    await page.locator('#battle-home').click();
    await t.until(() => document.body.dataset.mode === 'home' && document.body.dataset.view === 'game');
    check((await t.resources()).coins >= 1750, 'la recompensa de 1500 de oro llega al imperio');
    await t.context.close();
  },

  async vecinos(browser) {
    const t = await Tester.open(browser, 'vecinos');
    const { page } = t;
    await t.register();
    for (const [index, category] of ['Edificios', 'Defensa', 'Ataque', 'Decoraciones', 'Maravillas', 'Personajes'].entries()) {
      await page.locator('[data-tool="shop"]').click();
      await page.locator('.tab', { hasText: category }).click();
      if (!index) await t.shot('09-tienda');
      if (['Edificios', 'Decoraciones', 'Maravillas'].includes(category)) check(await page.locator('#shop-cards [data-item="1344"]').isVisible(), `Social Wars está a la vista en «${category}»`);
      await page.locator('#shop-next').click();
      await page.waitForTimeout(250);
      const broken = await page.locator('#shop-cards img.thumb').evaluateAll(nodes => nodes.filter(node => node.complete && !node.naturalWidth).length);
      check(!broken && await page.locator('#shop-cards .card').count() > 0, `tienda: «${category}» sin imágenes rotas`);
      await page.locator('#sheet-close').click();
    }
    // Llevar una casa al almacén pide permiso, avisa de dónde queda y se puede deshacer.
    const count = () => t.state(() => window.socialEmpires.app.home.world.entities.filter(entity => entity.id === 1).length);
    const houses = await count();
    await t.click({ id: 1 });
    await page.locator('[data-action="store"]').click();
    await page.waitForTimeout(300);
    check(await count() === houses, 'el almacén pide confirmación antes de quitar nada');
    await page.locator('#confirm').click();
    await t.until(amount => window.socialEmpires.app.home.world.entities.filter(entity => entity.id === 1).length < amount, houses);
    await page.locator('[data-tool="shop"]').click();
    await page.locator('#tab-storage').click();
    await page.locator('#shop-cards [data-item="1"]').click();
    await page.locator('#place-ok').click();
    await t.until(amount => window.socialEmpires.app.home.world.entities.filter(entity => entity.id === 1).length === amount, houses);
    check(true, 'lo guardado vuelve al mapa desde Construir → Almacén');
    await page.locator('#sheet-close').waitFor({ state: 'hidden' });

    // Torres en serie: cada «Colocar» compra una y propone el hueco siguiente; un doble clic no compra dos.
    const TOWER = 29;
    const towers = () => t.count(TOWER);
    const first = await towers();
    await page.locator('[data-tool="shop"]').click();
    await (await t.find(TOWER)).click();
    await page.locator('#place-ok').dblclick();
    await t.until(([id, amount]) => window.socialEmpires.engine.world.entities.filter(entity => entity.id === id).length === amount, [TOWER, first + 1]);
    await page.waitForTimeout(400);
    check(await towers() === first + 1 && await page.locator('#place-cancel').innerText() === 'Terminar', 'tras colocar una torre se puede poner otra sin volver a la tienda');
    await page.locator('#place-ok').click();
    await t.until(([id, amount]) => window.socialEmpires.engine.world.entities.filter(entity => entity.id === id).length === amount, [TOWER, first + 2]);
    await page.locator('#placing').waitFor({ state: 'hidden' });
    check((await t.resources()).stone < 125, 'dos torres seguidas y el cursor se suelta solo cuando ya no alcanza la piedra');
    await page.locator('[data-tool="shop"]').click();
    check(await page.locator(`#shop-cards .card.last[data-item="${TOWER}"]`).isVisible() && await page.locator('#tab-defense').getAttribute('aria-selected') === 'true', 'BUILD se abre en el último artículo comprado');
    await t.shot('09-ultima-compra');
    await page.locator('#sheet-close').click();

    // Una tropa que cae en casa se levanta y sigue ahí al recargar.
    const army = () => t.state(() => window.socialEmpires.app.home.soldiers().length);
    const troops = await army();
    await t.state(() => { const { simulation } = window.socialEmpires.app.home; simulation.kill(window.socialEmpires.app.home.soldiers()[0]); });
    check(await army() === troops - 1, 'una tropa cae');
    await t.until(amount => window.socialEmpires.app.home.soldiers().length === amount, troops, 20000);
    await t.state(() => window.socialEmpires.app.home.reload());
    await t.until(() => window.socialEmpires.engine.visible.length > 0);
    check(await army() === troops, 'la tropa se recupera y no se borra de la partida');

    await t.click({ id: 512 });
    const from = await t.state(() => { const [unit] = window.socialEmpires.engine.selection; return [unit.x, unit.y]; });
    await t.click({ x: 47, y: 47 });
    await t.until(([x, y]) => { const [unit] = window.socialEmpires.engine.selection; return Math.hypot(unit.x - x, unit.y - y) > 2; }, from);
    check(true, 'seleccionar una unidad y mover con dos clics');

    // Patrulla enemiga: se lleva la tropa junto a los trolls iniciales y se combate de verdad.
    const trolls = await t.state(() => window.socialEmpires.app.home.world.entities.filter(entity => entity.side === 1).length);
    await page.locator('#pointer').click();
    await page.locator('[data-tool="army"]').click();
    await t.click({ id: 525, enemy: true });
    await t.until(amount => window.socialEmpires.app.home.world.entities.filter(entity => entity.side === 1 && !entity.dead).length < amount, trolls, 40000);
    check(true, 'el ejército derrota a un troll en el imperio');
    await t.shot('10-patrulla');
    await t.deselect(); // La ficha ocupa el sitio de los aliados, como en el original.

    await page.locator('[data-tool="allies"]').click();
    await page.locator('#sheet [data-pid="1111"]').click();
    await t.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
    check(await t.state(() => window.socialEmpires.engine.world.entities.length) > 300, 'visitar a un vecino dibuja su imperio completo');
    await t.shot('11-vecino');

    // Atacar otro imperio: en cuanto cae su ayuntamiento es victoria, aunque quede en pie todo lo demás.
    await page.locator('#attack-village').click();
    check((await page.locator('#dialog .task').innerText()).includes('Destruye el ayuntamiento'), 'antes de atacar a un vecino se explica cómo se gana');
    await page.locator('#start-battle').click();
    await t.until(() => document.body.dataset.mode === 'battle' && document.body.dataset.view === 'game');
    await page.locator('#landfall').waitFor({ state: 'detached', timeout: 15000 }).catch(() => {});
    await t.state(() => { const { battle } = window.socialEmpires.app.scene; battle.hall.hp = 60; battle.squad.forEach(unit => { unit.hp = unit.maxHp = 1e6; unit.x = battle.hall.x + 3; unit.y = battle.hall.y + 3; }); });
    await page.locator('#battle-left').click();
    await page.waitForTimeout(1200);
    const [hallX, hallY] = await t.state(() => { const { engine, app } = window.socialEmpires; const { hall } = app.scene.battle; engine.select(app.scene.battle.squad); const at = engine.toScreen(54 * (hall.x - hall.y), 27 * (hall.x + hall.y - 4)); return [at.x, at.y]; });
    await page.mouse.click(hallX, hallY);
    await page.locator('#dialog.victory').waitFor({ timeout: 60000 });
    const standing = await t.state(() => window.socialEmpires.app.scene.battle.enemies.filter(entity => !entity.dead).length);
    check(standing > 0 && (await page.locator('#dialog').innerText()).includes('El ayuntamiento enemigo ha caído'), `al destruir el ayuntamiento del vecino se gana, con ${standing} enemigos aún en pie`);
    await t.shot('12-ayuntamiento');
    await page.locator('#battle-home').click();
    await t.until(() => document.body.dataset.mode === 'home' && document.body.dataset.view === 'game');
    await t.context.close();
  },

  async aliados(browser) {
    const [ana, leo] = await Promise.all([Tester.open(browser, 'ana'), Tester.open(browser, 'leo')]);
    await ana.register();
    await leo.register();
    await ana.page.locator('[data-tool="allies"]').click();
    await ana.page.fill('#ally-name', leo.user);
    await ana.page.keyboard.press('Enter');
    await ana.page.locator('#friends .person', { hasText: leo.user }).waitFor();
    check(await ana.page.locator('#friends').innerText().then(text => text.includes('pendiente')), 'la solicitud de alianza queda pendiente');
    await leo.reload();
    await leo.playing();
    await leo.page.locator('#allies-badge').waitFor();
    await leo.page.locator('[data-tool="allies"]').click();
    await leo.page.locator(`[data-accept="${ana.user}"]`).click();
    await leo.page.locator('#friends .person', { hasText: ana.user }).waitFor();
    await leo.shot('15-aliados');
    await leo.page.locator('#friends .person', { hasText: ana.user }).getByRole('button', { name: 'Visitar' }).click();
    await leo.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
    check(await leo.page.locator('#scene strong').innerText() === ana.user, 'aceptar la solicitud y visitar al nuevo aliado');
    await ana.context.close();
    await leo.context.close();
  },

  async ajustes(browser) {
    const t = await Tester.open(browser, 'ajustes', { colorScheme: 'light' });
    const { page } = t;
    await t.register('/html5', { tutorial: true });
    await page.locator('#coach-next').click();
    await page.mouse.move(700, 420);
    await page.mouse.down();
    await page.mouse.move(600, 400, { steps: 6 });
    await page.mouse.up();
    await page.locator('#coach strong', { hasText: 'Tus recursos' }).waitFor();
    await page.locator('#coach-next').click();
    await page.waitForTimeout(900); // Vuelo de la cámara hasta el ayuntamiento.
    await t.shot('16-tutorial');
    const spot = await page.locator('#coach-spot').boundingBox();
    await page.mouse.click(spot.x + spot.width / 2, spot.y + spot.height * 0.55);
    await page.locator('#coach strong', { hasText: 'objetivos' }).waitFor();
    await page.locator('#coach-next').click();
    check(await page.locator('#coach').isHidden(), 'el tutorial avanza con las acciones del jugador');
    await page.locator('#open-settings').click();
    await page.locator('#set-music').click();
    await page.locator('#open-theme').click();
    await page.locator('[data-choice="dark"]').click();
    await page.locator('#dialog-close').click();
    await t.reload();
    await t.playing();
    check(await t.state(() => document.documentElement.dataset.theme === 'dark') && await page.locator('#coach').isHidden(), 'el tema oscuro se recuerda y el tutorial no se repite');
    await page.waitForTimeout(600);
    await t.shot('17-noche');
    await page.locator('#open-settings').click();
    check(await page.locator('#set-music').isChecked(), 'la música se guarda en la cuenta');
    await page.locator('#open-theme').click();
    await page.locator('[data-choice="auto"]').click();
    check(await t.state(() => document.documentElement.dataset.theme) === 'light', 'el tema automático sigue al sistema');
    await page.emulateMedia({ colorScheme: 'dark' });
    await t.until(() => document.documentElement.dataset.theme === 'dark');
    check(true, 'y cambia con él al instante');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.keyboard.press('Escape');
    // Un corte justo al volver a casa ofrece reintentar, y la partida sigue ahí.
    await page.locator('[data-tool="allies"]').click();
    await page.locator('#sheet [data-pid="1111"]').click();
    await t.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
    await page.route('**/api/game-save', route => route.fulfill({ status: 200, contentType: 'text/plain', body: 'corte' }));
    await page.locator('#leave').click();
    await page.locator('#loading-retry').waitFor();
    await page.unroute('**/api/game-save');
    await page.locator('#loading-retry').click();
    await t.until(() => document.body.dataset.mode === 'home' && document.body.dataset.view === 'game');
    check(true, 'tras un fallo del servidor se puede reintentar');
    await t.context.close();
  },

  async maquinas(browser) {
    const t = await Tester.open(browser, 'maquinas');
    const { page } = t;
    await t.register();
    await page.locator('#online').waitFor(); // Recargar con esa consulta a medias la corta, y WebKit lo cuenta como error.
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user]);
    await t.reload();
    await t.playing();
    // Doble clic sobre un soldado: se eligen los compañeros cercanos del mismo oficio.
    const id = await t.state(() => {
      const units = window.socialEmpires.engine.world.entities.filter(entity => entity.unit && entity.side === 0);
      const counts = units.map(unit => [units.filter(other => other.id === unit.id).length, unit.id]);
      return counts.sort((a, b) => b[0] - a[0])[0][1];
    });
    const spot = await t.point({ id });
    await t.until(({ x, y }) => window.socialEmpires.engine.pick(x, y)?.unit, spot); // Su dibujo ya se ha cargado.
    await page.mouse.dblclick(spot.x, spot.y);
    const chosen = await t.state(() => [...window.socialEmpires.engine.selection].map(entity => entity.id));
    check(chosen.length > 1, `el doble clic elige ${chosen.length} unidades cercanas`);
    await page.keyboard.press('Escape');
    await t.click({ id: 1463 });
    await page.locator('[data-action="menu"]').click();
    await page.locator('#hourglasses').waitFor();
    check(await page.locator('#hourglasses .tile-card').count() === 6, 'la máquina del tiempo ofrece sus seis relojes');
    await page.locator('[data-buy="1"]').click();
    await page.locator('[data-use="1"]:enabled').waitFor();
    await t.shot('20-maquina-del-tiempo');
    // Una cola de entrenamiento del ayuntamiento debe acabar gracias al viaje.
    const workers = () => t.state(() => window.socialEmpires.engine.world.entities.filter(entity => entity.id === 500).length);
    await page.locator('#dialog-close').click();
    const before = await workers();
    await t.click({ id: 26 });
    await page.locator('[data-action="train"]').click();
    await t.until(() => window.socialEmpires.engine.world.entities.find(entity => entity.id === 26).row[7].queue?.length === 1);
    await t.click({ id: 1463 });
    await page.locator('[data-action="menu"]').click();
    await page.locator('[data-use="1"]').click();
    await page.locator('#travel').waitFor();
    await page.waitForTimeout(700);
    await t.shot('21-viaje');
    await page.locator('#travel').waitFor({ state: 'detached' });
    await t.until(count => window.socialEmpires.engine.world.entities.filter(entity => entity.id === 500).length > count, before, 5000);
    check(true, 'viajar una hora termina al instante el entrenamiento');
    await t.click({ id: 373 });
    await page.locator('[data-action="menu"]').click();
    await page.locator('[data-skin="1"]').click();
    await page.locator('[data-skin="1"][aria-pressed="true"]').waitFor();
    check(await t.state(() => window.socialEmpires.engine.world.skin) === 1, 'la máquina del clima cambia el paisaje');
    await page.locator('#dialog-close').click();
    await t.shot('22-desierto');
    await t.reload();
    await t.playing();
    check(await t.state(() => window.socialEmpires.engine.world.skin) === 1, 'el paisaje se conserva al volver');
    await t.context.close();
  },

  // Cementerio, templo, altares, nidos, jinetes, mezclas, magia y colecciones, y los hechizos en batalla.
  async tienda(browser) {
    const t = await Tester.open(browser, 'tienda');
    const { page } = t;
    await t.register();
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'legendarios']);
    await t.reload();
    await t.playing();
    const stored = () => t.state(() => Object.values(window.socialEmpires.app.shop.stored).reduce((sum, amount) => sum + amount, 0));
    const units = () => t.state(() => window.socialEmpires.engine.world.entities.filter(entity => entity.unit && entity.side === 0).length);

    // Con el reloj del audio averiado, como a veces en iPhone, la tienda se abre igual.
    await page.mouse.click(5, 300);
    await t.state(() => Object.defineProperty(BaseAudioContext.prototype, 'currentTime', { configurable: true, get: () => NaN }));
    await page.locator('[data-tool="shop"]').click();
    await page.locator('#tab-news').click();
    await t.shot('40-paquetes');
    await page.locator('.chip', { hasText: 'Paquetes' }).click();
    await page.locator('[data-pack="1"]').click();
    const prizes = await page.locator('#dialog .prize').count();
    await page.locator('.packs-buy .btn').click();
    await page.locator('.prizes.won').waitFor();
    await t.shot('41-premios');
    check(prizes === 3 && await stored() === 3, 'el paquete de inicio entrega sus tres artículos en el almacén');
    await page.locator('#pack-storage').click();
    await page.locator('#shop-cards .card').first().waitFor();
    check(await page.locator('#shop-cards .card').count() === 3, 'los premios se ven en la pestaña Almacén');

    // Vender desde el almacén devuelve el precio de la tienda.
    const sold = await t.state(() => { const id = Number(document.querySelector('[data-sell]').dataset.sell); const { cost_type, cost } = window.socialEmpires.app.catalog.get(id); return { cost_type, cost }; });
    const purse = { c: 'cash', g: 'coins', w: 'wood', s: 'stone', f: 'food' }[sold.cost_type];
    const wallet = (await t.resources())[purse];
    await page.locator('[data-sell]').first().click();
    await t.shot('41-vender-almacen');
    await page.locator('#confirm').click();
    await t.until(() => Object.values(window.socialEmpires.app.shop.stored).reduce((sum, amount) => sum + amount, 0) === 2);
    check((await t.resources())[purse] === wallet + sold.cost, 'vender desde el almacén devuelve lo que vale');
    check(await page.locator('#shop-cards .card').count() === 2, 'y el almacén se queda abierto y al día');
    const all = await t.resources();
    await page.locator('[data-sell]').first().click();
    await page.locator('#sell-free').click();
    await t.until(() => Object.values(window.socialEmpires.app.shop.stored).reduce((sum, amount) => sum + amount, 0) === 1);
    check((await t.resources()).cash === all.cash && (await t.resources()).coins === all.coins, '«Vender por 0» lo quita sin dar nada');

    await page.locator('#tab-news').click();
    await page.locator('.chip', { hasText: 'Dragones' }).click();
    const box = page.locator('.card.pack').filter({ hasText: 'premios posibles' }).first();
    for (let turn = 0; turn < 8 && !await box.count(); turn += 1) await page.locator('#shop-next').click();
    await box.click();
    await page.locator('.packs-buy .btn').last().click();
    await page.locator('.prizes.won').waitFor();
    check(await stored() > 1, 'una caja misteriosa de dragones da su premio');
    await page.locator('#dialog-close').click();

    // Un dragón y una torre de otra civilización, sueltos.
    await page.locator('#tab-characters').click();
    await page.locator('.chip', { hasText: 'Dragones' }).click();
    await t.shot('42-personajes');
    const before = await units();
    await (await t.find(2000)).click();
    await page.locator('#place-ok').click();
    await t.until(amount => window.socialEmpires.engine.world.entities.filter(entity => entity.unit && entity.side === 0).length === amount, before + 1);
    check(true, 'se compra un dragón suelto desde Personajes');
    await page.locator('[data-tool="shop"]').click();
    await page.locator('#tab-defense').click();
    await (await t.find(376)).click();
    await page.locator('#place-ok').click();
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.id === 376));
    check(true, 'se compra una torre vikinga');
    await page.locator('#place-cancel').click();
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.id === 2000 && entity.shot) || window.socialEmpires.engine.pieces > 0);
    check(true, 'los dragones se dibujan por piezas en alta calidad');

    await page.locator('[data-tool="shop"]').click();
    await page.locator('#tab-expand').click();
    await page.locator('#expand-troll').click();
    check(await page.locator('#shop-cards .card').count() > 3, 'la civilización troll tiene sus edificios');
    await page.locator('#shade').click({ position: { x: 5, y: 400 } });
    await page.locator('#sheet').waitFor({ state: 'hidden' });
    await t.context.close();
  },

  // Botón «atrás» de la aplicación de Android: cierra lo que haya abierto, de arriba abajo.
  async atras(browser) {
    const t = await Tester.open(browser, 'atrás', { viewport: { width: 844, height: 390 }, hasTouch: true });
    const { page } = t;
    await t.register('/html5', { tutorial: true });
    const back = () => t.state(() => window.socialEmpires.back());
    check(await back() && await page.locator('#coach').isHidden(), '«atrás» salta el tutorial');
    check(await back() === false, 'sin nada abierto, «atrás» deja salir');
    await page.locator('[data-tool="shop"]').click();
    await page.locator('#sheet-close').waitFor();
    check(await back() && await t.state(() => !document.body.dataset.sheet), '«atrás» cierra la tienda');
    await page.locator('#open-settings').click();
    await page.locator('#dialog-close').waitFor();
    check(await back() && !await page.locator('#dialog').isVisible(), '«atrás» cierra los ajustes');
    await page.locator('#gifts').click();
    check(await back() && await page.locator('#hanger-gift').isHidden(), '«atrás» recoge el submenú');
    await t.state(() => { const { engine } = window.socialEmpires; engine.select([engine.world.entities.find(entity => entity.id === 26)]); });
    check(await back() && await page.locator('#panel').isHidden(), '«atrás» suelta lo elegido');
    await t.state(() => window.socialEmpires.app.tool('allies'));
    await page.locator('#sheet [data-pid]').first().click();
    await t.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
    check(await back(), '«atrás» termina la visita');
    await t.until(() => document.body.dataset.mode === 'home' && document.body.dataset.view === 'game');
    check(await back() === false, 'de vuelta en casa, «atrás» deja salir');
    await t.context.close();
  },

  async templos(browser) {
    const t = await Tester.open(browser, 'templos');
    const { page } = t;
    await t.register();
    await page.locator('[data-tool="shop"]').click();
    for (const id of [9510, 9511, 9512]) {
      await (await t.find(id)).waitFor();
      check(true, `el templo ${id} está en la tienda`);
    }
    await t.shot('32-templos-tienda');
    for (const id of [2003, 9500, 9501, 9502]) {
      const card = await t.find(id);
      await card.waitFor();
      check(await card.locator('.seal').count() === 1 && await card.locator('.price').count() === 0, `el ${id} sale con candado y sin precio en la tienda`);
    }
    await t.shot('32-heroes-candado');
    await (await t.find(9502)).click();
    await page.locator('#shop-cards [data-item="9512"]').waitFor();
    check(await t.state(() => !window.socialEmpires.engine.ghost), 'pulsar un héroe bloqueado lleva a su templo, no lo compra');
    await page.locator('#sheet-close').click();
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'templos']);
    await t.reload();
    await t.playing();
    for (const [home, hero, name] of [[9510, 9500, 'Cuyo'], [9511, 9501, 'John'], [9512, 9502, 'Pedro']]) {
      await t.state(wanted => {
        const { engine } = window.socialEmpires;
        const place = engine.world.entities.find(entity => entity.id === wanted);
        engine.center(place.x, place.y);
        engine.select([place]);
      }, home);
      await page.waitForTimeout(900);
      await t.shot(`33-templo-${home}`);
      await page.locator('[data-action="menu"]').click();
      check(await page.locator('[data-step]').count() === 12 && await page.locator('[data-step].done').count() === 11, `el templo de ${name} pide doce ofrendas`);
      // Cuyo, entregando la unidad; John, completándolo con cash; Pedro, pagando la que falta.
      const before = await t.state(() => window.socialEmpires.eco.state.resources.cash);
      await t.shot(`33-faltan-${home}`);
      await page.locator(home === 9511 ? '#temple-finish' : home === 9512 ? '[data-step="11"] .pay' : '[data-step="11"] button:enabled').click();
      if (home !== 9512) await page.locator('#confirm').click();
      await page.locator('#summon').waitFor();
      const paid = before - await t.state(() => window.socialEmpires.eco.state.resources.cash);
      check(paid === { 9510: 0, 9511: 8, 9512: 14 }[home], `la última ofrenda de ${name} cuesta ${paid} de cash`);
      await t.shot(`34-ofrendas-${home}`);
      await page.locator('#summon').click();
      await t.until(wanted => window.socialEmpires.engine.world.entities.some(entity => entity.id === wanted && entity.unit && entity.side === 0), hero);
      check(true, `al completar las ofrendas aparece ${name}`);
      await page.locator('#dialog-close').click();
    }
    await t.reload();
    await t.playing();
    check(await t.state(() => [9500, 9501, 9502].every(id => window.socialEmpires.engine.world.entities.filter(entity => entity.id === id).length === 1)), 'Cuyo, John y Pedro siguen ahí al volver a entrar');
    await t.context.close();
  },

  async legendarios(browser) {
    const t = await Tester.open(browser, 'legendarios');
    const { page } = t;
    await t.register();
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'legendarios']);
    await t.reload();
    await t.playing();
    const dialog = page.locator('#dialog');
    const enter = async id => {
      if (await dialog.isVisible()) await page.locator('#dialog-close').click();
      await t.state(wanted => {
        const { engine } = window.socialEmpires;
        engine.select([engine.world.entities.find(entity => entity.id === wanted && !entity.unit)]);
      }, id);
      await page.locator('[data-action="menu"]').click();
    };
    const count = id => t.state(wanted => window.socialEmpires.engine.world.entities.filter(entity => entity.id === wanted && entity.unit && !entity.dead).length, id);
    const becomes = (id, total) => t.until(([wanted, amount]) => window.socialEmpires.engine.world.entities.filter(entity => entity.id === wanted && entity.unit && !entity.dead).length === amount, [id, total]);

    await enter(486);
    await t.shot('30-cementerio');
    const archers = await count(516);
    await page.locator('[data-revive="516"]').click();
    await becomes(516, archers + 1);
    await page.locator('#buy-potion').click();
    await page.locator('[data-revive="516"]:enabled').click();
    await becomes(516, archers + 2);
    check(true, 'el cementerio revive a las unidades caídas y vende pociones');
    await enter(239);
    await page.locator('[data-unit="534"] button').click();
    await becomes(534, 1);
    check(true, 'la tumba de los héroes devuelve a un héroe');

    await enter(1394);
    check(await page.locator('[data-step]').count() === 12, 'el templo pide sus doce ofrendas');
    await page.locator('[data-step="0"] button').click();
    await page.locator('#temple-skip').click();
    await page.locator('[data-step="6"] button:enabled').click();
    await page.locator('#confirm').click();
    await page.locator('#temple-skip').waitFor();
    await becomes(649, 0);
    await t.shot('31-templo');
    check(true, 'el templo acepta oro y un dragón, y se puede saltar la espera');

    await enter(225);
    const spears = await count(509);
    await page.locator('[data-offer="509"]').click();
    await t.shot('32-altar');
    await page.locator('#more').click();
    await page.locator('#confirm').click();
    await becomes(509, spears - 2);
    check(true, 'el altar sacrifica dos unidades de una vez');

    await enter(1233);
    await page.locator('#care').click();
    await page.locator('#hatch').click();
    await becomes(638, 1);
    check(true, 'el nido termina de criar un dragón');
    await enter(1345);
    await page.locator('[data-rider="1"]').click();
    await page.locator('#rider-train').click();
    await page.locator('#rider-skip').waitFor();
    check(true, 'la academia empieza a formar un jinete');
    await enter(1346);
    await page.locator('[data-dragon="684"] button').click();
    await becomes(684, 0);
    check(await count(822) === 0, 'un dragón y su jinete se unen');
    await enter(1529);
    const units = await t.state(() => window.socialEmpires.engine.world.entities.filter(entity => entity.unit && entity.side === 0).length);
    await page.locator('[data-soul="509"]').click();
    await page.locator('[data-soul="512"]').click();
    await page.locator('.figure.dark').waitFor();
    const brewing = () => t.state(() => window.socialEmpires.eco.state.legends.mix?.unit);
    const first = await brewing();
    await page.waitForTimeout(1500);
    check(await t.state(() => { const canvas = document.querySelector('.figure'); return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some(Boolean); }), 'entre el humo aparece la silueta de lo que va a salir');
    await t.shot('33-mezclador');
    const funds = (await t.resources()).cash;
    await page.locator('#mix-boost').click();
    await t.until(unit => window.socialEmpires.eco.state.legends.mix.unit !== unit, first);
    check((await t.resources()).cash === funds - 5, 'Potenciar cuesta cash y cambia la silueta por otra unidad');
    await page.waitForTimeout(700);
    await t.shot('33-mezclador-potenciado');
    const promised = await brewing();
    await page.locator('#mix').click();
    await page.locator('#confirm').click();
    await page.locator('#mix-get').waitFor();
    await page.waitForTimeout(2400);
    await t.shot('33-mezclador-resultado');
    await page.locator('#mix-get').click();
    check(await t.state(unit => [...window.socialEmpires.engine.selection][0]?.id === unit, promised), 'Obtener lleva a la unidad que se enseñaba');
    await t.until(total => window.socialEmpires.engine.world.entities.filter(entity => entity.unit && entity.side === 0).length === total, units - 1);
    check(true, 'el mezclador convierte dos unidades en una');
    await enter(218);
    await page.locator('[data-collection="1"] button').click();
    await page.locator('[data-collection="1"].ready').waitFor({ state: 'detached' });
    check(true, 'una colección completa entrega su premio');
    await enter(416);
    await page.locator('[data-spell="4"] button').last().click();
    await page.locator('[data-spell="4"].known').waitFor();
    await t.shot('34-hechizos');
    await page.locator('#dialog-close').click();

    await page.locator('[data-tool="battles"]').click();
    await page.locator('[data-isle="100000006"]').click();
    await page.locator('[data-mission="100000006"]').click();
    await page.locator('#start-battle').click();
    await t.until(() => document.body.dataset.mode === 'battle' && document.body.dataset.view === 'game');
    await page.locator('[data-cast="4"]').click();
    const enemy = await t.point({ id: await t.state(() => window.socialEmpires.engine.world.entities.find(entity => entity.unit && entity.side === 1).id), enemy: true });
    await page.mouse.click(enemy.x, enemy.y);
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.side === 1 && entity.frozen));
    await t.shot('35-hechizo');
    check(true, 'un hechizo congela a los enemigos en batalla');
    await t.context.close();
  },

  // Como en GitHub Pages: la web en un sitio y las partidas en otro, sin cookies.
  async pages(browser) {
    const root = path.join(__dirname, '../../build', `pages-${process.pid}`);
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, '../../tools/build_pages.py'), root, '--api', new URL(base).origin, '--base', '/socialempires']);
    const kinds = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.mp3': 'audio/mpeg' };
    const site = http.createServer((request, response) => {
      const name = decodeURIComponent(new URL(request.url, 'http://x').pathname).replace(/^\/socialempires/, '');
      const file = path.join(root, name.endsWith('/') ? `${name}index.html` : name);
      if (!request.url.startsWith('/socialempires/') || !file.startsWith(root) || !fs.existsSync(file)) { response.writeHead(404).end(); return; }
      response.writeHead(200, { 'Content-Type': kinds[path.extname(file)] || 'application/octet-stream' });
      fs.createReadStream(file).pipe(response);
    });
    await new Promise(resolve => { site.listen(5051, 'localhost', resolve); });
    try {
      const t = await Tester.open(browser, 'pages');
      const { page } = t;
      const strays = [];
      page.on('request', request => { const url = new URL(request.url()); if (url.origin === new URL(base).origin && !url.pathname.startsWith('/api/')) strays.push(url.pathname); });
      await t.register('', { origin: 'http://localhost:5051/socialempires/' });
      check((await t.context.cookies()).length === 0, 'desde otra web se juega sin cookies');
      await t.buy(10, 'Edificios', { x: 48, y: 57 });
      check(await t.count(10) === 1, 'desde otra web se construye y se guarda');
      await t.reload();
      await t.playing();
      check(await t.count(10) === 1, 'la sesión y la partida siguen al recargar');
      check(!strays.length, `los dibujos salen de la propia web ${strays.slice(0, 3)}`);
      await page.locator('#open-settings').click();
      await page.locator('#logout').click();
      await page.locator('#confirm').click();
      await t.until(() => document.body.dataset.view === 'auth');
      await t.reload();
      await t.until(() => document.body.dataset.view === 'auth');
      check(true, 'salir cierra la sesión también allí');
      await t.context.close();
    } finally {
      site.close();
      fs.rmSync(root, { recursive: true, force: true });
    }
  },

  async menu(browser) {
    const t = await Tester.open(browser, 'menu', { viewport: { width: 1100, height: 760 } });
    const { page } = t;
    await page.route('**/api/html5/site', route => route.fulfill({ json: { version: 'prueba', recovery: false, community: { discord: 'https://discord.gg/prueba', whatsapp: 'https://wa.me/1' } } }));
    await t.register();
    check(await page.locator('#online-count').textContent().then(Number) >= 1, 'se ve cuántos jugadores hay en línea');
    const open = () => page.locator('#open-settings').click();
    const sky = name => t.state(key => { const { engine } = window.socialEmpires; return { ...engine.sky, lights: engine.lights, giants: engine.giants, mode: engine.mode, quality: engine.quality }[key]; }, name);
    await open();
    for (const [id, key] of [['set-weather', 'weather'], ['set-cycle', 'cycle'], ['set-lights', 'lights'], ['set-snow', 'snow']]) {
      const before = await sky(key);
      await page.locator(`#${id}`).click();
      if (await sky(key) === before) throw new Error(`${id} no cambia nada`);
    }
    check(true, 'clima, ciclo, luces y nieve actúan al instante');
    const networks = await page.locator('a[data-network]').evaluateAll(links => links.map(link => [link.textContent, link.href]));
    check(JSON.stringify(networks) === '[["Discord","https://discord.gg/prueba"],["WhatsApp","https://wa.me/1"]]', 'solo se enseñan las redes configuradas');
    await page.locator('#open-dragons').click();
    await page.locator('[data-choice="large"]').click();
    check(await sky('giants') > 1, 'los dragones y dioses cambian de tamaño');
    await page.locator('#dialog-back').click();
    await page.locator('#open-quality').click();
    await page.locator('[data-choice="low"]').click();
    check(await sky('quality') === 0.75, 'la calidad gráfica se aplica');
    await page.locator('#dialog-back').click();
    await page.locator('#open-email').click();
    await page.fill('#new-email', `n-${t.user}@example.com`);
    await page.fill('#email-password', PASSWORD);
    await page.locator('#dialog-body .btn').click();
    await page.locator('.toast', { hasText: 'Correo guardado' }).waitFor();
    check(true, 'el correo de recuperación se cambia');
    await page.locator('#open-report').click();
    await page.fill('#report-text', 'Prueba automática del formulario.');
    await page.setInputFiles('#attach-files', path.join(__dirname, '../../assets/images_new/CESPED.jpg'));
    // Como el Safari que devuelve vacío al exportar: el PNG lo escribe el propio juego.
    await t.state(() => { const { toBlob } = HTMLCanvasElement.prototype; window.repair = () => { HTMLCanvasElement.prototype.toBlob = toBlob; }; HTMLCanvasElement.prototype.toBlob = done => done(null); });
    await page.locator('#attach-capture').click();
    await page.locator('.shots figure').nth(1).waitFor();
    await t.state(() => window.repair());
    await t.until(() => { const image = document.querySelectorAll('.shots img')[1]; return image.complete && image.naturalWidth > 400; });
    const colors = await t.state(() => {
      const g = Object.assign(document.createElement('canvas'), { width: 60, height: 40 }).getContext('2d', { willReadFrequently: true });
      g.drawImage(document.querySelectorAll('.shots img')[1], 0, 0, 60, 40);
      return new Set(new Uint32Array(g.getImageData(0, 0, 60, 40).data.buffer)).size;
    });
    check(colors > 100, `la captura del juego no sale en blanco (${colors} colores)`);
    // Pegar una captura con Ctrl+V.
    await t.state(async () => {
      const blob = await (await fetch('/assets/html5/ui/time0.webp')).blob();
      const data = new DataTransfer();
      data.items.add(new File([blob], 'captura.webp', { type: 'image/webp' }));
      document.getElementById('report-text').dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: data }));
    });
    // Firefox no deja simular el portapapeles; allí quedan las dos anteriores.
    if (browserName !== 'firefox') await page.locator('.shots figure').nth(2).waitFor();
    const images = await page.locator('.shots figure').count();
    let sent = 0;
    const answers = [];
    page.on('response', response => { if (/report\/.+\/image$/.test(response.url())) { answers.push(response.status()); if (response.ok()) sent += 1; } });
    page.on('requestfailed', request => { if (/image$/.test(request.url())) answers.push(request.failure().errorText); });
    await t.shot('19-reporte');
    await page.locator('#dialog-body .btn').click();
    const thanks = page.locator('.toast', { hasText: 'recibido tu reporte' });
    await thanks.waitFor();
    // El aviso del juego distingue si faltó alguna imagen; el navegador puede contar la respuesta algo después.
    check(await thanks.textContent().then(text => text.includes('¡Gracias!')), `el servidor acepta todas las imágenes ${answers}`);
    for (let wait = 0; sent < images && wait < 20; wait += 1) await page.waitForTimeout(100);
    check(sent === images && images >= 2, `el reporte llega al servidor con ${images} imágenes`);
    await page.locator('#open-purchases').click();
    await page.locator('#dialog-body .odds').waitFor();
    await page.locator('#dialog-back').click();
    await page.locator('#open-language').click();
    await Promise.all([page.waitForEvent('load'), page.locator('[data-choice="en"]').click()]);
    await t.playing();
    check(await sky('weather') === true && await sky('mode') === 'low', 'los ajustes se recuerdan al recargar');
    // En inglés no debe quedar ninguna palabra española a la vista en ninguna pantalla.
    const spanish = () => t.state(() => {
      const found = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const { data, parentElement: parent } = walker.currentNode;
        if (parent.closest('[data-raw], script, noscript, #auth') || !parent.checkVisibility?.({ visibilityProperty: true })) continue;
        if (/[áéíóúñ¿¡«]|\b(de|el|la|los|las|tu|un|una|con|para|nivel|madera|oro|comida|piedra)\b/i.test(data) && data.trim() !== 'Español') found.push(data.trim());
      }
      return found;
    });
    const left = new Set();
    const look = async () => { await page.waitForTimeout(250); for (const text of await spanish()) left.add(text); };
    await look();
    await page.locator('[data-tool="shop"]').click();
    for (const tab of await page.locator('#sheet .tab').all()) { await tab.click(); await look(); }
    await page.locator('#sheet-close').click();
    for (const name of ['battles', 'allies']) { await page.locator(`[data-tool="${name}"]`).click(); await look(); }
    await page.locator('#sheet-close').click();
    for (const id of await t.state(() => { const { engine } = window.socialEmpires; return [...new Map(engine.world.entities.map(entity => [entity.id, entity.uid])).values()]; })) {
      await t.state(uid => { const { engine } = window.socialEmpires; engine.select(engine.world.entities.filter(entity => entity.uid === uid)); }, id);
      await look();
    }
    await t.state(() => window.socialEmpires.engine.select([]));
    await open();
    await look();
    for (const id of ['volume', 'dragons', 'quality', 'theme', 'language', 'email', 'purchases', 'report', 'keys', 'about']) {
      if (!await page.locator(`#open-${id}`).count()) continue;
      await page.locator(`#open-${id}`).click();
      await page.locator('#dialog-back').waitFor();
      await look();
      await page.locator('#dialog-back').click();
    }
    await t.shot('18-menu-ingles');
    check(!left.size, `en inglés no queda español${left.size ? `: ${[...left].slice(0, 40).join(' | ')}` : ''}`);
    await t.context.close();
  },

  async memoria(browser) {
    const t = await Tester.open(browser, 'memoria');
    const { page } = t;
    // La prueba de Ultra carga dibujos más finos en un momento que depende de la máquina, y en una lenta no llega a hacerse:
    // aquí se entra con ella ya hecha. De comprobarla se encarga `fluidez`.
    await page.addInitScript(() => localStorage.setItem('social-empires-ultra', `no ${Date.now()}`));
    await t.register();
    const cdp = browserName === 'firefox' || browserName === 'webkit' ? null : await t.context.newCDPSession(page);
    const measure = async () => {
      if (cdp) { await cdp.send('HeapProfiler.enable'); await cdp.send('HeapProfiler.collectGarbage'); }
      const metrics = cdp && (await cdp.send('Memory.getDOMCounters'));
      return { ...(await t.state(() => ({ dom: document.querySelectorAll('*').length, heap: performance.memory?.usedJSHeapSize, ...window.socialEmpires.memory() }))), listeners: metrics?.jsEventListeners };
    };
    // Los dibujos de cada mapa se adelantan poco a poco: la primera vez se espera a que estén todos.
    const settled = () => t.state(async () => {
      let last = -1;
      for (let still = 0, turns = 0; still < 5 && turns < 60; turns += 1) {
        const { sprites, busy } = window.socialEmpires.memory();
        still = sprites === last && !busy ? still + 1 : 0;
        last = sprites;
        await new Promise(resolve => setTimeout(resolve, 250));
      }
    });
    const trip = async first => {
      await page.locator('[data-tool="allies"]').click();
      await page.locator('#sheet [data-pid="1111"]').click();
      await t.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
      if (first) await settled();
      await page.locator('#leave').click();
      await t.until(() => document.body.dataset.mode === 'home' && document.body.dataset.view === 'game');
      if (first) await settled();
      await page.locator('[data-tool="shop"]').click();
      await page.locator('#sheet-close').click();
    };
    // Cuando las tropas vencen a los trolls de casa llega otra patrulla, con dibujos nuevos: que llegue antes de medir.
    await t.state(() => { const { home } = window.socialEmpires.app; home.world.entities.filter(entity => entity.side === 1).forEach(troll => home.simulation.kill(troll)); });
    await page.waitForTimeout(1500);
    await trip(true);
    await trip(true);
    const before = await measure();
    for (let index = 0; index < 8; index += 1) await trip();
    await page.waitForTimeout(500);
    const after = await measure();
    check(after.dom <= before.dom + 5, `8 viajes más no acumulan nodos (${before.dom} → ${after.dom})`);
    check(after.sprites === before.sprites && after.megabytes < 420, `ni atlas de imagen (${before.sprites} → ${after.sprites}, ${after.megabytes} MB)`);
    if (cdp) check(after.listeners <= before.listeners + 40, `ni manejadores (${before.listeners} → ${after.listeners})`);
    if (after.heap) check(after.heap < before.heap * 1.25 + 3e6, `ni memoria (${Math.round(before.heap / 1e6)} → ${Math.round(after.heap / 1e6)} MB)`);
    await t.context.close();
  },

  // En un móvil, cuarenta dragones gigantes distintos a la vez: ninguno se queda con el dibujo pequeño estirado.
  // El ayuntamiento rodeado de torres se elige, sus aldeanos salen a la vista y el enemigo enseña la espada.
  // Las islas originales: lista completa, estrellas, ayuntamiento, jefe, isla grande y supervivencia; y los encargos del rey.
  async misiones(browser) {
    const t = await Tester.open(browser, 'misiones');
    const { page } = t;
    await t.register();
    await t.leave();
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'misiones']);
    await page.goto(`${base}/play.html`);
    await t.playing();
    await page.locator('#all-goals').click();
    await page.locator('[data-errand="58"].ready').waitFor();
    check(/^0 de 1\d\d cumplidas$/.test(await page.locator('#missions-done').innerText()), 'la lista del rey enseña más de cien misiones');
    await t.shot('22-misiones');
    await page.locator('[data-errand="58"] .btn').click();
    await page.locator('[data-errand="58"]').waitFor({ state: 'detached' });
    check((await page.locator('#missions-done').innerText()).startsWith('1 de '), 'una misión cumplida se cobra sin esperar a las anteriores');
    await page.locator('#more-missions').click();
    // «Ir» tiene que llevar a alguna parte en todas: la tienda, el mapa de islas, un edificio propio o un aviso.
    const lost = await t.state(async () => {
      const { app, engine } = window.socialEmpires;
      const { objectives } = await (await fetch('/api/html5/objectives')).json();
      const bad = [];
      for (const row of objectives.filter(entry => !entry.done)) {
        engine.select([]);
        document.getElementById('toasts')?.replaceChildren();
        document.querySelector(`[data-go="${row.id}"]`)?.click();
        for (let wait = 0; wait < 320; wait += 1) {
          await new Promise(resolve => setTimeout(resolve, 25));
          const { sheet } = document.body.dataset;
          if (row.progress >= row.goal || (sheet && sheet !== 'missions') || engine.selection.size || document.getElementById('dialog').open || document.getElementById('toasts')?.children.length) break;
          if (wait === 319) bad.push(row.title);
        }
        if (document.getElementById('dialog').open) document.getElementById('dialog').close();
        await document.getElementById('sheet-close')?.click();
        document.getElementById('all-goals').click();
        for (let wait = 0; wait < 320 && !document.getElementById('more-missions'); wait += 1) await new Promise(resolve => setTimeout(resolve, 25));
        document.getElementById('more-missions')?.click();
      }
      return [bad, objectives.length, app.scene.name];
    });
    check(!lost[0].length && lost[2] === 'home', `«Ir» lleva a cumplir cada una de las ${lost[1]} misiones${lost[0].length ? `: fallan ${lost[0].join(', ')}` : ''}`);
    check(await page.locator('.errand').count() > 150, 'se ven todas las misiones pendientes');
    await page.locator('#sheet-close').click();

    const battles = async () => { await Promise.all([page.waitForResponse(answer => answer.url().includes('/skirmishes')), page.locator('[data-tool="battles"]').click()]); await page.waitForTimeout(250); };
    const army = () => t.state(() => { const { battle } = window.socialEmpires.app.scene; battle.squad.forEach(unit => { unit.hp = unit.maxHp = 1e6; unit.item = { ...unit.item, attack: 20000 }; }); });
    const sail = async (id, text) => {
      await battles();
      if (text) await t.shot(text);
      await page.locator(`[data-isle="${id}"]`).click();
      await page.locator(`[data-mission="${id}"]`).click();
      await page.locator('#start-battle').click();
      await t.until(() => document.body.dataset.mode === 'battle' && document.body.dataset.view === 'game');
      return t.state(() => { const { battle } = window.socialEmpires.app.scene; return { left: battle.left, squad: battle.squad.length, foes: battle.enemies.length, waves: battle.waves.length, friends: battle.world.entities.filter(unit => unit.unit && unit.side === 0 && !unit.origin).length }; });
    };
    // Los dragones van al objetivo que se les dice; «fast» acorta la prueba, no cambia las reglas.
    const conquer = async () => {
      await army();
      await t.state(() => { const { battle } = window.socialEmpires.app.scene; battle.squad.forEach(unit => { unit.fast = 6; }); });
      await page.locator('#attack-all').click();
      const push = setInterval(() => page.locator('#attack-all').click({ timeout: 800 }).catch(() => {}), 2000);
      try { await page.locator('#battle-home').waitFor({ timeout: 60000 }); } finally { clearInterval(push); }
      const title = await page.locator('#dialog-title').textContent();
      const text = await page.locator('#dialog p').first().innerText();
      return [title, text];
    };
    const back = async () => { await page.locator('#battle-home').click(); await t.playing(); };
    const retreat = async () => { await page.locator('#retreat').click(); await page.locator('#confirm').click(); await page.locator('#battle-home').waitFor(); await back(); };

    await battles();
    check(await page.locator('.isle').count() === 35 && await page.locator('.isle.locked').count() === 0, 'las 35 islas están en los mapas');
    await page.locator('[data-isle="100000006"]').click();
    check(await page.locator('.mission .star:not([disabled])').count() === 1, 'al principio solo está abierta la primera estrella');
    await page.locator('#dialog-close').click();
    await page.locator('#sheet-close').click();

    let seen = await sail('100000006', '22-islas');
    check(seen.squad === 60 && seen.friends === 1, `el prisionero pelea de tu lado (${seen.foes} enemigos)`);
    let [title, text] = await conquer();
    check(title === '¡Victoria!', 'Isla misteriosa: se gana con todos los enemigos derrotados');
    await back();
    await battles();
    await page.locator('[data-isle="100000006"]').click();
    check(await page.locator('.mission .star:not([disabled])').count() === 2, 'ganar abre la segunda estrella');
    await t.shot('22-estrellas');
    await page.locator('#dialog-close').click();
    await page.locator('#sheet-close').click();

    seen = await sail('100000021');
    check(seen.left === 1 && seen.foes > 40, `Isla nublada: un ayuntamiento que destruir entre ${seen.foes} enemigos`);
    await t.shot('22-vikingos');
    await t.state(() => { const { battle, simulation } = window.socialEmpires.app.scene; const hall = battle.enemies.find(foe => foe.item.subcat_functional === 135); battle.squad.forEach(unit => { unit.x = hall.x + 3; unit.y = hall.y + 3; }); simulation.attack(battle.squad, hall); });
    [title, text] = await conquer();
    check(title === '¡Victoria!' && /ayuntamiento/.test(text), 'al caer el ayuntamiento se gana la isla');
    await back();

    seen = await sail('100000028');
    check(seen.left === 1 && await t.state(() => window.socialEmpires.app.scene.battle.enemies[0].maxHp) === 12000, 'Isla del nido: el dragón Escama Carmesí con su vida original');
    await t.state(() => { const { engine, app } = window.socialEmpires; const [boss] = app.scene.battle.enemies; engine.center(boss.x, boss.y); });
    await page.waitForTimeout(700);
    await t.shot('22-dragon');
    await retreat();

    seen = await sail('100000046');
    check(seen.left > 200, `Imperio de los faraones: ${seen.left} enemigos a la vez`);
    await t.state(() => { const { engine, app } = window.socialEmpires; const foe = app.scene.battle.enemies[40]; engine.center(foe.x, foe.y); });
    await page.waitForTimeout(700);
    await t.shot('22-faraones');
    await retreat();

    seen = await sail('100000035');
    check(seen.waves === 33 && seen.foes === 0, 'supervivencia: 33 oleadas por llegar');
    await t.until(() => window.socialEmpires.app.scene.battle.enemies.length >= 8);
    await t.shot('22-supervivencia');
    await t.state(() => { const { battle } = window.socialEmpires.app.scene; battle.relic.hp = 1; battle.squad.forEach(unit => { unit.frozen = true; }); battle.enemies.forEach(foe => { foe.fast = 8; }); });
    await page.locator('#battle-home').waitFor({ timeout: 30000 });
    check((await page.locator('#dialog-title').textContent()) === 'Derrota' && /reliquia/.test(await page.locator('#dialog p').first().innerText()), 'si cae la reliquia se pierde');
    await back();
    await t.context.close();
  },

  async fortaleza(browser) {
    const t = await Tester.open(browser, 'fortaleza');
    const { page } = t;
    await t.register();
    await t.leave();
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'fortaleza']);
    await page.goto(`${base}/play.html`);
    await t.playing();
    await t.until(() => window.socialEmpires.engine.visible.length > 30);
    const chosen = () => t.state(() => [...window.socialEmpires.engine.selection].map(entity => entity.id));
    const spot = await t.point({ id: 26 });
    await page.mouse.click(spot.x, spot.y);
    check((await chosen()).join() === '26', 'el ayuntamiento se elige aunque lo tapen las torres');
    await t.until(() => window.socialEmpires.engine.visible.some(entity => entity.veil < 0.4));
    await t.shot('21-ayuntamiento');
    await page.waitForTimeout(600);
    await page.mouse.click(spot.x, spot.y);
    check((await chosen()).join() === '1361', 'otro toque en el mismo sitio elige la torre de delante');
    await t.deselect();
    await page.keyboard.press('h');
    check((await chosen()).join() === '26', 'el botón de inicio elige el ayuntamiento');
    await page.locator('[data-action="train"]').click();
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.id === 500));
    check(await t.state(() => { const { entities } = window.socialEmpires.engine.world; const { x, y } = entities.find(entity => entity.id === 500);
      return (x > 53 || y > 53 || x < 44 || y < 44) && !entities.some(tower => tower.id === 1361 && Math.abs(tower.x - tower.y - x + y) < 2 && tower.x + tower.y > x + y && tower.x + tower.y < x + y + 11); }), 'el aldeano sale fuera de la muralla de torres y a la vista');
    await t.shot('21-aldeano');
    await t.deselect();
    // Dragón y trol juntos: sin elegir nada no hay espada; con el dragón elegido, la espada manda.
    const aim = async () => { await page.waitForTimeout(150); return t.state(() => [document.getElementById('map').dataset.aim, getComputedStyle(document.getElementById('map')).cursor]); };
    await t.state(() => { const { engine } = window.socialEmpires; const find = id => engine.world.entities.find(entity => entity.id === id);
      const foe = find(529); foe.hp = 1e9; foe.maxHp = 1e9; Object.assign(find(649), { x: foe.x - 1, y: foe.y - 1, path: null }); engine.center(foe.x, foe.y); });
    await page.waitForTimeout(200);
    const foe = await t.point({ id: 529, enemy: true });
    await page.mouse.move(foe.x, foe.y);
    check(!(await aim())[0], 'sin tropas elegidas no sale la espada');
    await t.state(() => { const { engine } = window.socialEmpires; engine.select([engine.world.entities.find(entity => entity.id === 649)]); });
    const again = await t.point({ id: 529, enemy: true });
    await page.mouse.move(again.x, again.y);
    const [name, cursor] = await aim();
    check(name === 'attack' && /attack/.test(cursor), `con el dragón elegido, sobre el enemigo sale la espada (${cursor.slice(0, 90)})`);
    await page.mouse.click(again.x, again.y);
    await t.until(() => { const { entities } = window.socialEmpires.engine.world; return entities.find(entity => entity.id === 649).target?.id === 529 || !entities.some(entity => entity.id === 529 && !entity.dead); });
    check(true, 'y un clic lanza el ataque');
    await t.context.close();
  },

  async ejercito(browser) {
    const t = await Tester.open(browser, 'ejército', { viewport: { width: 412, height: 790 }, hasTouch: true, deviceScaleFactor: 2.625, ...(browserName === 'firefox' ? {} : { isMobile: true }) });
    const { page } = t;
    await t.register();
    const ids = await t.state(async () => {
      const items = (await (await fetch('/api/html5/catalog')).json()).filter(item => item.type === 'u' && item.in_store && item.puppet && item.id > 2000);
      return Array.from({ length: 40 }, (_, index) => items[Math.floor(index * items.length / 40)].id);
    });
    await t.leave(); // Que la partida abierta no pise la preparada.
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'ejercito', ids.join()]);
    await page.goto(`${base}/play.html`);
    await t.playing();
    for (const zoom of [0.45, 0.8]) {
      await t.state(value => { const { camera } = window.socialEmpires.engine; camera.zoomTo(value); camera.fly(54, 74); }, zoom);
      const look = () => t.state(async () => {
        const { engine } = window.socialEmpires;
        const coarse = new Set();
        const seen = new Set();
        engine.puppetOf = function (entity, now) {
          const puppet = Object.getPrototypeOf(this).puppetOf.call(this, entity, now);
          if (entity.unit && entity.item.puppet) { seen.add(entity.id); if (!puppet) coarse.add(entity.id); }
          return puppet;
        };
        await new Promise(resolve => setTimeout(resolve, 1200));
        delete engine.puppetOf;
        return { seen: seen.size, coarse: [...coarse], ...window.socialEmpires.memory() };
      });
      let now;
      for (let turn = 0; turn < 12; turn += 1) { now = await look(); if (now.seen > 12 && !now.coarse.length) break; }
      check(now.seen > 12 && !now.coarse.length, `a zoom ${zoom}, ${now.seen} gigantes distintos nítidos en un móvil${now.coarse.length ? `; pixelados: ${now.coarse}` : ''}`);
      check(now.megabytes < 340, `sin pasarse de memoria (${now.megabytes} MB)`);
      await t.shot(`20-ejercito-${zoom}`);
    }
    // Con la memoria así de llena se desembarca en una isla: su suelo tiene que verse entero a cualquier distancia.
    await t.state(() => window.socialEmpires.app.tool('battles'));
    const dunes = '100000022';
    await page.locator(`[data-isle="${dunes}"]`).waitFor({ state: 'attached' });
    await t.state(id => document.querySelector(`[data-isle="${id}"]`).click(), dunes);
    await page.locator(`[data-mission="${dunes}"]`).tap();
    await page.locator('#start-battle').tap();
    await t.until(() => document.body.dataset.mode === 'battle' && document.body.dataset.view === 'game');
    for (const zoom of [0, 0.3, 0.45, 0.8]) {
      await t.state(value => { const { camera } = window.socialEmpires.engine; camera.zoomTo(Math.max(value, camera.minZoom)); }, zoom);
      await page.waitForTimeout(1200);
      const [land, sea] = await t.state(async () => {
        const { engine } = window.socialEmpires;
        const { world, canvas, quality } = engine;
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const copy = Object.assign(document.createElement('canvas'), { width: canvas.width, height: canvas.height }).getContext('2d', { willReadFrequently: true });
        copy.drawImage(canvas, 0, 0);
        const { data } = copy.getImageData(0, 0, canvas.width, canvas.height);
        const count = [0, 0];
        // Puntos del interior de cada loseta de tierra (la 5 es mar): ninguno debe salir del color del agua.
        world.tiles.forEach((tile, index) => {
          for (let spot = 0; tile !== 5 && spot < 64; spot += 1) {
            const x = (index % world.columns) * 20 + 3 + (spot % 8) * 2;
            const y = Math.floor(index / world.columns) * 20 + 3 + Math.floor(spot / 8) * 2;
            const at = engine.toScreen(54 * (x - y), 27 * (x + y));
            if (at.x < 0 || at.y < 0 || at.x >= engine.width || at.y >= engine.height) continue;
            const offset = (Math.floor(at.y * quality) * canvas.width + Math.floor(at.x * quality)) * 4;
            count[0] += 1;
            if ([29, 111, 147].every((tone, channel) => Math.abs(data[offset + channel] - tone) < 8)) count[1] += 1;
          }
        });
        return count;
      });
      check(land > 20 && sea === 0, `a zoom ${zoom || 'mínimo'}, el suelo de la isla se ve entero (${sea} huecos en ${land} puntos)`);
    }
    await t.shot('20-isla-con-ejercito');
    await t.context.close();
  },

  // Señalar cualquier parte de un gigante lo elige y lo mueve; y cada ataque lleva su efecto y su sonido.
  async ataques(browser) {
    const t = await Tester.open(browser, 'ataques');
    const { page } = t;
    await t.register();
    await t.leave();
    const giants = [2295, 2193, 2132];
    execFileSync(process.env.PYTHON || 'python3', [path.join(__dirname, 'grant.py'), t.user, 'ejercito', [...giants, 836, 509, 540, 2012, 9501].join()]);
    await page.goto(`${base}/play.html`);
    await t.playing();
    await t.state(() => { const { engine } = window.socialEmpires; engine.world.entities.filter(entity => entity.unit).forEach((unit, index) => { unit.x = 42 + (index % 3) * 9; unit.y = 44 + Math.floor(index / 3) * 8; }); engine.center(50, 50); engine.camera.zoom = 0.4; });
    await t.until(ids => ids.every(id => { const { engine } = window.socialEmpires; return engine.placement(engine.world.entities.find(entity => entity.id === id)); }), giants);
    // Puntos pintados del dibujo, lejos de los pies, y a quién señala ahí el puntero.
    const probe = id => t.state(wanted => {
      const { engine } = window.socialEmpires;
      const unit = engine.world.entities.find(entity => entity.id === wanted);
      const place = engine.placement(unit);
      const feet = engine.toScreen(unit.sx, unit.sy);
      const spots = [];
      let all = 0;
      let none = 0;
      // Dentro del píxel, no en su borde: ir y volver de la pantalla redondea y el borde caería fuera del dibujo.
      for (let i = 0.37; i < place.w; i += 12) {
        for (let j = 0.37; j < place.h; j += 12) {
          if (!engine.solidAt(place, i, j)) continue;
          const at = engine.toScreen(unit.sx + (i + place.x) * place.mirror, unit.sy + j + place.y);
          const hit = engine.pick(at.x, at.y);
          all += 1;
          if (!hit) none += 1;
          if (hit === unit && document.elementFromPoint(at.x, at.y) === engine.canvas) spots.push(at);
        }
      }
      spots.sort((a, b) => Math.hypot(b.x - feet.x, b.y - feet.y) - Math.hypot(a.x - feet.x, a.y - feet.y));
      return { all, none, spot: spots[Math.floor(spots.length * 0.15)], from: [unit.x, unit.y] };
    }, id);
    const chosen = () => t.state(() => [...window.socialEmpires.engine.selection].map(unit => unit.id).join());
    for (const id of giants) {
      let seen;
      for (let turn = 0; turn < 3; turn += 1) { // Aletean: entre mirar y pulsar el dibujo puede haber cambiado.
        seen = await probe(id);
        await page.mouse.click(seen.spot.x, seen.spot.y);
        await page.waitForTimeout(80);
        if (await chosen() === String(id)) break;
        await t.deselect();
      }
      check(seen.all > 300 && seen.none === 0 && await chosen() === String(id), `el dragón ${id} se elige por cualquier parte dibujada (${seen.all} puntos, ${seen.none} vacíos, elegido: ${await chosen()})`);
      await t.deselect();
    }
    let from;
    for (let turn = 0; turn < 4; turn += 1) { // Lo mismo: si justo plegó el ala, se empuja el mapa y se vuelve a coger.
      const seen = await probe(2193);
      ({ from } = seen);
      await page.mouse.move(seen.spot.x, seen.spot.y);
      await page.mouse.down();
      await page.mouse.move(700, 430, { steps: 8 });
      await page.waitForTimeout(60);
      if (await t.state(() => Boolean(window.socialEmpires.engine.haul)) && await chosen() === '2193') break;
      await page.mouse.up();
    }
    await t.shot('36-arrastrar');
    await page.mouse.up();
    await t.until(([x, y]) => { const unit = window.socialEmpires.engine.world.entities.find(entity => entity.id === 2193); return Math.hypot(unit.x - x, unit.y - y) > 2; }, from);
    check(true, 'y arrastrándolo se le manda a otro sitio');
    await t.deselect();

    await t.state(() => {
      const { engine } = window.socialEmpires;
      const units = engine.world.entities.filter(entity => entity.unit && entity.side === 0);
      const foe = units.find(unit => unit.id === 509);
      foe.side = 1;
      foe.hp = foe.maxHp = 1e9;
      window.seen = new Set();
      const { draw } = engine;
      engine.draw = function (seconds) { for (const effect of this.world.effects) window.seen.add(effect.name ?? effect.weapon); return draw.call(this, seconds); };
      for (const unit of units) if (unit !== foe) { unit.order = null; unit.target = foe; }
    });
    const wanted = ['p.wraithBeam', 'p.arrow', 'p.catapultFireball', 'slash', 'b.fireBeam01'];
    await t.until(names => names.every(name => window.seen.has(name)), wanted, 30000);
    await page.waitForTimeout(600);
    await t.shot('36-ataques');
    check(true, `rayo, flecha, bola de fuego, espadazo y estallido originales: ${await t.state(() => window.seen.size)} efectos distintos a la vez`);
    const heard = await t.state(() => window.socialEmpires.soundState());
    check(heard.state !== 'running' || heard.clips.length >= 5, `los ataques suenan (${heard.state}): ${heard.clips.join(', ')}`);
    await t.context.close();
  },

  // Se mide sola, sin otras páginas compitiendo por el procesador, y con el mapa en movimiento.
  async fluidez(browser) {
    const t = await Tester.open(browser, 'fluidez');
    const { page } = t;
    await t.register();
    // La calidad automática prueba Ultra una sola vez por equipo; se mide lo que queda después.
    const trial = await t.state(async () => {
      const { engine } = window.socialEmpires;
      let worst = 0;
      for (let last = performance.now(), end = last + 14000; performance.now() < end && !localStorage.getItem('social-empires-ultra');) {
        await new Promise(resolve => requestAnimationFrame(resolve));
        const now = performance.now();
        if (engine.extra) worst += now - last > 21 ? now - last : 0;
        last = now;
      }
      return { answer: localStorage.getItem('social-empires-ultra'), worst: Math.round(worst) };
    });
    check(trial.worst < 1500, `la prueba de Ultra (${trial.answer}) no molesta: ${trial.worst} ms lentos, una sola vez`);
    const measure = async name => {
      await t.state(() => {
        const { engine } = window.socialEmpires;
        const { x, y } = engine.camera;
        engine.shake = setInterval(() => { const time = performance.now() / 600; engine.camera.x = x + Math.sin(time) * 260; engine.camera.y = y + Math.cos(time) * 160; }, 8);
      });
      const speed = await t.fps(3);
      await t.state(() => clearInterval(window.socialEmpires.engine.shake));
      const { quality, amount } = await t.state(() => ({ quality: window.socialEmpires.engine.quality, amount: window.socialEmpires.engine.world.entities.length }));
      check(speed.fps >= minimumFps, `${name}: ${speed.fps} FPS, p95 ${speed.p95} ms, ${amount} elementos, resolución ×${quality}`);
    };
    await measure('imperio');
    await page.locator('[data-tool="allies"]').click();
    await page.locator('#sheet [data-pid="1111"]').click();
    await t.until(() => document.body.dataset.mode === 'visit' && document.body.dataset.view === 'game');
    await measure('vecino');
    await page.locator('#leave').click();
    await t.until(() => document.body.dataset.mode === 'home' && document.body.dataset.view === 'game');
    await page.locator('[data-tool="battles"]').click();
    await page.locator('[data-isle="100000006"]').click();
    await page.locator('[data-mission="100000006"]').click();
    await page.locator('#start-battle').click();
    await t.until(() => document.body.dataset.mode === 'battle' && document.body.dataset.view === 'game');
    await page.locator('#attack-all').click();
    await measure('batalla');
    await t.context.close();
  },

  async movil(browser) {
    // Firefox no emula móviles: se prueba el mismo tamaño y los mismos toques.
    const t = await Tester.open(browser, 'móvil', { viewport: { width: 390, height: 780 }, hasTouch: true, deviceScaleFactor: 3, ...(browserName === 'firefox' ? {} : { isMobile: true }) });
    t.touch = true;
    const { page } = t;
    await t.register();
    await t.shot('12-movil');
    await t.layout('móvil');
    await page.setViewportSize({ width: 780, height: 390 });
    await page.waitForTimeout(200);
    await t.layout('móvil apaisado');
    // Ninguna ventana es más alta que la pantalla: se puede bajar hasta lo último.
    for (const [kind, size] of [['allies', [780, 390]], ['missions', [780, 390]], ['allies', [390, 600]], ['missions', [390, 600]]]) {
      await page.setViewportSize({ width: size[0], height: size[1] });
      await page.evaluate(name => (name === 'allies' ? window.socialEmpires.app.tool('allies') : document.getElementById('all-goals').click()), kind);
      await t.until(name => document.body.dataset.sheet === name, kind);
      await page.waitForTimeout(400);
      const [last, tall] = await page.evaluate(() => {
        const body = document.getElementById('sheet-body');
        body.scrollTop = 1e6;
        return [[...body.querySelectorAll('button')].at(-1).getBoundingClientRect().bottom, innerHeight];
      });
      check(last <= tall, `ventana «${kind}» a ${size.join('×')}: se llega hasta el final`);
      await page.keyboard.press('Escape');
      await t.until(() => !document.body.dataset.sheet);
    }
    await page.setViewportSize({ width: 390, height: 780 });
    await page.waitForTimeout(200);
    check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'en móvil no hay desbordamiento horizontal');
    await page.locator('[data-tool="shop"]').tap();
    await t.shot('13-movil-tienda');
    await (await t.find(10)).tap();
    await page.locator('#place-ok').tap();
    await t.until(() => window.socialEmpires.engine.world.entities.some(entity => entity.id === 10));
    check(true, 'en móvil se construye tocando la tienda y «Colocar»');
    await page.locator('#place-cancel').tap();
    await t.click({ id: 26 });
    // Con el dedo, el clic llega un poco después de levantarlo: el botón tiene que seguir ahí aunque entretanto llegue una respuesta.
    check(await t.state(async () => {
      const button = document.querySelector('[data-action="train"]');
      for (const name of ['pointerdown', 'pointerup']) button.dispatchEvent(new PointerEvent(name, { bubbles: true, pointerType: 'touch' }));
      await new Promise(resolve => setTimeout(resolve, 30));
      await window.socialEmpires.app.home.act('settle');
      return button.isConnected;
    }), 'un toque no se pierde aunque la ficha se redibuje antes del clic');
    await page.locator('[data-action="train"]').tap();
    await t.until(() => window.socialEmpires.engine.world.entities.find(entity => entity.id === 26).row[7].queue?.length === 1);
    await t.shot('14-movil-panel');
    check(true, 'en móvil se selecciona el ayuntamiento y se entrena');
    await t.context.close();
  },
};

(async () => {
  const channel = ['chrome', 'msedge'].includes(browserName) ? browserName : undefined;
  const browser = await playwright[channel ? 'chromium' : browserName].launch({ channel });
  console.log(`${browserName} ${browser.version()} contra ${base}`);
  let failed = 0;
  const run = async ([name, flow]) => {
    const started = Date.now();
    try { await flow(browser); console.log(`       ${name}: ${Math.round((Date.now() - started) / 1000)} s`); } catch (error) {
      failed += 1;
      console.error(` FALLO ${name}: ${error.stack}`);
      for (const page of browser.contexts().flatMap(context => context.pages())) if (page.tester) console.error(await page.tester.explain());
      if (shots) for (const [index, page] of browser.contexts().flatMap(context => context.pages()).entries()) await page.screenshot({ path: path.join(shots, `fallo-${name}-${index}.png`) }).catch(() => {});
    }
  };
  const chosen = Object.entries(flows).filter(([name]) => !only || only.includes(name));
  try {
    const alone = chosen.filter(([name]) => name === 'fluidez' || args.includes('--serial'));
    await Promise.all(chosen.filter(entry => !alone.includes(entry)).map(run));
    for (const entry of alone) await run(entry);
  } finally { await browser.close(); }
  for (const problem of [...new Set(problems)]) console.error(` FALLO ${problem}`);
  console.log(`\n${results.filter(([ok]) => ok).length} comprobaciones correctas, ${failed} recorridos fallidos, ${problems.length} errores de consola o red`);
  process.exit(failed || problems.length ? 1 : 0);
})();
