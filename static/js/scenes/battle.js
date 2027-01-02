// Escaramuzas y asaltos: elegir tropas, combatir y cobrar.
import { app, go, register, veil } from '../core/app.js';
import { playMusic, sound } from '../core/audio.js';
import { clock, number } from '../core/format.js';
import { prepare } from '../engine/fx.js';
import { World } from '../engine/world.js';
import { sprite } from '../engine/assets.js';
import { Battle, canFight } from '../game/combat.js';
import { castSpell, spellLevel } from '../game/spells.js';
import * as eco from '../game/economy.js';
import * as api from '../net/api.js';
import { asset } from '../net/site.js';
import { found } from '../ui/legends.js';
import { isleArt, isleMap, KINDS, pageName } from '../ui/isles.js';
import { art, asAvatar, closeDialog, closeSheet, confirm, h, icon, openDialog, openSheet, price, sheetOpen, thumb, toast } from '../ui/dom.js';
import { drawMinimap, landfall, sceneBar, stat } from '../ui/hud.js';
import { refreshPanel, renderPanel } from '../ui/panel.js';
import { aimAt, armed, chooseNear, chooseUnit, cry, defaultZoom, effects, forgetTouch, grab, middle, mySelection, orderAttack, orderMove, problem } from './common.js';

const MAX_SQUAD = 100;
const TASKS = { hall: 'Destruye el ayuntamiento enemigo para ganar.', relic: 'Protege la reliquia durante 5 minutos. Aquí no pierdes ninguna tropa.', all: 'Derrota a todos los enemigos para ganar.' };
const home = params => go('home', { center: true, ...params }, { text: 'Volviendo a casa…' });

const scene = {
  map: true,
  enter({ setup, place }) {
    const { engine } = app;
    this.place = place;
    this.battle = new Battle(setup, app.catalog, World);
    this.world = this.battle.world;
    this.simulation = this.battle.simulation;
    this.closing = false;
    this.landed = performance.now();
    this.follow = false;
    this.casting = null;
    this.hunters = new Set(); // Siguen con el próximo enemigo hasta recibir otra orden.
    this.timer = 0;
    Object.assign(this.simulation.handlers, effects);
    this.battle.onChange = entity => {
      engine.selection.delete(entity);
      cry(entity);
      const at = middle(entity);
      engine.particles.burst('dust', at.x, at.y, 8, 16);
      renderPanel(this);
      this.bar();
    };
    this.battle.onWave = (number_, total) => { toast(`¡Llega la oleada ${number_} de ${total}!`); this.bar(); };
    this.battle.onEnd = won => setTimeout(() => this.end(won), 1500);
    engine.bind({
      armed,
      aim: hit => (this.casting ? null : aimAt(hit)),
      tap: tap => this.tap(tap),
      grab: (at, touch) => !this.casting && grab(at, touch),
      drop: at => {
        const units = mySelection();
        units.forEach(unit => this.hunters.delete(unit));
        if (!orderAttack(engine.pick(at.x, at.y, at.touch), units, this.simulation)) orderMove(at.tile, units, this.simulation);
      },
      double: chooseNear,
      box: units => { engine.select(units.filter(unit => unit.side === 0)); app.boxTool(false); },
      select: () => renderPanel(this),
      moved: () => { this.follow = false; },
      update: (seconds, now) => this.update(seconds, now),
      key: name => {
        if (name === 'Escape' && this.casting) this.aim(null);
        else if (name === 'Escape') engine.select([]);
        else if (name === 'e') engine.select(this.army());
        else if (name === 'r') app.boxTool(!engine.boxTool);
        else if (name === 'h') this.home();
      },
    });
    const [x, y] = setup.spawn;
    engine.show(this.world, { x, y }, defaultZoom());
    for (const entity of this.battle.enemies) if (entity.item.sprite) sprite(entity.item.sprite);
    prepare(this.world.entities);
    this.bar();
  },
  ready() {
    playMusic('BATALLA');
    app.engine.select(this.battle.squad);
    this.tray();
    const { goal } = this.battle.setup;
    landfall(this.place.art(), this.place.kind, this.place.name, TASKS[goal], Boolean(this.place.raw['data-raw']));
    // El consejo espera a que se vaya el cartel de llegada.
    const helped = this.battle.setup.friends?.length;
    setTimeout(() => { if (app.scene === this && !this.closing) toast(helped ? 'Aquí hay tropas que luchan contigo: elígelas y dales órdenes.' : 'Toca a un enemigo para atacarlo o el terreno para moverte.'); }, 4000);
  },
  leave() { this.battle.finished = true; sceneBar(); document.getElementById('spells')?.remove(); document.getElementById('landfall')?.remove(); },
  // Las tropas propias y lo que se haya invocado.
  army() { return this.world.entities.filter(entity => entity.unit && entity.side === 0 && !entity.dead); },
  home() { const [unit] = this.battle.alive; if (unit) app.engine.camera.fly(unit.x, unit.y); },

  tap(tap) {
    const { engine } = app;
    if (this.casting) { this.cast(tap); return; }
    const hit = engine.pick(tap.x, tap.y, tap.touch);
    const units = mySelection();
    this.follow = false;
    forgetTouch();
    if (hit?.side !== 0 || !hit.unit) units.forEach(unit => this.hunters.delete(unit));
    if (orderAttack(hit, units, this.simulation)) { this.follow = true; return; }
    if (hit?.unit && hit.side === 0) chooseUnit(hit, tap);
    else if (hit && hit.side !== 2) engine.select([hit]);
    else if (!orderMove(tap.tile, units, this.simulation)) engine.select([]);
  },

  update(seconds, now) {
    const { camera } = app.engine;
    const { alive } = this.battle;
    this.simulation.update(seconds, now);
    this.battle.update(seconds);
    // La cámara acompaña a las tropas hasta que el jugador mueve el mapa.
    if (this.follow && alive.length) {
      const x = 54 * alive.reduce((sum, unit) => sum + unit.x - unit.y, 0) / alive.length;
      const y = 27 * alive.reduce((sum, unit) => sum + unit.x + unit.y, 0) / alive.length;
      const ease = Math.min(1, seconds * 2.5);
      camera.pan((x - camera.x) * ease, (y - camera.y) * ease);
    }
    this.timer += seconds;
    if (this.timer < 0.25) return;
    this.timer = 0;
    if (this.battle.relic) { const life = document.getElementById('relic-life'); if (life) life.lastChild.data = this.relicLife(); }
    if (this.battle.setup.goal === 'hall') { const life = document.getElementById('battle-left'); if (life) life.lastChild.data = this.hallLife(); }
    refreshPanel();
    drawMinimap();
    const idle = [...this.hunters].filter(unit => !unit.dead && !unit.target && !unit.order && !unit.path);
    if (idle.length && this.battle.left) this.hunt(idle);
  },

  autoAttack(units) {
    for (const unit of units) this.hunters.add(unit);
    this.hunt(units);
    this.follow = true;
  },

  hunt(units) {
    for (const unit of units.filter(canFight)) {
      let best = null;
      let bestDistance = Infinity;
      for (const enemy of this.battle.enemies) {
        const distance = enemy.dead ? Infinity : unit.distanceTo(enemy);
        if (distance < bestDistance) { best = enemy; bestDistance = distance; }
      }
      if (best) this.simulation.attack([unit], best);
    }
  },

  // -------------------------------------------------------------- hechizos

  aim(spell) {
    this.casting = this.casting === spell ? null : spell;
    if (this.casting) toast(`${spell.name}: toca el lugar donde quieres lanzarlo.`);
    this.tray();
  },

  tray() {
    const { magics, mana } = eco.state.legends;
    const known = eco.state.config.legends.spells.filter(spell => magics[spell.id] !== undefined);
    document.getElementById('spells')?.remove();
    if (!known.length || app.scene !== this || this.closing) return;
    document.getElementById('hud').append(h('div', { id: 'spells', role: 'toolbar', 'aria-label': 'Hechizos' }, h('span', { class: 'purse' }, art('mana'), h('b', {}, number(mana))),
      known.map(spell => h('button', { 'data-cast': spell.id, title: `${spell.name}: ${spell.text}`, 'aria-pressed': String(this.casting === spell), disabled: mana < spell.mana, onclick: () => this.aim(spell) },
        h('img', { src: asset(`/assets/html5/ui/${spell.img}.webp`), alt: spell.name, width: 52, height: 52 }), h('b', {}, `${spell.mana}`)))));
  },

  async cast(tap) {
    const spell = this.casting;
    this.aim(null);
    const { x, y } = tap.tile;
    if (tap.button === 2 || !this.world.inside(x, y) || this.battle.finished) return;
    try {
      const { legends } = await api.command('cast', { spell: spell.id });
      eco.state.legends = legends;
      sound('level');
      castSpell(this.simulation, spell, spellLevel(legends.magics[spell.id] - 1), x, y);
      this.tray();
    } catch (error) { await problem(error); }
  },

  relicLife() {
    const { relic, hold, time } = this.battle;
    const life = `Reliquia ${Math.ceil((Math.max(0, relic.hp) / relic.maxHp) * 100)} %`;
    const left = Math.max(0, Math.ceil(hold - time));
    return hold ? `${life} · ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : life;
  },

  hallLife() {
    const { hall } = this.battle;
    return `${hall ? Math.ceil((hall.hp / hall.maxHp) * 100) : 0} %`;
  },
  showHall() {
    const { hall } = this.battle;
    if (!hall) return;
    this.follow = false;
    app.engine.camera.fly(hall.x - (hall.width - 1) / 2, hall.y - (hall.height - 1) / 2);
  },

  bar() {
    const { battle } = this;
    sceneBar(h('span', { class: 'place', id: 'battle-place' }, this.place.art(), h('span', {}, h('small', {}, this.place.kind), h('strong', this.place.raw, this.place.name))), battle.setup.goal === 'hall' ? h('button', { class: 'stat', id: 'battle-left', title: 'Ver el ayuntamiento enemigo', onclick: () => this.showHall() }, icon('target'), h('span', { class: 'long' }, 'Ayuntamiento enemigo'), h('span', { class: 'short' }, 'Ayuntamiento'), this.hallLife()) : stat('target', battle.left === 1 ? '1 enemigo' : `${battle.left} enemigos`, 'battle-left'),
      battle.relic ? stat('shield', this.relicLife(), 'relic-life') : null, stat('users', `${battle.alive.length} tropas`),
      h('button', { class: 'btn small', id: 'attack-all', onclick: () => { app.engine.select(this.army()); this.autoAttack(this.army()); } }, icon('swords'), 'Atacar todos'),
      h('button', { class: 'btn small quiet', id: 'retreat', onclick: () => confirm('Retirarse', 'Conservas las tropas vivas, pero no cobras el oro.', 'Retirarse', () => { battle.finished = true; this.end(false); }, { danger: true }) }, icon('flag'), 'Retirada'));
  },

  async end(won) {
    if (this.closing || app.scene !== this) return;
    this.closing = true;
    this.simulation.over = true; // Mientras se guarda el resultado ya no cae nadie.
    document.getElementById('spells')?.remove();
    try {
      // El servidor no acepta victorias relámpago: un ejército imparable espera aquí, no en un error.
      const report = this.battle.result();
      const felled = Object.values(report.kills).reduce((sum, amount) => sum + amount, 0);
      const early = felled ? Math.min(20, Math.max(3, Math.floor(felled / 10))) + 1 - (performance.now() - this.landed) / 1000 : 0;
      if (early > 0) await new Promise(done => { setTimeout(done, early * 1000); });
      const { result, events } = await api.finishSkirmish(report);
      for (const event of events) if (event.type === 'piece') found(event);
      const survivors = this.battle.alive.length;
      sound(result.won ? 'win' : 'lose');
      if (result.won) for (let index = 0; index < 3; index += 1) setTimeout(() => app.engine.world && app.engine.particles.burst('party', app.engine.camera.x + (index - 1) * 260, app.engine.camera.y - 60, 40, 40), index * 220);
      const { goal } = this.battle.setup;
      const fallen = this.battle.relic?.dead;
      openDialog(result.won ? '¡Victoria!' : survivors && !fallen ? 'Retirada' : 'Derrota', [
        placeCard(this.place),
        h('p', {}, result.won ? (goal === 'hall' ? 'El ayuntamiento enemigo ha caído.' : goal === 'relic' ? 'La reliquia está a salvo.' : 'Has derrotado a todos los enemigos.') : fallen ? 'Han destruido la reliquia.' : 'Vuelve con más tropas: el enemigo sigue ahí.'),
        h('dl', { class: 'loot' }, [['Oro', price('g', result.gold)], ['Experiencia', number(result.xp)], ['Enemigos derrotados', result.kills], ['Unidades perdidas', result.lost]]
          .map(([name, value]) => h('div', {}, h('dt', {}, name), h('dd', {}, typeof value === 'number' ? String(value) : value)))),
        result.buried ? h('p', { class: 'odds' }, icon('skull'), `En el cementerio puedes revivir a ${result.buried} de tus unidades caídas.`)
          : result.lost ? h('p', { class: 'odds bad' }, 'El cementerio está lleno: las unidades caídas se han perdido.') : null,
        h('div', { class: 'actions' }, h('button', { class: 'btn', id: 'battle-home', onclick: closeDialog }, 'Volver al imperio'))], { close: home, tone: result.won ? 'victory' : '' });
    } catch (error) {
      this.closing = false;
      openDialog('No se pudo guardar el resultado', [h('p', {}, error.message), h('div', { class: 'actions' },
        h('button', { class: 'btn quiet', onclick: () => { closeDialog(); home(); } }, 'Volver sin premio'),
        h('button', { class: 'btn', onclick: () => { closeDialog(); this.end(won); } }, 'Reintentar'))], { locked: true });
    }
  },
};
register('battle', scene);

// ------------------------------------------------------ antes de la batalla

// A dónde se va: dibujo, nombre y qué clase de lugar es. Se enseña al navegar, al llegar, durante la batalla y al final.
function placeOf(target) {
  if (target.village) {
    const neighbor = app.save.neighbors.find(entry => String(entry.pid) === String(target.village)) || { name: target.name };
    return { name: neighbor.name, kind: neighbor.npc ? 'Imperio vecino' : 'Imperio de otro jugador', raw: { 'data-raw': true }, art: () => asAvatar(neighbor.pic, neighbor.name) };
  }
  return { name: target.name.replace('Supervivencia: ', ''), kind: KINDS[target.group], raw: {}, art: () => isleArt(target.id) };
}
const placeCard = place => h('div', { class: 'place-card' }, place.art(), h('div', {}, h('small', {}, place.kind), h('strong', place.raw, place.name)));

let lastIsle = null; // El mapa se vuelve a abrir donde se dejó.
export async function openBattles(target) {
  try {
    const { skirmishes } = await api.skirmishes();
    if (app.scene?.name !== 'home') return;
    const won = skirmishes.filter(entry => entry.won).length;
    const map = isleMap(skirmishes, eco.state.resources.level, eco.now(), openIsle);
    openSheet('battles', 'Batallas', [map.box, h('div', { class: 'isle-foot' }, h('div', {}, map.caption, h('small', { id: 'isles-won' }, `Islas ganadas: ${won} de ${skirmishes.length}`)), map.dots,
      h('button', { class: 'btn small', id: 'other-empires', title: 'Visita o ataca los imperios de otros jugadores', onclick: () => app.tool('allies') }, icon('users'), 'Otros imperios'))]);
    const wanted = typeof target === 'function' && skirmishes.find(target);
    map.start(wanted ? wanted.id : lastIsle);
    if (wanted) openIsle(wanted);
  } catch (error) { await problem(error); }
}

// Con cada victoria se abre una estrella más: más enemigos y más oro.
function openIsle(entry) {
  lastIsle = entry.id;
  const locked = eco.state.resources.level < entry.level;
  const until = eco.now() + entry.wait;
  const top = entry.gold.length;
  const place = placeOf(entry);
  let stars = Math.min(top, entry.stars + 1);
  const prize = h('span', { class: 'prize' });
  const go_ = h('button', { class: 'btn', 'data-mission': entry.id, disabled: locked, onclick: () => {
    if (stars <= entry.stars && eco.now() < until) { toast(`Podrás volver en ${clock(until - eco.now())}.`); return; }
    const many = entry.goal === 'all' ? stars : 1;
    openSquad(entry.name, { id: entry.id, name: entry.name, group: entry.group, stars }, entry.enemies.map(([id, amount]) => [id, app.catalog.get(id).type === 'u' ? amount * many : amount]));
  } });
  const choose = value => {
    stars = value;
    // Solo se espera para repetir una estrella ya ganada; la siguiente se puede intentar al momento.
    const rest = stars <= entry.stars ? until - eco.now() : 0;
    go_.replaceChildren(...(locked ? [`Nivel ${entry.level}`] : [icon('swords'), rest > 0 ? `En ${clock(rest)}` : 'Atacar']));
    prize.replaceChildren(price('g', entry.gold[stars - 1]));
    choices.forEach((button, index) => { button.setAttribute('aria-pressed', String(index + 1 === stars)); button.classList.toggle('on', index < stars); });
  };
  const choices = top === 1 ? [] : entry.gold.map((_, index) => h('button', { class: 'star', 'data-stars': index + 1, disabled: locked || index > entry.stars,
    title: index > entry.stars ? 'Gana antes la isla con una estrella menos.' : null, 'aria-label': `Dificultad: ${index + 1}`, onclick: () => choose(index + 1) }));
  choose(stars);
  const shown = entry.enemies.slice(0, 8);
  openDialog(place.name, [h('article', { class: `mission${locked ? ' off' : ''}`, 'data-place': entry.id },
    h('figure', { class: 'isle-hero' }, isleArt(entry.id), h('figcaption', {}, h('strong', {}, place.kind), h('span', {}, pageName(entry.id)))),
    h('p', { class: 'task' }, icon('target'), TASKS[entry.goal], entry.won ? h('span', { class: 'won' }, icon('check'), 'Ganada') : null),
    h('div', {}, h('h3', {}, 'Vas a encontrar'), h('ul', { class: 'foes' }, shown.map(([id, amount]) => h('li', {}, h('span', {}, thumb(app.catalog.get(id), 44), h('b', {}, `${amount}`)), h('small', {}, app.catalog.get(id).name))))),
    h('div', { class: 'mission-foot' }, top === 1 ? null : h('span', { class: 'stars' }, choices), prize, go_))]);
}

export function openSquad(name, target, enemies) {
  const soldiers = app.home.soldiers();
  if (!soldiers.length) {
    openDialog(name, [h('p', {}, 'Aún no tienes tropas. Construye un cuartel y entrena soldados antes de salir a combatir.'), h('div', { class: 'actions' }, h('button', { class: 'btn', onclick: closeDialog }, 'Entendido'))]);
    return;
  }
  const place = placeOf(target);
  const groups = new Map();
  for (const unit of soldiers) groups.set(unit.id, [...(groups.get(unit.id) || []), unit]);
  const chosen = new Map();
  let room = MAX_SQUAD;
  for (const [id, list] of groups) { chosen.set(id, Math.min(list.length, room)); room -= chosen.get(id); }
  const count = () => [...chosen.values()].reduce((sum, value) => sum + value, 0);
  const total = h('span', { class: 'stat' });
  const odds = h('p', { class: 'odds' });
  const go_ = h('button', { class: 'btn', id: 'start-battle', onclick: () => start(target, place, [...groups].flatMap(([id, list]) => list.slice(0, chosen.get(id))), go_) }, icon('swords'), 'Al ataque');
  const foe = eco.strength(enemies.map(([id, amount]) => [app.catalog.get(id), amount]));
  const update = () => {
    total.replaceChildren(icon('users'), `${count()} de ${MAX_SQUAD}`);
    go_.disabled = !count();
    const ratio = eco.strength([...chosen].map(([id, amount]) => [app.catalog.get(id), amount])) / Math.max(1, foe);
    odds.className = `odds ${ratio < 0.8 ? 'bad' : ratio < 1.2 ? 'even' : 'good'}`;
    odds.textContent = ratio < 0.8 ? `Tu ejército tiene el ${Math.round(ratio * 100)} % de la fuerza enemiga. Entrena más tropas antes de ir.` : ratio < 1.2 ? 'Será una batalla igualada.' : 'Tu ejército es superior.';
  };
  const rows = [...groups].map(([id, list]) => {
    const label = h('b', {}, `${chosen.get(id)} / ${list.length}`);
    const change = delta => {
      if (delta > 0 && count() >= MAX_SQUAD) { toast(`Como máximo ${MAX_SQUAD} unidades por batalla.`); return; }
      chosen.set(id, Math.max(0, Math.min(list.length, chosen.get(id) + delta)));
      label.textContent = `${chosen.get(id)} / ${list.length}`;
      update();
    };
    return h('li', { class: 'person' }, thumb(list[0].item, 44), h('div', {}, h('strong', {}, list[0].item.name)),
      h('span', { class: 'stepper' }, h('button', { 'aria-label': `Quitar ${list[0].item.name}`, onclick: () => change(-1) }, icon('minus')), label, h('button', { 'aria-label': `Añadir ${list[0].item.name}`, onclick: () => change(1) }, icon('plus'))));
  });
  update();
  openDialog(name, [placeCard(place), target.goal ? h('p', { class: 'task' }, icon('target'), TASKS[target.goal]) : null, h('h3', {}, 'Elige tus tropas'), h('ul', { class: 'people' }, rows), odds, h('div', { class: 'actions' }, total, go_)]);
}

async function start(target, place, units, button) {
  button.disabled = true;
  try {
    await app.home.flushMoves();
    const order = target.village ? { village: target.village } : { id: target.id, stars: target.stars };
    const { result } = await api.startSkirmish(() => ({ ...order, units: units.filter(unit => !unit.dead).map(unit => unit.row.slice(0, 3)) }));
    closeDialog();
    if (sheetOpen()) closeSheet();
    veil('Navegando hacia la batalla…', 0.2);
    await go('battle', { setup: result, place }, { text: 'Navegando hacia la batalla…', limit: 6000, card: placeCard(place) });
  } catch (error) {
    closeDialog();
    if (document.body.dataset.view === 'loading' && app.scene?.map) document.body.dataset.view = 'game';
    await problem(error);
  }
}
