// Misiones del rey: la lista completa, para cumplirlas en el orden que se quiera.
import { app } from '../core/app.js';
import * as api from '../net/api.js';
import { problem } from '../scenes/common.js';
import { goTo } from './guide.js';
import { h, icon, openSheet, price, sheetOpen } from './dom.js';

const PAGE = 30;

export async function openMissions() {
  try {
    const { objectives } = await api.objectives();
    if (app.scene?.name !== 'home') return;
    draw(objectives);
  } catch (error) { await problem(error); }
}

function draw(rows) {
  const done = rows.filter(row => row.done).length;
  const ready = rows.filter(row => !row.done && row.progress >= row.goal);
  const open = rows.filter(row => !row.done && row.progress < row.goal);
  const list = h('ul', { class: 'errands' }, ready.map(errand), open.slice(0, PAGE).map(errand));
  const more = open.length > PAGE ? h('button', { class: 'btn quiet', id: 'more-missions', onclick: () => { list.append(...open.slice(PAGE).map(errand)); more.remove(); } }, `Ver ${open.length - PAGE} más`) : null;
  openSheet('missions', 'Misiones del rey', [h('p', { class: 'hint' }, 'Puedes cumplirlas en el orden que quieras.'),
    h('div', { class: 'total' }, h('strong', { id: 'missions-done' }, `${done} de ${rows.length} cumplidas`), h('div', { class: 'meter' }, h('i', { style: `transform:scaleX(${done / rows.length})` }))),
    ready.length > 1 ? h('div', { class: 'actions' }, h('button', { class: 'btn gold', id: 'claim-all', onclick: async event => { event.currentTarget.disabled = true; if (await app.home.act('objectives') && sheetOpen() === 'missions') await openMissions(); } }, icon('check'), `Cobrar todas (${ready.length})`)) : null,
    list, more ? h('div', { class: 'actions' }, more) : null]);
}

function errand(row) {
  const ready = row.progress >= row.goal;
  const claim = async event => {
    event.currentTarget.disabled = true;
    if (await app.home.act('objective', { id: row.id }) && sheetOpen() === 'missions') await openMissions();
  };
  return h('li', { class: `errand${ready ? ' ready' : ''}`, 'data-errand': row.id },
    h('div', {}, h('strong', {}, row.title), h('span', { class: 'hint' }, row.hint),
      row.goal > 1 && !ready ? h('div', { class: 'meter' }, h('i', { style: `transform:scaleX(${row.progress / row.goal})` })) : null),
    h('div', { class: 'errand-side' }, row.goal > 1 && !ready ? h('small', {}, `${row.progress}/${row.goal}`) : null,
      ready ? h('button', { class: 'btn gold small', onclick: claim }, icon('check'), 'Cobrar') : h('button', { class: 'btn small', 'data-go': row.id, onclick: () => goTo(row) }, 'Ir'), price('g', row.reward)));
}
