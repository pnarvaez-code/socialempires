// Proyectiles, rayos, estelas y estallidos originales. Cada lámina se descarga la primera vez que alguien la usa.
import { asset } from '../net/site.js';

const KEPT = 44; // Láminas en memoria; las menos usadas se sueltan.
const sheets = new Map();
let book = null;
let asked = null;

// Lista de efectos y sonidos de cada personaje (effects.json).
export function openBook() {
  asked ??= fetch(asset('/assets/html5/fx/effects.json')).then(answer => (answer.ok ? answer.json() : null)).then(data => { book = data; }).catch(() => { asked = null; });
  return asked;
}
export const styleOf = id => book?.items[id] ?? null;
export const sheetMeta = name => book?.fx[name] ?? null;

export function sheet(name) {
  const meta = book?.fx[name];
  if (!meta) return null;
  let entry = sheets.get(name);
  if (entry) { sheets.delete(name); sheets.set(name, entry); return entry.ready ? entry : null; }
  entry = { ...meta, image: new Image(), ready: false, length: meta.frames.length / meta.fps };
  entry.image.decoding = 'async';
  entry.image.onload = () => { entry.ready = true; };
  entry.image.onerror = () => setTimeout(() => sheets.get(name) === entry && sheets.delete(name), 4000);
  entry.image.src = asset(`/assets/html5/fx/${name}.webp`);
  sheets.set(name, entry);
  if (sheets.size > KEPT) {
    const [oldest, old] = sheets.entries().next().value;
    sheets.delete(oldest);
    old.image.onload = null;
    old.image.src = '';
  }
  return null;
}

// Pide lo que van a necesitar estas unidades para que el primer disparo ya salga bien.
export async function prepare(entities) {
  await openBook();
  const names = new Set();
  for (const { item } of entities) {
    const style = styleOf(item.id);
    if (style) for (const name of [...(style.f ?? []), style.b, style.t]) if (name) names.add(name);
  }
  [...names].slice(0, KEPT - 8).forEach(sheet);
}

// Dibuja el fotograma que toca con el punto de anclaje en el origen.
function stamp(g, entry, seconds, loop) {
  const count = entry.frames.length;
  const index = Math.floor(seconds * entry.fps);
  const frame = entry.frames[loop ? index % count : Math.min(index, count - 1)];
  if (!frame) return;
  const [x, y, w, h, left, top] = frame;
  g.drawImage(entry.image, x, y, w, h, left, top, w / entry.scale, h / entry.scale);
}

const HEAD = Math.PI / 180;

export function drawShot(g, entry, x, y, angle, seconds) {
  g.save();
  g.translate(x, y);
  if (entry.turn !== undefined) g.rotate(angle + entry.turn * HEAD);
  stamp(g, entry, seconds, true);
  g.restore();
}

// El rayo se estira de quien ataca al enemigo, como en el original, sin engordar cuando están cerca.
export function drawBeam(g, entry, from, to, seconds, left) {
  const length = Math.hypot(to.x - from.x, to.y - from.y);
  g.save();
  g.translate(from.x, from.y);
  g.rotate(Math.atan2(to.y - from.y, to.x - from.x));
  g.scale(length / entry.beam, Math.min(1, Math.max(0.4, length / entry.beam)) * Math.min(1, left * 7));
  stamp(g, entry, seconds, true);
  g.restore();
}

export function drawBlast(g, entry, x, y, size, seconds) {
  g.save();
  g.translate(x, y);
  g.scale(size, size);
  const end = Math.max(entry.length, 0.3);
  if (seconds > end * 0.7) g.globalAlpha = Math.max(0, (end - seconds) / (end * 0.3));
  stamp(g, entry, seconds, entry.length < 0.3);
  g.restore();
}
export const blastTime = name => Math.max(0.3, sheetMeta(name) ? sheetMeta(name).frames.length / sheetMeta(name).fps : 0);
