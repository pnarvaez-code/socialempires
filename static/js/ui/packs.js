// Paquetes de oferta y cajas misteriosas del juego original, en la pestaña Noticias de la tienda.
import { app } from '../core/app.js';
import { RESOURCE } from '../core/format.js';
import { asset } from '../net/site.js';
import { affordable, missing, state } from '../game/economy.js';
import { sound } from '../core/audio.js';
import { closeDialog, h, openDialog, price, thumb, toast } from './dom.js';

const SINGLE = 0;
const LUCKY = 1;
const BANNERS = new Set([1, 3, 5, 6, 7, 11, 33, 65, 71]);
const SIZES = ['Caja pequeña', 'Caja mediana', 'Caja grande'];
const PROMISES = ['1 premio al azar', '2 premios al azar', '1 premio raro seguro y 3 al azar'];
const DRAGON = /\b(dragon|draggy)\b/;
const itemOf = id => app.catalog.get(Number(id));
// Todos los premios posibles, de más a menos raro.
const prizes = pack => (pack.kind === SINGLE ? pack.items : pack.kind === LUCKY ? pack.items.map(([id]) => id) : pack.items.flat()).map(itemOf).filter(Boolean);
const chance = (pack, index) => Number(pack.items[index][1]) - (index ? Number(pack.items[index - 1][1]) : 0);

function groupOf(pack) {
  const all = prizes(pack);
  return all.filter(item => DRAGON.test(item.groups || '')).length * 2 > all.length ? 'dragons' : pack.kind === SINGLE ? 'packs' : 'boxes';
}
export const packGroups = () => [['dragons', 'Dragones'], ['packs', 'Paquetes'], ['boxes', 'Cajas misteriosas']];

function nameOf(pack) {
  if (pack.name) return pack.name;
  const star = pack.kind === LUCKY ? itemOf([...pack.items].sort((a, b) => chance(pack, pack.items.indexOf(a)) - chance(pack, pack.items.indexOf(b)))[0][0]) : prizes(pack)[0];
  return pack.kind === SINGLE ? `Pack: ${star?.name ?? ''}` : `Caja misteriosa: ${star?.name ?? ''}`;
}

const RANK = ['dragons', 'packs', 'boxes'];
export const packCards = sub => [...state.config.packs].sort((a, b) => RANK.indexOf(groupOf(a)) - RANK.indexOf(groupOf(b)) || BANNERS.has(b.id) - BANNERS.has(a.id)).filter(pack => !sub || groupOf(pack) === sub).map(pack => () => card(pack));

function card(pack) {
  const name = nameOf(pack);
  const shown = [...new Set(prizes(pack))];
  return h('button', { class: `card pack ${groupOf(pack)}`, 'data-pack': pack.id, title: name, onclick: () => details(pack) },
    BANNERS.has(pack.id) ? h('img', { class: 'flyer', src: asset(`/assets/html5/ui/pack-${pack.id}.webp`), alt: name })
      : h('span', { class: 'flyer drawn' }, shown.slice(0, 5).map(item => thumb(item, 64)), h('em', {}, name)),
    h('span', { class: 'fact' }, h('i', {}, pack.kind === SINGLE ? `${pack.items.length} artículos` : `${shown.length} premios posibles`),
      h('span', {}, pack.prices.length > 1 ? h('i', {}, 'Desde') : null, price('c', pack.prices[0], affordable([['c', pack.prices[0]]])))));
}

function details(pack) {
  const tally = new Map();
  for (const item of prizes(pack)) tally.set(item, (tally.get(item) || 0) + 1);
  const prize = (item, note) => h('div', { class: 'prize', title: item.name }, thumb(item, 96), h('strong', {}, item.name), note ? h('small', {}, note) : null);
  const gallery = entries => h('div', { class: 'prizes' }, entries.map(([item, note]) => prize(item, note)));
  const lists = pack.kind === SINGLE ? [h('p', {}, 'Recibes todo esto. Va directo a tu almacén.'), gallery([...tally].map(([item, amount]) => [item, `× ${amount}`]))]
    : pack.kind === LUCKY ? [h('p', {}, 'Te toca uno de estos premios al azar. Va directo a tu almacén.'), gallery(pack.items.map(([id], index) => [itemOf(id), `${+chance(pack, index).toFixed(1)} %`]).filter(([item]) => item))]
      : [h('p', {}, 'Cuanto mayor es la caja, más premios. Van directos a tu almacén.'),
        ...pack.items.flatMap((tier, index) => [h('h3', {}, ['Raros', 'Poco comunes', 'Comunes'][index]), gallery([...new Set(tier)].map(id => [itemOf(id)]).filter(([item]) => item))])];
  const extras = [...pack.extras.map(([kind, amount]) => `${amount} de ${RESOURCE[kind].name}`), pack.mana ? `${pack.mana} de maná` : null].filter(Boolean);
  openDialog(nameOf(pack), [h('div', { class: 'pack-list' }, lists), extras.length ? h('p', {}, `Además: ${extras.join(', ')}.`) : null,
    h('div', { class: 'actions packs-buy' }, pack.prices.map((cost, size) => h('button', { class: 'btn', 'data-size': size, onclick: event => purchase(pack, size, event.currentTarget) },
      h('span', {}, pack.prices.length > 1 ? SIZES[size] : 'Comprar', pack.prices.length > 1 ? h('small', {}, PROMISES[size]) : null), price('c', cost, affordable([['c', cost]])))))]);
}

async function purchase(pack, size, button) {
  const cost = [['c', pack.prices[size]]];
  if (!affordable(cost)) { toast(missing(cost), 'error'); return; }
  button.disabled = true;
  const answer = await app.home.act('pack_buy', { pack: pack.id, size });
  if (!answer) { button.disabled = false; return; }
  if (!answer.result) { closeDialog(); app.shop.open({ category: 'storage', sub: 0, text: '' }); return; }
  sound('level');
  const tally = new Map();
  for (const id of answer.result.items) tally.set(itemOf(id), (tally.get(itemOf(id)) || 0) + 1);
  openDialog('¡Ya es tuyo!', [h('div', { class: 'prizes won' }, [...tally].map(([item, amount]) => h('div', { class: 'prize', title: item.name }, thumb(item, 128), h('strong', {}, item.name), amount > 1 ? h('small', {}, `× ${amount}`) : null))),
    h('p', {}, 'Lo tienes en el almacén, listo para colocarlo en el mapa.'),
    h('div', { class: 'actions' }, h('button', { class: 'btn quiet', onclick: () => details(pack) }, 'Volver al paquete'),
      h('button', { class: 'btn', id: 'pack-storage', onclick: () => { closeDialog(); app.shop.open({ category: 'storage', sub: 0, text: '' }); } }, 'Ir al almacén'))]);
}
