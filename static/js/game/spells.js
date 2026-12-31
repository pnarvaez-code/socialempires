// Hechizos de batalla, con los daños y duraciones del juego original.
import { ANIM, sprite } from '../engine/assets.js';
import { toWorld } from '../engine/world.js';

export const spellLevel = uses => (uses >= 50 ? 3 : uses >= 25 ? 2 : 1);
const BOSS = new Set([84, 85]);
const HALL = 135; // Los ayuntamientos y jefes no se pueden tragar, congelar ni envenenar.
const DRAGONS = [853, 875];

// Animación suelta del atlas de un hechizo; cada estado es un fotograma.
class Clip {
  constructor(image, x, y, now, { seconds = 0, scale = 1 } = {}) {
    Object.assign(this, { ...toWorld(x, y), entry: sprite(`/assets/html5/sprites/${image}`), now, seconds, scale });
  }

  done(now) { return now - this.now > (this.seconds || (this.entry.ready ? this.entry.meta.states.length / this.entry.meta.fps : 4)); }

  draw(g, now) {
    if (!this.entry.ready || now < this.now) return;
    this.entry.used = now;
    const { states, frames, fps } = this.entry.meta;
    const tick = Math.floor((now - this.now) * fps);
    const state = states[this.seconds ? Math.min(tick, Math.round(states.length * 0.8)) : Math.min(tick, states.length - 1)];
    const frame = frames[state.f[tick % state.f.length]];
    if (!frame) return;
    const [sx, sy, w, h, ox, oy] = frame;
    const size = this.scale;
    g.drawImage(this.entry.image, sx, sy, w, h, this.x + ox * size, this.y + oy * size, w / this.entry.scale * size, h / this.entry.scale * size);
  }
}

// Aro de color bajo la unidad mientras le dura el efecto.
class Aura {
  constructor(entity, key, color) { Object.assign(this, { entity, key, color, value: entity[key] }); }
  done() { return this.entity.dead || !this.entity[this.key]; }
  draw(g) {
    const { x, y } = toWorld(this.entity.x, this.entity.y);
    g.globalAlpha = 0.45;
    g.fillStyle = this.color;
    g.beginPath();
    g.ellipse(x, y, 34, 17, 0, 0, Math.PI * 2);
    g.fill();
    g.globalAlpha = 1;
  }
}

// Marca temporal; si se repite el hechizo, cuenta desde el último.
function charm(simulation, entity, key, value, seconds, color, end = null) {
  const fresh = !entity[key];
  const token = {};
  entity[key] = value;
  (entity.charms ??= {})[key] = token;
  if (fresh && color) simulation.world.effects.push(new Aura(entity, key, color));
  simulation.later(seconds, () => {
    if (entity.charms[key] !== token) return;
    entity[key] = 0;
    end?.();
  });
}

export function castSpell(simulation, spell, level, x, y) {
  const { world, now } = simulation;
  const area = spell.area[level - 1];
  const reach = area / 2 + 0.7;
  const by = values => values[level - 1];
  const inside = (side, units = false) => world.entities.filter(entity => !entity.dead && entity.side === side && (entity.unit || !units)
    && (entity.unit ? Math.hypot(entity.x - x, entity.y - y) : entity.distanceTo.call({ x, y }, entity)) <= reach);
  const weak = entity => !BOSS.has(entity.item.subcat_functional) && !(entity.keep && entity.item.subcat_functional === HALL);
  const clip = (px, py, wait = 0, options = {}) => world.effects.push(new Clip(spell.img, px, py, now + wait, options));
  // Lluvia: varios impactos repartidos por la zona.
  const rain = (drops, spread, hit) => {
    for (let index = 0; index < drops; index += 1) {
      const angle = Math.random() * Math.PI * 2;
      const far = Math.sqrt(Math.random()) * reach;
      clip(x + Math.cos(angle) * far, y + Math.sin(angle) * far, index / drops * spread);
    }
    simulation.later(0.4 + spread / 2, hit);
  };
  const summon = (id, life, seconds) => {
    clip(x, y);
    simulation.later(1.2, () => {
      const cell = world.nearestFree(x, y) || { x, y };
      const unit = world.add([id, cell.x, cell.y, 0, 0, 0, [], {}]);
      if (!unit) return;
      Object.assign(unit, { side: 0, summoned: true, bornAt: simulation.now });
      if (life) Object.assign(unit, { hp: life, maxHp: life });
      if (seconds) simulation.later(seconds, () => { if (!unit.dead) { Object.assign(unit, { dead: true, anim: ANIM.IDLE, left: 0.6 }); } });
    });
  };

  switch (spell.id) {
    case 2: // Caos de fuego
      rain(4 + level * 4, 1.4, () => inside(1).forEach(entity => simulation.strike(entity, by([300, 450, 600]) * (entity.unit ? 1 : 0.5))));
      break;
    case 3: // Granizo definitivo: aturde a las unidades y machaca edificios
      rain(6 + level * 5, 2, () => inside(1).forEach(entity => {
        if (!simulation.strike(entity, by([800, 1000, 1500]) * (entity.unit ? 0.1 : 1)) && entity.unit) charm(simulation, entity, 'frozen', 1, 2, null);
      }));
      break;
    case 4: // Congelación mortal
      rain(3 + level * 3, 0.8, () => inside(1).filter(weak).forEach(entity => {
        if (!simulation.strike(entity, by([50, 60, 70]))) charm(simulation, entity, 'frozen', 1, by([15, 20, 30]), '#7fe3ff');
      }));
      break;
    case 5: // Lluvia sagrada
      rain(8 + level * 6, 1.2, () => inside(0, true).forEach(unit => {
        const heal = amount => { if (!unit.dead) unit.hp = Math.min(unit.maxHp, unit.hp + amount); };
        heal(100);
        for (let second = 1; second <= by([0, 5, 10]); second += 1) simulation.later(second, () => heal(20));
      }));
      break;
    case 6: summon(630, by([4000, 5000, 7000])); break;
    case 10: summon(631, by([4000, 5000, 7000])); break;
    case 12: summon(DRAGONS[Math.floor(Math.random() * DRAGONS.length)], 0, by([30, 60, 0])); break;
    case 7: // Abismo infernal
      clip(x, y, 0, { scale: (level * 2 + 3) / 5 });
      simulation.later(0.6, () => inside(1).filter(weak).forEach(entity => simulation.kill(entity)));
      break;
    case 8: // Marea venenosa
      rain(5 + level * 3, 0.8, () => inside(1, true).filter(weak).forEach(unit => {
        const seconds = by([5, 7, 10]);
        charm(simulation, unit, 'poisoned', 1, seconds, '#d63fe0');
        for (let second = 1; second <= seconds; second += 1) simulation.later(second, () => simulation.strike(unit, by([15, 20, 25])));
      }));
      break;
    case 9: { // Escudo de éter: protege la zona, no a quien estaba al lanzarlo
      const seconds = by([20, 30, 40]);
      clip(x, y, 0, { seconds, scale: area / 5 });
      for (let second = 0; second < seconds; second += 1) simulation.later(second, () => inside(0, true).forEach(unit => charm(simulation, unit, 'shield', by([0.7, 0.55, 0.4]), 1.2, null)));
      break;
    }
    case 11: // Era de colosos
      inside(0, true).forEach(unit => {
        clip(unit.x, unit.y);
        unit.scale = 1.45;
        charm(simulation, unit, 'big', 1.6, by([30, 45, 60]), null, () => { unit.scale = 1; });
      });
      break;
    case 14: clip(x, y); inside(0, true).forEach(unit => charm(simulation, unit, 'fast', 2, by([15, 30, 45]), '#ffffff')); break;
    case 15: clip(x, y); inside(0, true).forEach(unit => charm(simulation, unit, 'far', 2, by([15, 30, 45]), '#ffd23f')); break;
    case 16: { // Agujero negro
      const seconds = by([15, 20, 30]);
      clip(x, y, 0, { seconds, scale: area / 5 });
      for (let second = 1; second <= seconds; second += 1) simulation.later(second, () => inside(1).forEach(entity => simulation.strike(entity, 30)));
      break;
    }
    default: return false;
  }
  return true;
}
