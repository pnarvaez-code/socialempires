// Los ataques a la vista: proyectiles, rayos, estallidos y golpes de espada. El daño lo decide combat.js.
import { toWorld } from '../engine/world.js';
import { blastTime, drawBeam, drawBlast, drawShot, sheet, sheetMeta, styleOf } from '../engine/fx.js';

const MANY = 70; // Con tantos efectos a la vez se dejan de añadir estelas y estallidos.
const TINTS = {
  fire: '#ff9a2e', lava: '#ff6a1e', ice: '#bff2ff', water: '#5cc8ff', electric: '#9fd8ff', poison: '#7be03a', plant: '#8ed04a',
  dark: '#b06bff', light: '#ffe98a', wind: '#e6f6ff', earth: '#e2c79a', claw: '#ffffff', ball: '#ffffff', blade: '#ffffff',
};
// A qué altura sale el disparo y dónde da, según lo alto que sea cada uno.
const mouth = (entity, tall) => (entity.unit ? Math.max(34, Math.min(tall * 0.62, 210)) : 110);
const chest = (entity, tall) => (entity.unit ? Math.max(28, Math.min(tall * 0.42, 120)) : 45);

function ends(from, to, tallness) {
  const start = toWorld(from.x, from.y);
  const end = toWorld(to.x, to.y);
  const tall = tallness?.(from) ?? 74;
  const side = Math.sign(end.x - start.x) * (from.unit ? Math.min(60, tall * 0.28) : 0);
  return { x0: start.x + side, y0: start.y - mouth(from, tall), x1: end.x, y1: end.y - chest(to, tallness?.(to) ?? 74), ground: end.y };
}

export class Projectile {
  constructor(from, to, item, now, onHit, options = {}) {
    const style = styleOf(item.id);
    Object.assign(this, ends(from, to, options.tall), { now, onHit, style, world: options.world, name: options.name });
    if (this.name) sheet(this.name);
    const distance = Math.hypot(this.x1 - this.x0, this.y1 - this.y0);
    this.heavy = item.groups.includes('siege') || style?.e === 'cannon' || style?.e === 'earth';
    this.magic = !this.heavy && item.type === 'u' && item.attack_range >= 8;
    this.time = Math.max(0.12, distance / (this.heavy ? 520 : 800));
    this.arc = this.heavy ? distance * 0.35 : distance * 0.1;
    this.puffed = now;
  }

  point(t) {
    return { x: this.x0 + (this.x1 - this.x0) * t, y: this.y0 + (this.y1 - this.y0) * t - Math.sin(t * Math.PI) * this.arc };
  }

  done(now) { return now - this.now >= this.time; }

  draw(g, now) {
    const t = Math.min(1, (now - this.now) / this.time);
    const at = this.point(t);
    const before = this.point(Math.max(0, t - 0.06));
    const after = this.point(t + 0.06);
    const angle = Math.atan2(after.y - before.y, after.x - before.x);
    const image = this.name && sheet(this.name);
    if (image) {
      drawShot(g, image, at.x, at.y, angle, now - this.now);
      const { effects } = this.world ?? {};
      if (this.style.t && effects && now - this.puffed > 0.035 && effects.length < MANY) {
        this.puffed = now;
        effects.push(new Puff(this.style.t, before.x, before.y, now));
      }
      return;
    }
    // Mientras se descarga el dibujo.
    if (this.heavy || this.magic) {
      g.beginPath();
      g.arc(at.x, at.y, this.heavy ? 9 : 7, 0, Math.PI * 2);
      g.fillStyle = this.heavy ? '#4a4540' : '#8fe3ff';
      g.strokeStyle = this.heavy ? '#241f1b' : '#ffffff';
      g.lineWidth = 2;
      g.fill();
      g.stroke();
      return;
    }
    g.strokeStyle = '#5b3414';
    g.lineWidth = 3;
    g.beginPath();
    g.moveTo(at.x - Math.cos(angle) * 24, at.y - Math.sin(angle) * 24);
    g.lineTo(at.x, at.y);
    g.stroke();
  }
}

// El daño llega enseguida y el rayo sigue un momento más, pegado a los dos.
export class Beam {
  constructor(from, to, now, name, lasts, tall) {
    Object.assign(this, { from, to, now, name, lasts, tall });
    this.ends = ends(from, to, tall);
    sheet(name);
  }

  done(now) { return now - this.now >= this.lasts; }

  draw(g, now) {
    const image = sheet(this.name);
    if (!image) return;
    if (!this.from.dead && !this.to.dead) this.ends = ends(this.from, this.to, this.tall);
    const { x0, y0, x1, y1 } = this.ends;
    drawBeam(g, image, { x: x0, y: y0 }, { x: x1, y: y1 }, now - this.now, this.lasts - (now - this.now));
  }
}

class Puff {
  constructor(name, x, y, now) { Object.assign(this, { name, x, y, now }); }

  done(now) { return now - this.now >= 0.45; }

  draw(g, now) {
    const image = sheet(this.name);
    const t = Math.max(0, now - this.now) / 0.45;
    if (!image || t >= 1) return;
    g.globalAlpha = 1 - t;
    drawBlast(g, image, this.x, this.y - t * 8, 0.7 + t * 0.9, 0);
    g.globalAlpha = 1;
  }
}

export class Blast {
  constructor(name, x, y, size, now) { Object.assign(this, { name, x, y, size, now, lasts: blastTime(name) }); sheet(name); }

  done(now) { return now - this.now >= this.lasts; }

  draw(g, now) {
    const image = sheet(this.name);
    if (image) drawBlast(g, image, this.x, this.y, this.size, now - this.now);
  }
}

// Golpe cuerpo a cuerpo: la estela del arma, los zarpazos o la onda del mazazo.
export class Strike {
  constructor(from, to, style, now, tall) {
    const at = ends(from, to, tall);
    const size = Math.max(0.8, Math.min(2.6, (tall?.(from) ?? 74) / 80));
    Object.assign(this, { now, size, weapon: style?.w ?? 'slash', tint: TINTS[style?.e] ?? '#ffffff' });
    this.angle = Math.atan2(at.y1 - at.y0, at.x1 - at.x0);
    this.x = at.x1 - Math.cos(this.angle) * 10;
    this.y = at.y1;
    this.flip = Math.random() < 0.5 ? -1 : 1;
  }

  done(now) { return now - this.now >= 0.24; }

  draw(g, now) {
    const t = Math.max(0, Math.min(1, (now - this.now) / 0.24));
    g.save();
    g.translate(this.x, this.y);
    g.rotate(this.angle);
    g.scale(this.size, this.size * this.flip);
    g.globalAlpha = (1 - t) ** 0.7;
    g.fillStyle = this.tint;
    g.strokeStyle = this.tint;
    if (this.weapon === 'slash') {
      const sweep = -1.5 + Math.min(1, t * 2.2) * 2.7;
      g.beginPath();
      g.arc(-16, 0, 34, -1.5, sweep);
      g.arc(-22, 0, 32, sweep, -1.5, true);
      g.fill();
    } else if (this.weapon === 'claw') {
      g.beginPath();
      for (const lane of [-11, 0, 11]) {
        const reach = Math.min(1, t * 2.4) * 40 - 20;
        g.moveTo(lane - 8, -20);
        g.quadraticCurveTo(lane + 7, (reach - 20) / 2, lane - 4, reach);
        g.quadraticCurveTo(lane + 2, (reach - 20) / 2, lane - 8, -20);
      }
      g.fill();
    } else if (this.weapon === 'thrust') {
      const reach = Math.min(1, t * 2.6) * 46;
      g.beginPath();
      g.moveTo(reach - 34, 0);
      g.lineTo(reach - 62, -5);
      g.lineTo(reach - 62, 5);
      g.fill();
      g.fillRect(reach - 62, -1, 24, 2);
    } else {
      g.lineWidth = 5 * (1 - t) + 1;
      g.beginPath();
      g.ellipse(0, 0, 10 + t * 26, 7 + t * 17, 0, 0, Math.PI * 2);
      for (let ray = 0; ray < 6; ray += 1) {
        const turn = ray * 1.047 + 0.4;
        g.moveTo(Math.cos(turn) * (12 + t * 14), Math.sin(turn) * (9 + t * 10));
        g.lineTo(Math.cos(turn) * (20 + t * 28), Math.sin(turn) * (15 + t * 20));
      }
      g.stroke();
    }
    g.restore();
  }
}

// La explosión de un kamikaze, a ras de suelo.
export function explosion(world, from, now, plain = false) {
  const style = styleOf(from.item.id);
  if (!style?.b || plain || world.effects.length >= MANY) return;
  const { x, y } = toWorld(from.x, from.y);
  world.effects.push(new Blast(style.b, x, y, style.k, now));
}

// Lanza el ataque que le toca a `from`: lo añade al mundo y llama a `hit` cuando llega.
export function strike(world, from, to, now, hit, { tall, pause = 1, plain = false } = {}) {
  const { item } = from;
  const style = styleOf(item.id);
  const busy = () => plain || world.effects.length >= MANY;
  const land = (x, y, ground, when) => {
    hit();
    if (!style?.b || busy()) return;
    const crater = style.b.startsWith('b.earth');
    world.effects.push(new Blast(style.b, x, crater ? ground : y, style.k, when));
  };
  const close = style ? Boolean(style.w) : item.attack_range <= 1;
  if (close) {
    if (!busy()) world.effects.push(new Strike(from, to, style, now, tall));
    hit();
    return;
  }
  from.volley = (from.volley ?? -1) + 1; // Quien tenía varios proyectiles los va alternando.
  const name = style?.f[from.volley % style.f.length];
  if (sheetMeta(name)?.beam) {
    const beam = new Beam(from, to, now, name, Math.max(0.3, Math.min(style.d ?? 0.5, pause * 0.8, 0.9)), tall);
    world.effects.push(beam, { done: later => later - now >= 0.14, draw() {}, onHit: when => land(beam.ends.x1, beam.ends.y1, beam.ends.ground, when) });
    return;
  }
  const shot = new Projectile(from, to, item, now, when => land(shot.x1, shot.y1, shot.ground, when), { name, tall, world: plain ? null : world });
  world.effects.push(shot);
}
