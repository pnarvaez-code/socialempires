// Pergamino de abajo y columna derecha, como en 2011: tarjetas de aliados, submenús de madera,
// deslizador de zoom, sonido rápido y el rey Arturo con los objetivos.
import { MAX_ZOOM } from '../engine/camera.js';
import { app } from '../core/app.js';
import { number, short } from '../core/format.js';
import { account, onChange, setAccount } from '../core/settings.js';
import { asset } from '../net/site.js';
import { $, h, piece, toast } from './dom.js';

let neighbors = [];
let page = 0;
let visit = null;

const card = neighbor => h('button', { class: 'neighbor', 'data-pid': neighbor.pid, title: `Visitar a ${neighbor.name}`, onclick: () => visit(neighbor) },
  h('strong', { 'data-raw': true }, neighbor.name),
  neighbor.pic ? h('img', { src: asset(neighbor.pic), alt: '' }) : h('span', { class: 'avatar', 'data-raw': true }, neighbor.name.slice(0, 1).toUpperCase()),
  h('b', { class: 'level' }, number(neighbor.level)), neighbor.xp ? h('small', {}, `XP: ${short(neighbor.xp)}`) : null,
  h('em', {}, piece('assist'), h('span', {}, '¡Visitar!')));

export function drawCards(list = neighbors) {
  neighbors = list;
  const box = $('cards');
  const unit = parseFloat(getComputedStyle(box).columnGap) / 3 || 1;
  // Con la ficha abierta solo se enseñan las que quedan enteras a su derecha.
  const room = Math.floor((box.clientWidth + 3 * unit) / (87 * unit));
  const fit = document.body.classList.contains('selected') ? Math.max(0, room) : Math.max(1, room);
  const pages = Math.max(1, Math.ceil(neighbors.length / (fit || 1)));
  page = Math.min(page, pages - 1);
  const shown = neighbors.slice(page * fit, page * fit + fit).map(card);
  while (shown.length < fit) shown.push(h('button', { class: 'neighbor free', 'aria-label': 'Añadir aliado', onclick: () => app.tool('allies') }, piece('add-ally')));
  box.replaceChildren(...shown);
  $('cards-prev').disabled = page === 0;
  $('cards-next').disabled = page >= pages - 1;
}

function hanger(name) {
  for (const button of document.querySelectorAll('[data-hanger]')) {
    const open = button.dataset.hanger === name && button.getAttribute('aria-expanded') !== 'true';
    button.setAttribute('aria-expanded', String(open));
    $(`hanger-${button.dataset.hanger}`).hidden = !open;
  }
}
export const closeHangers = () => hanger(null);

function drawSound() {
  for (const [id, name] of [['quick-music', 'music'], ['quick-sound', 'effects']]) {
    $(id).dataset.piece = `${name === 'music' ? 'music' : 'sound'}-${account[name] ? 'on' : 'off'}`;
    $(id).setAttribute('aria-pressed', String(Boolean(account[name])));
  }
}

const slider = camera => Math.log(camera.zoom / camera.minZoom) / Math.log(MAX_ZOOM / camera.minZoom) * 100;
export function syncZoom() {
  const range = $('zoom-range');
  if (document.activeElement !== range || !range.matches(':active')) range.value = slider(app.engine.camera);
}

export function setupDock(travel) {
  visit = travel;
  const { camera } = app.engine;
  $('cards-prev').addEventListener('click', () => { page -= 1; drawCards(); });
  $('cards-next').addEventListener('click', () => { page += 1; drawCards(); });
  // Solo importa el ancho, y se redibuja en el fotograma siguiente: cambiar tamaños aquí mismo hace saltar un aviso en Safari.
  let width = -1;
  new ResizeObserver(([{ contentRect }]) => {
    if (contentRect.width === width) return;
    width = contentRect.width;
    requestAnimationFrame(() => drawCards());
  }).observe($('cards'));
  for (const button of document.querySelectorAll('[data-hanger]')) button.addEventListener('click', () => hanger(button.dataset.hanger));
  document.addEventListener('pointerdown', event => { if (!event.target.closest('.hang')) closeHangers(); }, true);
  $('zoom-in').addEventListener('click', () => camera.zoomBy(1.3));
  $('zoom-out').addEventListener('click', () => camera.zoomBy(1 / 1.3));
  $('zoom-range').addEventListener('input', event => { camera.halt(); camera.zoomTo(camera.minZoom * (MAX_ZOOM / camera.minZoom) ** (event.target.value / 100)); });
  for (const [id, name] of [['quick-music', 'music'], ['quick-sound', 'effects']]) {
    $(id).addEventListener('click', () => setAccount(name, !account[name]).catch(error => toast(error.message, 'error')));
  }
  onChange(drawSound);
  $('goals-button').addEventListener('click', () => {
    const closed = $('objective').classList.toggle('closed');
    $('goals-button').setAttribute('aria-expanded', String(!closed));
  });
}
