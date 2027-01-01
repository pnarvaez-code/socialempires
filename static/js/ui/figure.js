// Unidad animada dentro de un menú, con el mejor dibujo que tenga; se para sola al salir de la pantalla.
import { detail, frameOf, sprite } from '../engine/assets.js';
import { drawPuppet, listOf } from '../engine/puppet.js';
import { h } from './dom.js';

const LOOK = 3; // Mirando de frente hacia la derecha, como en el menú original.

// Hueco que ocupa la animación entera, para que no salte de tamaño entre fotogramas.
function room({ meta, scale }) {
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const index of meta.states[LOOK].f) {
    const frame = meta.frames[index];
    if (!frame) continue;
    const [, , w, tall, x, y] = frame;
    box[0] = Math.min(box[0], x);
    box[1] = Math.min(box[1], y);
    box[2] = Math.max(box[2], x + w / scale);
    box[3] = Math.max(box[3], y + tall / scale);
  }
  return box;
}

export function figure(item, className = '') {
  const canvas = h('canvas', { class: `figure ${className}`, width: 600, height: 600 });
  const g = canvas.getContext('2d');
  const base = sprite(item.sprite);
  let began = 0;
  const draw = now => {
    if (!canvas.isConnected && began) return;
    requestAnimationFrame(draw);
    if (!canvas.isConnected) return; // Todavía no se ha puesto en el menú.
    began ||= now;
    if (!sprite(item.sprite).ready) return;
    const seconds = (now - began) / 1000;
    const [left, top, right, bottom] = room(base);
    const scale = Math.min(590 / (right - left), 590 / (bottom - top), 4.5);
    const x = 300 - (left + right) / 2 * scale;
    const y = 595 - bottom * scale;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, 600, 600);
    const puppet = item.puppet ? detail(item.puppet, true, scale) : null;
    const list = puppet ? listOf(puppet.meta, LOOK, seconds) : -1;
    if (list >= 0) {
      drawPuppet(g, puppet.image, puppet.meta, list, { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }, x, y, scale, scale, 1, puppet.share);
      return;
    }
    const fine = item.hd ? detail(item.hd, false, scale) : null;
    const image = fine && fine.meta.states.length > LOOK ? fine : base;
    const { frame } = frameOf(image, LOOK, seconds);
    if (!frame) return;
    const [source, share] = image.view(scale / image.scale);
    const [fx, fy, w, tall, ox, oy] = frame;
    g.drawImage(source, fx * share, fy * share, w * share, tall * share, x + ox * scale, y + oy * scale, w / image.scale * scale, tall / image.scale * scale);
  };
  requestAnimationFrame(draw);
  return canvas;
}
