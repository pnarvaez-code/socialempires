// Pruebas unitarias del cliente sin navegador: node --test tests/js/*.test.mjs
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { describe, it } from 'node:test';
import { fileURLToPath } from 'node:url';
import { clock, number, short } from '../../static/js/core/format.js';
import { Camera } from '../../static/js/engine/camera.js';
import { Particles } from '../../static/js/engine/particles.js';
import { dayCycle, isChristmas, weatherAt } from '../../static/js/engine/sky.js';
import { inflateSync } from 'node:zlib';
import { png } from '../../static/js/core/png.js';
import { tr, useWords } from '../../static/js/core/i18n.js';
import { WORDS } from '../../static/js/core/english.js';
import { toTile, toWorld, World } from '../../static/js/engine/world.js';
import { Battle, comrades, Simulation } from '../../static/js/game/combat.js';
import { castSpell, spellLevel } from '../../static/js/game/spells.js';
import * as eco from '../../static/js/game/economy.js';
import { allot, detail, sprite } from '../../static/js/engine/assets.js';
import { drawPuppet, listOf } from '../../static/js/engine/puppet.js';
import * as puppet from '../../static/js/engine/puppet.js';

const base = { life: 100, attack: 0, attack_range: 0, defense: 0, velocity: 20, groups: [], width: 1, height: 1, collect: 0, collect_type: 'g', activation: 0, unit_capacity: 0, race: 'h', category_id: 1 };
const catalog = new Map([
  { id: 26, type: 'b', width: 5, height: 5, subcat_functional: 141 },
  { id: 10, type: 'b', width: 3, height: 3, subcat_functional: 122, collect: 15, collect_type: 'f', activation: 30, unit_capacity: 1 },
  { id: 40, type: 'b', width: 2, height: 2, subcat_functional: 221 },
  { id: 19, type: 'b', category_id: 4, collect_type: 'w' },
  { id: 500, type: 'u', subcat_functional: 71, attack: 1, attack_range: 1 },
  { id: 509, type: 'u', subcat_functional: 78, attack: 20, attack_range: 1, attack_interval: 30, cost: 100, cost_type: 'g', population: 1 },
  { id: 516, type: 'u', subcat_functional: 79, attack: 12, attack_range: 6, attack_interval: 30 },
  { id: 900, type: 'u', subcat_functional: 78, attack: 5, attack_range: 1, life: 60, race: 't' },
].map(item => [item.id, { ...base, ...item }]));
const world = (items, extra = {}) => new World({ items, columns: 5, expansions: [13], catalog, sideOf: row => (row[0] === 900 ? 1 : 0), ...extra });
const row = (id, x, y) => [id, x, y, 0, 0, 0, [], {}];
const run = (simulation, seconds) => { for (let time = 0; time < seconds; time += 0.05) simulation.update(0.05, simulation.now + 0.05); };

describe('memoria de los dibujos', () => {
  // Solo los atlas de detalle se encogen para caber. El suelo de una isla, encogido, se recortaba fuera del dibujo y se veía el mar.
  it('con la memoria llena de dragones, el suelo se carga entero', async () => {
    const keep = Object.fromEntries(['fetch', 'createImageBitmap', 'document'].map(name => [name, globalThis[name]]));
    const sizes = { terrenodesierto: [2563, 3847] };
    const bitmap = (width, height) => ({ width, height, close() {} });
    globalThis.fetch = async url => ({ ok: true, json: async () => ({ scale: 1, states: [], frames: [] }), blob: async () => bitmap(...(sizes[/([^/]+)\.webp/.exec(url)?.[1]] || [2896, 2896])) });
    globalThis.createImageBitmap = async source => bitmap(source.width, source.height);
    globalThis.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ({ drawImage() {} }) }) };
    try {
      const dragons = Array.from({ length: 16 }, (_, index) => `/hd/dragon${index}`);
      for (let turn = 0; turn < 200 && !dragons.every(url => detail(url)); turn += 1) await new Promise(resolve => setTimeout(resolve, 1));
      assert.ok(dragons.some(url => detail(url).share < 1), 'los dragones no llenan la memoria: la prueba no mide nada');
      const land = await sprite('/sprites/terrenodesierto').done;
      const [image, share] = land.view(1);
      assert.deepEqual([image.width, image.height, share], [2563, 3847, 1]);
    } finally { Object.assign(globalThis, keep); }
  });
});

describe('formato', () => {
  it('cifras y tiempos', () => {
    assert.equal(number(1234567.9), '1.234.567');
    assert.equal(short(950), '950');
    assert.equal(short(1250000), '1,3 M');
    assert.deepEqual([5, 65, 3700, -3].map(clock), ['5 s', '1 min 5 s', '1 h 1 min', '0 s']);
  });
});

describe('mapa isométrico', () => {
  it('pantalla y casilla son inversas', () => {
    for (const [x, y] of [[1, 1], [48, 57], [99, 3]]) {
      const point = toWorld(x, y);
      assert.deepEqual(toTile(point.x, point.y - 14), { x, y });
    }
  });
  it('solo deja construir en terreno propio y libre', () => {
    const map = world([row(26, 50, 50)]);
    const house = catalog.get(40);
    assert.equal(map.canPlace(house, 50, 50), false, 'ocupado');
    assert.equal(map.canPlace(house, 53, 53), true);
    assert.equal(map.canPlace(house, 40, 50), false, 'asoma fuera de la parcela');
    assert.equal(map.canPlace(catalog.get(26), 51, 51, map.entities[0]), true, 'un edificio no se estorba a sí mismo al moverse');
  });
  it('las rutas rodean los obstáculos y no cortan esquinas', () => {
    const map = world([row(40, 50, 50), row(40, 50, 52), row(40, 50, 48)]);
    const route = map.path({ x: 47, y: 50 }, { x: 53, y: 50 });
    assert.deepEqual(route.at(-1), { x: 53, y: 50 });
    let from = { x: 47, y: 50 };
    for (const step of route) {
      assert.equal(map.solid[step.y * map.size + step.x], 0);
      if (step.x !== from.x && step.y !== from.y) assert.equal(map.solid[from.y * map.size + step.x] + map.solid[step.y * map.size + from.x], 0);
      from = step;
    }
  });
  it('un destino inaccesible lleva lo más cerca posible', () => {
    const map = world([row(26, 50, 50)]);
    const last = map.path({ x: 42, y: 48 }, { x: 48, y: 48 }).at(-1);
    assert.equal(map.solid[last.y * map.size + last.x], 0);
    assert.ok(Math.hypot(last.x - 48, last.y - 48) <= 3.2);
  });
});

describe('cámara', () => {
  const camera = () => Object.assign(new Camera(), { width: 1000, height: 600 });
  it('el zoom deja quieto el punto bajo el ratón', () => {
    const view = camera();
    view.center(50, 50);
    const before = view.toWorld(200, 150);
    view.zoomBy(1.5, 200, 150);
    for (let index = 0; index < 60; index += 1) view.update(1 / 60);
    const after = view.toWorld(200, 150);
    assert.ok(Math.hypot(after.x - before.x, after.y - before.y) < 0.01);
    assert.ok(Math.abs(view.zoom - 1.2) < 0.01);
  });
  it('vuela, llega y nunca sale del mapa', () => {
    const view = camera();
    view.fly(50, 50, 1);
    for (let index = 0; index < 60; index += 1) view.update(1 / 60);
    assert.deepEqual([view.x, Math.round(view.y), view.zoom, view.flight], [0, 2673, 1, null]);
    view.pan(1e6, 1e6);
    assert.deepEqual([view.x, view.y], [5400, 5400]);
  });
  it('alejando del todo cabe el mapa entero, centrado, en móvil y escritorio', () => {
    for (const [width, height, size] of [[1920, 1080, 180], [1366, 768, 100], [390, 844, 180], [844, 390, 180], [3840, 2160, 180]]) {
      const view = Object.assign(new Camera(), { width, height, size });
      view.center(3, size - 3);
      view.zoomTo(0);
      const [left, right, top, bottom] = [view.toScreen(-54 * size, 0).x, view.toScreen(54 * size, 0).x, view.toScreen(0, 0).y, view.toScreen(0, 54 * size).y];
      assert.ok(left >= 0 && right <= width && top >= 0 && bottom <= height, `${width}x${height}: ${[left, right, top, bottom]}`);
    }
  });
  it('la inercia se detiene sola', () => {
    const view = camera();
    view.center(50, 50);
    view.speed = { x: 900, y: 0 };
    for (let index = 0; index < 120; index += 1) view.update(1 / 60);
    assert.equal(view.speed, null);
  });
});

describe('economía', () => {
  const start = () => Object.assign(eco.state, { offset: 0, resources: { coins: 100, wood: 50, stone: 0, food: 250, cash: 0, level: 2, xp: 40, population: 5, populationMax: 8 },
    config: { trees: [19], stones: [], golds: [], levels: [[0, 'Aldea'], [30, 'Villa'], [70, 'Ciudad']] } });
  it('sabe lo que falta y lo que cuesta entrenar', () => {
    start();
    const cost = eco.unitCost(world([]), catalog.get(509));
    assert.deepEqual(cost, [['g', 100], ['f', 200]]);
    assert.equal(eco.affordable(cost), true);
    assert.equal(eco.missing([['w', 80]]), 'Te faltan 30 de madera.');
    assert.deepEqual(eco.levelProgress(), [10, 40, 'Villa']);
    assert.equal(eco.freePopulation(), 3);
  });
  it('una granja solo produce con un aldeano dentro', () => {
    start();
    const [farm] = world([row(10, 50, 50)]).entities;
    assert.equal(eco.progress(farm), null);
    farm.row[6].push(500);
    farm.row[4] = eco.now() - 15;
    assert.ok(Math.abs(eco.progress(farm) - 0.5) < 0.01);
    farm.row[4] = eco.now() - 90;
    assert.equal(eco.ready(farm), true);
  });
});

describe('unidades y combate', () => {
  it('varias unidades reciben casillas distintas', () => {
    const map = world([row(509, 45, 45), row(509, 46, 45), row(509, 47, 45)]);
    const simulation = new Simulation(map);
    simulation.move(map.entities, 52, 52);
    run(simulation, 8);
    assert.equal(new Set(map.entities.map(unit => `${unit.x},${unit.y}`)).size, 3);
    for (const unit of map.entities) assert.ok(Math.hypot(unit.x - 52, unit.y - 52) < 2);
  });
  it('la velocidad es la original: píxeles por fotograma sobre el eje dominante', () => {
    // De (45,45) a (53,45): 432 px en horizontal; a 6 px por fotograma y 30 fps son 2,4 s.
    const slow = { ...catalog.get(509), velocity: 6 };
    const map = world([row(509, 45, 45)], { catalog: new Map([[509, slow]]) });
    const [unit] = map.entities;
    const simulation = new Simulation(map);
    simulation.move([unit], 53, 45);
    run(simulation, 1.2);
    assert.ok(Math.abs(unit.x - 49) < 0.35, `a mitad de camino: ${unit.x}`);
    run(simulation, 1.4);
    assert.deepEqual([unit.x, unit.y, unit.path], [53, 45, null]);
  });
  it('el aldeano va más rápido con un ayuntamiento mejor', () => {
    const walk = pace => {
      const map = world([row(500, 45, 45)]);
      const simulation = new Simulation(map, { workerSpeed: () => pace });
      simulation.move(map.entities, 55, 45);
      run(simulation, 1);
      return map.entities[0].x - 45;
    };
    assert.ok(Math.abs(walk(6) / walk(3) - 2) < 0.15);
  });
  it('lo que vuela cruza por encima de los edificios en línea recta', () => {
    const map = world([row(26, 52, 52), row(509, 46, 50)], { catalog: new Map([[26, catalog.get(26)], [509, { ...catalog.get(509), flying: 1, velocity: 6 }]]) });
    const unit = map.entities.find(entity => entity.unit);
    const simulation = new Simulation(map);
    simulation.move([unit], 56, 50);
    assert.equal(unit.path.length, 1);
    run(simulation, 1);
    assert.equal(unit.y, 50);
    run(simulation, 4);
    assert.deepEqual([unit.x, unit.y], [56, 50]);
  });
  it('el grupo forma un cuadro que crece desde la casilla pulsada', () => {
    const map = world([1, 2, 3, 4].map(n => row(509, 44 + n, 44)));
    const cells = new Simulation(map).formation(map.entities, 50, 50);
    assert.deepEqual(cells.map(cell => [cell.x, cell.y]), [[50, 50], [51, 50], [51, 51], [50, 51]]);
  });
  it('el doble clic elige a los compañeros del mismo oficio que están cerca', () => {
    const crowd = Array.from({ length: 25 }, (_, n) => row(509, 45 + (n % 5), 45 + Math.floor(n / 5)));
    const map = world([...crowd, row(516, 46, 50), row(500, 47, 50), row(900, 48, 50), row(509, 59, 59)]);
    const near = comrades(map.entities[0], map.entities);
    assert.equal(near[0], map.entities[0]);
    assert.equal(near.length, 20, 'como máximo 20');
    assert.ok(near.every(unit => unit.id === 509 && unit.x < 55));
  });
  it('un soldado derrota a un enemigo débil y avisa una sola vez', () => {
    const map = world([row(509, 45, 45), row(900, 50, 50)]);
    const killed = [];
    const simulation = new Simulation(map, { killed: entity => killed.push(entity.id) });
    simulation.attack([map.entities[0]], map.entities[1]);
    run(simulation, 20);
    assert.deepEqual(killed, [900]);
    assert.equal(map.entities.length, 1, 'el caído desaparece del mapa');
  });
  it('un árbol junto a un troll ni pega ni cae', () => {
    const wood = { ...base, id: 19, type: 'b', category_id: 4, width: 1, height: 1, race: 'h', attack: 2, attack_range: 1, attack_interval: 35, life: 50 };
    const troll = { ...base, id: 525, type: 'u', race: 't', attack: 60, attack_range: 1, attack_interval: 10, life: 100 };
    const map = new World({ items: [row(19, 40, 40), row(525, 41, 40)], columns: 5, catalog: new Map([[19, wood], [525, troll]]), sideOf: line => (line[0] === 525 ? 1 : 0) });
    const simulation = new Simulation(map);
    for (let time = 0; time < 20; time += 0.05) simulation.update(0.05, time);
    assert.deepEqual(map.entities.map(entity => [entity.id, entity.dead, entity.hp]), [[19, false, 50], [525, false, 100]]);
  });

  it('en casa una unidad caída se levanta con media vida', () => {
    const map = world([row(509, 45, 45)]);
    const [unit] = map.entities;
    const simulation = new Simulation(map, { killed: entity => simulation.knockOut(entity) });
    simulation.kill(unit);
    run(simulation, 5);
    assert.equal(unit.dead, true);
    run(simulation, 9);
    assert.deepEqual([unit.dead, map.entities.length], [false, 1]);
    assert.ok(unit.hp >= unit.maxHp * 0.5);
  });
  it('un aldeano tumbado retoma su trabajo al levantarse', () => {
    const map = world([row(500, 45, 45), row(19, 55, 45)]);
    const [worker, tree] = map.entities;
    let harvests = 0;
    const simulation = new Simulation(map, { killed: entity => simulation.knockOut(entity), harvest: () => { harvests += 1; } });
    simulation.work(worker, tree, 'harvest');
    run(simulation, 1);
    simulation.kill(worker);
    run(simulation, 11);
    assert.equal(harvests, 0);
    run(simulation, 14);
    assert.deepEqual([worker.dead, harvests], [false, 1]);
  });
  it('un aldeano rodea el recurso si el lado más cercano está encerrado', () => {
    // La casilla (47, 45), pegada al árbol, es la más cercana en línea recta, pero otros árboles la cierran: solo se llega por detrás.
    const map = world([row(500, 44, 45), row(19, 48, 45), row(19, 47, 44), row(19, 47, 46), row(19, 46, 45), row(19, 48, 44), row(19, 48, 46)]);
    const [worker, tree] = map.entities;
    let harvests = 0;
    let lost = 0;
    const simulation = new Simulation(map, { harvest: () => { harvests += 1; }, unreachable: () => { lost += 1; } });
    simulation.work(worker, tree, 'harvest');
    run(simulation, 12);
    assert.deepEqual([harvests, lost], [1, 0]);
  });
  it('un aldeano recién levantado tiene un respiro ante el enemigo que lo tumbó', () => {
    const map = world([row(500, 45, 45), row(509, 46, 45)]);
    const [worker, troll] = map.entities;
    troll.side = 1;
    let falls = 0;
    const simulation = new Simulation(map, { killed: entity => { falls += 1; simulation.knockOut(entity); } });
    simulation.kill(worker);
    for (let time = 0; time < 16; time += 0.05) simulation.update(0.05, time);
    assert.deepEqual([worker.dead, falls], [false, 1]);
    for (let time = 16; time < 40; time += 0.05) simulation.update(0.05, time);
    assert.ok(falls > 1, 'el respiro se acaba');
  });
  it('talar da golpes visibles y pide la cosecha una sola vez', () => {
    const map = world([row(500, 45, 45), row(19, 48, 45)]);
    let harvests = 0;
    let chops = 0;
    const simulation = new Simulation(map, { harvest: () => { harvests += 1; }, chop: () => { chops += 1; } });
    simulation.work(map.entities[0], map.entities[1], 'harvest');
    run(simulation, 9);
    assert.equal(harvests, 1);
    assert.ok(chops >= 4);
  });
  it('la batalla termina con el recuento que valida el servidor', () => {
    const battle = new Battle({ token: 't', items: [row(900, 52, 52), row(19, 40, 40)], enemies: [[900, 52, 52]], columns: 5, tiles: Array(25).fill(7), terrain: 1001,
      spawn: [46, 46], units: [[509, 1, 1], [516, 2, 2]] }, catalog, World);
    let won = null;
    battle.onEnd = value => { won = value; };
    battle.simulation.attack(battle.squad, battle.enemies[0]);
    run(battle.simulation, 25);
    assert.equal(won, true);
    assert.deepEqual(battle.result(), { token: 't', kills: { 900: 1 }, lost: [] });
  });
});

describe('hechizos y cúpulas', () => {
  const island = () => new Battle({ token: 't', items: [row(900, 70, 70), row(900, 71, 70), row(900, 46, 70)], enemies: [[900, 70, 70], [900, 71, 70], [900, 46, 70]], columns: 5, tiles: Array(25).fill(7), terrain: 1001,
    spawn: [46, 46], units: [[509, 1, 1], [516, 2, 2]] }, catalog, World);
  const spell = (id, area = 5) => ({ id, img: 'nada', area: [area, area, area] });
  it('el rango sube con el uso', () => {
    assert.deepEqual([0, 24, 25, 49, 50].map(spellLevel), [1, 1, 2, 2, 3]);
  });
  it('el fuego solo daña a los enemigos de la zona', () => {
    const battle = island();
    castSpell(battle.simulation, spell(2), 1, 70, 70);
    run(battle.simulation, 3);
    assert.deepEqual(battle.enemies.map(enemy => Boolean(enemy.dead)), [true, true, false]);
    assert.equal(battle.squad.every(unit => !unit.dead), true);
  });
  it('la congelación detiene y luego se pasa', () => {
    const battle = island();
    battle.enemies.forEach(enemy => Object.assign(enemy, { hp: 1000, maxHp: 1000 }));
    castSpell(battle.simulation, spell(4), 1, 70, 70);
    run(battle.simulation, 2);
    assert.deepEqual(battle.enemies.map(enemy => Boolean(enemy.frozen)), [true, true, false]);
    run(battle.simulation, 16);
    assert.ok(battle.enemies.every(enemy => !enemy.frozen));
  });
  it('una unidad invocada no cuenta como baja', () => {
    const battle = island();
    const summon = battle.simulation.world.add([509, 47, 47, 0, 0, 0, [], {}]);
    Object.assign(summon, { side: 0, summoned: true });
    battle.simulation.kill(summon);
    assert.deepEqual(battle.result().lost, []);
  });
});

describe('partículas', () => {
  const g = new Proxy({}, { get: () => () => {}, set: () => true });
  it('reutilizan siempre los mismos objetos y se apagan', () => {
    const particles = new Particles();
    const { length } = particles.pool;
    for (let index = 0; index < 50; index += 1) particles.burst('party', 0, 0, 40);
    assert.equal(particles.pool.length, length);
    for (let index = 0; index < 60; index += 1) particles.draw(g, 0.1);
    assert.equal(particles.live, 0);
    particles.enabled = false;
    particles.burst('gold', 0, 0, 10);
    particles.draw(g, 0.01);
    assert.equal(particles.live, 0);
  });
});

describe('módulos', () => {
  it('todos los imports existen y cada nombre importado se exporta', () => {
    const root = resolve(dirname(fileURLToPath(import.meta.url)), '../../static/js');
    const files = readdirSync(root, { recursive: true }).filter(name => name.endsWith('.js')).map(name => join(root, name));
    assert.ok(files.length > 20);
    for (const file of files) {
      for (const [, names, target] of readFileSync(file, 'utf8').matchAll(/import \{([^}]+)\} from '(\.[^']+)'/g)) {
        const source = readFileSync(resolve(dirname(file), target), 'utf8');
        for (const name of names.split(',').map(text => text.trim().split(' as ')[0]).filter(Boolean)) {
          assert.match(source, new RegExp(`export (async )?(const|let|function|class) ${name.replace('$', '\\$')}(?![\\w$])`), `${file}: ${name}`);
          const body = readFileSync(file, 'utf8').replace(/import [^;]+;/g, '');
          const local = names.split(',').map(text => text.trim()).find(text => text.startsWith(name))?.split(' as ').at(-1);
          assert.ok(new RegExp(`(?<![\\w$])${local.replace('$', '\\$')}(?![\\w$])`).test(body), `${file}: ${local} se importa y no se usa`);
        }
      }
    }
  });
});

describe('cielo', () => {
  it('el día pasa a la noche sin saltos y vuelve a empezar', () => {
    let last = dayCycle(0).night;
    let darkest = 0;
    for (let time = 0; time <= 16 * 60000; time += 500) {
      const { night, warm } = dayCycle(time);
      assert.ok(Math.abs(night - last) < 0.02 && night >= 0 && night <= 1 && warm >= -1e-9 && warm <= 1);
      last = night;
      darkest = Math.max(darkest, night);
    }
    assert.equal(darkest, 1);
    assert.equal(dayCycle(16 * 60000).night, 0);
  });
  it('el clima varía y es igual para todos a la misma hora', () => {
    const start = Date.UTC(2026, 11, 31);
    const spells = Array.from({ length: 200 }, (_, index) => weatherAt(start + index * 300000));
    assert.deepEqual(new Set(spells), new Set(['clear', 'clouds', 'rain']));
    assert.equal(weatherAt(start + 1000), spells[0]);
  });
  it('la nieve llega en diciembre y se va tras Reyes', () => {
    assert.deepEqual([[11, 1], [0, 6], [0, 7], [6, 1]].map(([month, day]) => isChristmas(new Date(2026, month, day))), [true, true, false, false]);
  });
});

describe('inglés', () => {
  it('cada traducción usa los mismos huecos que su original', () => {
    for (const [from, to] of Object.entries(WORDS)) {
      const holes = from.split('{}').length - 1;
      assert.deepEqual([...new Set(to.match(/\{\d\}/g) || [])].sort(), Array.from({ length: holes }, (_, index) => `{${index}}`), from);
    }
  });
  it('en español no se toca nada', () => {
    useWords(WORDS);
    assert.equal(tr('Construir'), 'Construir');
  });
});

describe('imágenes', () => {
  it('el PNG escrito a mano conserva los puntos', async () => {
    const data = Uint8ClampedArray.from([10, 20, 30, 255, 250, 5, 0, 255, 1, 2, 3, 255, 200, 100, 50, 255]);
    const bytes = Buffer.from(await (await png({ width: 2, height: 2, data })).arrayBuffer());
    assert.deepEqual([...bytes.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10]);
    assert.deepEqual([bytes.readUInt32BE(16), bytes.readUInt32BE(20)], [2, 2]);
    const rows = inflateSync(bytes.subarray(41, 41 + bytes.readUInt32BE(33)));
    assert.deepEqual([...rows], [1, 10, 20, 30, 240, 241, 226, 1, 1, 2, 3, 199, 98, 47]);
  });
});

describe('detalle de los personajes', () => {
  const cost = (wishes, shares) => wishes.reduce((sum, { full }, index) => sum + full * shares[index] ** 2, 0);

  it('reparte la memoria entre todos sin dejar a nadie fuera', () => {
    const army = Array.from({ length: 30 }, (_, index) => ({ full: 2e6 + index * 1.5e5, share: 1 }));
    const shares = allot(army, 24e6);
    assert.equal(shares.length, 30);
    assert.ok(shares.every(share => share >= 0.25) && cost(army, shares) <= 24e6);
  });

  it('con sitio de sobra da a cada uno lo que pide', () => {
    assert.deepEqual(allot([{ full: 4e6, share: 1 }, { full: 4e6, share: 0.5 }], 24e6), [1, 0.5]);
  });

  it('aunque no quepan ni al mínimo, termina', () => {
    assert.deepEqual(allot([{ full: 9e6, share: 1 }, { full: 9e6, share: 0.7 }], 1), [0.25, 0.25]);
  });

  it('la caída se queda en su último fotograma y usa su propia lámina', () => {
    const meta = { fps: 10, states: [[0, 1]], own: 1, parts: [[1, 1, 4, 4, 0, 0, 4, 4], [1, 1, 2, 2, 0, 0, 2, 2]], starts: [0, 2], poses: 2, order: [0, 1], table: [0, 1, 256, 256, 4096, 4096, 0, 0, 0, 0, 4096, 4096, 0, 0, 0, 0] };
    assert.equal(listOf(meta, 0, 9, null, true), 1);
    assert.equal(listOf(meta, 0, 0.2), 0);
    const drawn = [];
    const g = { setTransform() {}, drawImage(image, ...values) { drawn.push([image, values[2]]); } };
    const base = { a: 1, d: 1, e: 0, f: 0 };
    drawPuppet(g, 'cuerpo', meta, 0, base, 0, 0, 1, 1, 1, 0.5);
    assert.deepEqual(drawn, [['cuerpo', 2]], 'sin la lámina de la caída solo sale el cuerpo');
    drawPuppet(g, 'cuerpo', { ...meta, strip: 'caida' }, 0, base, 0, 0, 1, 1, 1, 0.5);
    assert.deepEqual(drawn.slice(1), [['cuerpo', 2], ['caida', 2]]);
  });
});

describe('ataques', () => {
  it('un proyectil hace daño al llegar y no antes; un golpe, al momento', () => {
    const map = world([row(516, 50, 50), row(900, 54, 50)]);
    const [archer, foe] = map.entities;
    const simulation = new Simulation(map);
    archer.target = foe;
    simulation.update(0.05, 0.05);
    assert.equal(foe.hp, foe.maxHp);
    assert.equal(map.effects.length, 1);
    run(simulation, 1);
    assert.ok(foe.hp < foe.maxHp);
  });
  it('lo que aparece al acabar un efecto no se pierde', () => {
    const map = world([row(509, 50, 50)]);
    const late = { done: () => false };
    map.effects.push({ done: () => true, onHit: () => map.effects.push(late) });
    new Simulation(map).update(0.05, 0.05);
    assert.deepEqual(map.effects, [late]);
  });
});

describe('islas', () => {
  const isle = extra => new Battle({ items: [], enemies: [], units: [[509, 1, 1], [509, 1, 2]], columns: 5, terrain: 1000, tiles: Array(25).fill(3), spawn: [40, 40], gold: 1, token: 't', power: {}, waves: [], ...extra }, catalog, World);
  const advance = (battle, seconds) => { for (let time = 0; time < seconds && !battle.finished; time += 0.05) { battle.simulation.update(0.05, battle.simulation.now + 0.05); battle.update(0.05); } };
  catalog.set(139, { ...base, id: 139, type: 'b', width: 3, height: 3, subcat_functional: 135, life: 50 });
  catalog.set(1253, { ...base, id: 1253, type: 'b', width: 3, height: 3, race: 'n', life: 500 });

  it('un imperio cae con su ayuntamiento, aunque queden soldados', () => {
    const battle = isle({ goal: 'hall', items: [row(139, 44, 44), row(900, 90, 90)], enemies: [[139, 44, 44], [900, 90, 90]] });
    let won = null;
    battle.onEnd = result => { won = result; };
    assert.equal(battle.left, 1);
    battle.simulation.attack(battle.squad, battle.enemies[0]);
    advance(battle, 60);
    assert.equal(won, true);
    assert.deepEqual(battle.result().kills, { 139: 1 });
  });

  it('al caer el ayuntamiento la batalla queda decidida: ya no muere nadie mientras sale el cartel', () => {
    const battle = isle({ goal: 'hall', items: [row(139, 44, 44), row(139, 60, 60), row(900, 41, 41)], enemies: [[139, 44, 44], [139, 60, 60], [900, 41, 41]] });
    let ends = 0;
    battle.onEnd = () => { ends += 1; };
    const [hall, other] = battle.enemies.filter(entity => entity.id === 139);
    hall.hp = 1;
    assert.equal(battle.hall, hall);
    battle.simulation.kill(hall);
    const [soldier] = battle.squad;
    battle.simulation.damage(soldier, battle.enemies.at(-1), 1e6);
    battle.simulation.strike(other, 1e6);
    for (let time = 0; time < 5; time += 0.05) battle.simulation.update(0.05, battle.simulation.now + 0.05);
    assert.deepEqual([ends, battle.left, battle.alive.length, other.dead, battle.result().lost], [1, 0, 2, false, []]);
  });

  it('el kamikaze espera una orden, estalla una sola vez y daña todo lo que tiene alrededor', () => {
    catalog.set(575, { ...base, id: 575, type: 'u', subcat_functional: 89, life: 200, attack: 500, attack_range: 1, attack_interval: 5 });
    catalog.set(901, { ...base, id: 901, type: 'b', width: 3, height: 3, race: 't', life: 6000, attack: 1 });
    const battle = isle({ goal: 'all', units: [[575, 1, 1], [509, 1, 2]], spawn: [44, 44], items: [row(901, 52, 52), row(900, 50, 48), row(900, 60, 60), row(575, 41, 41)],
      enemies: [[901, 52, 52], [900, 50, 48], [900, 60, 60]], friends: [[575, 41, 41]] });
    const [bomber, soldier] = battle.squad;
    const [tower, near, far] = battle.enemies;
    for (const foe of battle.enemies) foe.frozen = true;
    soldier.frozen = true;
    advance(battle, 6);
    assert.deepEqual([bomber.dead, bomber.target ?? null, tower.hp], [false, null, 6000], 'sin una orden no se mueve');
    battle.simulation.attack([bomber], tower);
    advance(battle, 15);
    assert.deepEqual([bomber.dead, soldier.dead, near.dead, far.hp, battle.finished], [true, false, true, 60, false]);
    assert.ok(tower.hp < 6000 - 2 * 500 && !tower.dead, `el edificio recibe el golpe por cada casilla alcanzada: le quedan ${tower.hp}`);
    assert.deepEqual(battle.result(), { token: 't', kills: { 900: 1 }, lost: [[575, 1, 1]] });
  });

  it('las tropas de largo alcance disparan a un edificio desde cualquier ángulo: ninguna se queda parada a un paso de llegar', () => {
    const still = [];
    for (const range of [6, 8, 12, 18]) {
      const shooters = new Map([...catalog, [516, { ...catalog.get(516), attack_range: range }]]);
      for (const tower of [19, 40]) {
        for (let angle = 0; angle < 360; angle += 15) {
          for (const extra of [0.4, 0.9, 1.4]) { // Distancias justo por encima de su alcance, también entre casilla y casilla.
            const map = new World({ items: [row(tower, 52, 52), row(516, 40, 40)], columns: 5, expansions: null, catalog: shooters, sideOf: entry => (entry[0] === tower ? 1 : 0) });
            const simulation = new Simulation(map); simulation.battle = true;
            const [foe, archer] = [tower, 516].map(id => map.entities.find(entity => entity.id === id));
            archer.x = 52 + Math.cos(angle * Math.PI / 180) * (range + extra); archer.y = 52 + Math.sin(angle * Math.PI / 180) * (range + extra);
            simulation.attack([archer], foe);
            run(simulation, 9);
            if (foe.hp === foe.maxHp) still.push([range, tower, angle, extra, archer.distanceTo(foe).toFixed(2)].join(' '));
          }
        }
      }
    }
    assert.deepEqual(still, []);
  });

  it('si el último kamikaze se lleva al último enemigo, se gana', () => {
    const battle = isle({ goal: 'all', units: [[575, 1, 1]], spawn: [44, 44], items: [row(900, 50, 50)], enemies: [[900, 50, 50]] });
    let won = null;
    battle.onEnd = result => { won = result; };
    battle.enemies[0].frozen = true;
    battle.simulation.attack(battle.squad, battle.enemies[0]);
    advance(battle, 15);
    assert.deepEqual([won, battle.result()], [true, { token: 't', kills: { 900: 1 }, lost: [[575, 1, 1]] }]);
  });

  it('el aliado pelea de tu lado y el jefe trae su propia vida y ataque', () => {
    const battle = isle({ goal: 'all', items: [row(516, 60, 60), row(900, 90, 90)], enemies: [[900, 90, 90]], friends: [[516, 60, 60]], power: { 900: [7000, 33] } });
    const friend = battle.world.entities.find(entity => entity.id === 516);
    assert.deepEqual([friend.side, battle.squad.includes(friend)], [0, false]);
    assert.deepEqual([battle.enemies[0].hp, battle.enemies[0].item.attack, catalog.get(900).attack], [7000, 33, 5]);
  });

  it('la supervivencia se gana al acabar con todas las oleadas y se pierde con la reliquia', () => {
    const survival = { goal: 'relic', items: [row(1253, 50, 50)], waves: [[20, [[900, 45, 45], [900, 46, 46]]], [5, [[900, 45, 45]]]], spawn: [45, 48] };
    const battle = isle(survival);
    const seen = [];
    let won = null;
    battle.onWave = (wave, total) => seen.push([wave, total]);
    battle.onEnd = result => { won = result; };
    assert.equal(battle.left, 3);
    advance(battle, 120);
    assert.deepEqual([won, seen, battle.result().kills], [true, [[1, 2], [2, 2]], { 900: 3 }]);

    const lost = isle({ ...survival, units: [[509, 1, 1]], spawn: [90, 90] });
    lost.squad[0].item = { ...lost.squad[0].item, attack: 0 };
    lost.onEnd = result => { won = result; };
    lost.relic.hp = 20;
    advance(lost, 120);
    assert.deepEqual([won, lost.relic.dead, lost.result().held], [false, true, undefined]);
  });

  it('en la supervivencia basta aguantar el tiempo, aunque no quede ninguna tropa', () => {
    const waves = [[20, [[900, 45, 45]]], [20, [[900, 90, 90]]]];
    const battle = isle({ goal: 'relic', hold: 30, items: [row(1253, 50, 50)], waves, spawn: [45, 48], units: [[509, 1, 1]] });
    let won = null;
    battle.onEnd = result => { won = result; };
    battle.simulation.kill(battle.squad[0]);
    advance(battle, 29);
    assert.deepEqual([won, battle.relic.hp < 500], [null, true]);
    advance(battle, 3);
    assert.deepEqual([won, battle.result()], [true, { token: 't', kills: {}, lost: [[509, 1, 1]], held: true }]);
  });

  it('el enemigo que pega a la reliquia se vuelve contra quien le hiere; el jefe, no', () => {
    const battle = isle({ goal: 'relic', hold: 300, items: [row(1253, 50, 50)], waves: [[2, [[900, 48, 52], [900, 48, 53]]], [90, [[900, 52, 48]]]], spawn: [70, 70], units: [[516, 1, 1]] });
    const [archer] = battle.squad;
    Object.assign(archer, { frozen: true });
    advance(battle, 14);
    const [common, , boss] = battle.enemies;
    assert.deepEqual([common, boss].map(foe => foe.target === battle.relic), [true, true]);
    assert.deepEqual([common, boss].map(foe => foe.item.velocity), [20, 2]);
    for (const foe of [common, boss]) { foe.hp = 1000; battle.simulation.damage(foe, archer); }
    assert.deepEqual([common, boss].map(foe => foe.target === archer), [true, false]);
  });
});

describe('marionetas fluidas', () => {
  // Una pieza que avanza 10 píxeles, otra lista con una pieza distinta y un salto de lado a lado.
  const rows = [[0, 256, 4096, 0, 0, 4096, 0, 0], [0, 128, 4096, 0, 0, 4096, 80, 0], [1, 256, 4096, 0, 0, 4096, 0, 0], [0, 256, -4096, 0, 0, 4096, 0, 0]];
  const meta = { fps: 10, parts: [[0, 0, 4, 4, 0, 0, 4, 4], [4, 0, 4, 4, 0, 0, 4, 4]], states: [[0, 1], [0, 2], [0, 3], [0]], starts: new Uint32Array([0, 1, 2, 3, 4]),
    table: Int16Array.from({ length: 32 }, (_, index) => rows[index % 4][index >> 2]), poses: 4, order: new Uint16Array([0, 1, 2, 3]), own: 2 };
  const pen = () => ({ seen: [], setTransform(...values) { if (values.length > 1) this.seen.push(values); }, drawImage() { this.alpha = this.globalAlpha; } });
  const paint = (list, glide) => { const g = pen(); puppet.drawPuppet(g, {}, meta, list, { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }, 0, 0, 1, 1, 1, 1, glide); return [g.seen[0], g.alpha]; };

  it('entre dos dibujos se ve el camino', () => {
    const glide = puppet.between(meta, 0, 0.05);
    assert.equal(glide.next, 1);
    assert.ok(Math.abs(glide.mix - 0.5) < 1e-9);
    const [[a, , , , x], alpha] = paint(0, glide);
    assert.equal(a, 1);
    assert.ok(Math.abs(x - 5) < 1e-6 && Math.abs(alpha - 0.75) < 1e-6);
    assert.equal(paint(0, null)[0][4], 0);
  });
  it('no inventa nada si cambia de piezas, se da la vuelta o ya ha terminado', () => {
    assert.equal(puppet.between(meta, 1, 0.05), null);
    assert.equal(paint(0, puppet.between(meta, 2, 0.05))[0][0], 1);
    assert.equal(puppet.between(meta, 3, 0.05), null);
    assert.equal(puppet.between(meta, 0, 0.15, true), null);
  });
});
