// Motor: bucle, dibujo en Canvas 2D y selección. No sabe de reglas ni de red.
import { tr } from '../core/i18n.js';
import { ANIM, art, detail, frameOf, picture, foresee, settling, sprite, tick, unitState } from './assets.js';
import { Camera } from './camera.js';
import { Input } from './input.js';
import { Particles } from './particles.js';
import { baked, between, calmList, canBake, drawPuppet, listOf, pieces } from './puppet.js';
import { Sky } from './sky.js';
import { BIG, Entity, TILE_X, TILE_Y, toTile, toWorld } from './world.js';

export const LAND = [['terreno', '#76c138'], ['terrenodesierto', '#f4cf6a'], ['terrenohielo', '#eef9fc'], ['terrenomar2', '#1dc2f3'],
  ['terrenomineral', '#983f18'], ['terrenoselva', '#3e8f09'], ['terrenonubes', '#ecf2f9']];
const GOLD = '#ffd84a';
const RED = '#ff3b2e';
// Los aros de 2011 (PeanaMC): amarillo lo tuyo, rojo el enemigo y plateado lo demás.
const RINGS = { own: ['#fedf00', '#e4a800'], foe: ['#fe2900', '#bb0f00'], other: ['#f2f2f2', '#b5b5b5'] };
const MARKED = 8;
const SEA = '#1d6f93';
const ICE = 2;
// Dragones adultos, dioses y titanes: su tamaño en pantalla se puede elegir.
const GIANT = /\b(dragon|god|colossus)\b/;
export const GIANT_SIZE = { small: 0.7, original: 1, large: 1.35 };
const PIECES = 2600; // Piezas de marionetas por fotograma; el resto, con poses guardadas.
const BAKE_TIME = 4; // Milisegundos por fotograma para montar poses: en equipos justos se mueven algo menos, pero el juego va fluido.
const BAKES = 4; // Poses que se montan como mucho en cada fotograma.
// Puntos del lienzo por punto de pantalla. Ultra dibuja al doble aunque la pantalla no lo pida y el navegador lo reduce.
const COARSE = Boolean(globalThis.matchMedia?.('(pointer: coarse)').matches);
const THRIFTY = COARSE || Boolean(globalThis.navigator?.connection?.saveData); // No gasta datos por adelantado.
const PIXELS = COARSE ? 5e6 : 8.4e6; // Hasta 4K; un iPhone no admite lienzos mucho mayores.
const FONT = '"Eras Bold", "Arial Rounded", system-ui, sans-serif';

// En algunos edificios los fotogramas no son una animación sino variantes:
// árboles según el bioma, ranchos según sus ocupantes, minas terminadas o en obras.
const SOLDIER = [52, 74];
const AROUND = [0, 0.3, 1].flatMap(far => (far ? [[far, 0], [-far, 0], [0, far], [0, -far]] : [[0, 0]]));
const GREAT = 150; // Desde esta altura se mira el dibujo, no un recuadro.

function staticFrame(image, stateIndex, entity, skin) {
  const state = image.meta.states[stateIndex];
  const count = state.f.length;
  const { img } = entity.item;
  let index = 0;
  if (/^arbol[123]$/.test(img)) index = skin;
  else if (/^rancho/.test(img)) index = Math.min(count - 1, entity.row[6]?.length || 0);
  else if (count !== 2 && !/^(powergem|huevogrande2?|portonhielo)$/.test(img)) return null;
  const frame = state.f[index] >= 0 ? state.f[index] : state.f[0];
  return { box: state.b, frame: image.meta.frames[frame], index: state.f[index] >= 0 ? index : 0 };
}

// Halo cálido de las ventanas en modo noche, dibujado una sola vez.
function makeGlow() {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const g = canvas.getContext('2d');
  const light = g.createRadialGradient(64, 64, 4, 64, 64, 64);
  light.addColorStop(0, 'rgba(255,190,90,.85)');
  light.addColorStop(0.4, 'rgba(255,160,60,.28)');
  light.addColorStop(1, 'rgba(255,150,50,0)');
  g.fillStyle = light;
  g.fillRect(0, 0, 128, 128);
  return canvas;
}

// La automática recuerda si este equipo mueve bien Ultra. Un «no» se vuelve a probar a la semana: pudo ser un tirón puntual.
const MEMO = 'social-empires-ultra';
const WEEK = 7 * 86400e3;
const remembered = () => {
  try {
    const [answer, at] = (localStorage.getItem(MEMO) || '').split(' ');
    return answer === 'no' && !(Date.now() - at < WEEK) ? null : answer || null;
  } catch { return null; }
};
const remember = value => { try { localStorage.setItem(MEMO, `${value} ${Date.now()}`); } catch { /* Navegación privada: se probará otra vez. */ } };

export class Engine {
  constructor(canvas) {
    this.canvas = canvas;
    this.context = canvas.getContext('2d', { alpha: false });
    this.camera = new Camera();
    this.particles = new Particles();
    this.world = null;
    this.selection = new Set();
    this.ghost = null;
    this.box = null;
    this.hover = null;
    this.haul = null;
    this.night = 0;
    this.sky = new Sky();
    this.lights = true;
    this.giants = 1;
    this.grown = true; // Personajes agrandados para no quedar diminutos junto a los dragones.
    this.stride = 1;
    this.saving = false; // Con poses guardadas en vez de montarlas en cada fotograma.
    this.mode = 'auto';
    this.handlers = {};
    this.visible = [];
    this.stats = { fps: 60, frame: 0 };
    this.fallen = 0; // Escalones que ha bajado la calidad automática.
    this.quality = 1;
    this.extra = remembered() === 'si'; // ¿La automática está en Ultra?
    this.trial = 0; // Segundos fluidos antes de probar Ultra; después, segundos de prueba.
    this.slow = 0;
    this.calm = 0; // Segundos fluidos desde que se bajó la resolución.
    this.retries = 0;
    this.wanted = 0; // Piezas que pedirían todas las marionetas a la vista.
    this.crowded = false;
    this.credit = 0; // Tiempo que queda para montar poses.
    this.glow = makeGlow();
    this.input = new Input(this);
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
    this.last = performance.now();
    this.now = this.last / 1000;
    this.loop = this.loop.bind(this);
    requestAnimationFrame(this.loop);
  }

  // auto se adapta al equipo; las demás se respetan aunque vaya más lento.
  setQuality(mode) {
    if (this.mode === mode) return;
    this.mode = mode;
    this.fallen = 0;
    this.saving = mode === 'low' && canBake;
    this.sky.density = mode === 'low' ? 0.4 : 1;
    this.slow = 0;
    this.resize();
  }
  get level() { return this.quality >= this.sharpness('ultra') - 0.01 ? 'ultra' : this.quality >= this.sharpness('high') - 0.01 ? 'high' : this.quality >= 1 ? 'medium' : 'low'; }

  sharpness(mode) {
    const screen = window.devicePixelRatio || 1; // Cambia al mover la ventana a otra pantalla o con Ctrl +.
    const high = Math.min(screen, 2);
    const wanted = { ultra: Math.min(3, Math.max(2, screen)), high, medium: Math.min(1, high), low: 0.75 }[mode];
    return Math.min(wanted, Math.max(0.75, Math.sqrt(PIXELS / (this.width * this.height))));
  }

  // La automática empieza con la nitidez de la pantalla, sube a Ultra si va sobrada y baja poco a poco si no llega.
  chosen() {
    if (this.mode !== 'auto') return this.sharpness(this.mode);
    return this.extra ? this.sharpness('ultra') : Math.max(0.75, this.sharpness('high') - 0.35 * this.fallen);
  }

  // Con la nieve de Navidad los prados se ven nevados, sin tocar la partida.
  landOf(world) { return world.skin === 0 && this.sky.snow ? ICE : world.skin; }

  // Un manejador por evento: los pone la escena activa y se van con ella.
  bind(handlers) { this.handlers = handlers; }
  emit(name, ...values) { return this.handlers[name]?.(...values); }

  show(world, center, zoom) {
    this.world = world;
    this.selection.clear();
    this.ghost = null;
    this.hover = null;
    this.box = null;
    this.visible.length = 0;
    this.particles.clear();
    this.camera.size = world.size;
    if (zoom) this.camera.zoom = zoom;
    if (center) this.camera.center(center.x, center.y);
    this.emit('select', []);
  }

  hide() {
    this.world = null;
    this.selection.clear();
    this.visible.length = 0;
    this.ghost = null;
  }

  center(tx, ty) { this.camera.center(tx, ty); }
  toScreen(wx, wy) { return this.camera.toScreen(wx, wy); }
  toWorld(sx, sy) { return this.camera.toWorld(sx, sy); }
  tileAt(sx, sy) { const point = this.toWorld(sx, sy); return toTile(point.x, point.y); }

  resize() {
    const { clientWidth, clientHeight } = this.canvas;
    this.width = clientWidth || 1;
    this.height = clientHeight || 1;
    this.camera.width = this.width;
    this.camera.height = this.height;
    this.camera.zoom = Math.max(this.camera.zoom, this.camera.minZoom);
    this.quality = this.chosen();
    this.canvas.width = Math.round(this.width * this.quality);
    this.canvas.height = Math.round(this.height * this.quality);
    if (this.world) this.draw(0); // Cambiar el tamaño borra el lienzo: se repinta ya para que no parpadee.
  }

  // ------------------------------------------------------------------ bucle

  loop(now) {
    requestAnimationFrame(this.loop);
    const elapsed = now - this.last;
    this.last = now;
    this.now = now / 1000;
    if (!this.world) return;
    if (elapsed < 400) {
      this.stats.fps += (1000 / Math.max(1, elapsed) - this.stats.fps) * 0.05;
      // En equipos lentos se baja la resolución antes que la fluidez.
      const loading = elapsed > 21 && settling();
      if (!loading) this.slow = Math.max(0, this.slow + (elapsed > 21 ? Math.min(5, elapsed / 21) : -0.5));
      if (this.mode === 'auto') this.recover(elapsed);
      if (this.mode === 'auto') this.tryUltra(elapsed);
      if (this.mode === 'auto' && this.slow > 80) {
        this.slow = 0;
        // Primero la nitidez extra, luego las poses guardadas y al final la resolución.
        if (this.extra) this.leaveUltra();
        else if (!this.saving && canBake) this.saving = true;
        // Por debajo de la nitidez de la pantalla todo se ve borroso: solo si de verdad va a saltos.
        else if (this.quality > 1.3 || (this.quality > 0.75 && this.stats.fps < 28)) { this.fallen += 1; this.resize(); }
      }
    }
    const seconds = Math.min(elapsed / 1000, 0.1);
    this.input.update(seconds);
    this.camera.update(seconds);
    if (this.world.dirty) this.world.rebuild();
    this.emit('update', seconds, this.now);
    if (!this.world) return;
    this.resolveHover();
    this.night += (this.sky.update(seconds) - this.night) * Math.min(1, seconds * 3);
    this.draw(seconds);
    tick(this.now);
    if (!THRIFTY && this.stats.frame % 6 === 0) foresee(new Set(this.world.entities.filter(entity => entity.item.sprite && !entity.dead).map(entity => entity.item)), this.camera.minZoom * this.quality);
    this.stats.frame += 1;
  }

  // Si bajó la resolución por un mal momento, la recupera tras un rato fluido. Cada intento espera más.
  recover(elapsed) {
    if (!this.fallen || this.retries > 3) return;
    this.calm = elapsed > 21 ? Math.max(0, this.calm - 0.5) : this.calm + elapsed / 1000;
    if (this.calm < 8 * 2 ** this.retries) return;
    this.calm = 0;
    this.slow = 0;
    this.retries += 1;
    this.fallen -= 1;
    this.resize();
  }

  // En móvil no se prueba: gasta batería y la pantalla ya es muy densa.
  tryUltra(elapsed) {
    if (COARSE || this.fallen || this.saving || remembered() || this.sharpness('ultra') <= this.sharpness('high')) return;
    this.trial = elapsed > 21 && !this.extra ? 0 : this.trial + elapsed / 1000;
    // Tirones sueltos también cuentan: más de medio segundo en toda la prueba y el equipo va justo.
    if (this.extra && elapsed > 21) this.late += elapsed;
    if (!this.extra && this.trial > 3) {
      Object.assign(this, { extra: true, trial: 0, slow: 0, late: 0 });
      this.resize();
    } else if (this.extra && (this.slow > 15 || this.late > 500)) this.leaveUltra();
    else if (this.extra && this.trial > 8) remember('si');
  }

  leaveUltra() {
    remember('no');
    Object.assign(this, { extra: false, slow: 0 });
    this.resize();
  }

  resolveHover() {
    const at = this.input.hoverAt;
    if (!at) return;
    if (this.ghost) { this.emit('ghost', this.tileAt(at.x, at.y)); return; }
    this.hover = this.pick(at.x, at.y);
    if (this.input.gesture) return;
    // La espada, el hacha… las decide la escena y las pone la hoja de estilos.
    const aim = (this.hover && this.emit('aim', this.hover)) || '';
    if (this.canvas.dataset.aim !== aim) this.canvas.dataset.aim = aim;
    this.canvas.style.cursor = this.hover && !aim ? 'pointer' : '';
  }

  // ----------------------------------------------------------------- dibujo

  draw(seconds) {
    const { context: g, world, camera, now, quality } = this;
    const zoom = camera.zoom * quality;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.fillStyle = world.tiles ? SEA : this.landOf(world) === ICE ? '#7f97a8' : '#2d5420';
    g.fillRect(0, 0, this.canvas.width, this.canvas.height);
    const matrix = [zoom, 0, 0, zoom, this.canvas.width / 2 - camera.x * zoom, this.canvas.height / 2 - camera.y * zoom];
    this.base = { a: zoom, b: 0, c: 0, d: zoom, e: matrix[4], f: matrix[5] };
    this.pieces = 0;
    g.setTransform(...matrix);
    // Con las copias reducidas nunca se encoge a menos de la mitad: solo al ver el mapa entero hace falta más filtro.
    g.imageSmoothingQuality = zoom < 0.125 ? 'medium' : 'low';
    const from = this.toWorld(0, 0);
    const to = this.toWorld(this.width, this.height);
    this.view = { left: from.x, top: from.y, right: to.x, bottom: to.y };
    this.snowy = this.sky.snow && this.landOf(world) === ICE;
    this.drawLand(g);
    this.cull();

    const { visible, selection } = this;
    this.unveil(seconds);
    // Si entre todos pasan del tope de piezas también se guardan poses, hasta que baje con holgura.
    this.crowded = this.wanted > PIECES * (this.crowded ? 0.7 : 1);
    this.wanted = 0;
    this.credit = Math.min(BAKE_TIME * 2, this.credit + BAKE_TIME);
    if (this.saving || this.crowded) {
      // Les toca montar pose a las que más tiempo llevan con la misma.
      const ages = visible.filter(entity => entity.item.puppet).map(entity => entity.shotAt || 0).sort((a, b) => a - b);
      const turns = seconds < 0.025 ? BAKES : seconds < 0.045 ? 2 : 1;
      this.due = ages.length > turns ? ages[turns - 1] : now;
    }
    for (const entity of visible) {
      const chosen = selection.has(entity);
      if (!chosen && entity !== this.hover) continue;
      const foe = entity.side === 1 || (chosen && this.emit('doomed', entity));
      if (entity.unit) this.drawRing(g, entity, RINGS[foe ? 'foe' : chosen && entity.side === 0 ? 'own' : 'other'], chosen);
      else if (chosen) this.drawFootprint(g, entity, entity.side === 1 ? RED : entity.side === 0 ? this.toneOf(entity) : '#ffffff', 1);
      else this.drawFootprint(g, entity, foe ? '#ff6a4d' : '#ffffff', 0.7);
    }
    for (const entity of visible) if (entity !== this.ghost?.moving) this.drawEntity(g, entity, now);
    this.sky.drawClouds(g, this.view, now);
    if (this.night > 0.01 || this.sky.warm > 0.01 || this.snowy) this.drawNight(g, matrix);
    this.drawMarks(g, now);
    if (this.ghost) this.drawGhost(g);
    for (const effect of world.effects) effect.draw(g, now);
    this.particles.draw(g, seconds);
    g.setTransform(1, 0, 0, 1, 0, 0);
    this.sky.drawFalling(g, this.width, this.height, quality, camera, now, this.snowy);
    g.setTransform(...matrix);
    for (const entity of visible) this.drawStatus(g, entity, seconds);
    this.emit('overlay', g, now);
    if (this.box) this.drawBox(g);
    if (this.haul) this.drawHaul(g);
  }

  cull() {
    const { visible, view, world } = this;
    visible.length = 0;
    for (const entity of world.entities) {
      const x = TILE_X * (entity.x - entity.y);
      const y = TILE_Y * (entity.x + entity.y);
      const margin = entity.unit ? 120 + Math.max(...this.bodyOf(entity)) : 90 + 60 * Math.max(entity.width, entity.height);
      if (x < view.left - margin || x > view.right + margin || y < view.top - 60 || y > view.bottom + margin * 2.5) continue;
      entity.sx = x;
      entity.sy = y;
      entity.sortKey = entity.depth;
      visible.push(entity);
    }
    visible.sort((a, b) => a.sortKey - b.sortKey || a.uid - b.uid);
  }

  drawLand(g) {
    const { world, view } = this;
    const [name, color] = LAND[this.landOf(world)] || LAND[0];
    const land = sprite(`/assets/html5/sprites/${name}`);
    // Cada loseta monta un poco sobre la vecina. De lejos ese poco ha de ser mayor en el mapa para tapar la junta.
    const lap = 3 / (land.scale || 1) + 2 / (this.camera.zoom * this.quality);
    for (let row = 0; row < world.columns; row += 1) {
      for (let column = 0; column < world.columns; column += 1) {
        const point = toWorld(column * BIG + BIG - 1, row * BIG + BIG - 1);
        if (point.x + 1080 < view.left || point.x - 1080 > view.right || point.y < view.top || point.y - 1080 > view.bottom) continue;
        const number = row * world.columns + column + 1;
        const mine = !world.expansions || world.expansions.has(number);
        if (!land.ready) {
          this.diamond(g, point.x, point.y, BIG, BIG);
          g.fillStyle = mine ? color : '#5f9a30';
          g.fill();
          continue;
        }
        const [picture, share] = land.view(this.camera.zoom * this.quality / land.scale);
        const { frame } = frameOf(land, world.tiles ? world.tiles[number - 1] - 1 : mine ? 2 : 0, 0);
        if (!frame) continue;
        // Centrada en su parcela: el punto de anclaje original de las losetas de costa está corrido y dejaba rendijas.
        const wide = frame[2] / land.scale + lap * 2;
        const tall = frame[3] / land.scale + lap;
        g.drawImage(picture, frame[0] * share, frame[1] * share, frame[2] * share, frame[3] * share,
          point.x - wide / 2, point.y - TILE_Y * BIG - tall / 2, wide, tall);
      }
    }
  }

  diamond(g, x, y, w, h) {
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x + TILE_X * h, y - TILE_Y * h);
    g.lineTo(x + TILE_X * (h - w), y - TILE_Y * (w + h));
    g.lineTo(x - TILE_X * w, y - TILE_Y * w);
    g.closePath();
  }

  // Un personaje elegido se distingue por el aro del suelo: su dibujo conserva los colores.
  drawRing(g, entity, [light, dark], chosen) {
    const { sx, sy } = entity;
    const ring = this.bodyOf(entity)[0] / 2 * (chosen ? 1.1 + Math.sin(this.now * 5) * 0.04 : 1);
    const thick = Math.max(4, Math.min(ring * 0.17, 9), 2 / this.camera.zoom); // De lejos no se queda en un hilo.
    const shade = g.createLinearGradient(sx - ring, 0, sx + ring, 0);
    for (const [stop, color] of [[0, light], [0.5, dark], [1, light]]) shade.addColorStop(stop, color);
    g.beginPath();
    g.ellipse(sx, sy, ring, ring / 2, 0, 0, Math.PI * 2);
    g.globalAlpha = chosen ? 1 : 0.7;
    for (const [color, width] of [['rgba(0,0,0,.75)', thick * 1.45], [shade, thick]]) {
      g.strokeStyle = color;
      g.lineWidth = width;
      g.stroke();
    }
    g.globalAlpha = 1;
  }

  drawFootprint(g, entity, color, alpha) {
    this.diamond(g, entity.sx, entity.sy, entity.width, entity.height);
    g.lineJoin = 'round';
    g.lineWidth = 3;
    g.strokeStyle = color;
    g.fillStyle = color;
    g.globalAlpha = 0.95 * alpha;
    g.stroke();
    g.globalAlpha = 0.22 * alpha;
    g.fill();
    g.globalAlpha = 1;
  }

  // Devuelve el recorte y su posición en el mundo; también lo usa la selección.
  placement(entity, now = this.now) {
    const { item } = entity;
    if (!item.sprite) return null;
    let image = sprite(item.sprite);
    if (!image.ready) return null;
    let picked;
    if (entity.unit) {
      const state = unitState(image, entity.anim, entity.direction);
      picked = frameOf(image, state, this.elapsed(entity, now), entity.anim !== ANIM.DIE);
      // De cerca se usa el atlas en alta definición, si trae esa animación.
      const need = this.camera.zoom * this.quality * this.sizeOf(entity);
      const fine = item.hd && (this.mode !== 'low' || item.size || item.grow) && need > image.scale ? detail(item.hd, false, need, need / image.scale) : null;
      // Recién traído puede estar reducido: entonces el normal se ve mejor.
      if (fine && fine.scale * fine.share > image.scale && state < fine.meta.states.length) {
        const better = frameOf(fine, state, this.elapsed(entity, now));
        if (better.frame) { picked = better; image = fine; }
      }
      if (!picked.frame) return null;
      const [, , w, h, ox, oy] = picked.frame;
      const size = this.sizeOf(entity);
      return { image, frame: picked.frame, x: ox * size, y: oy * size, w: w / image.scale * size, h: h / image.scale * size, mirror: entity.mirror };
    }
    const state = Math.min(entity.row[3] || 0, image.meta.states.length - 1);
    picked = staticFrame(image, state, entity, this.landOf(this.world)) || frameOf(image, state, now + entity.uid * 0.37);
    if (!picked.frame) return null;
    const [, , w, h, ox, oy] = picked.frame;
    return { image, frame: picked.frame, x: ox - Math.trunc(picked.box[0] / 2), y: oy - picked.box[1], w: w / image.scale, h: h / image.scale, mirror: 1 };
  }

  // Marioneta del dibujo y la lista de piezas que toca, si compensa y hay margen en este fotograma.
  puppetOf(entity, now) {
    const { item } = entity;
    if (!item.puppet) return null;
    const image = sprite(item.sprite);
    const need = this.camera.zoom * this.quality * (entity.unit ? this.sizeOf(entity) : 1);
    if (!image.ready || need <= image.scale * 0.8) return null;
    const puppet = detail(item.puppet, true, need, need / image.scale);
    // Lo traído por adelantado llega en pequeño: hasta que crezca, el atlas se ve mejor.
    if (!puppet || (!THRIFTY && puppet.meta.detail * puppet.share < Math.min(need, image.scale))) return null;
    const thrifty = this.saving || (this.crowded && canBake);
    const pick = thrifty ? calmList : listOf;
    let list;
    let box;
    let glide = null;
    let falling = false;
    if (entity.unit) {
      falling = entity.anim === ANIM.DIE;
      if (falling) puppet.openFall();
      const state = unitState(image, entity.anim, entity.direction);
      const spent = this.elapsed(entity, now);
      list = pick(puppet.meta, state, spent, null, falling);
      if (!thrifty) glide = between(puppet.meta, state, spent, falling);
    } else {
      const state = Math.min(entity.row[3] || 0, image.meta.states.length - 1);
      const still = staticFrame(image, state, entity, this.landOf(this.world));
      list = pick(puppet.meta, state, now + entity.uid * 0.37, still ? still.index * (image.meta.states[state].s || 1) : null);
      if (!thrifty && !still) glide = between(puppet.meta, state, now + entity.uid * 0.37);
      box = image.meta.states[state].b;
    }
    if (list < 0) return null;
    const amount = pieces(puppet.meta, list);
    this.wanted += amount;
    if (thrifty && amount > 1) {
      // Una pose de la caída no se guarda hasta tener todas sus piezas.
      const whole = !falling || !puppet.meta.fall || puppet.meta.strip;
      const make = whole && this.credit > 0 && (entity.shotAt || 0) <= this.due;
      const began = make ? performance.now() : 0;
      const shot = baked(puppet, list, need, make, this.visible.length);
      if (make) this.credit -= performance.now() - began;
      if (shot) entity.shotAt = now;
      entity.shot = shot || (entity.shotOf === puppet && entity.shot?.image.width ? entity.shot : null);
      entity.shotOf = puppet;
      if (entity.shot) return { puppet, box, shot: entity.shot };
    }
    // Mientras no haya pose guardada se monta al momento: el atlas pequeño se vería pixelado.
    this.pieces += amount;
    // Por encima del tope el fotograma siguiente ya usa poses; un fotograma lento es mejor que una mancha.
    return this.pieces > PIECES * 2 ? null : { puppet, list, box, glide };
  }

  drawEntity(g, entity, now) {
    const opacity = Math.max(0, entity.fade ?? 1) * (entity.veil ?? 1);
    const drawn = this.puppetOf(entity, now);
    if (drawn) {
      const { puppet, list, box, shot, glide } = drawn;
      const grow = this.bounce(entity, now);
      const size = entity.unit ? this.sizeOf(entity) : 1;
      const wide = (entity.unit ? entity.mirror : 1) * size * (2 - grow);
      const tall = size * grow;
      const x = entity.unit ? 0 : -Math.trunc(box[0] / 2);
      const y = entity.unit ? 0 : -box[1];
      const fade = opacity;
      if (shot) {
        g.globalAlpha = fade;
        g.setTransform(this.base.a * wide, 0, 0, this.base.d * tall, this.base.a * (entity.sx + x * wide) + this.base.e, this.base.d * (entity.sy + y * tall) + this.base.f);
        g.drawImage(shot.image, shot.x, shot.y, shot.w, shot.h);
        g.setTransform(this.base);
        g.globalAlpha = 1;
        return;
      }
      drawPuppet(g, puppet.image, puppet.meta, list, this.base, entity.sx + x * wide, entity.sy + y * tall, wide, tall, fade, puppet.share, glide);
      return;
    }
    const place = this.placement(entity, now);
    if (!place) { this.drawPlaceholder(g, entity); return; }
    const { image, frame } = place;
    const [source, share] = image.view(this.camera.zoom * this.quality * (entity.unit ? this.sizeOf(entity) : 1) / image.scale);
    const cut = [frame[0] * share, frame[1] * share, frame[2] * share, frame[3] * share];
    // Rebote al construir o al recibir una orden, desde la base del sprite.
    const grow = this.bounce(entity, now);
    g.globalAlpha = opacity;
    if (place.mirror < 0 || grow !== 1) {
      g.save();
      g.translate(entity.sx, entity.sy);
      g.scale(place.mirror * (2 - grow), grow);
      g.drawImage(source, ...cut, place.x, place.y, place.w, place.h);
      g.restore();
    } else {
      g.drawImage(source, ...cut, entity.sx + place.x, entity.sy + place.y, place.w, place.h);
    }
    g.globalAlpha = 1;
  }

  // Tiempo de animación: al ir más deprisa también se mueven más deprisa las piernas y las alas.
  elapsed(entity, now) { return (now - entity.animAt) * (entity.anim === ANIM.WALK ? this.stride : 1); }

  bounce(entity, now) {
    if (entity.bornAt === undefined) return 1;
    const t = (now - entity.bornAt) / 0.45;
    if (t < 1) return 1 + Math.sin(t * Math.PI * 2.2) * (1 - t) * 0.16 - (1 - t) ** 4 * 0.6;
    entity.bornAt = undefined;
    return 1;
  }

  // Ancho y alto de una unidad para el aro, la barra de vida y los clics. Los héroes lo traen en su atlas; el resto se mide en su dibujo.
  bodyOf(entity) {
    const { item } = entity;
    const image = item.sprite && sprite(item.sprite);
    if (!image?.meta) return SOLDIER;
    image.body ??= image.meta.body || (() => {
      const frame = frameOf(image, unitState(image, ANIM.IDLE, 3), 0).frame;
      return frame ? [Math.max(SOLDIER[0], Math.min(frame[2] / image.scale * 0.5, 190)), Math.max(SOLDIER[1], -frame[5] * 0.88)] : SOLDIER;
    })();
    const size = this.sizeOf(entity);
    return size === 1 ? image.body : image.body.map(side => side * size);
  }

  // Hilera de puntos desde las tropas que se arrastran hasta donde van a ir.
  drawHaul(g) {
    const tile = this.tileAt(this.haul.x, this.haul.y);
    const to = toWorld(tile.x, tile.y);
    const fine = this.world.inside(tile.x, tile.y);
    const thick = Math.max(1, 0.8 / this.camera.zoom); // De lejos no se queda en un hilo.
    g.lineCap = 'round';
    for (const [color, width] of [['rgba(20,30,10,.5)', 8], [fine ? '#ffffff' : '#ff6a4d', 4]]) {
      g.strokeStyle = color;
      g.lineWidth = width * thick;
      g.setLineDash([2, 15 * thick]);
      g.lineDashOffset = -this.now * 46;
      g.beginPath();
      let lines = 0;
      for (const unit of this.selection) {
        if (!unit.unit || unit.sx === undefined || (lines += 1) > 12) continue;
        g.moveTo(unit.sx, unit.sy);
        g.lineTo(to.x, to.y);
      }
      g.stroke();
      g.setLineDash([]);
      g.beginPath();
      g.ellipse(to.x, to.y, 34, 17, 0, 0, Math.PI * 2);
      g.stroke();
    }
    g.lineCap = 'butt';
  }

  // `size` es el tamaño propio de los héroes gigantes: Cuyo, John y Pedro.
  growOf({ item }) { return (this.grown && item.grow) || 1; }
  sizeOf(entity) {
    const { item, scale } = entity;
    return ((item.giant ??= Boolean(item.size) || GIANT.test(item.groups || '')) ? this.giants : 1) * (item.size || 1) * this.growOf(entity) * (scale || 1);
  }

  drawPlaceholder(g, entity) {
    const { item } = entity;
    if (item.sprite && !sprite(item.sprite).failed) {
      g.globalAlpha = 0.16;
      if (entity.unit) { g.beginPath(); g.ellipse(entity.sx, entity.sy, 16, 8, 0, 0, Math.PI * 2); } else this.diamond(g, entity.sx, entity.sy, entity.width, entity.height);
      g.fillStyle = '#10202c';
      g.fill();
      g.globalAlpha = 1;
      return;
    }
    const size = entity.unit ? 60 : 70 * Math.max(entity.width, entity.height) ** 0.8;
    const image = item.thumb ? picture(item.thumb) : null;
    const y = entity.sy - (entity.unit ? 0 : TILE_Y * Math.min(entity.width, entity.height) * 0.6);
    if (image?.complete && image.naturalWidth) g.drawImage(image, entity.sx - size / 2, y - size, size, size);
  }

  drawNight(g, matrix) {
    g.setTransform(1, 0, 0, 1, 0, 0);
    // Multiplicar conserva el dibujo y solo lo enfría, como luz de luna.
    g.globalCompositeOperation = 'multiply';
    // La nieve se atenúa un poco: si no, deslumbra y los copos no se distinguen.
    for (const [amount, color] of [[this.snowy ? 0.75 : 0, '#bccde2'], [this.night, '#7a8fd8'], [this.sky.warm * 0.7, '#ffb27c']]) {
      if (amount < 0.01) continue;
      g.globalAlpha = amount;
      g.fillStyle = color;
      g.fillRect(0, 0, this.canvas.width, this.canvas.height);
    }
    g.setTransform(...matrix);
    g.globalCompositeOperation = 'lighter';
    if (this.lights) for (const entity of this.visible) {
      if (entity.unit || !entity.item.lit) continue;
      const size = 90 + 62 * Math.max(entity.width, entity.height);
      g.globalAlpha = this.night * (0.42 + Math.sin(this.now * 2 + entity.uid) * 0.04);
      g.drawImage(this.glow, entity.sx + TILE_X * (entity.height - entity.width) / 2 - size / 2, entity.sy - TILE_Y * entity.height - size * 0.55, size, size);
    }
    g.globalCompositeOperation = 'source-over';
    g.globalAlpha = 1;
  }

  drawStatus(g, entity, seconds) {
    entity.shownHp = entity.shownHp === undefined ? entity.hp : entity.shownHp + (entity.hp - entity.shownHp) * Math.min(1, seconds * 9);
    const hurt = entity.hp < entity.maxHp;
    if (entity.dead || entity.side === 2 || !(hurt || (entity.unit && this.selection.has(entity)))) return;
    const width = entity.unit ? 44 : 84;
    const top = entity.sy - (entity.unit ? this.bodyOf(entity)[1] + 10 : 60 + 40 * entity.height);
    this.pill(g, entity.sx - width / 2 - 2, top - 2, width + 4, 10, 'rgba(12,20,34,.72)');
    const ratio = Math.max(0, entity.shownHp / entity.maxHp);
    if (ratio > 0.02) this.pill(g, entity.sx - width / 2, top, Math.max(6, width * ratio), 6, entity.side === 1 ? '#ff5c4d' : ratio > 0.5 ? '#46d17b' : ratio > 0.25 ? '#ffc531' : '#ff5c4d');
  }

  pill(g, x, y, w, h, color) {
    const r = h / 2;
    g.beginPath();
    g.moveTo(x + r, y);
    g.arcTo(x + w, y, x + w, y + h, r);
    g.arcTo(x + w, y + h, x, y + h, r);
    g.arcTo(x, y + h, x, y, r);
    g.arcTo(x, y, x + w, y, r);
    g.fillStyle = color;
    g.fill();
  }

  // Aviso «listo para recoger» y barras de producción o entrenamiento.
  bubble(g, entity, name) {
    const y = entity.sy - 54 * entity.height - 62 + Math.sin(this.now * 3 + entity.uid) * 5;
    const image = art(name);
    g.beginPath();
    g.arc(entity.sx, y, 27, Math.PI * 0.68, Math.PI * 0.32);
    g.lineTo(entity.sx, y + 38);
    g.closePath();
    g.shadowColor = 'transparent';
    g.fillStyle = '#ffffff';
    g.strokeStyle = 'rgba(12,20,34,.22)';
    g.lineWidth = 4;
    g.stroke();
    g.fill();
    if (!image.complete || !image.naturalWidth) return;
    const scale = Math.min(38 / image.naturalWidth, 34 / image.naturalHeight);
    g.drawImage(image, entity.sx - image.naturalWidth * scale / 2, y - image.naturalHeight * scale / 2, image.naturalWidth * scale, image.naturalHeight * scale);
  }

  bar(g, entity, ratio, color) {
    const y = entity.sy - 54 * entity.height - 40;
    this.pill(g, entity.sx - 37, y - 2, 74, 14, 'rgba(12,20,34,.72)');
    this.pill(g, entity.sx - 35, y, Math.max(10, 70 * Math.max(0, Math.min(1, ratio))), 10, color);
  }

  drawGhost(g) {
    const { item, x, y, ok, orientation = 0 } = this.ghost;
    const point = toWorld(x, y);
    this.drawGrid(g, x, y, item);
    this.diamond(g, point.x, point.y, Math.max(1, item.width), Math.max(1, item.height));
    g.fillStyle = ok ? 'rgba(70,209,123,.5)' : 'rgba(255,92,77,.55)';
    g.strokeStyle = '#ffffff';
    g.lineWidth = 3;
    g.fill();
    g.stroke();
    if (this.ghostEntity?.item !== item) this.ghostEntity = new Entity([0, 0, 0, 0], item);
    Object.assign(this.ghostEntity, { x, y, sx: point.x, sy: point.y, mirror: 1 });
    this.ghostEntity.row = [item.id, x, y, orientation, 0, 0, [], {}];
    if (ok) this.drawEntity(g, this.ghostEntity, this.now);
    else this.drawMark(g, this.ghostEntity, this.now, RED);
  }

  // Rojo, lo que se va a quitar; dorado, el borde del edificio elegido, que conserva sus colores.
  toneOf(entity) { return this.emit('doomed', entity) ? RED : GOLD; }

  // Se dibujan otra vez por encima de todo: lo elegido se distingue aunque esté entre cien torres iguales.
  // Los personajes no se tiñen (en 2011 tampoco), salvo el que se va a quitar.
  drawMarks(g, now) {
    if (this.ghost) return;
    const marked = new Set([...this.selection].filter(entity => entity.side === 0 && !entity.dead && (!entity.unit || this.emit('doomed', entity))));
    if (marked.size > MARKED) marked.clear(); // A un ejército entero le basta el aro del suelo.
    const victim = this.emit('victim');
    if (victim) marked.add(victim);
    for (const entity of this.visible) if (marked.has(entity)) this.drawMark(g, entity, now, this.toneOf(entity));
  }

  // Contorno con la silueta exacta del dibujo. Solo el rojo tiñe además el dibujo entero.
  drawMark(g, entity, now, color) {
    const place = this.placement(entity, now);
    if (!place) return;
    const { base, quality } = this;
    const edge = color === RED ? Math.max(2, 4 * quality) : Math.max(1.5, 2.5 * quality);
    const slack = edge * 2 + place.w * 0.12 * base.a; // Las piezas de un dragón salen algo del recorte.
    const left = entity.sx + (place.mirror < 0 ? -place.x - place.w : place.x);
    const x = Math.floor(Math.max(-slack, left * base.a + base.e - slack));
    const y = Math.floor(Math.max(-slack, (entity.sy + place.y) * base.d + base.f - slack));
    const w = Math.ceil(Math.min(this.canvas.width + slack, (left + place.w) * base.a + base.e + slack)) - x;
    const h = Math.ceil(Math.min(this.canvas.height + slack, (entity.sy + place.y + place.h) * base.d + base.f + slack)) - y;
    if (w <= 0 || h <= 0) return;
    const [shape, tint] = this.layers ??= [0, 1].map(() => document.createElement('canvas').getContext('2d'));
    for (const layer of [shape, tint]) {
      if (layer.canvas.width < w || layer.canvas.height < h) {
        layer.canvas.width = Math.max(layer.canvas.width, w);
        layer.canvas.height = Math.max(layer.canvas.height, h);
      }
      layer.setTransform(1, 0, 0, 1, 0, 0);
      layer.globalCompositeOperation = 'source-over';
      layer.clearRect(0, 0, w, h);
    }
    const { veil } = entity;
    entity.veil = undefined;
    this.base = { ...base, e: base.e - x, f: base.f - y };
    shape.setTransform(this.base);
    this.drawEntity(shape, entity, now);
    this.base = base;
    entity.veil = veil;
    tint.drawImage(shape.canvas, 0, 0, w, h, 0, 0, w, h);
    tint.globalCompositeOperation = 'source-in';
    tint.fillStyle = color;
    tint.fillRect(0, 0, w, h);
    g.setTransform(1, 0, 0, 1, 0, 0);
    for (let step = 0; step < 8; step += 1) g.drawImage(tint.canvas, 0, 0, w, h, x + Math.cos(step * Math.PI / 4) * edge, y + Math.sin(step * Math.PI / 4) * edge, w, h);
    g.drawImage(shape.canvas, 0, 0, w, h, x, y, w, h);
    if (color === RED) {
      g.globalAlpha = 0.42 + Math.sin(this.now * 5) * 0.1;
      g.drawImage(tint.canvas, 0, 0, w, h, x, y, w, h);
      g.globalAlpha = 1;
    }
    g.setTransform(base);
  }

  // Cuadrícula alrededor del edificio que se está colocando.
  drawGrid(g, x, y, item) {
    const reach = 7;
    const x0 = x - item.width - reach;
    const x1 = x + reach;
    const y0 = y - item.height - reach;
    const y1 = y + reach;
    g.beginPath();
    for (let line = x0; line <= x1; line += 1) {
      const a = toWorld(line, y0);
      const b = toWorld(line, y1);
      g.moveTo(a.x, a.y);
      g.lineTo(b.x, b.y);
    }
    for (let line = y0; line <= y1; line += 1) {
      const a = toWorld(x0, line);
      const b = toWorld(x1, line);
      g.moveTo(a.x, a.y);
      g.lineTo(b.x, b.y);
    }
    g.lineWidth = 1.5;
    g.strokeStyle = 'rgba(255,255,255,.35)';
    g.stroke();
  }

  drawBox(g) {
    const from = this.toWorld(this.box.x0, this.box.y0);
    const to = this.toWorld(this.box.x1, this.box.y1);
    g.lineWidth = 2 / this.camera.zoom;
    g.strokeStyle = '#ffffff';
    g.fillStyle = 'rgba(47,107,255,.22)';
    g.fillRect(from.x, from.y, to.x - from.x, to.y - from.y);
    g.strokeRect(from.x, from.y, to.x - from.x, to.y - from.y);
  }

  label(g, words, x, y, size = 24, color = '#ffffff') {
    const text = tr(words);
    g.font = `400 ${size}px ${FONT}`;
    g.textAlign = 'center';
    g.lineJoin = 'round';
    g.lineWidth = size / 5;
    g.strokeStyle = 'rgba(12,20,34,.85)';
    g.strokeText(text, x, y);
    g.fillStyle = color;
    g.fillText(text, x, y);
  }

  // -------------------------------------------------------------- selección

  pick(sx, sy, touch = false) {
    const point = this.toWorld(sx, sy);
    const slack = touch ? 18 / this.camera.zoom : 4;
    // Primero las unidades: son pequeñas y quedan delante de los edificios.
    // Con tropas elegidas mandan los enemigos: un dragón propio, que es enorme, no los tapa.
    const armed = this.emit('armed');
    let best = null;
    let bestDistance = Infinity;
    let foe = null;
    let foeDistance = Infinity;
    for (const entity of this.visible) {
      if (!entity.unit || entity.dead) continue;
      const [width, height] = this.bodyOf(entity);
      const great = height / this.growOf(entity) >= GREAT;
      const dx = point.x - entity.sx;
      const dy = point.y - (entity.sy + 5 - height / 2);
      // Entre gigantes gana el que está dibujado delante; los pequeños, el más cercano y siempre antes que un gigante.
      let distance = great ? 1e6 - entity.sy : Math.hypot(dx, dy * 0.7);
      // Vale cualquier parte dibujada: las alas y la cabeza de un dragón también. Entre las piernas de un gigante se pulsa lo de detrás.
      const core = Math.abs(dx) < width / 2 + slack && Math.abs(dy) < height / 2 + 5 + slack;
      if (!(core && (!great || !this.placement(entity))) && !this.touches(entity, point, touch ? slack : great ? 12 / this.camera.zoom : 0)) continue;
      // El margen de un gigante no le quita el clic al que está justo bajo el puntero.
      if (great && !this.touches(entity, point)) distance += 1e6;
      if (distance < bestDistance) { best = entity; bestDistance = distance; }
      if (armed && entity.side === 1 && distance < foeDistance) { foe = entity; foeDistance = distance; }
    }
    if (foe) return foe;
    if (best && !(armed && this.selection.has(best))) return best;
    const pile = this.pile(point);
    if (best) return pile.find(entity => entity.side === 1) || best;
    if (pile.length) return pile.find(entity => this.emit('favorite', entity, pile[0])) || pile[0];
    const tile = toTile(point.x, point.y);
    return this.visible.find(entity => !entity.unit && !entity.dead && tile.x <= entity.x && tile.x > entity.x - entity.width
      && tile.y <= entity.y && tile.y > entity.y - entity.height) || null;
  }

  touches(entity, point, slack = 0) {
    const place = this.placement(entity);
    if (!place) return false;
    // Con el dedo, y en los gigantes porque aletean, se miran también los alrededores.
    return (slack ? AROUND : [[0, 0]]).some(([ax, ay]) => this.solidAt(place, (point.x + ax * slack - entity.sx) * place.mirror - place.x, point.y + ay * slack - entity.sy - place.y));
  }

  solidAt(place, px, py) {
    return px >= 0 && py >= 0 && px < place.w && py < place.h
      && place.image.opaque(place.frame[0] + px / place.w * place.frame[2], place.frame[1] + py / place.h * place.frame[3]);
  }

  // Edificios que se tocan en ese punto, del de delante al del fondo.
  pile(point) {
    const found = [];
    for (let index = this.visible.length - 1; index >= 0; index -= 1) {
      const entity = this.visible[index];
      if (entity.unit || entity.dead) continue;
      const place = this.placement(entity);
      if (!place) continue;
      const px = point.x - entity.sx - place.x;
      const py = point.y - entity.sy - place.y;
      if (px < 0 || py < 0 || px >= place.w || py >= place.h) continue;
      if (place.image.opaque(place.frame[0] + px * place.image.scale, place.frame[1] + py * place.image.scale)) found.push(entity);
    }
    return found;
  }

  // Otro toque en el mismo sitio pasa al edificio de detrás, y del último vuelve al de delante.
  behind(sx, sy) {
    const pile = this.pile(this.toWorld(sx, sy));
    const [chosen] = this.selection;
    const index = this.selection.size === 1 ? pile.indexOf(chosen) : -1;
    return index >= 0 && pile.length > 1 ? pile[(index + 1) % pile.length] : null;
  }

  // Como en 2011, lo que tapa al edificio que se señala o se ha elegido se vuelve transparente.
  unveil(seconds) {
    const { hover, selection, visible } = this;
    const { hoverAt } = this.input;
    const [entity] = selection;
    const covers = new Set();
    if (hoverAt && hover && !hover.unit) {
      const pile = this.pile(this.toWorld(hoverAt.x, hoverAt.y));
      for (const other of pile.slice(0, Math.max(0, pile.indexOf(hover)))) covers.add(other);
    }
    const own = selection.size === 1 && !entity.unit && !entity.dead && visible.includes(entity) ? this.placement(entity) : null;
    if (own) {
      const left = entity.sx + own.x;
      const top = entity.sy + own.y;
      for (let index = visible.length - 1; index >= 0 && visible[index] !== entity; index -= 1) {
        const other = visible[index];
        if (other.unit || other.dead || Math.abs(other.sx - entity.sx) > 900 || other.sy - entity.sy > 900) continue;
        const place = this.placement(other);
        if (!place) continue;
        const wide = Math.min(left + own.w, other.sx + place.x + place.w) - Math.max(left, other.sx + place.x);
        const tall = Math.min(top + own.h, other.sy + place.y + place.h) - Math.max(top, other.sy + place.y);
        if (wide > 0 && tall > 0 && wide * tall > own.w * own.h * 0.06) covers.add(other);
      }
    }
    for (const other of visible) {
      if (!covers.has(other) && other.veil === undefined) continue;
      const goal = covers.has(other) ? 0.3 : 1;
      other.veil = (other.veil ?? 1) + (goal - (other.veil ?? 1)) * Math.min(1, seconds * 9);
      if (goal === 1 && other.veil > 0.98) other.veil = undefined;
    }
  }

  unitsIn(x0, y0, x1, y1) {
    const from = this.toWorld(x0, y0);
    const to = this.toWorld(x1, y1);
    return this.visible.filter(entity => entity.unit && !entity.dead && entity.sx >= from.x && entity.sx <= to.x && entity.sy - 25 >= from.y && entity.sy - 25 <= to.y);
  }

  select(entities) {
    this.selection = new Set(entities);
    this.emit('select', [...this.selection]);
  }
}
