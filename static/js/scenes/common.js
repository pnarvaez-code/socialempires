// Lo que comparten las escenas con mapa.
import { app, go } from '../core/app.js';
import { playMix, sound } from '../core/audio.js';
import { clamp } from '../core/format.js';
import { device, particlesOn } from '../core/settings.js';
import { styleOf } from '../engine/fx.js';
import { toWorld } from '../engine/world.js';
import { canFight, comrades } from '../game/combat.js';
import { state } from '../game/economy.js';
import { closeDialog, closeSheet, h, openDialog, toast } from '../ui/dom.js';

export const defaultZoom = () => clamp(app.engine.width / 2000, 0.45, 0.8);
export const columnsOf = map => (map.expansions.some(land => land > 25) || map.items.some(row => Math.max(row[1], row[2]) >= 100) ? 9 : 5);
export const keepOf = world => world.entities.find(entity => state.config.townHalls.includes(entity.id));
export const anchorOf = world => keepOf(world) || { x: world.size / 2, y: world.size / 2 };
// Centro del dibujo de un edificio o unidad, en coordenadas del mundo.
export const middle = (entity, lift = 30) => {
  const point = toWorld(entity.x - (entity.unit ? 0 : (entity.width - 1) / 2), entity.y - (entity.unit ? 0 : (entity.height - 1) / 2));
  return { x: point.x, y: point.y - (entity.unit ? 30 : lift) };
};

// Onda que confirma dónde se ha dado la orden.
export class Ping {
  constructor(x, y, color, now) { Object.assign(this, { ...toWorld(x, y), color, now }); }
  done(now) { return now - this.now > 0.55; }
  draw(g, now) {
    const t = clamp((now - this.now) / 0.55, 0, 1);
    g.globalAlpha = 1 - t;
    g.lineWidth = 5 * (1 - t) + 1;
    g.strokeStyle = this.color;
    g.beginPath();
    g.ellipse(this.x, this.y, 14 + 34 * t, 7 + 17 * t, 0, 0, Math.PI * 2);
    g.stroke();
    g.globalAlpha = 1;
  }
}

export function ping(target) {
  const { engine } = app;
  const at = target.item && !target.unit ? { x: target.x - (target.width - 1) / 2, y: target.y - (target.height - 1) / 2 } : target;
  engine.world.effects.push(new Ping(at.x, at.y, target.side === 1 ? '#ff6a4d' : '#ffffff', engine.now));
  sound('tap');
}

export const mySelection = () => [...app.engine.selection].filter(entity => entity.unit && entity.side === 0 && !entity.dead);

// Un toque elige la unidad (con Mayús, la suma o la quita); dos, también a sus compañeras cercanas.
let touched = null;
export const forgetTouch = () => { touched = null; };
export function chooseUnit(hit, tap) {
  const { engine } = app;
  const set = tap.shift ? new Set(engine.selection) : new Set();
  if (tap.shift && set.has(hit)) set.delete(hit); else set.add(hit);
  engine.select(set);
  if (set.has(hit)) greet(hit);
  touched = hit;
}
export function chooseNear(at) {
  const { engine } = app;
  const hit = engine.pick(at.x, at.y, at.touch);
  // Si iba andando, el segundo toque ya no cae encima: vale la que eligió el primero.
  const unit = hit?.unit && hit.side === 0 ? hit : touched;
  touched = null;
  if (!unit || unit.dead) return false;
  engine.select(new Set([...(at.shift ? engine.selection : []), ...comrades(unit, engine.world.entities)]));
  sound('tap');
  return true;
}

// El enemigo que se señala con tropas elegidas enseña la espada, como en el original.
export const armed = () => [...app.engine.selection].some(entity => entity.unit && entity.side === 0 && !entity.dead && canFight(entity));
export const aimAt = hit => (hit.side === 1 && armed() ? 'attack' : null);

// Órdenes a tropas comunes al imperio y a la batalla. Devuelve true si ya se atendió.
export function orderAttack(hit, units, simulation) {
  if (hit?.side !== 1 || !units.some(canFight)) return false;
  simulation.attack(units.filter(canFight), hit);
  greet(units.find(canFight), true);
  ping(hit);
  return true;
}
export function orderMove(tile, units, simulation) {
  if (!units.length) return false;
  if (app.engine.world.inside(tile.x, tile.y)) {
    simulation.move(units, tile.x, tile.y);
    if (units[0].side === 0) greet(units[0], true);
    ping({ x: tile.x, y: tile.y });
  }
  return true;
}

// Arrastrar: se coge una tropa (o las elegidas, si es una de ellas) y se suelta donde tiene que ir.
// Con el dedo solo se arrastra lo ya elegido, para poder mover el mapa por encima de un ejército.
export function grab(at, touch) {
  const { engine } = app;
  const hit = engine.pick(at.x, at.y, touch);
  if (!hit?.unit || hit.side !== 0 || hit.dead || (touch && !engine.selection.has(hit))) return false;
  if (!engine.selection.has(hit)) { engine.select([hit]); greet(hit); }
  return true;
}

// Suena más bajo cuanto más lejos de la pantalla ocurre, y a la izquierda o a la derecha según dónde.
function heard(entity, layers, kind) {
  const { engine } = app;
  if (!engine.view) return false; // Aún no se ha dibujado nada.
  const { left, right, top, bottom } = engine.view;
  const at = middle(entity);
  const wide = (right - left) / 2;
  const tall = (bottom - top) / 2;
  const dx = (at.x - (left + right) / 2) / wide;
  const dy = (at.y - (top + bottom) / 2) / tall;
  const away = Math.max(Math.abs(dx), Math.abs(dy));
  return playMix(entity.item.id, layers, away <= 1 ? 1 : Math.max(0, 1 - (away - 1) * 1.2) * 0.6, dx * 0.6, kind);
}

// Al caer: los cuatro lamentos originales y, para las fieras, su propia voz más grave.
const LAST = { shout: 'die-man', grunt: 'die-man', 'shout-high': 'die-woman', growl: 'die-troll', bellow: 'die-troll' };
export function cry(entity) {
  const layers = styleOf(entity.item.id)?.s;
  if (!layers) return;
  const voice = entity.unit && layers[1];
  heard(entity, [voice ? [LAST[voice[0]] ?? voice[0], LAST[voice[0]] ? voice[1] : voice[1] * 0.72, 0.8, 0] : ['die-machine', 1, 0.8, 0]]);
}

// La voz de cada uno, la misma que suelta al atacar: más viva al elegirlo y más corta al cumplir una orden.
const tone = item => 0.94 + (item.id * 37 % 17) / 100;
function voiceOf(item) {
  const voice = styleOf(item.id)?.s?.[1];
  if (voice) return [voice[0], voice[1]];
  if (item.groups.includes('siege') || styleOf(item.id)) return ['gears', tone(item)];
  return [/aldeana|mujer|bruja|amazon/i.test(item.sprite) ? 'shout-high' : 'grunt', tone(item)];
}
export function greet(entity, order = false) {
  if (!entity?.unit || entity.dead) return;
  const [name, rate] = voiceOf(entity.item);
  const speak = () => heard(entity, [[name, rate * (order ? 1.16 : 1.05), order ? 0.34 : 0.5, 0]], 'voice');
  if (!speak()) setTimeout(speak, 260); // La primera vez el sonido todavía se está descargando.
}

// De qué está hecho quien recibe el golpe.
const BEASTS = new Set(['roar', 'roar-deep', 'roar-small', 'growl', 'bellow', 'groar', 'groar-big', 'trumpet']);
const PLATED = new Set(['sword', 'sword2', 'double', 'double2', 'clang', 'greatsword', 'mace', 'axe']);
export function materialOf({ unit, item }) {
  if (!unit) return item.attack > 0 || item.life >= 1500 ? 'hit-stone' : 'hit-wood';
  const [weapon, voice] = styleOf(item.id)?.s ?? [];
  if (item.groups.includes('siege')) return 'hit-wood';
  if (voice && BEASTS.has(voice[0])) return 'hit-hide';
  return weapon && PLATED.has(weapon[0]) ? 'hit-armor' : 'hit-flesh';
}

export const effects = {
  sound,
  plain: () => !particlesOn(),
  tall: entity => app.engine.bodyOf(entity)[1],
  attack(entity) { heard(entity, styleOf(entity.item.id)?.s); },
  hurt(target, source) {
    const size = target.unit ? Math.max(0.72, Math.min(1.25, 90 / Math.max(50, app.engine.bodyOf(target)[1]))) : 1; // Lo grande suena más grave.
    heard(target, [[materialOf(target), size, 0.5, source.item.attack_range > 1 ? 0 : 0.09]], 'hit');
    const at = middle(target);
    app.engine.particles.burst(!target.unit ? 'dust' : device.blood ? 'blood' : 'spark', at.x, at.y, source.item.attack_range > 1 ? 3 : 4, 8);
  },
};

export async function problem(error) {
  if (error.status === 401) {
    closeDialog();
    closeSheet();
    await go('auth', { message: 'Tu sesión terminó. Vuelve a entrar.' });
    return;
  }
  if (error.code === 'game_reset' || error.code === 'csrf') {
    openDialog('Partida actualizada', [h('p', {}, error.message), h('div', { class: 'actions' }, h('button', { class: 'btn', onclick: () => window.location.reload() }, 'Recargar'))], { locked: true });
    return;
  }
  toast(error.message || 'Algo salió mal.', 'error');
  if (!error.status && error.code !== 'offline') console.error(error);
}
