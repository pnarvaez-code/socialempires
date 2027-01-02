// «Ir»: lleva a donde se cumple cada misión del rey. Lee el mismo contador que mide el progreso en el servidor.
import { app } from '../core/app.js';
import { sound } from '../core/audio.js';
import { keepOf } from '../scenes/common.js';
import { openBattles } from '../scenes/battle.js';
import { grazes, state } from '../game/economy.js';
import { closeSheet, toast } from './dom.js';

const PLACES = { trade: [23, 188, 189], sacrifice: [225], tame: [227], hatch: [1233], hero: [150] };
const NODES = { w: 'trees', s: 'stones', g: 'golds' };

const buildings = () => app.home.world.entities.filter(entity => !entity.unit && !entity.dead);

// Edificio propio ya puesto, para enseñarlo y elegirlo.
function show(entity, hint) {
  closeSheet();
  app.engine.camera.fly(entity.x - (entity.width || 1) / 2, entity.y - (entity.height || 1) / 2);
  app.engine.select([entity]);
  sound('tap');
  toast(hint);
}

function shop(wanted, hint) {
  const item = app.shop.products.filter(item => !item.temple && wanted(item)).sort((a, b) => a.min_level - b.min_level || a.cost - b.cost)[0];
  if (!item) return false;
  app.engine.select([]);
  app.shop.reveal(item);
  toast(hint);
  return true;
}

// `own:31x` es una subcategoría de la tienda; `own:124w`, lo que produce; `own:122`, su función.
function family(code) {
  const number = Number.parseInt(code, 10);
  const mark = /[a-z]$/.exec(code)?.[0];
  return item => item.type === 'b' && (mark === 'x' ? item.subcategory_id === number : item.subcat_functional === number && (!mark || item.collect_type === mark));
}

export function goTo({ go, hint }) {
  const [kind, code = ''] = go.split(':');
  const ids = code.split(',').map(Number);
  const either = wanted => {
    const mine = buildings().find(entity => wanted(entity.item));
    if (mine) show(mine, hint); else if (!shop(wanted, hint)) toast(hint);
  };
  if (kind === 'isle') openBattles(entry => entry.id === code);
  else if (kind === 'group') openBattles(entry => entry.group === code && !entry.won);
  else if (['skirmish', 'kill', 'slay'].includes(kind)) openBattles();
  else if (kind === 'assault' || kind === 'raid') { closeSheet(); app.tool('allies'); }
  else if (kind === 'land') { closeSheet(); app.home.showLand(); } else if (kind === 'name') { closeSheet(); app.home.rename(); }
  else if (kind === 'harvest') {
    const keep = keepOf(app.home.world) || { x: 50, y: 50 };
    const [near] = buildings().filter(entity => state.config[NODES[code]].includes(entity.id)).sort((a, b) => Math.hypot(a.x - keep.x, a.y - keep.y) - Math.hypot(b.x - keep.x, b.y - keep.y));
    if (near) show(near, hint); else toast('Ahora mismo no queda ninguno. Vuelven a crecer con el tiempo.');
  } else if (go === 'push:123') {
    // El animal propio que ya tiene rancho; si no, uno suelto; y si no, la tienda.
    const { world, beasts } = app.home;
    const homes = buildings();
    const fits = animal => homes.some(home => home.item.subcat_functional === 123 && grazes(animal, home));
    const mine = world.entities.find(entity => entity.unit && entity.side === 0 && !entity.dead && fits(entity));
    const loose = beasts.find(fits);
    if (mine) show(mine, hint);
    else if (loose) { closeSheet(); app.engine.select([]); app.engine.camera.fly(loose.x, loose.y); sound('tap'); toast(hint); } else either(family(code));
  } else if (kind === 'train') {
    const unit = code === 'worker' ? 500 : ids[0];
    either(item => item.type === 'b' && item.trains === unit);
  } else if (kind === 'people') shop(family('111'), hint);
  else if (kind === 'collect' && !code) app.tool('collect');
  else if (kind === 'staff') either(item => ids.includes(item.id));
  else if (kind === 'push' || kind === 'collect') either(family(code));
  else if (kind === 'build') {
    if (code === 'decoration') { app.shop.open({ category: 'decorations', sub: 0, text: '' }); toast(hint); } else shop(family(code), hint);
  } else if (kind === 'own') shop(family(code), hint);
  else if (kind === 'has') {
    // Lo que no se vende sale de mejorar el ayuntamiento que ya se tiene.
    if (!shop(item => ids.includes(item.id), hint)) show(keepOf(app.home.world), hint);
  } else if (PLACES[kind]) either(item => PLACES[kind].includes(item.id));
  else { closeSheet(); toast(hint); }
}
