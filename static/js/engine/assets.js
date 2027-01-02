// Recursos: carga, caché con presupuesto de memoria y elección del fotograma.

import { asset } from '../net/site.js';
import { supported, unpack } from './puppet.js';

export const ANIM = { IDLE: 0, WALK: 1, ATTACK: 2, DIE: 3, HARVEST: 4, REPAIR: 5 };
const MEGA = 1048576;
// Píxeles descomprimidos (4 bytes cada uno). Safari en iPhone cierra la pestaña si se abusa.
const BUDGET = (globalThis.matchMedia?.('(pointer: coarse)').matches ? 45 : 100) * MEGA;
// Aparte, la versión en alta definición de los personajes que se ven de cerca. Se reparte entre todos los que
// están en pantalla: con muchos dragones cada uno va más pequeño, pero ninguno se queda con el atlas diminuto.
const DETAIL_BUDGET = (!globalThis.matchMedia?.('(pointer: coarse)').matches ? 90 : navigator.deviceMemory >= 6 ? 36 : 24) * MEGA;
const OPENING = globalThis.matchMedia?.('(pointer: coarse)').matches ? 3 : 6;
const SHARES = [0.25, 0.35, 0.5, 0.7, 1];

// Reparte `budget` píxeles: cada atlas pide una reducción y se van bajando los que más ocupan hasta que caben.
export function allot(wishes, budget) {
  const steps = wishes.map(({ share }) => SHARES.indexOf(share));
  const cost = index => wishes[index].full * SHARES[steps[index]] ** 2;
  let total = steps.reduce((sum, _, index) => sum + cost(index), 0);
  while (total > budget) {
    let largest = -1;
    for (let index = 0; index < steps.length; index += 1) if (steps[index] > 0 && (largest < 0 || cost(index) > cost(largest))) largest = index;
    if (largest < 0) break;
    total -= cost(largest);
    steps[largest] -= 1;
    total += cost(largest);
  }
  return steps.map(step => SHARES[step]);
}
const MASK = 4; // La máscara de clics guarda un punto de cada 4x4.
const pause = time => new Promise(resolve => setTimeout(resolve, time));

async function shrink(image, share, keep = false) {
  if (share === 1) return image;
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(image.width * share);
  canvas.height = Math.round(image.height * share);
  const g = canvas.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.drawImage(image, 0, 0, canvas.width, canvas.height);
  if (!keep) image.close();
  const small = await createImageBitmap(canvas);
  canvas.width = 0;
  return small;
}

class Sprite {
  constructor(url) {
    this.url = url;
    this.ready = false;
    this.failed = false;
    this.used = 0;
    this.strip = 0; // Píxeles de las piezas de la caída, si están abiertas.
    this.minis = {}; // Copias a la mitad y a la cuarta parte para ver el mapa de lejos.
  }

  async load() {
    const [path, version] = this.url.split('?');
    const file = kind => `${asset(path)}.${kind}${version ? `?${version}` : ''}`;
    for (let attempt = 0; attempt < 3 && !this.ready; attempt += 1) {
      if (attempt) await pause(600 * attempt);
      try {
        const [meta, image] = await Promise.all([
          fetch(file(this.puppet ? 'bin' : 'json')).then(response => (!response.ok ? Promise.reject(response) : this.puppet ? unpack(response) : response.json())),
          fetch(file('webp')).then(response => (response.ok ? response.blob() : Promise.reject(response)))
            .then(blob => { this.blob = blob; return createImageBitmap(blob); }),
        ]);
        this.meta = meta;
        this.full = image.width * image.height;
        this.share = this.detail ? this.shareFor(this.need) : 1;
        // Solo cede sitio el detalle. El atlas normal (suelo, edificios, árboles) se dibuja siempre como si estuviera entero.
        while (this.detail && this.share > SHARES[0] && detailed - DETAIL_GUESS + this.full * this.share ** 2 > DETAIL_BUDGET) this.share = SHARES[SHARES.indexOf(this.share) - 1];
        this.image = await shrink(image, this.share);
        this.scale = meta.scale || 1;
        this.pixels = this.image.width * this.image.height;
        if (this.detail) detailed += this.pixels - DETAIL_GUESS; else used += this.pixels;
        this.ready = true;
      } catch (error) {
        if (error?.status === 404) break;
      }
    }
    this.failed = !this.ready;
    if (this.failed && this.detail) detailed -= DETAIL_GUESS;
    return this;
  }

  // El detalle se guarda en memoria al tamaño que pide el zoom.
  shareFor(need) { return SHARES.find(share => (this.meta.detail || this.meta.scale || 1) * share >= need) || 1; }

  // Piezas que solo salen al caer. Ocupan poco y se abren la primera vez que ese personaje cae.
  async openFall() {
    const { fall } = this.meta;
    if (!fall || this.falling) return;
    this.falling = true;
    try {
      const image = await createImageBitmap(fall);
      if (sprites.get(this.url) !== this) { image.close(); return; }
      this.meta.strip = image;
      this.strip = image.width * image.height;
      detailed += this.strip;
    } catch { /* Cae sin esas piezas. */ }
  }

  async resize(share) {
    if (this.resizing) return;
    this.resizing = true;
    try {
      const image = share < this.share ? await shrink(this.image, share / this.share, true) : await shrink(await createImageBitmap(this.blob), share);
      const old = this.image;
      Object.assign(this, { image, share });
      const pixels = image.width * image.height;
      if (sprites.get(this.url) === this) { detailed += pixels - this.pixels; old.close(); } else image.close();
      this.pixels = pixels;
    } catch { /* Sin memoria para el cambio: sigue valiendo la que hay. */ }
    this.resizing = false;
  }

  // Imagen que toca a esta distancia y su reducción respecto al atlas. De lejos se dibuja con una copia
  // pequeña: no parpadea en ningún navegador y permite soltar la grande si falta memoria.
  view(need) {
    if (this.detail) return [this.image, this.share];
    const share = need <= 0.25 ? 0.25 : need <= 0.5 ? 0.5 : 1;
    if (share === 1) {
      this.near = clock;
      if (this.image) return [this.image, 1];
      this.make(1);
    } else if (this.minis[share]) return [this.minis[share], share];
    else this.make(share);
    if (this.image) return [this.image, 1];
    return this.minis[0.5] ? [this.minis[0.5], 0.5] : [this.minis[0.25], 0.25];
  }

  async make(share) {
    if (this.making || making >= 3) return;
    this.making = true;
    making += 1;
    try {
      const image = await shrink(await createImageBitmap(this.blob), share);
      if (sprites.get(this.url) !== this) image.close();
      else {
        if (share === 1) this.image = image; else this.minis[share] = image;
        this.pixels += image.width * image.height;
        used += image.width * image.height;
      }
    } catch { /* Sin memoria para otra copia: sigue valiendo la que hay. */ }
    making -= 1;
    this.making = false;
  }

  // Suelta el atlas grande mientras solo se use de lejos.
  slim() {
    if (!this.image || clock - this.near < 3 || !(this.minis[0.5] || this.minis[0.25])) return;
    const pixels = this.image.width * this.image.height;
    this.image.close();
    this.image = null;
    this.pixels -= pixels;
    used -= pixels;
  }

  close() { for (const image of [this.image, this.meta?.strip, ...Object.values(this.minis)]) image?.close(); }

  // ¿Hay dibujo en ese punto del atlas? La máscara se calcula una vez, no en cada clic.
  opaque(x, y) {
    if (!this.mask) {
      const [image, share] = this.image ? [this.image, this.share] : this.view(0.5);
      const width = Math.ceil(image.width / share / MASK);
      const height = Math.ceil(image.height / share / MASK);
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const g = canvas.getContext('2d', { willReadFrequently: true });
      g.drawImage(image, 0, 0, width, height);
      const { data } = g.getImageData(0, 0, width, height);
      this.mask = new Uint8Array(width * height);
      this.maskWidth = width;
      for (let index = 0; index < this.mask.length; index += 1) this.mask[index] = data[index * 4 + 3];
      canvas.width = 0;
    }
    return this.mask[Math.floor(y / MASK) * this.maskWidth + Math.floor(x / MASK)] > 60;
  }
}

const sprites = new Map();
let used = 0;
let detailed = 0;
// Lo que se reserva por cada atlas de detalle hasta conocer su tamaño.
const DETAIL_GUESS = 0.3 * MEGA;
let clock = 0;
let making = 0;
let sweep = 0;
let loading = 0;
let opening = 0;
const waiting = [];
const extras = [];

// De los de detalle, primero lo que está en pantalla y se vería más borroso mientras tanto.
function next() {
  const worth = entry => (entry.ahead ? 0 : 1e9) + entry.used * 1e3 + Math.min(900, entry.gap || 0);
  let best = 0;
  for (let index = 1; index < extras.length; index += 1) if (worth(extras[index]) > worth(extras[best])) best = index;
  return extras.splice(best, 1)[0];
}

function pump() {
  // Pocas descargas a la vez: lo que se ve en pantalla llega antes.
  // Los de detalle ocupan mucho al abrirse: de esos, solo unos cuantos.
  while (loading < 8 && (waiting.length || (extras.length && opening < OPENING))) {
    const sprite = waiting.shift() || next();
    loading += 1;
    opening += sprite.detail ? 1 : 0;
    sprite.promise = sprite.load().finally(() => { loading -= 1; opening -= sprite.detail ? 1 : 0; sprite.resolve(sprite); pump(); });
  }
}

export function sprite(url) {
  let entry = sprites.get(url);
  if (!entry) {
    entry = new Sprite(url);
    entry.done = new Promise(resolve => { entry.resolve = resolve; });
    sprites.set(url, entry);
    waiting.push(entry);
    pump();
  }
  entry.used = clock;
  return entry;
}

// Versión en alta definición o marioneta; null mientras no esté lista o no quepa en memoria.
export function detail(url, puppet = false, need = 1, gap = 0) {
  if (puppet && !supported) return null;
  let entry = sprites.get(url);
  if (!entry) {
    if (detailed > DETAIL_BUDGET * 1.3) return null;
    entry = new Sprite(url);
    entry.detail = true;
    entry.puppet = puppet;
    entry.need = need;
    entry.resolve = () => {};
    detailed += DETAIL_GUESS;
    sprites.set(url, entry);
    extras.push(entry);
    pump();
  }
  entry.used = clock;
  entry.need = need;
  entry.gap = gap;
  entry.ahead = false;
  return entry.ready ? entry : null;
}

// Trae por adelantado, en pequeño, el detalle de lo que aún no se ve: al alejar el mapa o moverlo ya está.
// Uno cada vez, sin estorbar a lo que se está viendo y solo mientras sobra memoria.
const foreseen = new Set(); // Una sola vez: si luego hace falta el sitio, no se vuelve a traer hasta que se vea.
export function foresee(items, need) {
  if (loading || waiting.length || extras.length || detailed > DETAIL_BUDGET * 0.6) return;
  for (const { sprite: base, puppet, hd } of items) {
    if (!base || sprites.get(base)?.failed) continue;
    if (!sprites.has(base)) { sprite(base); return; }
    const url = puppet || hd;
    if (!url || sprites.has(url) || foreseen.has(url)) continue;
    foreseen.add(url);
    detail(url, Boolean(puppet), puppet ? need : 1); // Los pequeños ocupan poco: se traen ya a buen tamaño.
    const entry = sprites.get(url);
    if (entry) entry.ahead = true;
    return;
  }
}

// Ajusta el detalle de lo que se está viendo a la memoria que hay.
function balance(now) {
  const all = [...sprites.values()].filter(entry => entry.detail && entry.ready);
  const seen = all.filter(entry => now - entry.used < 1.5);
  const goals = allot(seen.map(entry => ({ full: entry.full, share: entry.shareFor(entry.need) })), DETAIL_BUDGET * 0.95);
  let busy = all.filter(entry => entry.resizing).length;
  // Lo que ya no se ve deja sitio a lo que sí.
  const wanted = seen.reduce((sum, entry, index) => sum + Math.max(entry.pixels, entry.full * goals[index] ** 2), 0);
  const idle = all.filter(entry => now - entry.used > 6 || (now - entry.used > 1.5 && detailed > DETAIL_BUDGET)).sort((a, b) => a.used - b.used);
  for (const entry of idle) {
    if (detailed <= DETAIL_BUDGET * 0.7 && detailed - entry.pixels + wanted <= DETAIL_BUDGET) break;
    if (entry.resizing) continue;
    detailed -= entry.pixels + entry.strip;
    entry.close();
    sprites.delete(entry.url);
  }
  // Al alejarse solo se encoge si hace falta sitio; al acercarse, en cuanto se nota.
  const tight = detailed > DETAIL_BUDGET * 0.85;
  seen.forEach((entry, index) => {
    const goal = goals[index];
    if (busy >= 3 || entry.resizing || goal === entry.share) return;
    if (goal < entry.share ? tight : detailed + entry.full * goal ** 2 - entry.pixels <= DETAIL_BUDGET) { busy += 1; entry.resize(goal); }
  });
}

// Al pasarse del presupuesto suelta los atlas que llevan más tiempo sin dibujarse.
export function tick(now) {
  clock = now;
  if (now - sweep < 0.5) return;
  sweep = now;
  balance(now);
  if (used <= BUDGET) return;
  for (const entry of sprites.values()) if (entry.ready && !entry.detail && used > BUDGET * 0.85) entry.slim();
  const old = [...sprites.values()].filter(entry => entry.ready && !entry.detail && now - entry.used > 6).sort((a, b) => a.used - b.used);
  for (const entry of old) {
    if (used <= BUDGET * 0.85) break;
    used -= entry.pixels;
    entry.close();
    sprites.delete(entry.url);
  }
}

// Abrir dibujos da tirones que no dicen nada de lo que aguanta el equipo.
export const settling = () => opening > 0 || making > 0 || [...sprites.values()].some(entry => entry.resizing);

export const memory = () => ({ sprites: sprites.size, megabytes: Math.round((used + detailed) * 4 / MEGA), busy: loading > 0 || settling() });

export const progress = () => {
  let done = 0;
  let total = 0;
  for (const entry of sprites.values()) {
    if (entry.detail) continue; // El detalle llega después: no retrasa la entrada.
    total += 1;
    done += entry.ready || entry.failed;
  }
  return [done, total];
};

const pictures = new Map();
export function picture(url) {
  let image = pictures.get(url);
  if (!image) {
    image = new Image();
    image.src = asset(url);
    pictures.set(url, image);
  }
  return image;
}
export const art = name => picture(`/assets/html5/ui/${name}.webp`);

export function frameOf(entry, stateIndex, seconds, loop = true) {
  const { states, frames, fps } = entry.meta;
  const state = states[stateIndex] || states[0];
  const count = state.f.length;
  let index = count > 1 ? Math.floor(seconds * fps / (state.s || 1)) : 0;
  // Cada unidad empieza desfasada: al principio el tiempo puede ser negativo y también ha de verse.
  index = loop ? ((index % count) + count) % count : Math.max(0, Math.min(index, count - 1));
  const frame = state.f[index];
  return { box: state.b, frame: frame < 0 ? null : frames[frame] };
}

export function duration(entry, stateIndex) {
  const state = entry.meta.states[stateIndex] || entry.meta.states[0];
  return state.f.length * (state.s || 1) / entry.meta.fps;
}

// Dirección original (1 arriba … 5 abajo, 6–8 espejo) a partir del avance en pantalla.
export function facing(dx, dy) {
  const sector = Math.round(Math.atan2(dy, dx) / (Math.PI / 4));
  return [[3, 1], [4, 1], [5, 1], [4, -1], [3, -1], [2, -1], [1, 1], [2, 1]][(sector + 8) % 8];
}

export function unitState(entry, animation, direction) {
  if (entry.meta.states.length < 5) return 0; // Un huevo no mira a ningún lado: su segunda pose es ya roto.
  const index = animation * 5 + direction - 1;
  // Algunas unidades no traen cosecha o reparación: usan ataque o reposo.
  if (index < entry.meta.states.length) return index;
  const attack = ANIM.ATTACK * 5 + direction - 1;
  return animation > ANIM.DIE && attack < entry.meta.states.length ? attack : Math.min(direction - 1, entry.meta.states.length - 1);
}
