// El imperio propio: construir, producir, entrenar y defenderse de los trolls.
import { app, register } from '../core/app.js';
import { playMusic, sound } from '../core/audio.js';
import { number, RESOURCE } from '../core/format.js';
import { openBook } from '../engine/fx.js';
import { art } from '../engine/assets.js';
import { BIG, toWorld, World } from '../engine/world.js';
import { isSoldier, isWorker, Simulation } from '../game/combat.js';
import * as eco from '../game/economy.js';
import * as api from '../net/api.js';
import { asset } from '../net/site.js';
import { stopAllies, watchAllies } from '../ui/allies.js';
import { $, closeDialog, closeSheet, confirm, dialogOpen, flyTo, h, openDialog, price, sheetOpen, toast } from '../ui/dom.js';
import { openDaily } from '../ui/daily.js';
import { drawCards, syncZoom } from '../ui/dock.js';
import { drawMinimap, resetHud, updateHud, updateObjective } from '../ui/hud.js';
import { found } from '../ui/legends.js';
import { menuOf, NO_WORKERS } from '../ui/machines.js';
import { refreshPanel, renderPanel } from '../ui/panel.js';
import { goTo } from '../ui/guide.js';
import { openMissions } from '../ui/missions.js';
import { Shop } from '../ui/shop.js';
import { advance, hideTutorial, offerTutorial, placeTutorial } from '../ui/tutorial.js';
import { aimAt, anchorOf, armed, chooseNear, chooseUnit, columnsOf, cry, defaultZoom, effects, forgetTouch, grab, keepOf, middle, mySelection, orderAttack, orderMove, ping, problem } from './common.js';

// Errores que indican que el mapa local ya no coincide con el del servidor.
const RESYNC = new Set(['not_found', 'occupied', 'offline', 'http_500']);
const CATCH = 4; // Casillas a las que un animal suelto se va con una unidad, como en 2011.
const key = entity => ({ id: entity.row[0], x: entity.row[1], y: entity.row[2] });

// El catálogo se pide una sola vez por visita, antes de abrir el primer mapa.
async function loadCatalog() {
  if (app.items.length) return;
  const [catalog, config] = await Promise.all([api.catalog(), api.config()]);
  app.catalog = new Map(catalog.map(item => [item.id, item]));
  app.items = catalog;
  eco.state.config = config;
  // Edificios con ventanas encendidas en modo noche.
  for (const item of catalog) item.lit = item.type === 'b' && item.category_id !== 4 && item.width > 1 && (item.trains > 0 || item.population > 0 || item.attack > 1);
  app.shop = new Shop({
    buy: (item, x, y) => home.buy(item, x, y),
    placeStored: (item, x, y) => home.placeStored(item, x, y),
    sellStored: (item, amount, free) => home.act('sell_stored', { id: item.id, amount, free: Number(free) }),
    move: (entity, x, y) => home.moveBuilding(entity, x, y),
    land: () => home.showLand(),
    battles: () => app.tool('battles'),
  });
}

export const home = {
  map: true,
  world: null,
  simulation: null,
  objective: null,
  key,
  // La acción se cancela sola si la entidad desaparece mientras espera su turno.
  alive: (entity, args) => () => (entity.dead ? null : args()),

  async enter({ center = true } = {}) {
    if (!app.scene?.map) resetHud();
    await loadCatalog();
    await this.reload({ center });
    app.engine.bind(input);
    playMusic('Spirit of Eternity');
    watchAllies();
  },
  ready() { offerTutorial(this.objective); },
  leave() {
    this.removing(false);
    app.shop.cancel();
    app.boxTool(false);
    closeSheet();
    hideTutorial();
    stopAllies();
    app.engine.bind({});
    renderPanel(this);
  },

  async reload({ center = false } = {}) {
    const save = await api.gameSave();
    api.setSession({ generation: save.generation });
    app.save = save;
    drawCards(save.neighbors);
    const { enemies } = eco.state.config;
    this.world = new World({ items: save.map.items, columns: columnsOf(save.map), expansions: save.map.expansions, skin: Number(save.map.skin) || 0,
      catalog: app.catalog, sideOf: row => (enemies.includes(row[0]) ? 1 : 0) });
    this.beasts = (save.wild || []).map(([id, x, y]) => this.world.add([id, x, y, 0, 0, 0, [], {}])).filter(Boolean);
    for (const beast of this.beasts) beast.side = 2;
    this.simulation = new Simulation(this.world, handlers);
    this.moved = 0;
    this.timer = 0;
    this.applyState(save);
    const anchor = anchorOf(this.world);
    openBook();
    app.engine.show(this.world, center ? { x: anchor.x - 2, y: anchor.y - 1 } : null, center ? defaultZoom() : null);
  },

  home() { const { x, y } = anchorOf(this.world); app.engine.camera.fly(x - 2, y - 1, Math.max(app.engine.camera.zoom, defaultZoom())); },
  // El botón de inicio también elige el ayuntamiento, aunque esté rodeado de torres.
  hall() {
    this.home();
    const keep = keepOf(this.world);
    if (keep && !app.engine.ghost) { closeSheet(); app.engine.select([keep]); sound('tap'); advance('town'); }
  },
  soldiers() { return this.world.entities.filter(entity => isSoldier(entity) && entity.side === 0 && !entity.dead); },

  // --------------------------------------------------------- servidor → mapa

  applyState(data) {
    if (data.timestamp) eco.syncClock(data.timestamp);
    Object.assign(eco.state, { resources: data.resources, market: data.market, expansionPrice: data.expansionPrice, hourglasses: data.hourglasses, skin: data.skin, skins: data.skins, legends: data.legends, daily: data.daily });
    $('daily').hidden = !data.daily.ready;
    app.shop.stored = data.stored;
    app.shop.cheap = data.cheap || {};
    this.objective = data.objective;
    $('empire-name').textContent = data.name;
    updateHud();
    updateObjective(data.objective, objective => this.act('objective', { id: objective.id }), openMissions, goTo);
    if (sheetOpen() === 'shop') app.shop.refresh();
  },

  // Aplica los cambios [antes, después] confirmados por el servidor.
  applyChanges(changes) {
    const { world } = this;
    const { engine } = app;
    const puff = (entity, kind, amount) => { const at = middle(entity, 10); engine.particles.burst(kind, at.x, at.y, amount, 14 + 14 * entity.width); };
    for (const [before, after] of changes) {
      if (!before) {
        const entity = world.add(after);
        if (entity && !entity.unit) { entity.bornAt = engine.now; puff(entity, 'dust', 10); }
        continue;
      }
      const entity = world.find(before);
      if (!entity) continue;
      if (!after) {
        engine.selection.delete(entity);
        if (!entity.unit) puff(entity, eco.isNode(entity) ? NODE_CHIPS[entity.item.collect_type] : 'dust', 12);
        world.remove(entity);
        continue;
      }
      entity.row = after;
      const moved = after[1] !== before[1] || after[2] !== before[2];
      if (!entity.unit || moved) { entity.x = after[1]; entity.y = after[2]; }
      if (!entity.unit && moved) entity.bornAt = engine.now;
      if (after[0] !== before[0]) {
        entity.item = app.catalog.get(after[0]);
        entity.maxHp = Math.max(1, entity.item.life);
        entity.hp = entity.maxHp;
        if (entity.item.upgrades_to !== undefined && !eco.isRegrowing(entity) && !eco.isNode(entity)) { entity.bornAt = engine.now; puff(entity, 'shine', 16); }
      }
      if (!entity.unit) world.dirty = true;
    }
  },

  applyEvents(events) {
    const { engine } = app;
    for (const event of events) {
      if (event.type === 'collect') {
        const { art: name, key: resource } = RESOURCE[event.resource];
        const point = toWorld(event.x, event.y);
        engine.particles.burst(event.resource === 'g' ? 'gold' : 'shine', point.x, point.y - 60, 10, 20);
        const at = engine.toScreen(point.x, point.y - 60);
        flyTo(name, at, $(`res-${resource}`));
        this.gains.push({ x: point.x, y: point.y - 110, text: `+${number(event.amount)}`, at: engine.now });
        sound('collect');
      } else if (event.type === 'level') {
        sound('level');
        const { camera } = engine;
        for (const side of [-1, 1]) engine.particles.burst('party', camera.x + side * 180, camera.y + 40, 45, 30);
        toast(`¡Nivel ${event.level}! Ganas ${number(event.amount)} de ${RESOURCE[event.reward]?.name ?? 'premio'}.`, 'good');
      } else if (event.type === 'objective') {
        sound('level');
        const box = $('objective').getBoundingClientRect();
        flyTo('gold', { x: box.left + box.width / 2, y: box.top + box.height / 2 }, $('res-coins'), 8);
        toast(`Objetivo cumplido: ${event.title}. +${number(event.amount)} de oro.`, 'good');
      } else if (event.type === 'objectives') {
        sound('level');
        flyTo('gold', { x: engine.width / 2, y: engine.height / 2 }, $('res-coins'), 12);
        toast(`¡Misiones cobradas: ${event.count}! +${number(event.amount)} de oro.`, 'good');
      } else if (event.type === 'piece') found(event);
      else if (event.type === 'daily') {
        sound('level');
        const bag = { x: engine.width / 2, y: engine.height / 2 };
        if (event.id) toast(`${app.catalog.get(event.id).name} está en Construir → Almacén.`, 'good');
        else flyTo(RESOURCE[event.kind].art, bag, $(`res-${RESOURCE[event.kind].key}`), 8);
      } else if (event.type === 'reward') toast(`${app.catalog.get(event.id).name} está en Construir → Almacén.`, 'good');
      else if (event.type === 'sacrifice') {
        const point = toWorld(event.x, event.y);
        engine.particles.burst('blood', point.x, point.y - 50, 16, 24);
        engine.particles.burst('gold', point.x, point.y - 60, 14, 20);
        if (event.amount) this.gains.push({ x: point.x, y: point.y - 110, text: `+${number(event.amount)}`, at: engine.now });
        if (event.amount) flyTo('gold', engine.toScreen(point.x, point.y - 60), $('res-coins'));
      }
    }
  },
  gains: [],
  schools: {},
  beasts: [], // Animales sueltos, que todavía no son de nadie.

  async act(cmd, args = {}) {
    try {
      const answer = await api.command(cmd, args);
      if (!answer) return null;
      if (answer.duplicate) { await this.reload(); return answer; }
      this.applyChanges(answer.changes);
      this.applyState(answer);
      if (app.scene === this) { this.applyEvents(answer.events); renderPanel(this); }
      return answer;
    } catch (error) {
      await problem(error);
      if (RESYNC.has(error.code) && app.scene === this) await this.reload().catch(() => {});
      return null;
    }
  },

  // Guarda en bloque dónde se quedaron las tropas.
  async flushMoves() {
    const { world } = this;
    if (!world || this.moving) return;
    this.moving = true;
    let sent = [];
    try {
      await api.moveUnits(() => {
        sent = world.entities.filter(entity => entity.unit && entity.side === 0 && !entity.dead)
          .map(entity => [entity, Math.round(entity.x), Math.round(entity.y)])
          .filter(([entity, x, y]) => entity.row[1] !== x || entity.row[2] !== y).slice(0, 200);
        return sent.map(([entity, x, y]) => [entity.row[0], entity.row[1], entity.row[2], x, y]);
      });
      for (const [entity, x, y] of sent) { entity.row[1] = x; entity.row[2] = y; }
    } catch (error) {
      if (error.status === 401 || error.code === 'game_reset') await problem(error);
    } finally {
      this.moving = false;
    }
  },

  // ---------------------------------------------------------------- acciones

  buy(item, x, y) { sound('build'); return this.act('buy', { id: item.id, x, y }); },
  placeStored(item, x, y) { sound('build'); return this.act('place_stored', { id: item.id, x, y }); },
  moveBuilding(entity, x, y) {
    if (entity.x === x && entity.y === y) return;
    sound('build');
    this.act('move', this.alive(entity, () => ({ ...key(entity), nx: x, ny: y })));
  },
  store(entity) {
    confirm(`Llevar al almacén: ${entity.item.name}`, 'Saldrá del mapa. Puedes volver a colocarlo desde Construir → Almacén.', 'Llevar al almacén', async () => {
      app.engine.select([]);
      if (await this.act('store', this.alive(entity, () => key(entity)))) toast(`${entity.item.name} está en Construir → Almacén.`, 'good');
    });
  },
  async sell(entity) {
    if (entity.unit) await this.flushMoves();
    app.engine.select([]);
    await this.act('sell', this.alive(entity, () => key(entity)));
  },
  train(entity, unit) {
    const cost = eco.unitCost(this.world, unit);
    if ((entity.row[7].queue?.length || 0) >= eco.state.config.maxQueue) toast('La cola de entrenamiento está llena.', 'error');
    else if (eco.freePopulation() < unit.population) toast('No hay población libre. Construye más casas.', 'error');
    else if (!eco.affordable(cost)) toast(eco.missing(cost), 'error');
    else { sound('tap'); this.act('train', this.alive(entity, () => key(entity))); }
  },
  upgrade(entity, next) {
    const cost = [[next.cost_type, next.cost]];
    if (entity.row[7].queue?.length) { toast('Espera a que termine el entrenamiento.', 'error'); return; }
    if (!eco.affordable(cost)) { toast(eco.missing(cost), 'error'); return; }
    confirm(`Mejorar a ${next.name}`, `Costará ${number(next.cost)} de ${RESOURCE[next.cost_type].name}.`, 'Mejorar', () => { sound('build'); this.act('upgrade', this.alive(entity, () => key(entity))); });
  },
  collect(building) {
    if (building.collecting) return;
    if (building.item.subcat_functional === 122) {
      const cost = [['w', Math.round(building.item.collect / 3)]];
      if (!eco.affordable(cost)) { toast(`Replantar cuesta madera. ${eco.missing(cost)}`, 'error'); return; }
    }
    building.collecting = true;
    this.act('collect', this.alive(building, () => key(building))).finally(() => { building.collecting = false; });
  },

  // Recogida rápida del juego original: cobra de una vez todo lo que ya está listo.
  async collectAll() {
    const ready = this.world.entities.filter(entity => !entity.unit && !entity.dead && entity.side === 0 && !entity.collecting && !eco.isNode(entity) && eco.ready(entity));
    if (!ready.length) { toast('Todavía no hay nada listo para recoger.'); return; }
    for (const building of ready) this.collect(building);
  },
  // Con la cruz roja, cada toque sobre un edificio propio ofrece quitarlo.
  erasing: false,
  victim: null, // Lo que se está a punto de quitar, mientras se pregunta.
  removing(on) {
    if (this.erasing === on) return;
    this.erasing = on;
    document.body.classList.toggle('removing', on);
    document.querySelector('[data-hanger="tool"]').dataset.piece = on ? 'remove' : 'pointer';
    if (on) { app.engine.select([]); toast('Toca el edificio o el árbol que quieras quitar. Con Esc terminas.'); }
  },
  erase(entity) {
    const { config } = eco.state;
    if (entity.side !== 0 || entity.unit) return;
    if (config.townHalls.includes(entity.id)) { toast('El ayuntamiento no se puede quitar.', 'error'); return; }
    const wild = eco.isNode(entity) || eco.isRegrowing(entity);
    if (wild && !config.trees.includes(entity.id) && !this.world.owned(entity.x, entity.y)) { toast('Solo puedes quitar las rocas y vetas de tu territorio.', 'error'); return; }
    const refund = wild || entity.item.cost_type === 'c' ? 0 : Math.floor(entity.item.cost * config.sellRatio);
    this.victim = entity;
    confirm(`Quitar ${entity.item.name}`, refund ? `Recibirás ${number(refund)} de ${RESOURCE[entity.item.cost_type].name}.` : 'No recibirás nada a cambio.', 'Quitar', () => this.sell(entity), { danger: true });
  },

  // ---------------------------------------------------------------- aldeanos

  nodeKinds(id) {
    const { trees, stones, golds } = eco.state.config;
    return [trees, stones, golds].find(ids => ids.includes(id) || (id === 80 && ids.includes(73)) || (id === 81 && ids.includes(69)));
  },
  nearestNode(from, ids, range = 200) {
    const taken = new Set(this.world.entities.filter(entity => entity.order?.kind === 'harvest').map(entity => entity.order.target));
    let best = null;
    let bestDistance = range;
    for (const entity of this.world.entities) {
      if (entity.unit || !ids.includes(entity.id) || taken.has(entity)) continue;
      const distance = Math.hypot(entity.x - from.x, entity.y - from.y);
      if (distance < bestDistance) { best = entity; bestDistance = distance; }
    }
    return best;
  },
  // El aldeano sigue con el recurso igual más cercano, como en el juego original.
  nextNode(worker, last) {
    const kinds = this.nodeKinds(last.id);
    const node = kinds && this.nearestNode(worker, kinds, 9);
    if (node) this.simulation.work(worker, node, 'harvest');
  },
  sendHarvest(workers, node) {
    const ids = this.nodeKinds(node.id);
    workers.forEach((worker, index) => this.simulation.work(worker, index ? this.nearestNode(node, ids, 12) || node : node, 'harvest'));
  },
  chop(workers) {
    const node = this.nearestNode(workers[0], eco.state.config.trees);
    if (node) this.sendHarvest(workers, node); else toast('No quedan árboles cerca.');
  },
  // Lo más cercano a un sitio que no está haciendo nada.
  free(wanted, place) {
    return this.world.entities.filter(entity => entity.unit && entity.side === 0 && !entity.dead && !entity.order && !entity.entering && wanted(entity))
      .sort((a, b) => a.distanceTo(place) - b.distanceTo(place))[0];
  },
  sendWorker(building, kind) {
    const worker = this.free(isWorker, building);
    if (!worker) { toast('No hay aldeanos libres. Entrena más en el ayuntamiento.', 'error'); return; }
    this.simulation.work(worker, building, kind);
    ping(building);
    toast(kind === 'enter' ? 'Un aldeano va hacia allí.' : 'Un aldeano va a recogerlo.');
  },

  // ---------------------------------------------------------------- animales

  // Un animal suelto se va con la primera unidad que se le acerca, y de ahí a su rancho o al ayuntamiento.
  round() {
    if (!this.beasts.length) return;
    const near = this.world.entities.filter(entity => entity.unit && entity.side === 0 && !entity.dead);
    for (const beast of this.beasts) if (near.some(unit => unit.distanceTo(beast) <= CATCH)) this.capture(beast);
  },
  async capture(beast) {
    this.beasts = this.beasts.filter(other => other !== beast);
    const { world } = this;
    const answer = await this.act('capture', key(beast));
    world.remove(beast);
    const mine = answer?.changes?.length && world.find(answer.changes.at(-1)[1]);
    if (!mine) return;
    app.engine.particles.burst('shine', middle(mine).x, middle(mine).y, 14, 24);
    sound('collect');
    const ranch = this.ranchFor(mine);
    const keep = keepOf(world);
    if (ranch) this.simulation.work(mine, ranch, 'enter'); else if (keep) this.simulation.move([mine], keep.x + 2, keep.y + 2);
    toast(ranch ? `Animal capturado: ${mine.item.name}. Va hacia su rancho.` : `Animal capturado: ${mine.item.name}. Va hacia tu ayuntamiento.`, 'good');
  },
  ranchFor(animal) {
    return this.world.entities.filter(entity => !entity.unit && !entity.dead && entity.side === 0 && eco.grazes(animal, entity) && entity.row[6].length + (entity.entering || 0) < entity.item.unit_capacity)
      .sort((a, b) => animal.distanceTo(a) - animal.distanceTo(b))[0];
  },
  sendCatcher(beast) {
    const worker = this.free(isWorker, beast);
    if (!worker) { toast('No hay aldeanos libres. Entrena más en el ayuntamiento.', 'error'); return; }
    orderMove(beast, [worker], this.simulation);
    toast('Un aldeano va a por ese animal.');
  },
  sendAnimal(ranch) {
    const animal = this.free(unit => eco.grazes(unit, ranch), ranch);
    if (!animal) { toast('No tienes ningún animal para este rancho. Acerca un aldeano a uno de los que andan sueltos fuera de tu tierra.', 'error'); return; }
    this.simulation.work(animal, ranch, 'enter');
    ping(ranch);
  },

  // Pulsar un edificio con aldeanos elegidos los pone a trabajar; si está listo, se recoge.
  // Quiénes de los elegidos pueden entrar en ese edificio.
  guests(building, units) {
    const { unit_capacity: capacity, collect: yields } = building.item;
    if (!capacity || building.id === MIXER || building.id === RIDING) return [];
    return yields > 0 && !NO_WORKERS.has(building.id) ? units.filter(unit => isWorker(unit) || eco.grazes(unit, building)) : units;
  },

  useBuilding(building, units) {
    const workers = units.filter(isWorker);
    if (eco.isNode(building)) {
      if (!workers.length) return false;
      this.sendHarvest(workers, building);
      ping(building);
      return true;
    }
    if (eco.ready(building)) { this.collect(building); return true; }
    const { unit_capacity: capacity } = building.item;
    const guests = this.guests(building, units);
    if (!guests.length) return false;
    if (building.id === ALTAR) {
      const [unit] = guests;
      confirm(`Sacrificar: ${unit.item.name}`, 'La unidad desaparece para siempre y no pasa por el cementerio.', 'Sacrificar', () => { this.simulation.work(unit, building, 'enter'); ping(building); }, { danger: true });
      return true;
    }
    const room = capacity - building.row[6].length;
    if (room <= 0) { toast('El edificio está lleno.', 'error'); return true; }
    guests.slice(0, room).forEach(unit => this.simulation.work(unit, building, 'enter'));
    ping(building);
    return true;
  },

  // --------------------------------------------------------------- territorio

  landsForSale() {
    const { world } = this;
    const { columns, expansions } = world;
    if (world.saleSize === expansions.size) return world.sale;
    world.saleSize = expansions.size;
    world.sale = [];
    for (let land = 1; land <= columns * columns; land += 1) {
      if (expansions.has(land)) continue;
      const column = (land - 1) % columns;
      const row = Math.floor((land - 1) / columns);
      const next = [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([dx, dy]) => column + dx >= 0 && column + dx < columns && expansions.has((row + dy) * columns + column + dx + 1));
      if (next) world.sale.push({ number: land, at: toWorld(column * BIG + BIG / 2, row * BIG + BIG / 2) });
    }
    return world.sale;
  },
  landAt(tap) {
    const point = app.engine.toWorld(tap.x, tap.y);
    return this.landsForSale().find(land => Math.abs(point.x - land.at.x) < 80 && point.y < land.at.y + 10 && point.y > land.at.y - 130);
  },
  // Lleva la cámara al terreno en venta más cercano y lo ofrece.
  showLand() {
    const { camera } = app.engine;
    const lands = [...this.landsForSale()].sort((a, b) => Math.hypot(a.at.x - camera.x, a.at.y - camera.y) - Math.hypot(b.at.x - camera.x, b.at.y - camera.y));
    if (!lands.length) { toast('Ya tienes todo el territorio de esta isla.'); return; }
    camera.glide?.(lands[0].at.x, lands[0].at.y);
    this.expand(lands[0]);
  },
  expand(land) {
    const [gold, cash] = eco.state.expansionPrice;
    const pay = (kind, amount, mode) => h('button', { class: mode === 'gold' ? 'btn' : 'btn quiet', 'data-expand': mode, onclick: async () => {
      if (!eco.enough(kind, amount)) { toast(eco.missing([[kind, amount]]), 'error'); return; }
      closeDialog();
      if (await this.act('expand', { land: land.number, with: mode })) {
        this.world.expansions.add(land.number);
        app.engine.particles.burst('shine', land.at.x, land.at.y, 40, 220);
        toast('¡Tu imperio ha crecido!', 'good');
      }
    } }, price(kind, amount, eco.enough(kind, amount)));
    openDialog('Territorio en venta', [h('p', {}, 'Amplía tu imperio con esta parcela de 20 × 20 casillas.'), h('div', { class: 'actions' }, pay('c', cash, 'cash'), pay('g', gold, 'gold'))]);
  },
  market() {
    const render = () => openDialog('Mercado', [h('p', {}, 'Compra y vende por oro. Los precios cambian con cada trato y se restablecen cada día.'),
      ...['w', 's', 'f'].map(kind => {
        const { buy: cost, sell: value, left } = eco.state.market[kind];
        const trade = async (amount, selling) => { await this.act('trade', { resource: kind, amount, sell: selling }); render(); };
        const button = (amount, selling) => {
          const pays = selling ? eco.enough(kind, amount) : eco.enough('g', cost * amount / 100);
          return h('button', { class: `btn small${selling ? ' quiet' : ''}`, disabled: !left || !pays, onclick: () => trade(amount, selling) },
            `${selling ? 'Vender' : 'Comprar'} ${amount} por ${number((selling ? value : cost) * amount / 100)}`);
        };
        return h('div', { class: 'trade' }, h('strong', {}, h('img', { class: 'art', src: asset(`/assets/html5/ui/${RESOURCE[kind].art}.webp`), alt: '' }), RESOURCE[kind].name),
          h('div', {}, button(100, false), button(300, false), button(100, true), button(300, true)));
      })]);
    render();
  },
  daily() { if (app.scene === this) openDaily(() => this.act('daily')); },
  exchange() {
    if (app.scene !== this) return;
    const [cash, gold] = eco.state.config.exchange;
    confirm('Cambiar cash por oro', `Cambias ${cash} de cash por ${number(gold)} de oro.`, 'Cambiar', () => {
      if (eco.enough('c', cash)) this.act('exchange'); else toast(eco.missing([['c', cash]]), 'error');
    });
  },
  rename() {
    if (app.scene !== this) return;
    const input = h('input', { maxLength: 24, value: $('empire-name').textContent, 'aria-label': 'Nombre del imperio' });
    openDialog('Nombre del imperio', h('form', { onsubmit: event => {
      event.preventDefault();
      if (!input.value.trim()) return;
      closeDialog();
      this.act('name_map', { name: input.value });
    } }, input, h('div', { class: 'actions' }, h('button', { class: 'btn' }, 'Guardar nombre'))));
    input.select();
  },

  // ------------------------------------------------------------------- bucle

  update(seconds, now) {
    this.simulation.update(seconds, now);
    this.simulation.rest(seconds);
    this.moved += seconds;
    if (this.moved > 4) {
      this.moved = 0;
      if (this.world.entities.some(entity => entity.unit && entity.side === 0 && !entity.dead && !entity.path
        && (entity.row[1] !== Math.round(entity.x) || entity.row[2] !== Math.round(entity.y)))) this.flushMoves();
    }
    placeTutorial();
    this.timer += seconds;
    if (this.timer < 0.25) return;
    this.timer = 0;
    this.round();
    const hall = keepOf(this.world);
    this.pace = (hall ? HALL_SPEED[hall.id] || 6 : 3) + (this.world.entities.some(entity => entity.id === GYM) ? 2 : 0);
    const owns = id => this.world.entities.some(entity => entity.id === id);
    this.schools = { trees: owns(FORESTRY) ? 4 : 1, mines: owns(MINING) ? 4 : 1 };
    const time = eco.now();
    const due = this.world.entities.some(entity => !entity.unit && (entity.row[7].queue?.some(([, at]) => at <= time - 0.3)
      || (eco.isRegrowing(entity) && entity.row[4] && time - entity.row[4] > entity.item.activation + 1)));
    if (due && !this.settling) {
      this.settling = true;
      this.act('settle').finally(() => { this.settling = false; });
    }
    refreshPanel();
    drawMinimap();
    syncZoom();
  },

  overlay(g, now) {
    const { engine } = app;
    for (const entity of engine.visible) {
      if (entity.unit) continue;
      const { queue } = entity.row[7];
      if (queue?.length) {
        const time = app.catalog.get(queue[0][0])?.training_time || 5;
        engine.bar(g, entity, 1 - (queue[0][1] - eco.now()) / Math.max(1, time), '#5b8cff');
      } else {
        const ratio = eco.progress(entity);
        if (ratio === 1) engine.bubble(g, entity, RESOURCE[entity.item.collect_type]?.art || 'gift');
        else if (ratio !== null) engine.bar(g, entity, ratio, '#46d17b');
      }
    }
    const sign = art('forsale');
    if (sign.complete && sign.naturalWidth) {
      const height = 150 * sign.naturalHeight / sign.naturalWidth;
      for (const land of this.landsForSale()) g.drawImage(sign, land.at.x - 75, land.at.y - height, 150, height);
    }
    if (!this.gains.length) return;
    this.gains = this.gains.filter(gain => now - gain.at < 1.3);
    for (const gain of this.gains) {
      const t = (now - gain.at) / 1.3;
      g.globalAlpha = Math.max(0, 1 - t ** 3);
      engine.label(g, gain.text, gain.x, gain.y - 50 * (1 - (1 - t) ** 2), 30);
      g.globalAlpha = 1;
    }
  },
};

const NODE_CHIPS = { w: 'wood', s: 'rock', g: 'gold' };

// Velocidad original del aldeano según el nivel del ayuntamiento; el gimnasio suma 2.
const HALL_SPEED = { 26: 5, 289: 5, 139: 5, 321: 5, 140: 6, 322: 6, 141: 6 };
const GYM = 221;
const [MINING, FORESTRY] = [222, 223]; // Academias que aceleran la recolección.
const [ALTAR, RIDING, MIXER] = [225, 1346, 1529];

const handlers = {
  ...effects,
  workerSpeed: () => home.pace,
  workPace: node => home.schools[eco.state.config.trees.includes(node.id) ? 'trees' : 'mines'],
  chop(worker, target) {
    const at = middle(target);
    app.engine.particles.burst(NODE_CHIPS[target.item.collect_type] || 'dust', at.x, at.y, 4, 8);
  },
  harvest(worker, target) {
    home.act('harvest', home.alive(target, () => key(target))).then(answer => {
      if (worker.dead) return;
      if (!answer) { if (worker.order) Object.assign(worker.order, { sent: false, since: 1.6 }); return; }
      home.simulation.stop(worker);
      home.nextNode(worker, target);
    });
  },
  idle(worker, order) { if (order.kind === 'harvest') home.nextNode(worker, order.target); },
  enter(unit, building) {
    if (building.row[6].length + (building.entering || 0) >= building.item.unit_capacity) { toast('El edificio está lleno.', 'error'); return; }
    building.entering = (building.entering || 0) + 1;
    unit.entering = true;
    home.act('push_unit', () => (unit.dead || building.dead ? null : { ...key(unit), bid: building.row[0], bx: building.row[1], by: building.row[2] }))
      .finally(() => { building.entering -= 1; unit.entering = false; });
  },
  unreachable(unit) { toast(`${unit.item.name} no puede llegar hasta ahí.`, 'error'); },
  killed(entity) {
    cry(entity);
    app.engine.selection.delete(entity);
    if (app.scene === home) renderPanel(home);
    if (entity.side === 1) home.act('kill', () => key(entity));
    else { home.simulation.knockOut(entity); toast(`${entity.item.name} ha caído. Se recuperará en unos segundos.`); }
  },
};

// El ayuntamiento gana a lo que tenga delante, salvo que se vaya a recoger, a mandar tropas o a quitar edificios.
const favorite = (entity, front) => entity.side === 0 && !home.erasing && eco.state.config.townHalls.includes(entity.id) && !eco.ready(front) && !eco.isNode(front) && !mySelection().length;

const input = {
  armed: () => !home.erasing && armed(),
  favorite,
  aim(hit) {
    if (home.erasing || app.engine.ghost) return null;
    const units = mySelection();
    if (home.beasts.includes(hit)) return 'enter';
    if (units.length && hit.side !== 1 && !hit.unit) {
      const workers = units.filter(isWorker);
      if (eco.isNode(hit)) return workers.length ? (eco.state.config.trees.includes(hit.id) ? 'axe' : 'pick') : null;
      return hit.side === 0 && !eco.ready(hit) && home.guests(hit, units).length ? 'enter' : null;
    }
    return aimAt(hit);
  },
  tap(tap) {
    const { engine, shop } = app;
    if (engine.ghost) {
      if (tap.button === 2) shop.cancel(); else shop.tap(tap.tile, tap.touch);
      return;
    }
    let hit = engine.pick(tap.x, tap.y, tap.touch);
    if (home.erasing) { if (tap.button === 2) home.removing(false); else if (hit) home.erase(hit); return; }
    const units = mySelection();
    forgetTouch();
    if (orderAttack(hit, units, home.simulation)) return;
    // El cartel de «Se vende» se dibuja encima de los árboles: también manda al tocarlo.
    const land = home.landAt(tap);
    if (land && !hit?.unit) { home.expand(land); return; }
    if (hit) {
      if (home.beasts.includes(hit)) { if (!orderMove(hit, units, home.simulation)) home.sendCatcher(hit); return; }
      if (hit.unit && hit.side === 0) {
        chooseUnit(hit, tap);
        return;
      }
      if (!hit.unit && !units.length) hit = engine.behind(tap.x, tap.y) || hit;
      if (hit.side === 0 && home.useBuilding(hit, units)) return;
      engine.select([hit]);
      sound('tap');
      if (hit === keepOf(home.world)) advance('town');
      return;
    }
    if (!orderMove(tap.tile, units, home.simulation)) engine.select([]);
  },
  grab: (at, touch) => !home.erasing && grab(at, touch),
  drop(at) {
    const hit = app.engine.pick(at.x, at.y, at.touch);
    const units = mySelection();
    if (orderAttack(hit, units, home.simulation) || (hit && !hit.unit && hit.side === 0 && home.useBuilding(hit, units))) return;
    orderMove(at.tile, units, home.simulation);
  },
  double(at) {
    if (chooseNear(at)) return true;
    const { engine } = app;
    const [chosen] = engine.selection;
    const hit = engine.pile(engine.toWorld(at.x, at.y)).includes(chosen) ? chosen : engine.pick(at.x, at.y, at.touch);
    const menu = hit && menuOf(hit);
    if (!menu) return false;
    menu[2]();
    return true;
  },
  box(units) {
    const mine = units.filter(entity => entity.side === 0);
    const soldiers = mine.filter(isSoldier);
    app.engine.select(soldiers.length ? soldiers : mine);
    app.boxTool(false);
  },
  ghost: tile => app.shop.aim(tile),
  // Con la cruz roja, lo que se señala; después, lo que se pregunta si se quita.
  victim: () => {
    if (home.victim && !dialogOpen()) home.victim = null;
    const { hover } = app.engine;
    return home.victim || (home.erasing && hover?.side === 0 && !hover.unit ? hover : null);
  },
  doomed: entity => entity === home.victim || home.erasing || Boolean(document.querySelector('#panel .danger:hover, #dialog[open] #confirm.danger')),
  select: () => renderPanel(home),
  moved: () => advance('moved'),
  update: (seconds, now) => home.update(seconds, now),
  overlay: (g, now) => home.overlay(g, now),
  key(name) {
    const { engine, shop } = app;
    if (name === 'Escape') {
      if (home.erasing) home.removing(false); else if (engine.ghost) shop.cancel(); else if (sheetOpen()) closeSheet(); else { engine.select([]); app.boxTool(false); }
    } else if (name === 'Enter' && engine.ghost) shop.confirm();
    else if (name === 't') app.tool('collect');
    else if (name === 'b') app.tool('shop');
    else if (name === 'e') app.tool('army');
    else if (name === 'r') app.tool('box');
    else if (name === 'v') app.tool('allies');
    else if (name === 'h') app.tool('home');
  },
};

app.home = home;
register('home', home);
