// Tienda «Construir» del juego original, almacén y colocación de edificios sobre el mapa.
import { app } from '../core/app.js';
import { clock, number, RESOURCE } from '../core/format.js';
import { tr } from '../core/i18n.js';
import { sound } from '../core/audio.js';
import { asset } from '../net/site.js';
import { affordable, freePopulation, missing, state } from '../game/economy.js';
import { $, closeDialog, closeSheet, h, icon, openDialog, openSheet, price, sheetOpen, thumb, toast } from './dom.js';
import { shrine } from './legends.js';
import { packCards, packGroups } from './packs.js';

const TABS = [['news', 'Noticias'], ['village', 'Edificios'], ['decorations', 'Decoraciones'], ['defense', 'Defensa'], ['attack', 'Ataque'],
  ['characters', 'Personajes'], ['expand', 'Expandir'], ['storage', 'Almacén'], ['wonders', 'Maravillas']];
const TAB_OF = { 1: 'village', 2: 'defense', 3: 'attack', 4: 'decorations', 5: 'wonders' };
// Las civilizaciones no tienen categoría propia: cada edificio va con los que sirven para lo mismo.
const TOWER = 21;
const WALL = 22;
const CASTLE = 23;
const CIVILIZATION = 121;
const WONDER = 51;
const LANDMARKS = [1344, 1527]; // Social Wars y Ciudad Dragón: entre cientos de civilizaciones no había quien las encontrara.
const DEFENSES = { 211: TOWER, 221: WALL, 231: CASTLE, 1711: TOWER };
const KINDS = [['dragon', 'Dragones'], ['rider', 'Jinetes de dragón'], ['draggy', 'Dragoncitos'], ['god', 'Dioses y colosos'], ['ranged', 'A distancia'],
  ['melee', 'Cuerpo a cuerpo'], ['siege', 'Asedio'], ['other', 'Otros']];
const CARD = [158, 176]; // Tamaño mínimo de una ficha para decidir cuántas caben por página.
const LAST = 'social-empires-last'; // Último artículo comprado en este dispositivo.
const UNIQUE = [373, 1463]; // Las máquinas del clima y del tiempo: el servidor solo deja una de cada.
const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

function kindOf(item) {
  const groups = item.groups || '';
  if (/\bdragon\b/.test(groups)) return /jinete|rider/i.test(`${item.img} ${item.name}`) ? 'rider' : 'dragon';
  if (/\bdraggy\b/.test(groups)) return 'draggy';
  if (/\b(god|colossus)\b/.test(groups)) return 'god';
  return ['siege', 'ranged', 'melee'].find(kind => groups.includes(kind)) || 'other';
}

// Pestaña y filtro de cada artículo.
function place(item) {
  if (item.type === 'u') return ['characters', kindOf(item)];
  if (item.in_store === 2) return ['troll', 0];
  if (LANDMARKS.includes(item.id)) return ['wonders', WONDER];
  if (TAB_OF[item.category_id] && item.category_id !== 2) return [TAB_OF[item.category_id], item.subcategory_id];
  const defense = DEFENSES[item.subcat_functional] || (item.category_id === 2 ? item.subcategory_id : 0);
  if (defense) return ['defense', defense];
  if (item.subcat_functional === 411) return ['decorations', CIVILIZATION];
  return [Math.floor(item.subcat_functional / 100) === 3 ? 'attack' : 'village', CIVILIZATION];
}

export class Shop {
  constructor({ buy, placeStored, sellStored, move, land, battles }) {
    Object.assign(this, { buy, placeStored, sellStored, move, land, battles });
    this.stored = {};
    this.cheap = {}; // Lo que costaron los que no salieron de la tienda: paquetes, mezclador y establo.
    this.view = { category: 'village', sub: 0, text: '', page: 0, focus: 0 };
    try { this.last = Number(localStorage.getItem(LAST)); } catch { this.last = 0; }
    this.shelves = new Map();
    this.products = app.items.filter(item => item.in_store || item.temple);
    for (const item of this.products) {
      const [tab, sub] = place(item);
      item.shelf = sub;
      if (!this.shelves.has(tab)) this.shelves.set(tab, []);
      this.shelves.get(tab).push(item);
    }
    for (const [tab, items] of this.shelves) {
      items.sort(tab === 'characters' ? (a, b) => a.cost_type.localeCompare(b.cost_type) * -1 || a.cost - b.cost || a.id - b.id
        : (a, b) => (a.shelf === CIVILIZATION) - (b.shelf === CIVILIZATION) || a.shelf - b.shelf || a.display_order - b.display_order || a.id - b.id);
    }
    // «Maravillas» es la última pestaña y en el móvil queda fuera de la pantalla: también abren estas dos.
    const landmarks = this.products.filter(item => LANDMARKS.includes(item.id));
    for (const tab of ['village', 'decorations']) this.shelves.get(tab)?.unshift(...landmarks);
    addEventListener('resize', () => { if (document.body.dataset.sheet === 'shop') this.fill(); });
  }

  // Filtros de la pestaña, como los rótulos «Todo · Torretas · Muros» del original.
  filters(tab) {
    if (tab === 'news') return packGroups();
    const items = this.shelves.get(tab) || [];
    if (tab === 'characters') return KINDS.filter(([id]) => items.some(item => item.shelf === id));
    const names = new Map(state.config.categories.flatMap(entry => entry.sub));
    names.set(CIVILIZATION, 'Civilizaciones');
    return [...new Set(items.map(item => item.shelf))].filter(id => names.has(id)).map(id => [id, names.get(id)]);
  }

  // «Build» se abre en la página de lo último que se compró.
  enter() {
    const item = this.products.find(({ id }) => id === this.last);
    if (item) this.reveal(item); else this.open();
  }
  // Abre la tienda en la página de un artículo.
  reveal(item) {
    this.open({ category: place(item)[0], sub: 0, text: '', focus: item.id });
  }
  remember(item) {
    this.last = item.id;
    try { localStorage.setItem(LAST, item.id); } catch { /* sin almacenamiento */ }
  }

  open(view = {}) {
    Object.assign(this.view, { page: 0, focus: 0 }, view);
    const { category: current, sub, text } = this.view;
    const choose = change => () => this.open({ text: '', ...change });
    const amount = Object.values(this.stored).reduce((sum, value) => sum + value, 0);
    const search = h('input', { type: 'search', id: 'shop-search', placeholder: 'Buscar edificio o unidad', value: text, 'aria-label': 'Buscar en la tienda',
      oninput: event => { Object.assign(this.view, { text: event.target.value, page: 0, focus: 0 }); this.fill(); } });
    const filters = this.filters(current);
    const turn = (step, id, label) => h('button', { class: `turn ${id}`, id, 'aria-label': label, onclick: () => { this.view.page += step; this.view.focus = 0; this.fill(); } });
    openSheet('shop', 'Construir', [
      h('div', { class: 'tabs', role: 'tablist' }, TABS.map(([id, name]) => h('button', { class: 'tab', role: 'tab', id: `tab-${id}`, title: name,
        'aria-selected': String(id === current || (id === 'expand' && current === 'troll')), onclick: choose({ category: id, sub: 0 }) },
      id === 'expand' ? icon('expand') : h('img', { src: asset(`/assets/html5/ui/shop-${id}.webp`), alt: '' }),
      h('span', {}, name), id === 'storage' && amount ? h('b', { class: 'badge' }, amount > 99 ? '99+' : amount) : null))),
      h('div', { class: 'filters' }, h('div', { class: 'chips' }, filters.length > 1 ? [[0, 'Todo'], ...filters].map(([id, name]) => h('button', {
        class: 'chip', 'aria-pressed': String(id === sub), onclick: choose({ sub: id }) }, name)) : null),
      h('label', { class: 'search' }, icon('search'), search)),
      h('div', { class: 'shelf' }, turn(-1, 'shop-prev', 'Página anterior'), h('div', { class: 'cards', id: 'shop-cards' }), turn(1, 'shop-next', 'Página siguiente')),
      h('p', { id: 'shop-page' })]);
    this.fill();
    const tab = document.querySelector('.tab[aria-selected="true"]');
    if (tab) tab.parentElement.scrollLeft = tab.offsetLeft - tab.parentElement.offsetLeft - 60;
    this.swipe($('shop-cards'));
  }

  swipe(box) {
    let from = null;
    box.addEventListener('pointerdown', event => { from = event.clientX; });
    box.addEventListener('pointerup', event => {
      const moved = event.clientX - from;
      const button = $(moved < 0 ? 'shop-next' : 'shop-prev');
      if (from !== null && Math.abs(moved) > 60 && !button.disabled) button.click();
      from = null;
    });
    box.addEventListener('wheel', event => {
      if (performance.now() - (this.wheeled || 0) < 220 || Math.abs(event.deltaY) < 8) return;
      this.wheeled = performance.now();
      const button = $(event.deltaY > 0 ? 'shop-next' : 'shop-prev');
      if (!button.disabled) button.click();
    }, { passive: true });
  }

  // Lo que toca enseñar: cada entrada sabe dibujar su ficha.
  entries() {
    const { category, sub, text } = this.view;
    const wanted = plain(text.trim());
    if (wanted) return this.products.filter(item => plain(item.name).includes(wanted)).map(item => () => this.card(item));
    if (category === 'news') return packCards(sub);
    if (category === 'expand') return this.expansions();
    if (category === 'storage') {
      return Object.entries(this.stored).map(([id, amount]) => [app.catalog.get(Number(id)), amount]).filter(([item]) => item)
        .map(([item, amount]) => () => h('div', { class: 'card kept' },
          h('button', { class: 'put', 'data-item': item.id, title: item.name, onclick: () => this.start(item, 'stored') },
            h('strong', { class: tr(item.name).length > 26 ? 'long' : null }, item.name), thumb(item, 120), h('span', { class: 'fact' }, h('i', {}, 'Tienes'), h('b', {}, `× ${amount}`))),
          h('button', { class: 'btn small', 'data-sell': item.id, onclick: () => this.sell(item, amount) }, 'Vender', ...this.worth(item, 1).map(([kind, cost]) => price(kind, cost)))));
    }
    return (this.shelves.get(category) || []).filter(item => !sub || item.shelf === sub).map(item => () => this.card(item));
  }

  // Lo que se recupera por `count` iguales, por monedas. Como en el servidor, primero salen los que llegaron más baratos.
  worth(item, count) {
    const cheap = (this.cheap[item.id] || []).slice(0, count);
    const total = { [item.cost_type]: Math.max(0, item.cost) * (count - cheap.length) };
    for (const paid of cheap) {
      for (const [kind, cost] of typeof paid === 'number' ? [[item.cost_type, paid]] : Object.entries(paid)) total[kind] = (total[kind] || 0) + cost;
    }
    return Object.entries(total).filter(([, cost]) => cost > 0);
  }

  // Dos salidas para lo guardado: recuperar lo que costó o deshacerse de ello por 0.
  sell(item, amount, count = 1) {
    const worth = this.worth(item, count);
    const run = free => async () => {
      closeDialog();
      const answer = await this.sellStored(item, count, free);
      if (!answer?.result) return;
      const { refund, kind, back = refund ? { [kind]: refund } : {} } = answer.result;
      const got = Object.entries(back).map(([type, sum]) => tr(`${number(sum)} de ${RESOURCE[type].name}`));
      sound('collect');
      if (got.length) toast(`Vendido: ${item.name}. Recuperas ${got.join(' + ')}.`, 'good');
      else toast(`Vendido por 0: ${item.name}.`, 'good');
      if (sheetOpen() === 'shop') this.open({ category: 'storage', sub: 0, text: '', page: this.view.page });
    };
    const pick = value => () => this.sell(item, amount, value);
    openDialog(`Vender: ${item.name}`, [
      h('p', {}, worth.length ? 'Recupera lo que costó o véndelo por 0. Lo que vino de un paquete, del mezclador o del establo devuelve lo que pagaste por ello. Ese dinero no vuelve a dar experiencia.'
        : 'Es un regalo sin precio: solo se puede vender por 0.'),
      amount > 1 ? h('div', { class: 'actions' }, h('span', { class: 'stepper' },
        h('button', { 'aria-label': 'Menos', id: 'sell-less', disabled: count <= 1, onclick: pick(count - 1) }, icon('minus')), h('b', {}, `${count} / ${amount}`),
        h('button', { 'aria-label': 'Más', id: 'sell-more', disabled: count >= amount, onclick: pick(count + 1) }, icon('plus'))),
      h('button', { class: 'btn quiet', id: 'sell-all', disabled: count >= amount, onclick: pick(amount) }, 'Todos')) : null,
      h('div', { class: 'actions' }, h('button', { class: 'btn danger', id: 'sell-free', onclick: run(true) }, 'Vender por 0'),
        worth.length ? h('button', { class: 'btn', id: 'confirm', onclick: run(false) }, 'Recuperar', ...worth.map(([kind, cost]) => price(kind, cost))) : null)]);
  }

  fill() {
    const box = $('shop-cards');
    const { category, text } = this.view;
    const wide = !text.trim() && (category === 'news' || category === 'expand');
    const entries = this.entries();
    box.classList.toggle('packs', wide && category === 'news');
    box.classList.toggle('lands', wide && category === 'expand');
    const [width, height] = category === 'news' && wide ? [330, 116] : category === 'expand' && wide ? [170, 1e4] : CARD.map(side => side * Math.max(1, Math.min(1.2, window.innerWidth * 0.0095 / 14))); // Crecen con la letra, como en html5.css.
    const columns = Math.max(category === 'news' && wide ? 1 : 2, Math.min(6, Math.floor((box.clientWidth + 12) / (width + 12))));
    const rows = Math.max(1, Math.floor((box.clientHeight + 12) / (height + 12)));
    const size = category === 'expand' && wide ? 3 : columns * rows;
    const pages = Math.max(1, Math.ceil(entries.length / size));
    if (this.view.focus) this.view.page = Math.floor((this.shelves.get(category) || []).findIndex(item => item.id === this.view.focus) / size);
    const page = this.view.page = Math.max(0, Math.min(pages - 1, this.view.page));
    box.style.setProperty('--columns', columns);
    box.style.setProperty('--rows', rows);
    box.replaceChildren(...entries.slice(page * size, (page + 1) * size).map(draw => draw()));
    if (!entries.length) {
      box.append(h('p', { class: 'empty' }, text.trim() ? `No hay nada que se llame «${text.trim()}».` : 'Aquí se guardan los edificios que retires del mapa. Selecciona uno y pulsa «Guardar».'));
    }
    $('shop-prev').disabled = page === 0;
    $('shop-next').disabled = page === pages - 1;
    $('shop-page').textContent = pages > 1 ? `${page + 1} / ${pages}` : '';
  }

  expansions() {
    const card = (image, name, text, act, id) => () => h('button', { class: 'card land', id, onclick: act }, h('img', { src: asset(`/assets/html5/ui/shop-${image}.webp`), alt: name }), h('p', {}, text));
    return [card('expand', 'Amplía tu pueblo', 'Pulsa un cartel «En venta» del mapa para ampliar tu pueblo.', () => { closeSheet(); this.land(); }, 'expand-land'),
      card('conquer', 'Conquista el mundo', 'Compite contra otros imperios y conquista el mundo.', () => this.battles(), 'expand-world'),
      card('troll', 'Civilización troll', 'Construye con la civilización de los trolls.', () => this.open({ category: 'troll', sub: 0, text: '' }), 'expand-troll')];
  }

  // Pone al día qué se puede pagar sin cambiar de página.
  refresh() { this.fill(); }

  // Los héroes que solo acuden a su templo: la ficha lleva al templo o, si aún no está construido, a comprarlo.
  sealed(item, facts) {
    const temple = app.catalog.get(item.temple);
    return h('button', { class: 'card sealed', 'data-item': item.id, title: item.name, onclick: () => {
      const built = app.engine.world.entities.some(entity => entity.id === item.temple && entity.side === 0);
      if (built) { closeSheet(); shrine(item.temple); return; }
      this.reveal(temple);
      toast(`${item.name} solo se consigue en su templo. Constrúyelo y entrega las ofrendas.`);
    } }, h('strong', {}, item.name), thumb(item, 120), h('small', {}, facts.join(' · ')),
    h('span', { class: 'seal' }, icon('lock'), 'Solo en su templo'));
  }

  card(item) {
    const cost = [[item.cost_type, item.cost]];
    const locked = state.resources.level < item.min_level;
    const canPay = affordable(cost);
    const facts = [];
    if (item.population && item.type === 'b') facts.push(`+${item.population} población`);
    if (item.collect && item.activation) facts.push(`${item.collect} de ${RESOURCE[item.collect_type]?.name ?? 'recursos'} cada ${clock(item.activation)}`.replace(' 0 min', '').replace(' 0 s', ''));
    if (item.trains) facts.push(`Entrena ${app.catalog.get(item.trains)?.name ?? ''}`);
    if (item.attack) facts.push(`Ataque ${item.attack}`, `Vida ${item.life}`);
    if (item.temple) return this.sealed(item, facts);
    return h('button', { class: `card${canPay && !locked ? '' : ' off'}${item.id === this.last ? ' last' : ''}`, 'data-item': item.id, title: item.name, onclick: () => {
      if (locked) toast(`Necesitas el nivel ${item.min_level}.`, 'error');
      else if (!canPay) toast(missing(cost), 'error');
      else if (item.type === 'u' && freePopulation() < item.population) toast('No hay población libre. Construye más casas.', 'error');
      else this.start(item, 'buy');
    } }, item.id === this.last ? h('em', { class: 'ribbon' }, 'Última compra') : null, h('strong', { class: tr(item.name).length > 26 ? 'long' : null }, item.name), thumb(item, 120), facts.length ? h('small', {}, facts.join(' · ')) : null,
    item.xp ? h('span', { class: 'fact' }, h('i', {}, 'Exp. ganada'), h('b', {}, `${item.xp} exp`)) : null,
    h('span', { class: 'fact' }, h('i', {}, 'Coste'), locked ? h('span', { class: 'price missing' }, icon('lock'), `Nivel ${item.min_level}`) : price(...cost[0], canPay)));
  }

  // ------------------------------------------------------------- colocación

  start(item, mode, entity = null) {
    const { engine } = app;
    // El Corazón de Bahamut no es un edificio: no se coloca, se entrega en el templo.
    if (mode === 'stored' && state.config.legends?.temple.some(([kind, what]) => kind === 'i' && what === item.id)) {
      toast('El Corazón de Bahamut es la última ofrenda del templo del dragón supremo. Guárdalo en el almacén hasta entonces.');
      return;
    }
    closeSheet();
    engine.select([]);
    const from = entity || engine.tileAt(engine.width / 2, engine.height / 2);
    engine.ghost = { item, mode, moving: entity, orientation: entity?.row[3] || 0, x: from.x, y: from.y, ok: false, placed: 0, pending: [] };
    if (!entity) this.suggest(item, from);
    this.aim(engine.ghost);
    this.render();
  }

  // Hueco válido más cercano al centro: en móvil no hace falta buscarlo a mano.
  suggest(item, from) {
    const { world, ghost } = app.engine;
    let best = Infinity;
    for (let dy = -22; dy <= 22; dy += 1) {
      for (let dx = -22; dx <= 22; dx += 1) {
        const x = from.x + dx;
        const y = from.y + dy;
        const distance = Math.hypot(dx, dy);
        if (distance >= best || !this.fits(item, x, y)) continue;
        // Detrás de un edificio alto quedaría tapado: mejor uno despejado.
        const score = distance + (this.hidden(item, x, y) ? 9 : 0);
        if (score < best) { best = score; ghost.x = x; ghost.y = y; }
      }
    }
  }
  // Los que aún no ha confirmado el servidor también ocupan su sitio.
  fits(item, x, y) {
    const { ghost, world } = app.engine;
    return world.canPlace(item, x, y, ghost.moving) && !ghost.pending.some(spot => Math.abs(spot.x - x) < item.width && Math.abs(spot.y - y) < item.height);
  }
  hidden(item, x, y) {
    const { world } = app.engine;
    for (let step = 1; step <= 7; step += 1) {
      const cx = x - Math.floor(item.width / 2) + step;
      const cy = y - Math.floor(item.height / 2) + step;
      if (world.inside(cx, cy) && world.solid[cy * world.size + cx]) return true;
    }
    return false;
  }

  aim(tile) {
    const { ghost } = app.engine;
    if (!ghost) return;
    ghost.x = tile.x;
    ghost.y = tile.y;
    ghost.ok = this.fits(ghost.item, tile.x, tile.y);
  }

  // En táctil el primer toque apunta y el segundo sobre el mismo sitio coloca.
  tap(tile, touch) {
    const { ghost } = app.engine;
    const same = ghost.x === tile.x && ghost.y === tile.y;
    this.aim(tile);
    if (!touch || same) this.confirm(touch);
  }

  // next: propone el siguiente hueco. Con el ratón no hace falta, ya lo lleva el puntero.
  confirm(next = true) {
    const { ghost } = app.engine;
    if (!ghost) return;
    // Un doble clic no compra dos ni se queja de que el sitio esté ocupado.
    if (ghost.placed && performance.now() - ghost.at < 350 && (next || !ghost.ok)) return;
    if (!ghost.ok) { toast('Aquí no cabe: necesitas espacio libre en tu territorio.', 'error'); return; }
    const { item, x, y, mode, moving } = ghost;
    if (mode === 'move') { this.cancel(); this.move(moving, x, y); return; }
    const stored = mode === 'stored';
    // Lo que falta por confirmar ya está gastado.
    const cost = () => [[item.cost_type, item.cost * (ghost.pending.length + 1)]];
    if (!stored && !affordable(cost())) { this.cancel(); toast(missing(cost()), 'error'); return; }
    const spot = { x, y };
    ghost.pending.push(spot);
    const answer = (stored ? this.placeStored : this.buy)(item, x, y);
    if (!stored) this.remember(item);
    // Los edificios se ponen en serie: el cursor sigue armado hasta «Terminar», o hasta que no queden o no alcance.
    const more = () => (stored ? (this.stored[item.id] || 0) > ghost.pending.length : affordable(cost()));
    if (item.type !== 'b' || UNIQUE.includes(item.id) || (stored && !more())) { this.cancel(); return; }
    Object.assign(ghost, { placed: ghost.placed + 1, at: performance.now(), ok: false });
    if (next) { this.suggest(item, spot); this.aim(ghost); }
    this.render();
    answer.then(done => {
      ghost.pending.splice(ghost.pending.indexOf(spot), 1);
      if (app.engine.ghost !== ghost) return;
      if (done && more()) return;
      this.cancel();
      if (done && !stored) toast(missing(cost()), 'error');
    });
  }

  cancel() {
    app.engine.ghost = null;
    this.render();
  }

  render() {
    const { ghost } = app.engine;
    const bar = $('placing');
    bar.hidden = !ghost;
    document.body.classList.toggle('placing', Boolean(ghost));
    if (!ghost) return;
    bar.replaceChildren(thumb(ghost.item, 44), h('div', { class: 'who' }, h('strong', {}, ghost.item.name),
      ghost.mode === 'buy' ? price(ghost.item.cost_type, ghost.item.cost) : h('small', {}, ghost.mode === 'move' ? 'Elige el nuevo sitio' : 'Desde el almacén')),
    h('button', { class: 'btn quiet', id: 'place-cancel', onclick: () => this.cancel() }, ghost.placed ? 'Terminar' : 'Cancelar'),
    h('button', { class: 'btn', id: 'place-ok', onclick: () => this.confirm() }, 'Colocar'));
  }
}
