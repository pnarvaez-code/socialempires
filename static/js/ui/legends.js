// Menús de los edificios legendarios: cementerio, templo, altares, nidos, colecciones, jinetes y hechizos.
import { app } from '../core/app.js';
import { sound } from '../core/audio.js';
import { clock, number, RESOURCE } from '../core/format.js';
import * as eco from '../game/economy.js';
import { spellLevel } from '../game/spells.js';
import { asset } from '../net/site.js';
import { art, closeDialog, dialogOpen, h, icon, openDialog, price, thumb, toast } from './dom.js';
import { figure } from './figure.js';

const rules = () => eco.state.config.legends;
const mine = () => eco.state.legends;
const item = id => app.catalog.get(id);
const titled = (id, body) => openDialog(item(id).name, body, { tone: 'wide' });
const ui = name => asset(`/assets/html5/ui/${name}.webp`);
const lead = (text, ...stats) => h('div', { class: 'lead' }, h('p', {}, text), h('div', { class: 'purses' }, stats));
const purse = (picture, text, id) => h('span', { class: 'purse', id }, picture, h('b', {}, text));
const cash = () => purse(art('cash'), number(eco.state.resources.cash));
const potions = () => purse(icon('flask-round'), number(mine().potions), 'potions');
const mana = () => purse(art('mana'), number(mine().mana), 'mana');
const empty = text => h('p', { class: 'odds' }, text);
const banner = (name, ...inside) => h('div', { class: 'banner', style: `background-image:url("${ui(name)}")` }, inside);
const wide = { tone: 'wide' };

// Unidades propias del mapa, por tipo: [[id, cantidad], …] de la más fuerte a la más débil.
function army(filter = () => true) {
  const counts = new Map();
  for (const entity of app.home.world.entities) {
    if (entity.unit && entity.side === 0 && filter(entity.item)) counts.set(entity.id, (counts.get(entity.id) || 0) + 1);
  }
  return [...counts].sort((a, b) => item(b[0]).attack - item(a[0]).attack);
}
const owned = id => app.home.world.entities.filter(entity => entity.unit && entity.side === 0 && entity.id === id).length;

// Envía la acción una sola vez y vuelve a pintar el menú con el estado nuevo.
let busy = false;
async function send(cmd, args, redraw, note = '') {
  if (busy) return null;
  busy = true;
  // Hasta que responda el servidor no se puede pulsar otra cosa: ese clic se perdería sin avisar. Al repintar vuelven.
  for (const node of document.querySelectorAll('#dialog-body button:enabled')) node.disabled = true;
  const answer = await app.home.act(cmd, args).finally(() => { busy = false; });
  if (answer) { sound('collect'); if (note) toast(note, 'good'); }
  if (dialogOpen()) redraw();
  return answer;
}
const afford = (...prices) => {
  if (eco.affordable(prices)) return true;
  toast(eco.missing(prices), 'error');
  return false;
};
const button = (label, run, { cost = null, quiet = false, id = null, disabled = false } = {}) => h('button', { class: `btn small${quiet ? ' quiet' : ''}`, id, disabled, onclick: () => { if (!cost || afford(cost)) run(); } },
  label, cost ? price(...cost, eco.enough(...cost)) : null);

// Pregunta y vuelve al menú de origen tanto al aceptar como al cancelar.
function ask(title, text, action, run, back, extra = null) {
  openDialog(title, [h('p', {}, text), extra, h('div', { class: 'actions' }, h('button', { class: 'btn quiet', onclick: back }, 'Cancelar'),
    h('button', { class: 'btn danger', id: 'confirm', onclick: () => { back(); run(); } }, action))], { back });
}

const card = (id, count, ...rest) => h('article', { class: 'tile-card unit', 'data-unit': id }, thumb(item(id)), count > 1 ? h('b', { class: 'count' }, `× ${count}`) : null, h('strong', {}, item(id).name), rest);

// Cuenta atrás viva: al llegar a cero se vuelve a pintar el menú.
function wait(until, skip, redraw) {
  const text = h('b', {}, clock(until - eco.now()));
  const timer = setInterval(() => {
    if (!text.isConnected) { clearInterval(timer); return; }
    const left = until - eco.now();
    text.textContent = clock(Math.max(0, left));
    if (left <= 0) { clearInterval(timer); redraw(); }
  }, 1000);
  return h('div', { class: 'waiting' }, icon('hourglass'), h('span', {}, 'Siguiente paso en'), text, skip);
}
const steps = (done, total) => h('div', { class: 'steps', role: 'img', 'aria-label': `${done} de ${total}` }, Array.from({ length: total }, (_, index) => h('i', { class: index < done ? 'done' : '' })));

// --------------------------------------------------------------- cementerio y héroes

export function graveyard() {
  const { graves, graveyard: room, potions: kept } = mine();
  const { potion, graves: cost, gravesStep, gravesMax } = rules();
  const total = graves.reduce((sum, [, amount]) => sum + amount, 0);
  titled(486, [
    banner('graveyard', h('span', { class: 'purse', id: 'graves' }, icon('skull'), h('b', {}, `${total} / ${room}`)), potions(), cash()),
    h('p', { class: 'hint' }, 'Aquí descansan las unidades que caen en batalla. Revívelas con pociones.'),
    graves.length ? h('div', { class: 'gallery units' }, graves.map(([id, amount]) => card(id, amount,
      h('button', { class: 'btn small', 'data-revive': id, onclick: () => {
        if (kept < item(id).potion) toast(`Te faltan ${item(id).potion - kept} pociones.`, 'error');
        else send('revive', { unit: id }, graveyard, `${item(id).name} ha vuelto a la vida.`);
      } }, 'Revivir', h('span', { class: 'price' }, icon('flask-round'), `${item(id).potion}`))))) : empty('No hay nadie enterrado. Las unidades que pierdas en tu próxima batalla aparecerán aquí.'),
    h('div', { class: 'actions' },
      room < gravesMax ? button(`+${gravesStep} tumbas`, () => send('graveyard_expand', {}, graveyard), { cost: ['c', cost], quiet: true, id: 'more-graves' }) : null,
      button('Comprar poción', () => send('potion_buy', {}, graveyard), { cost: ['c', potion], id: 'buy-potion' }))]);
}

export function heroGrave() {
  const { deadHeroes } = mine();
  titled(239, [
    lead('Los héroes que caen en batalla se reviven aquí con oro.', purse(art('gold'), number(eco.state.resources.coins))),
    deadHeroes.length ? h('div', { class: 'gallery units' }, deadHeroes.map(([id, amount]) => card(id, amount,
      button('Revivir', () => send('hero_revive', { unit: id }, heroGrave, `${item(id).name} ha vuelto a la vida.`), { cost: ['g', item(id).hero * rules().heroGold] })))) : empty('Ningún héroe ha caído.')]);
}

export function heroAltar() {
  titled(150, [lead('Contrata héroes. Si caen en batalla, la tumba de los héroes los revive.', cash()),
    h('div', { class: 'gallery units' }, rules().heroes.map(id => card(id, 1, h('small', {}, `Ataque ${item(id).attack} · Vida ${number(item(id).life)}`),
      button('Contratar', () => send('hero_buy', { unit: id }, heroAltar, `${item(id).name} se une a tu imperio.`), { cost: ['c', item(id).hero] }))))]);
}

// --------------------------------------------------------------- altar de sacrificio

const ransom = unit => (unit.cost_type === 'g' ? Math.floor(unit.cost / 20) : 0);
export function altar() {
  // Primero las que devuelven oro: es difícil entregar un dragón por error.
  const units = army(unit => unit.subcat_functional !== 81).sort((a, b) => (ransom(item(b[0])) > 0) - (ransom(item(a[0])) > 0) || item(a[0]).attack - item(b[0]).attack);
  const offer = (id, count) => {
    let amount = 1;
    const label = h('b', {});
    const reward = h('span', {});
    const change = delta => {
      amount = Math.max(1, Math.min(count, 50, amount + delta));
      label.textContent = `${amount} / ${count}`;
      reward.replaceChildren('Recibirás ', price('g', ransom(item(id)) * amount));
    };
    change(0);
    ask(`Sacrificar: ${item(id).name}`, 'La unidad desaparece para siempre y no pasa por el cementerio.', 'Sacrificar', () => send('sacrifice', { unit: id, amount }, altar), altar,
      h('div', { class: 'offer' }, thumb(item(id)), h('span', { class: 'stepper' }, h('button', { 'aria-label': 'Menos', onclick: () => change(-1) }, icon('minus')), label, h('button', { 'aria-label': 'Más', id: 'more', onclick: () => change(1) }, icon('plus'))), reward));
  };
  titled(225, [lead('Entrega unidades que ya no necesites y recupera una parte de su oro.', purse(art('gold'), number(eco.state.resources.coins))),
    units.length ? h('div', { class: 'gallery units' }, units.map(([id, count]) => card(id, count,
      h('button', { class: 'btn small', 'data-offer': id, onclick: () => offer(id, count) }, 'Sacrificar', price('g', ransom(item(id))))))) : empty('No tienes unidades en el mapa.')]);
}

// --------------------------------------------------------------- templos: dragón supremo, Cuyo, John y Pedro

const SUPREME = 1394;
const TEMPLES = {
  [SUPREME]: { ask: 'El dragón se queda en el templo para siempre.', call: 'Invocar al dragón supremo', done: '¡El dragón supremo ha despertado!' },
  9510: { ask: 'Se queda en el templo para siempre.', call: 'Invocar a Cuyo', done: '¡Cuyo ha acudido a tu llamada!' },
  9511: { ask: 'Se queda en el templo para siempre.', call: 'Invocar a John Narváez', done: '¡John Narváez ha acudido a tu llamada!' },
  9512: { ask: 'Se queda en el templo para siempre.', call: 'Invocar a Pedro Narváez', done: '¡Pedro Narváez ha acudido a tu llamada!' },
};

export const temple = () => shrine(SUPREME);
export function shrine(home) {
  const { done, until } = mine().temples[home];
  const { temples, templeSkip } = rules();
  const { unit: hero, steps: list, cash: prices } = temples[home];
  const all = mine().templeFinish[home];
  const words = TEMPLES[home];
  const again = () => shrine(home);
  const waiting = until > eco.now();
  const complete = done.length === list.length;
  const have = { g: 'coins', s: 'stone', w: 'wood', f: 'food', c: 'cash' };
  const step = ([kind, what], index) => {
    const unit = kind === 'u' || kind === 'i' ? item(what) : null;
    const count = kind === 'u' ? owned(what) : kind === 'i' ? Number(app.shop.stored[what]) || 0 : kind === 'm' ? mine().mana : eco.state.resources[have[kind]];
    const enough = count >= (unit ? 1 : what);
    const give = () => send('temple_offer', { temple: home, step: index }, again, 'El templo acepta tu ofrenda.');
    const offer = () => {
      if (kind === 'u') ask(`Entregar: ${unit.name}`, words.ask, 'Entregar', give, again);
      else give();
    };
    const finished = done.includes(index);
    const pay = () => send('temple_offer', { temple: home, step: index, cash: 1 }, again, 'El templo acepta tu ofrenda.');
    const label = kind === 'm' ? 'maná' : unit ? '' : RESOURCE[kind].name;
    return h('article', { class: `tile-card step${finished ? ' done' : ''}`, 'data-step': index }, unit ? thumb(unit) : art(kind === 'm' ? 'mana' : RESOURCE[kind].art),
      h('strong', {}, unit ? unit.name : `${number(what)} de ${label}`),
      finished ? h('span', { class: 'state' }, icon('check'), 'Entregado')
        : enough ? h('button', { class: 'btn small', disabled: waiting, onclick: offer }, 'Entregar')
          : kind === 'i' ? h('button', { class: 'btn small quiet', onclick: () => collections(again) }, 'Ver colección')
            : h('span', { class: 'lack' }, icon('lock'), unit ? 'No lo tienes' : `Tienes ${number(count)}`),
      !finished && !enough && kind !== 'c' ? h('button', { class: 'btn small pay', disabled: waiting, onclick: () => { if (afford(['c', prices[index]])) pay(); } }, 'Pagar', price('c', prices[index], eco.enough('c', prices[index]))) : null);
  };
  titled(home, [
    h('div', { class: 'summon' }, thumb(item(hero)), h('div', {}, h('strong', {}, item(hero).name), h('small', {}, `Ataque ${number(item(hero).attack)} · Vida ${number(item(hero).life)} · Población ${item(hero).population}`), steps(done.length, list.length)),
      h('div', { class: 'purses' }, mana(), cash())),
    complete ? h('button', { class: 'btn gold', id: 'summon', onclick: () => send('temple_summon', { temple: home }, again, words.done) }, icon('flame'), words.call)
      : waiting ? wait(until, button('Saltar', () => send('temple_skip', { temple: home }, again), { cost: ['c', templeSkip], quiet: true, id: 'temple-skip' }), again)
        : h('p', { class: 'hint' }, 'Entrega las doce ofrendas en el orden que quieras. Entre una y otra pasan 48 horas.'),
    h('div', { class: 'gallery units' }, list.map(step)),
    complete ? null : h('div', { class: 'actions rush' }, h('span', { class: 'hint' }, 'Entrega de una vez todo lo que falta, sin esperas y sin gastar tus unidades:'),
      button('Completar con cash', () => ask(`Completar: ${item(home).name}`, 'Se pagan con cash todas las ofrendas que faltan y las esperas. Después solo queda invocar.', 'Completar con cash',
        () => send('temple_finish', { temple: home, cost: all }, again, 'El templo acepta todas tus ofrendas.'), again, h('p', {}, price('c', all))), { cost: ['c', all], id: 'temple-finish' })),
    manaShop(again)].filter(Boolean));
}
function manaShop(redraw) {
  const [amount, gems, gold] = rules().mana;
  return h('div', { class: 'actions' }, h('span', { class: 'hint' }, `Comprar ${amount} de maná:`),
    button('', () => send('mana_buy', { with: 'gold' }, redraw), { cost: ['g', gold], quiet: true }), button('', () => send('mana_buy', { with: 'cash' }, redraw), { cost: ['c', gems], id: 'buy-mana' }));
}

// --------------------------------------------------------------- nidos

const NESTS = { dragon: [1233, 'Cría tus propios dragones: aliméntalos y cuídalos diez veces.'], monster: [1255, 'Cría tus propios monstruos: aliméntalos y cuídalos diez veces.'] };
function nest(name) {
  const redraw = () => nest(name);
  const { active, unit, step, until, skip } = mine().nests[name];
  const { units, gold, cash: gems } = rules().nests[name];
  const { nestSteps } = rules();
  const [id, text] = NESTS[name];
  const args = extra => ({ nest: name, ...extra });
  const now = item(units[unit]);
  titled(id, [
    active ? lead(text, cash()) : null,
    active ? h('div', { class: 'summon' }, thumb(now), h('div', {}, h('strong', {}, now.name), h('small', {}, `Ataque ${now.attack} · Vida ${number(now.life)}`), steps(step, nestSteps)))
      : banner(`nest-${name}`),
    !active ? [h('p', {}, 'El nido está dormido. Despiértalo para empezar a criar.'), h('div', { class: 'actions' },
      button('Despertar', () => send('nest_wake', args({ with: 'gold' }), redraw), { cost: ['g', gold], quiet: true, id: 'wake-gold' }), button('Despertar', () => send('nest_wake', args({ with: 'cash' }), redraw), { cost: ['c', gems], id: 'wake-cash' }))]
      : step >= nestSteps ? h('button', { class: 'btn gold', id: 'hatch', onclick: () => send('nest_hatch', args(), redraw, `${now.name} ya es tuyo.`) }, icon('sparkles'), 'Recoger')
        : until > eco.now() ? wait(until, button('Saltar', () => send('nest_skip', args(), redraw), { cost: ['c', skip], quiet: true, id: 'nest-skip' }), redraw)
          : h('button', { class: 'btn', id: 'care', onclick: () => send('nest_care', args(), redraw) }, icon(step % 2 ? 'heart' : 'hand'), step % 2 ? 'Cuidar' : 'Alimentar'),
    h('div', { class: 'parade' }, units.map((kind, index) => h('span', { class: active && index < unit ? 'done' : active && index === unit ? 'now' : '', title: item(kind).name }, thumb(item(kind), 64), active && index < unit ? icon('check') : null)))].flat());
}
export const dragonNest = () => nest('dragon');
export const monsterNest = () => nest('monster');

// --------------------------------------------------------------- jinetes

export function riderAcademy() {
  const { number: current, step, until } = mine().rider;
  const { riders } = rules();
  const rider = riders.find(entry => entry.number === current);
  titled(1345, [lead('Forma jinetes capaces de montar dragones adultos.', cash()),
    ...(rider ? [h('div', { class: 'summon' }, thumb(item(rider.unit)), h('div', {}, h('strong', {}, item(rider.unit).name), steps(step, rider.steps))),
      step >= rider.steps ? h('button', { class: 'btn gold', id: 'rider-finish', onclick: () => send('rider_finish', {}, riderAcademy, `${item(rider.unit).name} se une a tu imperio.`) }, icon('sparkles'), 'Recoger')
        : until > eco.now() ? wait(until, button('Saltar', () => send('rider_skip', {}, riderAcademy), { cost: ['c', rider.cash], quiet: true, id: 'rider-skip' }), riderAcademy)
          : h('button', { class: 'btn', id: 'rider-train', onclick: () => send('rider_train', {}, riderAcademy) }, icon('swords'), 'Entrenar')]
      : [h('div', { class: 'gallery' }, riders.map(entry => card(entry.unit, 1, h('small', {}, `${entry.steps} entrenamientos de 15 horas`),
        h('button', { class: 'btn small', 'data-rider': entry.number, disabled: eco.state.resources.level < entry.level, onclick: () => send('rider_pick', { rider: entry.number }, riderAcademy) },
          eco.state.resources.level < entry.level ? `Nivel ${entry.level}` : 'Elegir'))))])]);
}

export function dragonRiding() {
  const { tamed } = rules();
  const dragons = army(unit => tamed[unit.id]);
  titled(1346, [lead('Une un dragón con su jinete para crear una unidad más fuerte. Los dos se convierten en ella.'),
    dragons.length ? h('div', { class: 'gallery' }, dragons.map(([id, count]) => {
      const [rider, unit] = tamed[id];
      const has = owned(rider) > 0;
      return h('article', { class: 'tile-card fusion', 'data-dragon': id }, h('div', {}, thumb(item(id), 64), icon('plus'), thumb(item(rider), 64)), thumb(item(unit)), h('strong', {}, item(unit).name),
        h('small', {}, `Ataque ${item(unit).attack} · Vida ${number(item(unit).life)}`), count > 1 ? h('b', { class: 'count' }, `× ${count}`) : null,
        has ? h('button', { class: 'btn small', onclick: () => send('tame', { dragon: id }, dragonRiding, `${item(unit).name} se une a tu imperio.`) }, 'Unir') : h('span', { class: 'lack' }, icon('lock'), `Falta: ${item(rider).name}`));
    })) : empty('No tienes dragones que se puedan montar. Críalos en el nido de dragones.')]);
}

// --------------------------------------------------------------- mezclador de almas

// Como en 2011: las dos almas entran en la máquina, entre el humo asoma la silueta de lo que va a salir y «Potenciar»
// la cambia por otra más fuerte pagando cash. Lo que sale lo decide y lo recuerda el servidor.
let pair = null;
let shown = 0; // Última silueta enseñada: el humo solo estalla cuando cambia.
const same = (one, two) => one?.length === two?.length && one.every((id, index) => id === two[index]);

function stage(left, right, ...middle) {
  return h('div', { class: 'altar', style: `background-image:url("${ui('mixer')}")` }, left, h('div', { class: 'vision' }, middle), right);
}
const smoke = kind => h('i', { class: `smoke ${kind}`, style: `background-image:url("${ui('smoke')}")` });

export function soulMixer() {
  const { level, boosts } = rules().mixer;
  const units = army(unit => unit.soul > 0 && unit.subcat_functional !== 71);
  const ready = mine().mix;
  pair ||= ready ? [...ready.pair] : [];
  // Si entretanto se perdió alguna de las elegidas, sale de la mezcla.
  pair = pair.filter((id, index) => owned(id) > pair.slice(0, index).filter(other => other === id).length);
  const brew = ready && same(ready.pair, pair) ? ready : null;
  const locked = eco.state.resources.level < level;
  const settle = () => (pair.length === 2 ? send('mix_souls', { a: pair[0], b: pair[1] }, soulMixer) : soulMixer());
  const remove = index => {
    const go = () => { pair.splice(index, 1); soulMixer(); };
    if (brew?.level) ask(item(1529).name, 'Si cambias las unidades perderás las potenciaciones aplicadas. ¿Continuar?', 'Cambiar', go, soulMixer);
    else go();
  };
  const slot = index => h('div', { class: 'soul' }, h('button', { class: 'slot', 'aria-label': pair[index] ? `Quitar ${item(pair[index]).name}` : 'Hueco libre', disabled: !pair[index], onclick: () => remove(index) },
    pair[index] ? [thumb(item(pair[index])), icon('x')] : icon('plus')), h('b', {}, pair[index] ? item(pair[index]).name : 'Sin unidad'));
  const fresh = brew && shown !== brew.unit;
  shown = brew?.unit || 0;
  const cost = boosts[Math.min(brew?.level || 0, boosts.length - 1)];
  titled(1529, [
    stage(slot(0), slot(1), brew ? figure(item(brew.unit), fresh ? 'dark fresh' : 'dark') : null, brew ? (fresh ? smoke('burst') : null) : pair.length ? smoke('waiting-soul') : null,
      brew?.level ? h('b', { class: 'powered' }, `Potenciada × ${brew.level}`) : null),
    h('p', { class: 'hint' }, locked ? `Necesitas el nivel ${level}.` : brew ? 'Esta es la silueta de lo que va a salir. Potencia la mezcla para cambiarla por una unidad más poderosa.'
      : pair.length === 2 ? 'Vuelve a elegir las unidades para mezclar.' : 'Elige dos unidades para mezclar. Cuanto más fuertes sean, mejor será el resultado.'),
    h('div', { class: 'actions' },
      button('Potenciar', () => send('mix_boost', {}, soulMixer).then(answer => { if (answer) sound('level'); }), { cost: ['c', cost], id: 'mix-boost', disabled: locked || !brew }),
      h('button', { class: 'btn', id: 'mix', disabled: locked || !brew, onclick: () => ask('Mezclar almas', 'Las dos unidades desaparecen y se fusionan en la nueva.', 'Mezclar', () => blend(brew), soulMixer) }, 'Mezclar')),
    brew ? null : units.length ? h('div', { class: 'gallery units pick' }, units.map(([id, count]) => {
      const left = count - pair.filter(other => other === id).length;
      return h('button', { class: 'tile-card unit', 'data-soul': id, disabled: locked || !left || pair.length > 1, onclick: () => { pair.push(id); settle(); } }, thumb(item(id)), left > 1 ? h('b', { class: 'count' }, `× ${left}`) : null, h('strong', {}, item(id).name));
    })) : empty('No tienes unidades en el mapa.')]);
}

// La silueta toma color entre el humo y se presenta con su nombre; «Obtener» lleva hasta ella en el mapa.
async function blend(brew) {
  const before = new Set(app.home.world.entities);
  const answer = await send('mix', { unit: brew.unit }, () => {});
  if (!answer?.result) { soulMixer(); return; }
  const souls = brew.pair.map(id => h('div', { class: 'soul spent' }, h('span', { class: 'slot' }, thumb(item(id)))));
  const born = item(answer.result.unit);
  const entity = app.home.world.entities.find(other => !before.has(other) && other.id === born.id);
  pair = [];
  shown = 0;
  sound('level');
  titled(1529, [
    stage(souls[0], souls[1], figure(born, 'bright'), smoke('burst')),
    h('div', { class: 'born' }, h('strong', {}, born.name), h('small', {}, `Ataque ${born.attack} · Vida ${number(born.life)}`)),
    h('div', { class: 'actions' }, h('button', { class: 'btn quiet', onclick: soulMixer }, 'Mezclar otra vez'),
      h('button', { class: 'btn', id: 'mix-get', onclick: () => { closeDialog(); if (entity && !entity.dead) { app.engine.select([entity]); app.engine.camera.fly(entity.x, entity.y); } } }, 'Obtener'))]);
}

// --------------------------------------------------------------- colecciones

const SOURCES = ['matando trolls', 'venciendo a jefes de isla', 'atacando a vecinos', 'recolectando madera, piedra y oro', 'en cofres y la mina del tesoro', 'ganando batallas'];
const piece = (collection, index) => h('i', { class: 'piece', style: `background-image:url("${ui('pieces')}");background-position:${index * 25}% ${collection / 22 * 100}%` });

export function collections(back = null) {
  const top = document.getElementById('collections') ? document.getElementById('dialog-body').scrollTop : 0;
  const { collections: list } = rules();
  const { collections: kept, prices } = mine();
  const redraw = () => collections(back);
  // Primero las que ya se pueden cobrar y luego las más avanzadas.
  const order = list.map((entry, index) => ({ ...entry, index, have: kept[index].slice(1).filter(Boolean).length }))
    .sort((a, b) => (b.have === 5) - (a.have === 5) || b.have - a.have || a.index - b.index);
  openDialog('Colecciones', [
    lead('Reúne las cinco piezas y cambia cada colección por su premio. Llega a Construir → Almacén.', cash()),
    h('div', { class: 'collections', id: 'collections' }, order.map(({ index, name, reward, pieces, sources, have }) => {
      const claim = extra => send('collection_claim', { collection: index + 1, ...extra }, redraw);
      const places = [...new Set(sources)].map(source => SOURCES[source]);
      return h('article', { class: `collection${have === 5 ? ' ready' : ''}`, 'data-collection': index + 1 },
        h('header', {}, thumb(item(reward), 60), h('div', {}, h('strong', {}, name), h('small', {}, `Premio: ${item(reward).name}`)),
          have === 5 ? h('button', { class: 'btn small gold', onclick: () => claim() }, 'Cobrar premio')
            : prices[index] ? button('Completar', () => claim({ with: 'cash' }), { cost: ['c', prices[index]], quiet: true }) : null),
        h('div', { class: 'pieces' }, pieces.map((label, position) => {
          const amount = kept[index][position + 1];
          return h('span', { class: amount ? '' : 'missing', title: label }, piece(index, position), h('small', {}, label), amount > 1 ? h('b', { class: 'count' }, `× ${amount}`) : null);
        })),
        h('small', { class: 'where' }, 'Se encuentra ', places.map((place, position) => [position ? ' · ' : '', h('span', {}, place)]).flat()));
    }))], { ...wide, back });
  document.getElementById('dialog-body').scrollTop = top;
}

// Aviso con el dibujo de la pieza recién encontrada.
export function found({ collection, piece: index }) {
  const entry = rules().collections[collection - 1];
  toast(`Has encontrado: ${entry.pieces[index - 1]} (${entry.name}).`, 'good');
}

// --------------------------------------------------------------- hechizos

export function wizardry() {
  const { magics } = mine();
  const { spells } = rules();
  const { level } = eco.state.resources;
  titled(416, [
    lead('Aprende hechizos y lánzalos en tus batallas. Con cash los aprendes antes de tener el nivel.', mana(), cash()),
    h('div', { class: 'spellbook' }, spells.map(spell => {
      const uses = magics[spell.id];
      const known = uses !== undefined;
      const rank = spellLevel(uses || 0);
      const learn = mode => send('spell_learn', { spell: spell.id, with: mode }, wizardry, `Has aprendido: ${spell.name}.`);
      return h('article', { class: `spell${known ? ' known' : ''}`, 'data-spell': spell.id }, h('img', { src: ui(spell.img), alt: '', width: 72, height: 72 }),
        h('div', {}, h('strong', {}, spell.name), h('small', {}, spell.text),
          h('span', { class: 'spell-foot' }, h('span', { class: 'price' }, art('mana'), `${spell.mana}`),
            known ? h('span', { class: 'state' }, icon('check'), `Rango ${rank}`)
              : [level < spell.level ? h('span', { class: 'lack' }, icon('lock'), `Nivel ${spell.level}`) : button('Aprender', () => learn('gold'), { cost: ['g', spell.gold], quiet: true }),
                button('Aprender', () => learn('cash'), { cost: ['c', spell.cash] })])));
    })),
    manaShop(wizardry)]);
}
