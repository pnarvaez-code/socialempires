// El mapa de batallas de 2011: las islas en sus láminas originales, con su cinta, sus estrellas y su candado.
import { calm } from '../core/settings.js';
import { clock } from '../core/format.js';
import { asset } from '../net/site.js';
import { h, icon } from './dom.js';

const WIDE = 723;
const HIGH = 562; // Medidas de las láminas en PopupQuestsManager.
const url = (name, kind = 'webp') => asset(`/assets/html5/ui/quests/${name}.${kind}`);

const PAGES = ['Mapa del barco 1', 'Mapa del barco 2', 'Mapa del zepelín 1', 'Mapa del zepelín 2', 'Mapa del zepelín 3', 'Mapa del zepelín 4', 'Mapa de dioses y colosos', 'Mapa del infierno', 'Supervivencia'];
export const KINDS = {
  islas: 'Isla de los trolls', imperios: 'Imperio enemigo', peligrosas: 'Imperio peligroso', dioses: 'Isla de los dioses', infierno: 'Infierno', supervivencia: 'Supervivencia',
};
// isla: [lámina, centro del dibujo (x, y), altura de la cinta]
const PLACES = {
  100000006: [1, 114, 130, 196], 100000007: [1, 560, 150, 236], 100000008: [1, 126, 350, 420], 100000002: [1, 380, 470, 520], 100000012: [1, 616, 355, 434],
  100000021: [2, 180, 430, 520], 100000022: [2, 333, 215, 312], 100000003: [2, 584, 125, 222], 100000028: [2, 582, 405, 496],
  100000014: [3, 284, 452, 520], 100000013: [3, 132, 170, 262], 100000020: [3, 606, 172, 252], 100000015: [3, 455, 345, 418], 100000019: [3, 634, 472, 520],
  100000018: [4, 242, 450, 520], 100000023: [4, 592, 440, 520], 100000011: [4, 347, 215, 322], 100000033: [4, 610, 148, 232],
  100000041: [5, 152, 160, 256], 100000042: [5, 604, 176, 262], 100000043: [5, 130, 388, 490], 100000044: [5, 383, 450, 520], 100000045: [5, 622, 385, 482],
  100000046: [6, 146, 428, 520], 100000047: [6, 330, 205, 306],
  100000090: [7, 156, 194, 300], 100000091: [7, 544, 194, 290], 100000092: [7, 287, 440, 520],
  100000051: [8, 526, 310, 370], 100000052: [8, 548, 155, 222], 100000053: [8, 290, 125, 192], 100000054: [8, 148, 300, 400], 100000055: [8, 345, 410, 486],
  100000035: [9, 200, 255, 372], 100000036: [9, 523, 255, 372],
};
const FRAME = [218, 168]; // Lo que se ve alrededor de cada isla.

/** El dibujo de la isla, recortado de su lámina. */
export function isleArt(id, tag = 'span') {
  const [page, x, y] = PLACES[id];
  const at = (center, part, whole) => Math.min(100, Math.max(0, ((center - part / 2) / (whole - part)) * 100));
  return h(tag, { class: 'isle-art', style: `background:url("${url(`map${page}`)}") ${at(x, FRAME[0], WIDE)}% ${at(y, FRAME[1], HIGH)}% / ${(WIDE / FRAME[0]) * 100}% ${(HIGH / FRAME[1]) * 100}%` });
}
export const pageName = id => PAGES[PLACES[id][0] - 1];

/** Estrellas ganadas, como en el cartel original. */
const stars = (won, top) => h('span', { class: 'isle-stars' }, Array.from({ length: top }, (_, index) => h('img', { src: url(index < won ? 'star' : 'star-off'), alt: '', width: 22, height: 21 })));

/** Láminas una al lado de otra: se pasan con las flechas, los puntos o el dedo. `open(entry)` abre la isla. */
export function isleMap(entries, level, now, open) {
  const next = entries.find(entry => !entry.won && entry.level <= level) || entries[0];
  const button = entry => {
    const [, x, y, ribbon] = PLACES[entry.id];
    const locked = level < entry.level;
    const label = `${entry.name}. ${locked ? `Nivel ${entry.level}` : entry.stars ? `Estrellas ganadas: ${entry.stars}` : entry.won ? 'Ganada' : 'Sin conquistar'}`;
    return h('button', { class: `isle${locked ? ' locked' : ''}${entry === next ? ' next' : ''}${entry.won ? ' conquered' : ''}`, 'data-isle': entry.id, 'aria-label': label,
      style: `left:${(x / WIDE) * 100}%;top:${((y - FRAME[1] / 2) / HIGH) * 100}%;height:${((ribbon + 34 - y + FRAME[1] / 2) / HIGH) * 100}%`, onclick: () => open(entry) },
    locked ? h('img', { class: 'isle-lock', src: url('lock'), alt: '', width: 40, height: 63 }) : null,
    h('span', { class: 'isle-plate' }, h('b', { class: 'isle-name' }, entry.name.replace('Supervivencia: ', '')),
      locked ? h('em', {}, `Nivel ${entry.level}`) : entry.wait ? h('em', { class: 'wait', 'data-until': now + entry.wait }, icon('hourglass'), clock(entry.wait)) : stars(entry.gold.length === 1 ? Number(entry.won) : entry.stars, entry.gold.length)));
  };
  const pages = PAGES.map((name, index) => h('section', { class: 'isle-page', 'aria-label': name, style: `background-image:url("${url(`map${index + 1}`)}")` },
    index < 7 ? null : h('h3', { class: 'isle-title' }, name), entries.filter(entry => PLACES[entry.id][0] === index + 1).map(button)));
  const strip = h('div', { class: 'isle-strip', tabIndex: 0, 'aria-label': 'Mapa de las islas' }, pages);
  let page = 0;
  const show = (index, smooth = true) => {
    page = Math.max(0, Math.min(PAGES.length - 1, index));
    strip.scrollTo({ left: pages[page].offsetLeft - (strip.clientWidth - pages[page].offsetWidth) / 2, behavior: smooth && !calm.matches ? 'smooth' : 'instant' });
    mark();
  };
  const dots = PAGES.map((name, index) => h('button', { 'aria-label': name, title: name, onclick: () => show(index) }, h('i')));
  const caption = h('strong', { id: 'isle-page' });
  const previous = h('button', { class: 'isle-turn back', 'aria-label': 'Mapa anterior', onclick: () => show(page - 1) });
  const following = h('button', { class: 'isle-turn', 'aria-label': 'Mapa siguiente', onclick: () => show(page + 1) });
  function mark() {
    caption.textContent = PAGES[page];
    dots.forEach((dot, index) => dot.setAttribute('aria-current', String(index === page)));
    previous.disabled = page === 0;
    following.disabled = page === PAGES.length - 1;
  }
  let settle = 0;
  strip.addEventListener('scroll', () => {
    clearTimeout(settle);
    settle = setTimeout(() => { // Al soltar el dedo se mira qué lámina quedó en el centro.
      const middle = strip.scrollLeft + strip.clientWidth / 2;
      page = pages.reduce((best, node, index) => (Math.abs(node.offsetLeft + node.offsetWidth / 2 - middle) < Math.abs(pages[best].offsetLeft + pages[best].offsetWidth / 2 - middle) ? index : best), 0);
      mark();
    }, 90);
  }, { passive: true });
  mark();
  return { box: h('div', { class: 'isle-map' }, strip, previous, following), caption, dots: h('div', { class: 'isle-dots' }, dots), start: id => show(PLACES[id || next.id][0] - 1, false) };
}
