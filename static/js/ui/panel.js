// Ficha de lo que está seleccionado: datos en vivo y acciones.
import { app } from '../core/app.js';
import { clock, number, RESOURCE } from '../core/format.js';
import { canFight, isWorker } from '../game/combat.js';
import * as eco from '../game/economy.js';
import { menuOf, NO_WORKERS, noteOf } from './machines.js';
import { $, confirm, h, icon, piece, price, thumb, toast } from './dom.js';

let live = null; // Actualiza cifras sin rehacer los botones.
export const refreshPanel = () => live?.();

function action(label, name, run, { id = label, cost = null, main = false, title = label, danger = false, picture = null } = {}) {
  return h('button', { class: `act${main ? ' main' : ''}${danger ? ' danger' : ''}`, 'data-action': id, title, onclick: run }, picture || h('i', { class: 'face' }, PIECES[id] ? piece(PIECES[id]) : icon(name)), h('span', {}, label),
    cost ? h('span', { class: 'costs' }, cost.map(([kind, amount]) => price(kind, amount, eco.enough(kind, amount)))) : null);
}
// Como en 2011: una placa marrón para lo principal y, a su derecha, las herramientas en cuadritos.
function desk(acts) {
  const [main, ...others] = acts.filter(act => act.classList.contains('main'));
  for (const act of others) act.classList.remove('main');
  const tools = acts.filter(act => act !== main);
  return h('div', { class: 'acts' }, main, tools.length ? h('div', { class: 'tools' }, tools) : null);
}
const portrait = item => {
  const life = h('i');
  const text = h('b');
  const bar = h('div', { class: 'meter life' }, life);
  const node = h('div', { class: 'portrait' }, thumb(item), bar, text);
  return { node, set: (hp, max) => { life.style.transform = `scaleX(${Math.max(0, hp / max)})`; text.textContent = `${number(Math.max(0, Math.ceil(hp)))}/${number(max)}`; }, plain: () => { bar.remove(); text.remove(); } };
};
const fact = (name, text, title) => h('span', { class: 'fact', title }, STATS[name] ? piece(STATS[name]) : icon(name), text);

// Dibujos originales de la ficha y de su menú de herramientas.
const STATS = { swords: 'stat-attack', hourglass: 'stat-interval', target: 'stat-range', boots: 'stat-speed', users: 'stat-people' };
const PIECES = { move: 'move', orient: 'flip', store: 'store', sell: 'remove', upgrade: 'sell', collect: 'collect', Talar: 'axe', Atacar: 'sword', 'Picar piedra': 'pick', 'Picar oro': 'pick', Quitar: 'remove' };

// Si la ficha se redibuja entre pulsar y soltar, el botón pulsado ya no existe y el clic se pierde: se espera a soltar.
let held = false;
let waiting = null;
let timer = 0;
function release(delay) {
  if (!held) return;
  clearTimeout(timer);
  timer = setTimeout(() => { held = false; const scene = waiting; waiting = null; if (scene && app.scene === scene) renderPanel(scene); }, delay);
}
addEventListener('pointerdown', event => { clearTimeout(timer); held = Boolean(event.target.closest?.('#panel button')) || (held && Boolean(waiting)); }, true);
addEventListener('pointerup', () => release(400)); // Con el dedo, el clic llega un poco después de levantarlo.
addEventListener('click', () => release(0));
for (const name of ['pointercancel', 'blur']) addEventListener(name, () => release(0));

export function renderPanel(scene) {
  if (held) { waiting = scene; return; }
  const panel = $('panel');
  const chosen = [...app.engine.selection].filter(entity => !entity.dead);
  live = null;
  const was = panel.hidden;
  panel.hidden = !chosen.length;
  document.body.classList.toggle('selected', Boolean(chosen.length));
  if (!chosen.length) return;
  const units = chosen.filter(entity => entity.unit);
  panel.replaceChildren(h('button', { class: 'round close', id: 'panel-close', 'aria-label': 'Cerrar la ficha', onclick: () => app.engine.select([]) }, icon('x')),
    ...(units.length ? unitPanel(units, scene) : buildingPanel(chosen[0], scene)));
  if (was && panel.animate) panel.classList.add('enter');
  refreshPanel();
}

function unitPanel(units, scene) {
  const mine = units[0].side === 0 && scene.name !== 'visit';
  const groups = new Map();
  for (const unit of units) groups.set(unit.id, [...(groups.get(unit.id) || []), unit]);
  const [first] = units;
  const text = h('small', {});
  const face = groups.size === 1 ? portrait(first.item) : null;
  const life = h('i');
  live = () => {
    const alive = units.filter(unit => !unit.dead);
    const hp = alive.reduce((sum, unit) => sum + unit.hp, 0);
    const max = units.reduce((sum, unit) => sum + unit.maxHp, 0);
    face?.set(hp, max);
    life.style.transform = `scaleX(${hp / max})`;
    text.hidden = units.length === 1;
    text.textContent = `${alive.length} ${alive.length === 1 ? 'unidad' : 'unidades'}`;
  };
  const actions = [];
  if (mine) {
    const workers = units.filter(isWorker);
    if (workers.length && scene.name === 'home') actions.push(action('Talar', 'axe', () => scene.chop(workers), { main: true }));
    if (scene.name === 'battle' && units.some(canFight)) actions.push(action('Atacar', 'swords', () => scene.autoAttack(units), { main: true }));
    actions.push(action('Detener', 'circle-stop', () => units.forEach(unit => { scene.hunters?.delete(unit); scene.simulation.stop(unit); })));
    if (units.length === 1 && scene.name === 'home') {
      actions.push(action('Despedir', 'log-out', () => confirm(`Despedir a ${first.item.name}`, 'La unidad se marchará para siempre.', 'Despedir', () => scene.sell(first), { danger: true }), { danger: true }));
    }
  }
  return [
    h('strong', { class: 'name' }, groups.size === 1 ? first.item.name : 'Tu ejército'), face?.node,
    h('div', { class: 'info' }, text, face ? h('div', { class: 'facts' }, fact('swords', number(first.item.attack), 'Ataque'), fact('hourglass', number(first.item.attack_interval), 'Intervalo entre ataques'), fact('target', number(first.item.attack_range), 'Alcance'),
      fact('boots', number(first.item.velocity), 'Velocidad'), first.item.defense ? fact('shield', number(first.item.defense), 'Defensa') : null)
      : [h('div', { class: 'meter life' }, life), h('div', { class: 'groups' }, [...groups.values()].slice(0, 8).map(list => h('button', { title: `Elegir solo: ${list[0].item.name}`, onclick: () => app.engine.select(list) }, thumb(list[0].item, 48), h('b', {}, `${list.length}`))))]),
    actions.length ? desk(actions) : null].filter(Boolean);
}

function buildingPanel(entity, scene) {
  const { item } = entity;
  const { config } = eco.state;
  const facts = h('div', { class: 'facts' });
  const note = h('small', {});
  const fill = h('i');
  const meter = h('div', { class: 'meter', hidden: true }, fill);
  const queue = h('div', { class: 'queue' });
  const acts = [];
  const face = portrait(item);
  const parts = () => [h('strong', { class: 'name' }, item.name), face.node, h('div', { class: 'info' }, note, meter, facts, queue), acts.length ? desk(acts) : null].filter(Boolean);
  const key = scene.key;

  if (scene.name !== 'home' || entity.side !== 0) {
    if (item.attack) facts.append(fact('swords', number(item.attack), 'Ataque'), fact('target', number(item.attack_range), 'Alcance'));
    live = () => face.set(entity.hp, entity.maxHp);
    return parts();
  }
  if (eco.isNode(entity) || eco.isRegrowing(entity) || !item.life) face.plain(); else face.set(item.life, item.life);
  if (eco.isNode(entity)) {
    const [label, name] = { w: ['Talar', 'axe'], s: ['Picar piedra', 'pickaxe'], g: ['Picar oro', 'pickaxe'] }[item.collect_type];
    note.textContent = `Un aldeano saca ${item.collect || config.treeWood} de ${RESOURCE[item.collect_type].name}`;
    acts.push(action(label, name, () => scene.sendWorker(entity, 'harvest'), { main: true }));
    if (config.trees.includes(entity.id) || scene.world.owned(entity.x, entity.y)) acts.push(action('Quitar', 'trash-2', () => scene.sell(entity), { danger: true }));
    return parts();
  }
  if (eco.isRegrowing(entity)) {
    if (scene.world.owned(entity.x, entity.y)) acts.push(action('Quitar', 'trash-2', () => scene.sell(entity), { danger: true }));
    live = () => { note.textContent = `Vuelve a crecer en ${clock(item.activation - (eco.now() - entity.row[4]))}`; };
    return parts();
  }

  const menu = menuOf(entity);
  if (menu) acts.push(action(menu[0], menu[1], menu[2], { id: 'menu', main: true }));
  const unit = app.catalog.get(item.trains);
  if (unit?.type === 'u') acts.push(action(`Entrenar ${unit.name}`, 'users', () => scene.train(entity, unit), { id: 'train', main: true, picture: thumb(unit, 40), cost: eco.unitCost(scene.world, unit) }));
  if (eco.produces(entity)) {
    acts.push(action('Recoger', 'hand', () => { if (eco.ready(entity)) scene.collect(entity); else toast('Todavía no está listo.'); }, { id: 'collect', main: !unit }));
  }
  const ranch = Object.values(config.ranches || {}).some(ids => ids.includes(entity.id));
  if (item.unit_capacity) {
    if (ranch) acts.push(action('Traer animal', 'user-plus', () => {
      if (entity.row[6].length >= item.unit_capacity) toast('El edificio está lleno.', 'error'); else scene.sendAnimal(entity);
    }, { id: 'graze' }));
    if (!NO_WORKERS.has(entity.id)) acts.push(action('Enviar aldeano', 'user-plus', () => {
      if (entity.row[6].length >= item.unit_capacity) toast('El edificio está lleno.', 'error'); else scene.sendWorker(entity, 'enter');
    }, { id: 'enter' }));
    if (entity.row[6].length) acts.push(action('Sacar', 'door-open', () => scene.act('pop_unit', scene.alive(entity, () => key(entity))), { id: 'pop' }));
  }
  if (item.subcat_functional === 132) acts.push(action('Comerciar', 'scale', () => scene.market(), { id: 'trade', main: true }));
  const next = app.catalog.get(item.upgrades_to);
  if (next) acts.push(action('Mejorar', 'chevrons-up', () => scene.upgrade(entity, next), { id: 'upgrade', cost: [[next.cost_type, next.cost]], title: `Mejorar a ${next.name}` }));
  acts.push(action('Mover', 'move', () => app.shop.start(item, 'move', entity), { id: 'move' }));
  if (item.max_frame > 1) acts.push(action('Girar', 'rotate-cw', () => scene.act('orient', scene.alive(entity, () => key(entity))), { id: 'orient' }));
  if (!config.townHalls.includes(entity.id)) {
    acts.push(action('Almacén', 'archive', () => scene.store(entity), { id: 'store' }));
    const refund = item.cost_type === 'c' ? 0 : Math.floor(item.cost * config.sellRatio);
    acts.push(action('Vender', 'trash-2', () => confirm(`Vender ${item.name}`, refund ? `Recibirás ${number(refund)} de ${RESOURCE[item.cost_type].name}.` : 'No recibirás nada a cambio.',
      'Vender', () => scene.sell(entity), { danger: true }), { id: 'sell', danger: true }));
  }

  if (item.population) facts.append(fact('house', `+${item.population} población`));
  if (item.attack) facts.append(fact('swords', `Ataque ${item.attack}`), fact('target', `Alcance ${item.attack_range}`));
  const guests = item.unit_capacity ? fact('users', '') : null;
  if (guests) facts.append(guests);
  let queued = '';
  live = () => {
    if (guests) guests.lastChild.textContent = `${entity.row[6].length} de ${item.unit_capacity} dentro`;
    const line = entity.row[7].queue || [];
    if (eco.produces(entity)) {
      const ratio = eco.progress(entity);
      const amount = { t: 'una pieza de colección', h: 'una cría' }[item.collect_type] || `${number(eco.yieldOf(entity))} de ${RESOURCE[item.collect_type].name}`;
      note.textContent = ratio === null ? noteOf(entity) || (ranch ? 'Necesita un animal o un aldeano' : 'Necesita un aldeano para producir') : ratio === 1 ? `Listo: ${amount}` : `${amount} en ${clock(eco.timeLeft(entity))}`;
      meter.hidden = ratio === null;
      fill.style.transform = `scaleX(${ratio || 0})`;
    } else if (line.length) {
      const total = app.catalog.get(line[0][0])?.training_time || 5;
      note.textContent = `Entrenando: ${clock(line[0][1] - eco.now())}`;
      meter.hidden = false;
      fill.style.transform = `scaleX(${Math.max(0, Math.min(1, 1 - (line[0][1] - eco.now()) / total))})`;
    } else {
      note.textContent = unit?.type === 'u' ? 'Nadie en la cola' : menu ? 'Pulsa el botón grande para abrir su menú' : noteOf(entity);
      meter.hidden = true;
    }
    const signature = line.map(([id, at]) => `${id}:${at}`).join();
    if (signature === queued) return;
    queued = signature;
    queue.replaceChildren(...line.slice(0, 6).map(([id]) => thumb(app.catalog.get(id), 36)), line.length > 6 ? h('b', {}, `+${line.length - 6}`) : '');
  };
  return parts();
}

