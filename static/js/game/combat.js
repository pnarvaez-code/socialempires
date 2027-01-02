// Movimiento, órdenes y combate de las unidades. Lo usan el imperio y las batallas.
import { ANIM } from '../engine/assets.js';
import { explosion, strike } from './attacks.js';
import { animate, dyingTime, face, TILE_X, TILE_Y, toWorld } from '../engine/world.js';

export const PACES = { original: 1, fast: 2, max: 3 };
export const motion = { pace: 1 }; // Ajuste «Velocidad de los personajes».
const LOGIC_FPS = 30; // attack_interval del juego original va en fotogramas a 30 por segundo
const AGGRO = 10; // AGGRO_RANGE del original.

export const isWorker = entity => entity.unit && entity.item.subcat_functional === 71;
// Los árboles traen ataque en los datos originales: sin esto pegaban a los trolls de al lado y ellos los derribaban.
export const canFight = entity => entity.item.attack > 0 && entity.item.attack_range > 0 && entity.item.category_id !== 4;
export const isSoldier = entity => entity.unit && canFight(entity) && !isWorker(entity);

// Doble clic del juego original: elige hasta 20 unidades del mismo oficio a 10 casillas o menos.
const NEAR = 10;
const MOST = 20;
const CRAFT = { 502: 'healer', 590: 'healer', 866: 'healer', 886: 'healer', 569: 'monk', 570: 'engineer' };
export const craftOf = ({ id, item }) => CRAFT[id] || ([72, 77, 78, 79, 80].includes(item.subcat_functional) ? (item.attack_range <= 1 ? 'melee' : 'ranged') : item.subcat_functional);
export function comrades(entity, entities) {
  const craft = craftOf(entity);
  const away = other => Math.hypot(other.x - entity.x, other.y - entity.y);
  return entities.filter(other => other.unit && !other.dead && other.side === entity.side && craftOf(other) === craft && away(other) <= NEAR)
    .sort((a, b) => away(a) - away(b)).slice(0, MOST);
}
// Los hechizos dejan marcas temporales en la unidad: far, fast, big, frozen y shield.
const reachOf = entity => (entity.item.attack_range <= 1 ? 1.5 : entity.item.attack_range + 0.5) * (entity.far || 1);
// Cúpulas: una reduce a la mitad el daño a su alrededor y la otra hace disparar el doble a las torres.
const SHELTER = 1358;
const ENHANCER = 1359;
// Los kamikazes solo van a donde se les manda y al llegar estallan: cuánto daño hacen a dos casillas a la redonda.
const KAMIKAZES = new Map([[575, 500], [686, 500], [743, 100]]);
const EXPLOSION = 2;

export class Floating {
  constructor(tx, ty, text, color, now, icon = null) {
    const point = toWorld(tx, ty);
    Object.assign(this, { x: point.x + (Math.random() - 0.5) * 20, y: point.y - 90, text, color, now, icon });
  }

  done(now) { return now - this.now > 1.3; }

  draw(g, now) {
    const t = (now - this.now) / 1.3;
    const y = this.y - t * 46;
    g.globalAlpha = Math.max(0, 1 - t * t);
    g.font = '400 24px "Eras Bold", system-ui, sans-serif';
    g.textAlign = 'center';
    g.lineWidth = 5;
    g.lineJoin = 'round';
    g.strokeStyle = 'rgba(12,20,34,.85)';
    g.strokeText(this.text, this.x, y);
    g.fillStyle = this.color;
    g.fillText(this.text, this.x, y);
    if (this.icon?.complete && this.icon.naturalWidth) g.drawImage(this.icon, this.x + g.measureText(this.text).width / 2 + 4, y - 24, 28, 28);
    g.globalAlpha = 1;
  }
}

export class Simulation {
  constructor(world, handlers = {}, { battle = false } = {}) {
    this.world = world;
    this.handlers = handlers;
    this.battle = battle;
    this.now = 0;
    this.scan = 0;
    this.timers = [];
    this.domes = [];
  }

  // Deja algo para dentro de unos segundos de partida; se detiene con ella.
  later(seconds, run) { this.timers.push({ at: this.now + seconds, run }); }

  covered(entity, id) {
    return this.domes.some(dome => dome.id === id && !dome.dead && dome.side === entity.side && dome !== entity && entity.distanceTo(dome) <= dome.item.attack_range);
  }

  // -------------------------------------------------------------- órdenes

  stop(entity) {
    entity.path = null;
    entity.target = null;
    entity.order = null;
    entity.goal = null;
    entity.resume = null;
  }

  go(entity, goal, reach = goal.reach || 0) {
    // Lo que vuela va en línea recta, por encima de todo.
    entity.path = entity.item.flying ? [{ x: goal.x, y: goal.y }] : this.world.path(entity, goal, reach);
    entity.goal = goal;
  }

  // Formación del juego original: un cuadro que crece desde la casilla pulsada, una unidad por casilla.
  formation(units, x, y) {
    const { world } = this;
    const { size } = world;
    const moving = new Set(units);
    const taken = new Set(world.entities.filter(entity => entity.unit && !entity.dead && !moving.has(entity) && !entity.path)
      .map(entity => Math.round(entity.y) * size + Math.round(entity.x)));
    const start = world.nearestFree(Math.max(0, Math.min(size - 1, x)), Math.max(0, Math.min(size - 1, y)), taken);
    const cells = [];
    const add = (cx, cy) => {
      if (cells.length < units.length && world.inside(cx, cy) && !world.solid[cy * size + cx] && !taken.has(cy * size + cx)) cells.push({ x: cx, y: cy });
    };
    for (let ring = 0; start && ring < size && cells.length < units.length; ring += 1) {
      for (let cy = start.y; cy <= start.y + ring; cy += 1) add(start.x + ring, cy);
      for (let cx = start.x + ring - 1; cx >= start.x; cx -= 1) add(cx, start.y + ring);
    }
    return cells;
  }

  move(units, x, y) {
    const cells = this.formation(units, x, y);
    const sorted = [...units].sort((a, b) => Math.hypot(a.x - x, a.y - y) - Math.hypot(b.x - x, b.y - y));
    for (const [index, unit] of sorted.entries()) {
      const cell = cells[index];
      if (!cell) continue;
      this.stop(unit);
      unit.order = { kind: 'move' };
      this.go(unit, cell);
    }
  }

  attack(units, target) {
    for (const unit of units) {
      if (!canFight(unit)) continue;
      this.stop(unit);
      unit.target = target;
      unit.order = { kind: 'attack' };
      unit.repath = 0;
    }
  }

  // Trabajo junto a un edificio o recurso: talar, picar o entrar.
  work(unit, target, kind) {
    this.stop(unit);
    unit.order = { kind, target, since: 0 };
    this.go(unit, unit.item.flying ? this.approach(unit, target) : { x: target.x, y: target.y, width: target.width, height: target.height, reach: 1.5 });
  }

  // Casilla libre pegada a la huella más cercana a la unidad.
  approach(unit, target) {
    let best = null;
    let bestDistance = Infinity;
    for (let y = target.y - target.height; y <= target.y + 1; y += 1) {
      for (let x = target.x - target.width; x <= target.x + 1; x += 1) {
        const edge = x === target.x - target.width || x === target.x + 1 || y === target.y - target.height || y === target.y + 1;
        if (!edge || !this.world.inside(x, y) || this.world.solid[y * this.world.size + x]) continue;
        const distance = Math.hypot(unit.x - x, unit.y - y);
        if (distance < bestDistance) { best = { x, y }; bestDistance = distance; }
      }
    }
    return best || { x: target.x, y: target.y };
  }

  // -------------------------------------------------------------- simulación

  update(seconds, now) {
    this.now = now;
    const { world } = this;
    if (this.timers.length) {
      const due = this.timers.filter(timer => timer.at <= now);
      if (due.length) {
        this.timers = this.timers.filter(timer => timer.at > now);
        for (const timer of due) timer.run();
      }
    }
    this.scan -= seconds;
    const scanning = this.scan <= 0;
    if (scanning) {
      this.scan = 0.35;
      this.domes = world.entities.filter(entity => entity.id === SHELTER || entity.id === ENHANCER);
    }
    const fighters = scanning ? world.entities.filter(entity => !entity.dead && entity.side !== 2) : null;
    for (const entity of [...world.entities]) {
      if (entity.dead) { this.decay(entity, seconds); continue; }
      if (entity.side === 2 || entity.frozen) continue;
      if (this.over && entity.side === 1) { entity.target = null; entity.path = null; } // La batalla ya se ha decidido.
      if (entity.cooldown > 0) entity.cooldown -= seconds;
      if (scanning && !entity.target && canFight(entity) && !isWorker(entity) && !KAMIKAZES.has(entity.id) && (!entity.order || entity.order.kind === 'idle')) this.acquire(entity, fighters);
      if (entity.unit) this.updateUnit(entity, seconds, now);
      else if (entity.target) this.shoot(entity, now);
    }
    if (world.effects.length) {
      const over = [];
      world.effects = world.effects.filter(effect => !effect.done(now) || !over.push(effect));
      for (const effect of over) effect.onHit?.(now); // Después de filtrar: un golpe puede añadir efectos nuevos.
    }
  }

  decay(entity, seconds) {
    if (!entity.unit) return;
    entity.left -= seconds;
    if (entity.recovers) {
      if (entity.left <= 0) this.revive(entity);
      return;
    }
    if (entity.left < 0.6) entity.fade = entity.left / 0.6;
    if (entity.left <= 0) this.world.remove(entity);
  }

  acquire(entity, fighters) {
    const range = entity.unit ? Math.max(AGGRO, entity.item.attack_range + 1) : entity.item.attack_range;
    let best = null;
    let bestScore = Infinity;
    for (const other of fighters) {
      if (other.side === entity.side || other.dead || other.spared > this.now) continue;
      // En casa los trolls solo persiguen tropas; los edificios no sufren daños.
      if (!other.unit && (!this.battle || (!canFight(other) && !other.keep))) continue;
      const distance = entity.distanceTo(other);
      const score = distance + (other.unit ? 0 : 3);
      if (distance <= range && score < bestScore) { best = other; bestScore = score; }
    }
    if (best) {
      entity.target = best;
      entity.repath = 0;
      entity.home ??= { x: Math.round(entity.x), y: Math.round(entity.y) };
    }
  }

  updateUnit(entity, seconds, now) {
    const { target } = entity;
    if (target) {
      if (target.dead) {
        const next = entity.resume;
        entity.resume = null;
        entity.target = null;
        entity.path = null;
        entity.order = null;
        // Tras derribar una muralla se retoma lo que se estaba haciendo.
        if (next?.item && !next.dead) { entity.target = next; entity.repath = 0; }
        else if (next && !next.item) { entity.order = { kind: 'move' }; this.go(entity, next); }
      } else {
        const distance = entity.distanceTo(target);
        if (distance <= reachOf(entity)) {
          entity.path = null;
          this.shoot(entity, now);
          return;
        }
        // Las patrullas de casa abandonan la persecución si se alejan demasiado.
        if (!this.battle && entity.side === 1 && entity.home && Math.hypot(entity.x - entity.home.x, entity.y - entity.home.y) > 22) {
          entity.target = null;
          entity.order = { kind: 'move' };
          this.go(entity, entity.home);
          return;
        }
        entity.repath -= seconds;
        if (entity.repath <= 0 || !entity.path) {
          entity.repath = 0.8 + Math.random() * 0.5;
          // En diagonal, la casilla de al lado del edificio queda más cerca que el edificio: si se para sin llegar, se acerca un poco más.
          const reach = Math.max(0, reachOf(entity) - 1.2 - 2 * (entity.stuck || 0));
          this.go(entity, target.unit ? { x: Math.round(target.x), y: Math.round(target.y) } : this.approach(entity, target), reach);
          if (!entity.path?.length) { entity.stuck = (entity.stuck || 0) + 1; if (entity.stuck > 4) { entity.target = null; entity.order = null; entity.stuck = 0; } }
          else entity.stuck = 0;
        }
      }
    }
    if (entity.path?.length) {
      this.step(entity, seconds, now);
      return;
    }
    const { order } = entity;
    if (order && (order.kind === 'harvest' || order.kind === 'enter')) { this.labour(entity, order, seconds, now); return; }
    if (entity.path) {
      entity.path = null;
      if (order?.kind === 'move') { entity.order = null; entity.home = { x: entity.x, y: entity.y }; }
      this.handlers.arrived?.(entity);
    }
    if (entity.target) return;
    animate(entity, ANIM.IDLE, now);
    // En reposo miran de vez en cuando a otro lado (4 % cada 61 fotogramas, como en el original).
    if (Math.random() < 0.04 * seconds * LOGIC_FPS / 61) this.glance(entity);
  }

  glance(entity) {
    const dx = Math.round(Math.random() * 2) - 1;
    const dy = Math.round(Math.random() * 2) - 1;
    if (dx || dy) face(entity, dx, dy);
  }

  // Píxeles por fotograma de cada unidad; los aldeanos dependen del ayuntamiento y el gimnasio.
  speed(entity) {
    return Math.max(1, (isWorker(entity) && entity.side === 0 && this.handlers.workerSpeed?.()) || entity.item.velocity) * (entity.fast || 1) * motion.pace;
  }

  // Como en el original, la velocidad se mide en la pantalla y sobre el eje que más avanza.
  step(entity, seconds, now) {
    let left = seconds;
    while (left > 0 && entity.path?.length) left = this.advance(entity, left, now);
  }

  advance(entity, seconds, now) {
    const { world } = this;
    const next = entity.path[0];
    const cell = world.solid[next.y * world.size + next.x];
    if (cell === 2 && (entity.side === 0 || this.siege) && !entity.item.flying) {
      // Una muralla enemiga cierra el paso: se derriba y se sigue.
      // Puede compartir casilla con un árbol, que no se toca.
      const wall = world.entities.find(other => !other.unit && !other.dead && other.side !== entity.side && other.breakable && next.x <= other.x && next.x > other.x - other.width
        && next.y <= other.y && next.y > other.y - other.height);
      if (wall && canFight(entity)) {
        entity.resume = entity.target || entity.goal;
        entity.target = wall;
        entity.path = null;
        return 0;
      }
    }
    if (cell === 1 && !entity.item.flying && !(Math.round(entity.x) === next.x && Math.round(entity.y) === next.y)) {
      // Alguien construyó en medio del camino.
      if (entity.goal) this.go(entity, entity.goal); else entity.path = null;
      if (entity.path?.[0] && world.solid[entity.path[0].y * world.size + entity.path[0].x] === 1) entity.path = null;
      return 0;
    }
    const dx = next.x - entity.x;
    const dy = next.y - entity.y;
    const time = Math.max(TILE_X * Math.abs(dx - dy), TILE_Y * Math.abs(dx + dy)) / (this.speed(entity) * LOGIC_FPS);
    if (time > 0.001) face(entity, dx, dy);
    animate(entity, ANIM.WALK, now);
    if (seconds < time) {
      entity.x += dx * seconds / time;
      entity.y += dy * seconds / time;
      return 0;
    }
    entity.x = next.x;
    entity.y = next.y;
    entity.path.shift();
    return seconds - time;
  }

  labour(entity, order, seconds, now) {
    const { target } = order;
    if (target.dead) { this.stop(entity); this.handlers.idle?.(entity, order); return; }
    if (entity.distanceTo(target) > 1.6) {
      // No hay forma de llegar.
      this.stop(entity);
      this.handlers.unreachable?.(entity, target);
      return;
    }
    if (order.kind === 'enter') {
      this.stop(entity);
      this.handlers.enter?.(entity, target);
      return;
    }
    face(entity, target.x - (target.width - 1) / 2 - entity.x, target.y - (target.height - 1) / 2 - entity.y);
    animate(entity, ANIM.HARVEST, now);
    if (Math.floor(now / 0.7) !== Math.floor((now + seconds) / 0.7)) this.handlers.chop?.(entity, target);
    order.since += seconds * (this.handlers.workPace?.(target) || 1);
    if (order.since >= 3.2 && !order.sent) {
      order.sent = true;
      this.handlers.harvest?.(entity, target);
    }
  }

  shoot(entity, now) {
    const { target } = entity;
    if (target.dead || (!entity.unit && entity.distanceTo(target) > reachOf(entity) + 0.5)) { entity.target = null; return; }
    if (KAMIKAZES.has(entity.id)) { this.explode(entity, now); return; }
    if (entity.unit) {
      const centre = target.unit ? target : { x: target.x - (target.width - 1) / 2, y: target.y - (target.height - 1) / 2 };
      face(entity, centre.x - entity.x, centre.y - entity.y);
      animate(entity, ANIM.ATTACK, now);
    }
    if (entity.cooldown > 0) return;
    entity.cooldown = Math.max(0.25, (entity.item.attack_interval || 35) / LOGIC_FPS / (!entity.unit && this.covered(entity, ENHANCER) ? 2 : 1));
    const hit = () => this.damage(target, entity);
    strike(this.world, entity, target, now, hit, { tall: this.handlers.tall, pause: entity.cooldown, plain: this.handlers.plain?.() });
    this.handlers.attack?.(entity);
  }

  // Un edificio recibe el golpe por cada casilla suya que alcanza la explosión, como en el original.
  explode(entity, now) {
    const [x, y] = [Math.round(entity.x), Math.round(entity.y)];
    const overlap = (end, size, at) => Math.max(0, Math.min(end, at + EXPLOSION) - Math.max(end - size + 1, at - EXPLOSION) + 1);
    explosion(this.world, entity, now, this.handlers.plain?.());
    this.handlers.attack?.(entity);
    for (const other of [...this.world.entities]) {
      if (other.dead || other.side === 2 || other.side === entity.side || (!this.battle && !other.unit)) continue;
      const cells = other.unit ? overlap(Math.round(other.x), 1, x) * overlap(Math.round(other.y), 1, y) : overlap(other.x, other.width, x) * overlap(other.y, other.height, y);
      if (cells) this.damage(other, entity, KAMIKAZES.get(entity.id) * cells);
    }
    this.kill(entity);
  }

  damage(target, source, power = source.item.attack) {
    if (target.dead || this.over) return;
    const critical = Math.random() < 0.08;
    const base = power * (source.big || 1) * (0.85 + Math.random() * 0.3) * (critical ? 1.6 : 1);
    const shelter = (target.shield || 1) * (this.domes.length && this.covered(target, SHELTER) ? 0.5 : 1);
    const amount = Math.max(1, Math.round((base - (target.item.defense || 0)) * shelter));
    if (critical) this.world.effects.push(new Floating(target.x, target.y, `${amount}!`, '#ffd23f', this.now));
    this.handlers.hurt?.(target, source);
    if (this.strike(target, amount)) return;
    // Quien recibe un golpe sin tener objetivo se defiende. El enemigo que pega a algo indefenso, como la reliquia, se vuelve contra quien le hiere.
    const free = !target.target || (target.side === 1 && !target.boss && !canFight(target.target));
    if (target.unit && free && canFight(target) && !isWorker(target) && (this.siege || !KAMIKAZES.has(target.id)) && target.order?.kind !== 'move') { target.target = source; target.repath = 0; }
  }

  // Quita vida y devuelve si ha sido el golpe final.
  strike(target, amount) {
    if (target.dead || this.over) return target.dead;
    target.hp -= amount;
    target.hurtAt = this.now;
    if (target.hp <= 0) this.kill(target);
    return target.dead;
  }

  kill(entity) {
    entity.dead = true;
    entity.hp = 0;
    entity.path = null;
    if (entity.unit) {
      entity.anim = ANIM.DIE;
      entity.animAt = this.now;
      entity.left = dyingTime(entity) + 0.8;
    } else {
      this.world.effects.push(new Collapse(entity, this.now));
      this.world.remove(entity);
    }
    this.handlers.killed?.(entity);
  }

  // En el propio imperio nadie se pierde: la unidad queda tendida y luego se levanta.
  knockOut(entity) {
    entity.recovers = true;
    entity.left = 12;
  }

  // Al levantarse, el aldeano vuelve al trabajo que tenía. Como no sabe defenderse, tiene un respiro para alejarse:
  // si no, el mismo troll lo tumbaría otra vez al instante, sin fin.
  revive(entity) {
    const { order } = entity;
    Object.assign(entity, { recovers: false, dead: false, hp: entity.maxHp * 0.5, anim: ANIM.IDLE, target: null, order: null, resume: null, path: null });
    if (isWorker(entity)) entity.spared = this.now + 5;
    if (order?.kind === 'harvest' || order?.kind === 'enter') this.work(entity, order.target, order.kind);
  }

  // Curación lenta de las tropas en reposo dentro del imperio.
  rest(seconds) {
    for (const entity of this.world.entities) {
      if (entity.unit && !entity.dead && entity.hp < entity.maxHp && !entity.target && this.now - (entity.hurtAt || 0) > 6) {
        entity.hp = Math.min(entity.maxHp, entity.hp + entity.maxHp * 0.04 * seconds);
      }
    }
  }
}

class Collapse {
  constructor(entity, now) {
    const point = toWorld(entity.x, entity.y);
    this.x = point.x;
    this.y = point.y - TILE_Y * entity.height;
    this.now = now;
    this.puffs = Array.from({ length: 10 + entity.width * 4 }, () => ({
      x: (Math.random() - 0.5) * TILE_X * entity.width * 1.6, y: (Math.random() - 0.5) * TILE_Y * entity.height * 1.6,
      size: 14 + Math.random() * 22, delay: Math.random() * 0.35 }));
  }

  done(now) { return now - this.now > 1.2; }

  draw(g, now) {
    for (const puff of this.puffs) {
      const t = (now - this.now - puff.delay) / 0.8;
      if (t < 0 || t > 1) continue;
      g.globalAlpha = 0.6 * (1 - t);
      g.fillStyle = '#d8c9ad';
      g.beginPath();
      g.arc(this.x + puff.x, this.y + puff.y - t * 40, puff.size * (0.6 + t), 0, Math.PI * 2);
      g.fill();
    }
    g.globalAlpha = 1;
  }
}

// ------------------------------------------------------------------ batallas

// Una escaramuza: el escenario viene del servidor, que también valida el resultado.
const RELIC = 1253;
const BOSS_PACE = 2;
const isHall = entity => entity.item.subcat_functional === 135;

export class Battle {
  constructor(setup, catalog, worldClass) {
    this.setup = setup;
    this.kills = {};
    this.lost = [];
    const wanted = new Set(setup.enemies.map(row => row.join()));
    const friends = new Set((setup.friends || []).map(row => row.join()));
    const relic = setup.goal === 'relic';
    const sideOf = (row, item) => {
      const key = row.slice(0, 3).join();
      if (wanted.has(key)) return 1;
      if (relic) return row[0] === RELIC ? 0 : 2;
      if (item.type === 'u') return friends.has(key) ? 0 : 2;
      return ['h', 't', 'e'].includes(item.race) && item.life > 5 && ![4, 6].includes(item.category_id) ? 1 : 2;
    };
    this.world = new worldClass({
      items: setup.items.map(row => [...row]), columns: setup.columns, tiles: setup.tiles, expansions: null,
      skin: setup.terrain - 1000, catalog, sideOf,
    });
    for (const entity of this.world.entities) {
      entity.wanted = wanted.has(entity.row.slice(0, 3).join());
      entity.keep = (entity.wanted || (relic && entity.side === 0)) && !entity.unit;
      entity.breakable = entity.side === 1 && !entity.unit;
      // Los jefes y las islas de dos y tres estrellas traen su propia vida y ataque.
      const power = entity.wanted && setup.power?.[entity.id];
      if (power) {
        [entity.maxHp] = power;
        entity.hp = entity.maxHp;
        entity.item = { ...entity.item, life: power[0], attack: power[1] };
      }
    }
    this.relic = relic ? this.world.entities.find(entity => entity.id === RELIC) : null;
    this.waves = [...(setup.waves || [])];
    this.total = this.waves.length;
    this.next = this.total ? 6 : 0; // Segundos hasta la primera oleada.
    this.hold = setup.hold || 0; // Lo que hay que aguantar: los 5 minutos del primer premio original.
    this.time = 0;
    this.enemies = this.world.entities.filter(entity => entity.wanted);
    this.world.rebuild();
    const [sx, sy] = setup.spawn;
    const taken = new Set();
    this.squad = setup.units.map(row => {
      const cell = this.world.nearestFree(sx, sy, taken) || { x: sx, y: sy };
      taken.add(cell.y * this.world.size + cell.x);
      const entity = this.world.add([row[0], cell.x, cell.y, 0, 0, 0, [], {}]);
      entity.side = 0;
      entity.origin = row;
      return entity;
    });
    this.simulation = new Simulation(this.world, { killed: entity => this.killed(entity) }, { battle: true });
    this.simulation.siege = relic; // En la supervivencia también los enemigos echan abajo las murallas.
    this.finished = false;
  }

  // Lo que falta para ganar: en los imperios basta con el ayuntamiento, como en el original.
  get left() {
    const standing = this.enemies.filter(entity => !entity.dead);
    if (this.setup.goal === 'hall') return this.enemies.some(entity => entity.dead && isHall(entity)) ? 0 : 1;
    return standing.length + this.waves.reduce((sum, [, troops]) => sum + troops.length, 0);
  }

  // El ayuntamiento que hay que derribar: el más dañado, si hubiera varios.
  get hall() {
    return this.enemies.filter(entity => !entity.dead && isHall(entity)).sort((one, other) => one.hp / one.maxHp - other.hp / other.maxHp)[0];
  }

  // Oleadas de la supervivencia: llegan por tiempo o en cuanto no queda nadie, y van a por la reliquia.
  update(seconds) {
    if (!this.relic || this.finished) return;
    this.time += seconds;
    if (this.hold && this.time >= this.hold) {
      this.finished = true;
      this.held = true;
      this.simulation.over = true;
      this.onEnd?.(true);
      return;
    }
    this.next -= seconds;
    const standing = this.enemies.filter(entity => !entity.dead);
    if (this.waves.length && (this.next <= 0 || (!standing.length && this.waves.length < this.total))) {
      const [pause, troops] = this.waves.shift();
      this.next = pause;
      const taken = new Set();
      for (const [id, x, y] of troops) {
        const cell = this.world.nearestFree(x, y, taken) || { x, y };
        taken.add(cell.y * this.world.size + cell.x);
        const entity = this.world.add([id, cell.x, cell.y, 0, 0, 0, [], {}]);
        entity.side = 1;
        entity.wanted = true;
        // Los jefes de la supervivencia avanzan despacio y nada los aparta de la reliquia.
        if (troops.length === 1) Object.assign(entity, { boss: true, item: { ...entity.item, velocity: BOSS_PACE } });
        this.enemies.push(entity);
        standing.push(entity);
      }
      this.onWave?.(this.total - this.waves.length, this.total);
    }
    if (!this.relic.dead) this.simulation.attack(standing.filter(entity => !entity.target && !entity.path?.length), this.relic);
  }
  get alive() { return this.squad.filter(entity => !entity.dead); }

  killed(entity) {
    if (entity.origin) this.lost.push(entity.origin);
    else if (entity.wanted && !this.relic?.dead) this.kills[entity.id] = (this.kills[entity.id] || 0) + 1;
    this.onChange?.(entity);
    const lost = this.relic ? this.relic.dead : !this.alive.length;
    if (!this.finished && (!this.left || lost)) {
      this.finished = true;
      this.simulation.over = true;
      this.onEnd?.(!lost);
    }
  }

  result() { return { token: this.setup.token, kills: this.kills, lost: this.lost, ...(this.held && { held: true }) }; }
}
