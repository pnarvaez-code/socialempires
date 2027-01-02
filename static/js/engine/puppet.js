// Marionetas: piezas sueltas en alta calidad que se componen en cada fotograma, como hacía Flash.
// El formato lo describe tools/build_html5_puppets.py.
const FULL = 256;
const TURN = 4096;
const STEP = 8;

export const supported = typeof DecompressionStream === 'function';

export async function unpack(response) {
  const data = await new Response(response.body.pipeThrough(new DecompressionStream('deflate'))).arrayBuffer();
  const length = new DataView(data).getUint32(0, true);
  const { fps, detail, parts, states, lists, poses, own = parts.length, strip = 0 } = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, length)));
  let at = 4 + length;
  const starts = new Uint32Array(data, at, lists + 1);
  at += starts.byteLength;
  const table = new Int16Array(data, at, poses * 8);
  at += table.byteLength;
  const order = new Uint16Array(data, at, starts[lists]);
  // Al final va una lámina pequeña con las piezas que solo salen al caer: se abre cuando hace falta.
  const fall = strip ? new Blob([new Uint8Array(data, at + order.byteLength, strip)], { type: 'image/webp' }) : null;
  return { fps, detail, parts, states, starts, table, poses, order, own, fall };
}

// Lista de poses que toca dibujar, o -1 si la marioneta no trae ese movimiento.
export function listOf(meta, state, seconds, tick = null, once = false) {
  const frames = meta.states[state];
  if (!frames) return -1;
  const index = tick ?? Math.max(0, Math.floor(seconds * meta.fps));
  return frames[once ? Math.min(index, frames.length - 1) : index % frames.length];
}

// A 60 imágenes por segundo sobran huecos entre los 24 o 30 dibujos originales: cuánto falta para el siguiente y cuál es.
// Solo enlaza dos dibujos hechos con las mismas piezas; si cambia alguna, se ve el original tal cual.
export function between(meta, state, seconds, once = false) {
  const frames = meta.states[state];
  const at = Math.max(0, seconds * meta.fps);
  const index = Math.floor(at);
  if (!frames || frames.length < 2 || (once && index >= frames.length - 1)) return null;
  const [list, next] = [frames[index % frames.length], frames[(index + 1) % frames.length]];
  return list !== next && akin(meta, list, next) ? { next, mix: at - index } : null;
}

function akin(meta, list, next) {
  const key = list * 65536 + next;
  const links = meta.links ??= new Map();
  let same = links.get(key);
  if (same === undefined) {
    const { starts, order, table } = meta;
    const amount = starts[list + 1] - starts[list];
    same = amount === starts[next + 1] - starts[next];
    for (let step = 0; same && step < amount; step += 1) same = table[order[starts[list] + step]] === table[order[starts[next] + step]];
    links.set(key, same);
  }
  return same;
}

// Un salto grande o una pieza que se da la vuelta no es un movimiento: es un cambio de dibujo.
const LEAP = 60 * STEP;
const SWING = 0.7 * TURN;
const slides = (table, poses, from, to) => Math.abs(table[to + poses * 6] - table[from + poses * 6]) < LEAP && Math.abs(table[to + poses * 7] - table[from + poses * 7]) < LEAP
  && [2, 3, 4, 5].every(column => Math.abs(table[to + poses * column] - table[from + poses * column]) < SWING);

export const pieces = (meta, list) => meta.starts[list + 1] - meta.starts[list];

// `base` es la transformación ya aplicada al lienzo; sx, sy y x, y colocan la figura sobre ella.
export function drawPuppet(g, image, meta, list, base, x, y, sx, sy, fade = 1, share = 1, glide = null) {
  const { parts, starts, table, poses, order, own, strip } = meta;
  const zoomX = base.a * sx;
  const zoomY = base.d * sy;
  const left = base.a * x + base.e;
  const top = base.d * y + base.f;
  const follow = glide ? starts[glide.next] - starts[list] : 0;
  let shown = -1;
  for (let index = starts[list]; index < starts[list + 1]; index += 1) {
    const pose = order[index];
    const to = glide ? order[index + follow] : pose;
    const mix = to !== pose && slides(table, poses, pose, to) ? glide.mix : 0;
    const value = column => { const from = table[pose + poses * column]; return mix ? from + (table[to + poses * column] - from) * mix : from; };
    const alpha = value(1);
    const extra = table[pose] >= own;
    if (extra && !strip) continue;
    const [u, v, w, h, px, py, pw, ph] = parts[table[pose]];
    if (alpha !== shown) { g.globalAlpha = fade * alpha / FULL; shown = alpha; }
    g.setTransform(zoomX * value(2) / TURN, zoomY * value(3) / TURN, zoomX * value(4) / TURN, zoomY * value(5) / TURN,
      left + zoomX * value(6) / STEP, top + zoomY * value(7) / STEP);
    if (extra) g.drawImage(strip, u, v, w, h, px, py, pw, ph);
    else g.drawImage(image, u * share, v * share, w * share, h * share, px, py, pw, ph);
  }
  g.globalAlpha = 1;
  g.setTransform(base);
}

// ------------------------------------------------------------- poses guardadas
// En equipos justos cada pose se monta una vez y se guarda al tamaño de la pantalla, a 10 por segundo.
const SKIP = 3;
const BAKED_BUDGET = (globalThis.matchMedia?.('(pointer: coarse)').matches ? 24 : 64) * 1024 * 1024;
const store = new Map(); // clave → { image, x, y, w, h, pixels }, de la menos a la más reciente
let stored = 0;
let stage = null;
export const canBake = typeof OffscreenCanvas === 'function' && Boolean(OffscreenCanvas.prototype.transferToImageBitmap);

export const calmList = (meta, state, seconds, tick, once) => listOf(meta, state, 0, Math.floor((tick ?? Math.max(0, seconds * meta.fps)) / SKIP) * SKIP, once);

function boundsOf({ parts, starts, table, poses, order }, list) {
  let [left, top, right, bottom] = [Infinity, Infinity, -Infinity, -Infinity];
  for (let index = starts[list]; index < starts[list + 1]; index += 1) {
    const pose = order[index];
    const [, , , , px, py, pw, ph] = parts[table[pose]];
    const [a, b, c, d, e, f] = [2, 3, 4, 5, 6, 7].map(column => table[pose + poses * column] / (column < 6 ? TURN : STEP));
    for (const [x, y] of [[px, py], [px + pw, py], [px, py + ph], [px + pw, py + ph]]) {
      left = Math.min(left, a * x + c * y + e); right = Math.max(right, a * x + c * y + e);
      top = Math.min(top, b * x + d * y + f); bottom = Math.max(bottom, b * x + d * y + f);
    }
  }
  return [left, top, right - left, bottom - top];
}

// Pose ya montada, o null si no está y `make` es falso. `need` es la escala en pantalla.
export function baked(entry, list, need, make, crowd = 1) {
  // Con mucha gente en pantalla cada pose se guarda más pequeña: así caben las de todos.
  const [x, y, w, h] = (entry.meta.bounds ??= [])[list] ??= boundsOf(entry.meta, list);
  if (!(w > 0 && h > 0)) return null;
  const fits = Math.sqrt(BAKED_BUDGET / (1.6 * Math.max(8, crowd)) / (w * h));
  const scale = 2 ** (fits < need ? Math.floor(Math.log2(fits) * 2) / 2 : Math.ceil(Math.log2(need) * 2) / 2);
  const key = `${entry.url} ${list} ${scale}`;
  let shot = store.get(key);
  if (shot) { store.delete(key); store.set(key, shot); return shot; }
  if (!make) return null;
  const width = Math.min(2048, Math.ceil(w * scale));
  const height = Math.min(2048, Math.ceil(h * scale));
  stage ??= new OffscreenCanvas(1, 1);
  stage.width = width;
  stage.height = height;
  const base = { a: width / w, b: 0, c: 0, d: height / h, e: -x * width / w, f: -y * height / h };
  drawPuppet(stage.getContext('2d'), entry.image, entry.meta, list, base, 0, 0, 1, 1, 1, entry.share);
  shot = { image: stage.transferToImageBitmap(), x, y, w, h, pixels: width * height };
  store.set(key, shot);
  stored += shot.pixels;
  for (const [old, { image, pixels }] of store) {
    if (stored <= BAKED_BUDGET || old === key) break;
    image.close();
    store.delete(old);
    stored -= pixels;
  }
  return shot;
}
