// Visita a un vecino: se mira, y si tiene defensas se puede atacar.
import { app, go, register, veil } from '../core/app.js';
import { World } from '../engine/world.js';
import * as api from '../net/api.js';
import { asAvatar, closeSheet, h, icon, price } from '../ui/dom.js';
import { drawMinimap, landfall, sceneBar } from '../ui/hud.js';
import { renderPanel } from '../ui/panel.js';
import { openSquad } from './battle.js';
import { anchorOf, columnsOf, defaultZoom, problem } from './common.js';

let timer = 0;
const faceOf = data => app.save.neighbors.find(entry => String(entry.pid) === String(data.pid))?.pic;

const visit = {
  map: true,
  enter({ data }) {
    const { map } = data;
    const { engine } = app;
    this.world = new World({ items: map.items, columns: columnsOf(map), expansions: map.expansions, skin: map.skin, catalog: app.catalog, sideOf: () => 0 });
    engine.bind({
      tap: ({ x, y, touch }) => { const hit = engine.pick(x, y, touch); engine.select(hit ? [hit] : []); },
      select: () => renderPanel(this),
      key: name => { if (name === 'Escape') { if (engine.selection.size) engine.select([]); else go('home'); } else if (name === 'h') this.home(); },
      update: seconds => { timer += seconds; if (timer > 0.25) { timer = 0; drawMinimap(); } },
    });
    engine.show(this.world, anchorOf(this.world), defaultZoom());
    this.data = data;
    sceneBar(h('span', { class: 'place' }, asAvatar(faceOf(data), data.name), h('span', {}, h('small', {}, 'Estás visitando'), h('strong', { 'data-raw': true }, data.name))), h('span', { class: 'stat' }, `Nivel ${data.level}`),
      data.enemies.length ? h('button', { class: 'btn small danger', id: 'attack-village', onclick: () => openSquad(`Atacar a ${data.name}`, { village: data.pid, name: data.name, goal: data.goal }, data.enemies) }, icon('swords'), 'Atacar', price('g', data.gold)) : null,
      h('button', { class: 'btn small', id: 'leave', onclick: () => go('home', { center: true }, { text: 'Volviendo a casa…' }) }, icon('arrow-left'), 'Volver'));
  },
  ready() { landfall(asAvatar(faceOf(this.data), this.data.name), 'Estás visitando el imperio de', this.data.name, `Nivel ${this.data.level}`, true); },
  leave() { sceneBar(); document.getElementById('landfall')?.remove(); },
  home() { const { x, y } = anchorOf(this.world); app.engine.camera.fly(x, y); },
};
register('visit', visit);

export async function travel(neighbor) {
  closeSheet();
  try {
    await app.home.flushMoves();
    veil(`Viajando a ${neighbor.name}…`, 0.2);
    const data = await api.village(neighbor.pid);
    await go('visit', { data }, { text: `Viajando a ${neighbor.name}…`, card: h('div', { class: 'place-card' }, asAvatar(neighbor.pic, neighbor.name), h('div', {}, h('small', {}, `Nivel ${data.level}`), h('strong', { 'data-raw': true }, neighbor.name))) });
  } catch (error) {
    document.body.dataset.view = 'game';
    await problem(error);
  }
}
